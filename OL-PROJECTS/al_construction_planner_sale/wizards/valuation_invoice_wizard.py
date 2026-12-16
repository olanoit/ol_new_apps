# -*- coding: utf-8 -*-
"""Vista previa de la factura de la valorización (paquete 1.17, M117-25).

Paquete 17 de CREVAL, CR-130, punto 10: muestra las líneas tal como saldrán,
con sus impuestos e importes, marca las que el comprobante electrónico no
admite (importe cero, sin impuesto) y compara la base con lo confirmado. Con
una línea no admitida o un total distinto, la factura no se crea."""
from markupsafe import Markup

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang

from ..models.construction_valuation import INVOICE_REVIEW

FORM_LABELS = {'by_partida': 'Por partida', 'single': 'Una línea por valorización'}


class ConstructionValuationInvoiceWizard(models.TransientModel):
    _name = 'construction.valuation.invoice.wizard'
    _description = 'Vista previa de la factura de la valorización'

    valuation_id = fields.Many2one('construction.valuation', string='Valorización', required=True,
                                   ondelete='cascade')
    partner_id = fields.Many2one(related='valuation_id.partner_id', string='Cliente')
    invoice_form = fields.Char(string='Forma de la factura', compute='_compute_preview')
    preview_html = fields.Html(string='Factura', compute='_compute_preview', sanitize=False)
    totals_html = fields.Html(string='Totales', compute='_compute_preview', sanitize=False)
    review_ok = fields.Boolean(string='Conforme', compute='_compute_preview')
    review_message = fields.Char(string='Revisión', compute='_compute_preview')
    warning = fields.Char(string='Aviso', compute='_compute_preview')
    missing = fields.Char(string='Lo que falta', compute='_compute_preview')

    def _compute_preview(self):
        today = fields.Date.context_today(self)
        for wizard in self:
            valuation = wizard.valuation_id
            wizard.missing = wizard.warning = False
            wizard.review_ok = False
            wizard.review_message = False
            wizard.totals_html = False
            wizard.invoice_form = FORM_LABELS.get(valuation._construction_invoice_form())
            try:
                lines, _delivered = valuation._prepare_invoice_lines(today)
            except UserError as error:
                wizard.missing = error.args[0]
                wizard.preview_html = False
                continue
            review = valuation._construction_invoice_review(lines, today)
            currency = review['currency']
            wizard.warning = valuation._construction_advance_warning()
            wizard.review_ok = not review['problems']
            wizard.review_message = self.env._(
                'Todas las líneas están conformes para el comprobante electrónico.') \
                if wizard.review_ok else ' '.join(review['problems'])

            def money(amount, currency=currency):
                return formatLang(self.env, amount, currency_obj=currency)

            rows = Markup('').join(
                Markup('<tr><td class="o_cp_invoice_preview_name">%s</td>'
                       '<td class="text-end">%s</td><td class="text-end">%s</td><td>%s</td>'
                       '<td class="text-end">%s</td><td><span class="badge text-bg-%s">%s</span>'
                       '</td></tr>') % (
                    Markup('<br/>').join((row['name'] or '').split('\n')),
                    formatLang(self.env, row['quantity']), money(row['price_unit']),
                    row['taxes'], money(row['amount']), INVOICE_REVIEW[row['review']][1],
                    self.env._(INVOICE_REVIEW[row['review']][0]))  # pylint: disable=translation-not-lazy
                for row in review['lines'])
            wizard.preview_html = Markup(
                '<div class="o_cp_invoice_preview" style="max-height: 340px; overflow-y: auto;">'
                '<table class="table table-sm o_main_table mb-0"><thead class="sticky-top bg-white">'
                '<tr><th>%s</th><th class="text-end">%s</th><th class="text-end">%s</th>'
                '<th>%s</th><th class="text-end">%s</th><th>%s</th></tr></thead>'
                '<tbody>%s</tbody></table></div>') % (
                self.env._('Línea'), self.env._('Cantidad'), self.env._('Precio'),
                self.env._('Impuestos'), self.env._('Importe'), self.env._('Revisión'), rows)
            status = self.env._('Igual') if review['equal'] else self.env._('Distinto')
            wizard.totals_html = Markup(
                '<table class="table table-sm mb-0 ms-auto" style="width: 380px;"><tbody>'
                '<tr><td>%s</td><td class="text-end">%s</td></tr>'
                '<tr><td>%s</td><td class="text-end">%s</td></tr>'
                '<tr class="fw-bold"><td>%s</td><td class="text-end">%s</td></tr>'
                '<tr><td>%s</td><td class="text-end">%s <span class="badge text-bg-%s">%s</span>'
                '</td></tr></tbody></table>') % (
                self.env._('Base imponible'), money(review['base']),
                self.env._('IGV'), money(review['tax']),
                self.env._('Total'), money(review['total']),
                self.env._('Total de la valorización (sin IGV)'), money(review['expected']),
                'success' if review['equal'] else 'danger', status)

    def action_create(self):
        self.ensure_one()
        return self.valuation_id.action_create_invoice()
