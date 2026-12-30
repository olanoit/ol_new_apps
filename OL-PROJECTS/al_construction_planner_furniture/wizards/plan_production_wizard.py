# -*- coding: utf-8 -*-
from odoo import Command, api, fields, models


class ConstructionPlanProductionWizardLine(models.TransientModel):
    _inherit = 'construction.plan.production.wizard.line'

    # Paquete 1.30, M130-03 y M130-04: el producto que se crea al emitir y lo
    # que fabrica cada línea.
    product_label = fields.Char(string='Producto ', compute='_compute_fabrication')
    fabrication = fields.Char(string='Fabricación', compute='_compute_fabrication')
    cut_only = fields.Boolean(string='Solo corte', compute='_compute_fabrication')

    @api.depends('product_id', 'bom_id', 'typology_id')
    def _compute_fabrication(self):
        Off = self.env['construction.family.stage.off']
        for line in self:
            company = line.wizard_id.company_id or self.env.company
            chain = self.env['construction.stage']._production_chain(company)
            line.product_label = line.product_id.display_name or (
                self.env._('Se crea al emitir') if line.typology_id else '')
            stages = self.env['construction.stage']
            if line.typology_id and not line.bom_id:
                stages = Off._construction_stages_for(line.typology_id.family, company)
            elif line.bom_id:
                # La lista la lee quien emite, aunque no administre listas.
                bom_sudo = line.bom_id.sudo()
                codes = set(bom_sudo.bom_line_ids.mapped('construction_consumption_stage'))
                if bom_sudo.construction_stage:
                    codes.add(bom_sudo.construction_stage)
                has_previous = any(bom_sudo.bom_line_ids.mapped('construction_intermediate'))
                stages = chain.filtered(lambda s: s.code in codes)
                if has_previous and chain[:1] not in stages:
                    stages = chain[:1] | stages
            if not chain or not stages:
                line.fabrication, line.cut_only = False, False
                continue
            line.cut_only = stages == chain[:1]
            line.fabrication = Off._construction_result_label(chain, stages)


class ConstructionPlanProductionWizard(models.TransientModel):
    _inherit = 'construction.plan.production.wizard'

    summary_total = fields.Integer(compute='_compute_fabrication_summary')
    summary_assembly = fields.Integer(compute='_compute_fabrication_summary')
    summary_cut = fields.Integer(compute='_compute_fabrication_summary')
    summary_noun = fields.Char(compute='_compute_fabrication_summary')

    @api.depends('line_ids.space_count', 'line_ids.cut_only', 'line_ids.fabrication')
    def _compute_fabrication_summary(self):
        """Paquete 1.30, M130-03: «23 muebles · 14 corte y armado · 9 solo corte»."""
        for wizard in self:
            lines = wizard.line_ids
            wizard.summary_total = sum(lines.mapped('space_count'))
            wizard.summary_cut = sum(lines.filtered('cut_only').mapped('space_count'))
            wizard.summary_assembly = sum(lines.filtered(
                lambda l: l.fabrication and not l.cut_only).mapped('space_count'))
            wizard.summary_noun = wizard.project_id._construction_level_plural(
                lines.space_task_ids[:1], self.env._('muebles')) if wizard.project_id \
                else self.env._('muebles')

    def _production_source(self, space):
        """En mobiliario, un mueble terminado por ambiente: el producto de su
        tipología con su lista de fabricación (la última etapa de la cadena,
        paquete 1.10 M110-02) o, si no tiene, su lista de materiales."""
        typology = space.construction_typology_id
        product = typology.product_tmpl_id.product_variant_id
        bom = typology.production_bom_id or typology.bom_id
        if bom and product:
            return product, bom, 1.0, typology
        # Paquete 1.30, M130-04: sin producto o sin lista, la estructura se
        # crea al emitir con las etapas de su tipo de mueble.
        if typology and typology._construction_needs_structure() and self.env[
                'construction.family.stage.off']._construction_stages_for(
                typology.family, self.company_id or self.env.company):
            return self.env['product.product'], self.env['mrp.bom'], 1.0, typology
        return super()._production_source(space)

    def _construction_before_emit(self, lines):
        """Paquete 1.30, M130-04: las tipologías sin estructura la reciben y
        sus líneas toman el producto y la lista."""
        res = super()._construction_before_emit(lines)
        pending = lines.filtered(lambda line: line.typology_id and not line.bom_id)
        pending.typology_id._construction_ensure_structure(self.company_id or self.env.company)
        for line in pending:
            # La lista nueva la lee quien emite, aunque no administre listas.
            typology_sudo = line.typology_id.sudo()
            bom = typology_sudo.production_bom_id or typology_sudo.bom_id
            product = typology_sudo.product_tmpl_id.product_variant_id
            if not bom or not product:
                continue
            line.write({'product_id': product.id, 'bom_id': bom.id,
                        'picking_type_id': self._production_picking_type(bom).id})
        return res

    def _production_extra_values(self, line):
        """Los módulos de los ambientes de la orden (paquete 1.10, M110-03):
        al cerrarla pasan a «Producido»."""
        values = super()._production_extra_values(line)
        if self._is_replacement():
            # Los módulos de la obra siguen siendo los del mueble original.
            return values
        modules = self.env['project.task'].search([
            ('construction_space_task_id', 'in', line.space_task_ids.ids),
            ('construction_level', '=', 'module')])
        if modules:
            values['construction_module_task_ids'] = [Command.set(modules.ids)]
        return values

    def _prepare_lines(self):
        """Ambiente medido (M19-06): la orden se puede preparar igual, con el
        aviso de los ambientes que el supervisor aún no marcó como medidos."""
        values, notes = super()._prepare_lines()
        space_ids = {space_id for vals in values
                     for space_id in vals['space_task_ids'][0][2]}
        unmeasured = self.env['project.task'].browse(sorted(space_ids)).filtered(
            lambda t: t.construction_typology_id and not t.construction_measured)
        created = {vals['typology_id'] for vals in values
                   if vals.get('typology_id') and not vals.get('bom_id')}
        if created and not self.picking_type_id and not self._is_replacement():
            # La planta es la de la última etapa que recorre su tipo de mueble
            # («Solo corte» se fabrica en la planta de corte).
            company = self.company_id or self.env.company
            Off = self.env['construction.family.stage.off']
            for vals in values:
                if vals.get('typology_id') in created:
                    typology = self.env['construction.typology'].browse(vals['typology_id'])
                    stage = Off._construction_stages_for(typology.family, company)[-1:]
                    picking_type = stage.with_company(company).sudo().production_picking_type_id
                    if picking_type:
                        vals['picking_type_id'] = picking_type.id
        if created:
            notes.append(self.env._(
                'Se crea al emitir: la estructura de %s, sin materiales, con las etapas de su '
                'tipo de mueble.', ', '.join(self.env['construction.typology'].browse(
                    sorted(created)).mapped('display_name'))))
        if unmeasured:
            notes.append(self.env._('Sin marcar como medidos: %s.', ', '.join(
                self._space_label(task) for task in unmeasured)))
        return values, notes
