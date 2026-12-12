# -*- coding: utf-8 -*-
"""Fabricación por tipo de mueble (paquete 1.30, M130-04).

Una tabla por compañía: una fila por tipo de mueble y una columna por etapa de
la cadena de plantas. Se guardan solo las etapas apagadas: sin cambios, todos
los muebles recorren toda la cadena, como antes del paquete, y una etapa nueva
de la cadena entra prendida.

Al emitir el requerimiento de fabricación, la tipología sin producto o sin
lista recibe la estructura que crea la importación de la receta (producto del
mueble, intermedios y una lista por etapa), sin líneas de material, con las
etapas que la tabla marca para su tipo."""
from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.al_construction_planner.models.common import TYPOLOGY_FAMILIES

from .construction_stage_bom import RECIPE_SEQUENCE


class ConstructionFamilyStageOff(models.Model):
    _name = 'construction.family.stage.off'
    _description = 'Etapa que no recorre un tipo de mueble'
    _check_company_auto = True

    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, default=lambda self: self.env.company,
        ondelete='cascade')
    family = fields.Selection(TYPOLOGY_FAMILIES, string='Tipo de mueble', required=True)
    stage_id = fields.Many2one(
        'construction.stage', string='Etapa', required=True, ondelete='cascade')

    _family_stage_unique = models.Constraint(
        'UNIQUE(company_id, family, stage_id)',
        'La etapa ya está apagada para ese tipo de mueble.')

    @api.model
    def _construction_stages_for(self, family, company):
        """Etapas de la cadena que recorre ``family`` en ``company``."""
        chain = self.env['construction.stage']._production_chain(company)
        # La tabla la lee quien emite, aunque no administre la configuración.
        off = self.sudo().search([('company_id', '=', company.id), ('family', '=', family)])
        return chain - off.stage_id

    @api.model
    def _construction_result_label(self, chain, stages):
        """«Solo corte», «Corte y armado» o los nombres de las etapas."""
        if stages == chain[:1]:
            return self.env._('Solo corte')
        if len(chain) == 2 and stages == chain:
            return self.env._('Corte y armado')
        return ', '.join(stage._label() for stage in stages)

    @api.model
    def get_family_stage_table(self):
        """Datos de la tabla de Ajustes."""
        company = self.env.company
        chain = self.env['construction.stage']._production_chain(company)
        off = self.search([('company_id', '=', company.id)])
        rows = []
        for family, label in self._fields['family']._description_selection(self.env):
            stages = chain - off.filtered(lambda r: r.family == family).stage_id
            rows.append({
                'family': family, 'name': label,
                'on': stages.ids,
                'result': self._construction_result_label(chain, stages),
                'cut_only': stages == chain[:1],
            })
        return {
            'stages': [{'id': stage.id, 'name': stage._label(), 'index': index}
                       for index, stage in enumerate(chain)],
            'rows': rows,
            'can_edit': self.has_access('create'),
        }

    @api.model
    def toggle_family_stage(self, family, stage_id):
        """Un clic prende o apaga la etapa del tipo de mueble y se guarda."""
        company = self.env.company
        if family not in dict(TYPOLOGY_FAMILIES):
            raise UserError(self.env._('Tipo de mueble desconocido.'))
        chain = self.env['construction.stage']._production_chain(company)
        stage = chain.filtered(lambda s: s.id == stage_id)
        if not stage:
            raise UserError(self.env._('La etapa no es de la cadena de plantas de la compañía.'))
        record = self.search([('company_id', '=', company.id), ('family', '=', family),
                              ('stage_id', '=', stage.id)])
        if record:
            record.unlink()
        else:
            if len(self._construction_stages_for(family, company)) <= 1:
                raise UserError(self.env._(
                    'Un tipo de mueble recorre al menos una etapa.'))
            self.create({'company_id': company.id, 'family': family, 'stage_id': stage.id})
        return self.get_family_stage_table()


class ConstructionTypology(models.Model):
    _inherit = 'construction.typology'

    construction_structure_empty = fields.Boolean(
        string='Estructura sin materiales', readonly=True, copy=False,
        help='La estructura de fabricación se creó al emitir el requerimiento, sin receta: '
             'Oficina Técnica completa sus listas al importarla (paquete 1.30, M130-04).')

    def _construction_needs_structure(self):
        """Sin producto o sin lista: recibe la estructura al emitir."""
        self.ensure_one()
        # La estructura la lee quien emite, aunque no administre productos.
        typology_sudo = self.sudo()
        return not (typology_sudo.product_tmpl_id and (
            typology_sudo.production_bom_id or typology_sudo.bom_id))

    def _construction_ensure_structure(self, company=None):
        """Producto del mueble, receta vacía y una lista por etapa de su tipo,
        sin líneas, con la misma regla que la importación de la receta."""
        for typology in self:
            if not typology._construction_needs_structure():
                continue
            target = company or typology.company_id or self.env.company
            stages = self.env['construction.family.stage.off']._construction_stages_for(
                typology.family, target)
            if not stages:
                continue
            # sudo: quien emite no administra productos ni listas; el sistema
            # crea la estructura como la crea la importación.
            typology_sudo = typology.sudo()
            template_sudo = typology_sudo.product_tmpl_id
            if not template_sudo:
                name = '%s · %s' % (typology.name, typology.project_id.name)
                Template_sudo = self.env['product.template'].sudo()
                template_sudo = Template_sudo.search([
                    ('name', '=', name), ('company_id', 'in', [target.id, False])], limit=1) \
                    or Template_sudo.create({'name': name, 'type': 'consu', 'is_storable': True,
                                             'company_id': target.id})
            values = {'product_tmpl_id': template_sudo.id, 'construction_structure_empty': True}
            if not typology_sudo.bom_id:
                values['bom_id'] = self.env['mrp.bom'].sudo().create({
                    'product_tmpl_id': template_sudo.id, 'product_qty': 1.0,
                    'company_id': target.id, 'sequence': RECIPE_SEQUENCE,
                    'code': self.env._('Receta (presupuesto)')}).id
            typology_sudo.write(values)
            Bom_sudo = self.env['mrp.bom'].sudo().with_context(active_test=False)
            previous = self.env['product.product']
            for stage in stages:
                if stage == stages[-1]:
                    bom = typology._construction_write_bom(
                        typology_sudo.production_bom_id, template_sudo, stage, target, {},
                        previous)
                    typology_sudo.production_bom_id = bom
                    continue
                product = typology._construction_intermediate_product(stage, target)
                bom = Bom_sudo.search([('product_tmpl_id', '=', product.product_tmpl_id.id),
                                       ('company_id', 'in', (target.id, False))], limit=1)
                typology._construction_write_bom(bom, product.product_tmpl_id, stage, target,
                                                 {}, previous)
                previous = product
        return True
