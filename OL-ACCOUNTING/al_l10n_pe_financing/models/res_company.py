from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    l10n_pe_fin_interest_account_id = fields.Many2one(
        'account.account', string='Cuenta de intereses compensatorios', check_company=True,
        domain="[('account_type', 'in', ('income', 'income_other'))]",
        help='Ingreso por los intereses de las ventas financiadas. Vacía: 7722 Rendimientos ganados – '
             'cuentas por cobrar comerciales.')
    l10n_pe_fin_auto_interest = fields.Boolean(
        string='Preparar notas de débito al vencer cada cuota',
        help='Cada día se crea en borrador la nota de débito con los intereses compensatorios de las '
             'cuotas vencidas de las ventas financiadas.')
    l10n_pe_fin_attach_schedule = fields.Boolean(
        string='Adjuntar el cronograma al enviar la factura', default=True)

    def _l10n_pe_fin_interest_account(self):
        """Cuenta configurada; si no hay, la 7722 del PCGE de l10n_pe o, si la empresa la archivó
        porque lleva su propio detalle, la primera 7722 activa."""
        self.ensure_one()
        company = self.root_id
        account = company.l10n_pe_fin_interest_account_id or self.env.ref(
            'account.%s_chart7722' % company.id, raise_if_not_found=False)
        if account and account.active:
            return account
        Account = self.env['account.account'].with_company(company)
        return Account.search(
            [*Account._check_company_domain(company), ('code', '=like', '7722%'), ('active', '=', True)], limit=1)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    l10n_pe_fin_interest_account_id = fields.Many2one(
        related='company_id.l10n_pe_fin_interest_account_id', readonly=False)
    l10n_pe_fin_auto_interest = fields.Boolean(related='company_id.l10n_pe_fin_auto_interest', readonly=False)
    l10n_pe_fin_attach_schedule = fields.Boolean(related='company_id.l10n_pe_fin_attach_schedule', readonly=False)
