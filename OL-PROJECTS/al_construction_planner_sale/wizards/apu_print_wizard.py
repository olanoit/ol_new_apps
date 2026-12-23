# -*- coding: utf-8 -*-
"""Análisis de precios unitarios de la cotización (paquete 22 de CREVAL,
CR-174): sus partidas en orden, con el costo unitario de la línea, y al final
las que no tienen receta."""
from odoo import api, fields, models
from odoo.tools import format_date


class ConstructionApuPrintWizard(models.TransientModel):
    _inherit = 'construction.apu.print.wizard'

    sale_order_id = fields.Many2one('sale.order', string='Cotización', readonly=True)

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get('active_model') == 'sale.order' and 'sale_order_id' in fields_list:
            values['sale_order_id'] = self.env.context.get('active_id')
        return values

    @api.depends('sale_order_id')
    def _compute_summary(self):
        return super()._compute_summary()

    def _construction_apu_content(self):
        order = self.sale_order_id
        if not order:
            return super()._construction_apu_content()
        sheets, missing = [], []
        section = subsection = ''
        for row in order._construction_budget_sections():
            if row['kind'] == 'section':
                section, subsection = self._construction_apu_title(row['item'], row['name']), ''
            elif row['kind'] == 'subsection':
                subsection = self._construction_apu_title(row['item'], row['name'])
            if row['kind'] != 'partida':
                continue
            line = row['line']
            uom = line.product_uom_id.name
            template = line.construction_execution_template_id
            if not template.line_ids:
                missing.append({'item': row['item'], 'name': row['name'], 'uom': uom})
                continue
            # La ruta del libro trae todos los títulos; sin ella, la sección y
            # la subsección de la cotización.
            path = [self._construction_apu_title(code, name)
                    for code, name in line.construction_budget_path or []] \
                or [title for title in (section, subsection) if title]
            sheets.append(template._construction_apu_sheet(
                # Sin costo guardado en la línea (partida escrita a mano), el
                # de la receta.
                unit_cost=line.construction_cost_apu or None,
                item=row['item'], name=row['name'], titles=' › '.join(path), uom=uom,
                project=order.project_id))
        return sheets, missing

    @api.model
    def _construction_apu_title(self, item, name):
        name = name or ''
        return name if not item or name.startswith('%s ' % item) or name == item \
            else '%s %s' % (item, name)

    def _construction_apu_header(self, sheets):
        header = super()._construction_apu_header(sheets)
        order = self.sale_order_id
        if order:
            header.update({
                'company': order.company_id,
                'project': order.project_id.name or order.construction_site_name or False,
                'partner': order.partner_id.name,
                'document': self.env._(
                    'Cotización %(name)s · %(date)s', name=order.name,
                    date=format_date(self.env, order.date_order, date_format='dd/MM/yyyy')),
            })
        return header
