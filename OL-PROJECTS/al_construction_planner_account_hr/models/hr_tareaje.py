# -*- coding: utf-8 -*-
"""Aviso en «Aplicar al periodo» del tareaje de RR. HH. (paquete 9, CR-86,
punto 7). Con la función «Cierre del devengado» encendida, si una persona del
tareaje tiene un tareo de obra sin aprobar en el rango, se pide un motivo
para aplicar igual (no se detiene el pago). Con la función apagada, el
tareaje funciona como siempre."""
from odoo import models

from odoo.addons.al_construction_planner_account.models.res_company import FEATURE_GROUP

#: Marca del servidor: el asistente ya pidió el motivo. Se compara por
#: identidad; un contexto enviado por el cliente no la puede imitar.
UNAPPROVED_CONFIRMED = object()


class HrTareajeManager(models.Model):
    _inherit = 'hr.tareaje.manager'

    def _accrual_unapproved_timesheets(self):
        """Tareos de obra sin aprobar de las personas del tareaje en su rango."""
        self.ensure_one()
        employees = self.tareaje_line_ids.employee_id
        if not employees:
            return self.env['construction.site.timesheet']
        # sudo: RR. HH. puede no ver las obras; solo se cuentan.
        return self.env['construction.site.timesheet.line'].sudo().search([
            ('employee_id', 'in', employees.ids),
            ('date', '>=', self.date_start), ('date', '<=', self.date_end),
            ('state', 'in', ('draft', 'sent', 'to_approve')),
        ]).timesheet_id

    def action_close(self):
        group = self.env.ref(FEATURE_GROUP, raise_if_not_found=False)
        active = group and group in self.env.ref('base.group_user').implied_ids
        if active and self.env.context.get('construction_unapproved_confirmed') \
                is not UNAPPROVED_CONFIRMED:
            pending = self.env['construction.site.timesheet']
            for record in self:
                pending |= record._accrual_unapproved_timesheets()
            if pending:
                wizard = self.env['construction.tareaje.apply.wizard'].create({
                    'tareaje_ids': [(6, 0, self.ids)],
                    'timesheet_names': '\n'.join(
                        '• %s (%s)' % (t.name, dict(t._fields['state'].selection)[t.state])
                        for t in pending),
                })
                return {
                    'type': 'ir.actions.act_window', 'name': self.env._('Tareos de obra sin aprobar'),
                    'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form',
                    'views': [(False, 'form')], 'target': 'new',
                }
        return super().action_close()
