# -*- coding: utf-8 -*-
"""Pie del presupuesto en la cotización y en su impresión (paquete 13 de
CREVAL, CR-104).

En una obra por partidas el precio de cada partida es su costo directo para
el cliente. Debajo de las partidas va el pie: costo directo, gastos
generales, imprevistos, utilidad y descuento, total sin IGV, IGV y total. Las
líneas del pie son líneas de la venta con «Rol en la obra» distinto de
Partida: la lista de la cotización no las muestra ni las suma en las
secciones, y el bloque «Pie del presupuesto» va en el lugar de los totales.
Los importes y los impuestos no cambian."""
import re

from odoo import api, fields, models

from .construction_valuation_progress import LINE_ROLES

PCT_IN_NAME = re.compile(r'(-?\d+(?:[.,]\d+)?)\s*%')


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _construction_is_footer(self):
        self.ensure_one()
        return not self.display_type and not self.is_downpayment and \
            self.construction_line_role not in (False, 'partida')

    def _construction_footer_pct_value(self):
        """El «% del pie» de la línea; en las líneas anteriores al paquete 13,
        el que dice su nombre («Gastos generales 6.0 %»)."""
        self.ensure_one()
        if self.construction_footer_pct:
            return self.construction_footer_pct
        match = PCT_IN_NAME.search((self.name or '').splitlines()[0] if self.name else '')
        return abs(float(match.group(1).replace(',', '.'))) if match else 0.0


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    construction_has_footer = fields.Boolean(
        string='Con pie del presupuesto', compute='_compute_construction_footer')
    construction_footer_html = fields.Html(
        string='Pie del presupuesto', compute='_compute_construction_footer', sanitize=False)

    # Paquete 16, CR-132: las líneas del pie, que la lista de la cotización
    # no muestra, con su presentación en la factura.
    construction_footer_line_ids = fields.One2many(
        'sale.order.line', 'order_id', string='Líneas del pie',
        domain=[('display_type', '=', False),
                ('construction_line_role', 'not in', (False, 'partida'))])

    @api.depends('order_line.price_subtotal', 'order_line.construction_line_role',
                 'order_line.construction_footer_pct', 'order_line.display_type',
                 'order_line.construction_invoice_presentation',
                 'amount_total', 'tax_totals', 'currency_id')
    def _compute_construction_footer(self):
        for order in self:
            has_footer = any(line._construction_is_footer() for line in order.order_line)
            order.construction_has_footer = has_footer
            order.construction_footer_html = self.env['ir.qweb']._render(
                'al_construction_planner_sale.construction_footer_block',
                {'footer': order._construction_footer_data(), 'show_inside': True}) \
                if has_footer else False

    def _construction_is_budget_quote(self):
        """La cotización de una obra por partidas: líneas del libro de
        presupuesto (con ítem) o del pie. Se imprime con la plantilla de
        partidas y pie; las demás, como siempre."""
        self.ensure_one()
        return any(line.construction_budget_item or line._construction_is_footer()
                   for line in self.order_line if not line.display_type)

    def _construction_footer_data(self):
        """Costo directo, líneas del pie (concepto, %, importe; sin las de
        importe 0), total sin IGV, impuestos por grupo y total, de los
        importes e impuestos de la cotización."""
        self.ensure_one()
        currency = self.currency_id
        lines = self.order_line.filtered(lambda l: not l.display_type and not l.is_downpayment)
        footer = lines.filtered(lambda l: l._construction_is_footer())
        labels = dict(LINE_ROLES)
        rows = []
        for role, _label in LINE_ROLES[1:]:
            for line in footer.filtered(lambda l, r=role: l.construction_line_role == r).sorted(
                    lambda l: (l.sequence, l.id)):
                if currency.is_zero(line.price_subtotal):
                    continue
                rows.append({'label': labels[role], 'pct': line._construction_footer_pct_value(),
                             'amount': line.price_subtotal,
                             'inside': line.construction_invoice_presentation == 'inside'})
        taxes = []
        Tax = self.env['account.tax']
        for subtotal in (self.tax_totals or {}).get('subtotals', []):
            for group in subtotal.get('tax_groups', []):
                involved = Tax.browse(group.get('involved_tax_ids') or [])
                rates = set(involved.mapped('amount'))
                pct = rates.pop() if involved and len(rates) == 1 and all(
                    tax.amount_type == 'percent' for tax in involved) else None
                taxes.append({'label': group.get('group_name'), 'pct': pct,
                              'amount': group.get('tax_amount_currency', 0.0)})
        return {
            'currency': currency,
            'direct': sum((lines - footer).mapped('price_subtotal')),
            'rows': rows,
            'untaxed': self.amount_untaxed,
            'taxes': taxes,
            'total': self.amount_total,
        }

    def _construction_budget_sections(self):
        """Filas del detalle impreso: especialidad y sub-especialidad con su
        ítem y su total, y las partidas; sin las líneas del pie.

        :return: [{'kind': 'section'|'subsection'|'partida'|'note', 'item', 'name',
            'line', 'total'}]
        """
        self.ensure_one()
        rows, current = [], {}
        counters = [0, 0]
        for line in self.order_line.sorted(lambda l: (l.sequence, l.id)):
            if line.is_downpayment or (not line.display_type and line._construction_is_footer()):
                continue
            if line.display_type == 'line_section':
                counters = [counters[0] + 1, 0]
                row = {'kind': 'section', 'item': False, 'name': line.name, 'total': 0.0,
                       'line': line, 'number': '%02d' % counters[0]}
                rows.append(row)
                current = {'section': row}
            elif line.display_type == 'line_subsection':
                counters[1] += 1
                row = {'kind': 'subsection', 'item': False, 'name': line.name, 'total': 0.0,
                       'line': line, 'number': '%02d.%02d' % tuple(counters)}
                rows.append(row)
                current['subsection'] = row
            elif line.display_type:
                rows.append({'kind': 'note', 'name': line.name, 'line': line})
            else:
                rows.append({'kind': 'partida', 'line': line,
                             'item': line.construction_budget_item or '',
                             'name': self._construction_client_description(line)})
                for key in ('section', 'subsection'):
                    if current.get(key):
                        current[key]['total'] += line.price_subtotal
        # El ítem de un título sale del de su primera partida: 01.02.01 → 01 y
        # 01.02; en el formato compacto del libro, 2.0105 → 2 y 2.01.
        section_item = False
        for index, row in enumerate(rows):
            if row['kind'] not in ('section', 'subsection'):
                continue
            depth = 1 if row['kind'] == 'section' else 2
            item = False
            for other in rows[index + 1:]:
                if other['kind'] == 'section' or (depth == 2 and other['kind'] == 'subsection'):
                    break
                if other['kind'] == 'partida' and other['item']:
                    item = other['item']
                    break
            row['item'] = self._construction_title_item(item, depth)
            if depth == 1:
                row['item'] = row['item'] or row['number']
                section_item = row['item']
            elif not row['item']:
                row['item'] = '%s.%s' % (section_item or row['number'].split('.')[0],
                                         row['number'].split('.')[1])
        return rows

    @api.model
    def _construction_title_item(self, item, depth):
        """Ítem del título de nivel ``depth`` (1 especialidad, 2
        sub-especialidad) a partir del ítem de una partida suya; False si no se
        puede leer."""
        parts = item.split('.') if item else []
        if len(parts) > depth:
            return '.'.join(parts[:depth])
        if depth == 2 and len(parts) == 2 and len(parts[1]) > 2:
            return '%s.%s' % (parts[0], parts[1][:2])
        return False

    @api.model
    def _construction_client_description(self, line):
        """La «Descripción para el cliente» de la partida: la primera línea de
        su descripción sin el ítem con que empieza."""
        first = (line.name or '').splitlines()[0].strip() if line.name else ''
        item = line.construction_budget_item or ''
        if item and first.startswith(item + ' '):
            first = first[len(item):].strip()
        return first or line.product_id.display_name or ''

    def _construction_specialty_summary(self):
        """Resumen del formato «Desglosado»: ítem, especialidad y total."""
        self.ensure_one()
        return [row for row in self._construction_budget_sections() if row['kind'] == 'section']
