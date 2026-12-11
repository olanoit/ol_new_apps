# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    # El nativo avisa del cheque repetido solo en el formulario del pago, cuando
    # el pago ya está publicado; al cobrar desde la factura no se ve.
    l10n_pe_check_duplicate_msg = fields.Text(
        string='Aviso de cheque repetido', compute='_compute_l10n_pe_check_duplicate_msg')

    @api.depends('payment_method_code', 'company_id', 'l10n_latam_new_check_ids.name',
                 'l10n_latam_new_check_ids.issuer_vat')
    def _compute_l10n_pe_check_duplicate_msg(self):
        Check = self.env['l10n_latam.check']
        for wizard in self:
            found = Check
            if wizard.payment_method_code == 'new_third_party_checks':
                for line in wizard.l10n_latam_new_check_ids.filtered(
                        lambda l: l.name and l.issuer_vat):
                    # Odoo 20: el cheque ya no guarda el banco; se identifica
                    # por su número y el documento del emisor.
                    found |= Check.search([
                        ('company_id', '=', wizard.company_id.id),
                        ('issuer_vat', '=', line.issuer_vat),
                        ('name', '=', line.name),
                        ('payment_id.state', 'not in', ['draft', 'canceled']),
                    ], limit=1)
            wizard.l10n_pe_check_duplicate_msg = found and self.env._(
                'Ya hay un cheque con el mismo número y emisor: %(checks)s. '
                'Revise que no lo esté registrando dos veces.',
                checks=', '.join(found.mapped(lambda c: '%s (%s)' % (c.name, c.payment_id.name)))) or False
