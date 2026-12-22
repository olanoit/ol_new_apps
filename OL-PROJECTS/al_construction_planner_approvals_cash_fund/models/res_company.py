# -*- coding: utf-8 -*-
from odoo import Command, api, fields, models

FUND_FORMS = [
    ('operations_manager', 'Un aprobador: gerente de operaciones'),
    ('coordinator', 'Un aprobador: coordinador de obra'),
    ('both', 'Dos aprobadores: coordinador y luego gerente'),
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_fund_form = fields.Selection(
        FUND_FORMS, string='Quién aprueba los fondos de obra', required=True,
        default='operations_manager',
        help='Al cambiarlo se rehacen los tramos de fondos y gastos de obra. Los tramos por '
             'monto se agregan en Rutas de aprobación.')

    @api.model
    def _construction_fund_documents(self):
        """Los documentos de dinero de una obra que siguen esta forma."""
        return ['cash_fund']

    def _construction_fund_roles(self):
        self.ensure_one()
        return ('coordinator', 'operations_manager') if self.construction_fund_form == 'both' \
            else (self.construction_fund_form,)

    def write(self, vals):
        changed = self.filtered(
            lambda c: c.construction_fund_form != vals['construction_fund_form']) \
            if 'construction_fund_form' in vals else self.browse()
        res = super().write(vals)
        for company in changed.filtered(
                lambda c: c.construction_approval_engine == 'approvals'):
            company._construction_apply_fund_form()
        return res

    def _construction_apply_fund_form(self):
        """Los tramos de la forma elegida reemplazan a los de antes, que se
        archivan."""
        self.ensure_one()
        # sudo: la opción de Ajustes escribe la tabla de rutas.
        Route_sudo = self.env['construction.approval.route'].sudo()
        documents = self._construction_fund_documents()
        Route_sudo.search([('company_id', '=', self.id),
                           ('document_type', 'in', documents)]).active = False
        labels = dict(self.env['construction.approval.route.approver']._selection_document_role())
        names = dict(Route_sudo._fields['document_type']._description_selection(self.env))
        for document in documents:
            Route_sudo.create([{
                'name': '%s: %s' % (names[document], labels[role].lower()),
                'document_type': document, 'change_type': 'all', 'basis': 'amount',
                'company_id': self.id, 'sequence': 10 * index,
                'category_id': self.env['approval.category']._approval_route_category(
                    document, self).id,
                'approver_ids': [Command.create({'document_role': role})],
            } for index, role in enumerate(self._construction_fund_roles(), start=1)])


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_fund_form = fields.Selection(
        related='company_id.construction_fund_form', readonly=False, required=True)


class ConstructionApprovalsSwitchWizard(models.TransientModel):
    _inherit = 'construction.approvals.switch.wizard'

    @api.model
    def _construction_initial_steps(self, document, company):
        """Los fondos y gastos siguen la forma de la compañía."""
        if document in company._construction_fund_documents():
            return company._construction_fund_roles()
        return super()._construction_initial_steps(document, company)
