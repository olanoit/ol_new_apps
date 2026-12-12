# -*- coding: utf-8 -*-
from odoo import Command, models


class ConstructionPlanProductionWizard(models.TransientModel):
    _inherit = 'construction.plan.production.wizard'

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
        if created:
            notes.append(self.env._(
                'Se crea al emitir: la estructura de %s, sin materiales, con las etapas de su '
                'tipo de mueble.', ', '.join(self.env['construction.typology'].browse(
                    sorted(created)).mapped('display_name'))))
        if unmeasured:
            notes.append(self.env._('Sin marcar como medidos: %s.', ', '.join(
                self._space_label(task) for task in unmeasured)))
        return values, notes
