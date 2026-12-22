# -*- coding: utf-8 -*-
"""El desvío del análisis en la aplicación Aprobaciones (paquete 1.27,
M127-05): la solicitud usa la ruta del documento «Orden de fabricación»."""
from odoo import models
from odoo.exceptions import UserError


class ConstructionManufacturingRequest(models.Model):
    _name = 'construction.manufacturing.request'
    _inherit = ['construction.manufacturing.request', 'construction.approval.mixin']

    _construction_approval_document_type = 'production'

    def _analysis_submit_approval(self):
        self.ensure_one()
        if self.company_id.construction_approval_engine != 'approvals':
            return super()._analysis_submit_approval()
        self._construction_set_approval_engine()
        # Sin ruta para las órdenes de fabricación no hay solicitud: aprueba la
        # jefatura en la vista, como sin la aplicación.
        try:
            with self.env.cr.savepoint():
                return bool(self._construction_submit_approval())
        except UserError as error:
            self._log_event(str(error))
            return False

    def _construction_approval_info(self):
        self.ensure_one()
        by_stage = self._analysis_excess_by_stage()
        if not any(by_stage.values()):
            return super()._construction_approval_info()
        # Paquete 1.28, M128-03: las cantidades, en planchas enteras (M128-02);
        # el monto y el porcentaje, contra el plan exacto de todo el
        # requerimiento, como la ventana de envío y la orden de corte. Paquete
        # 1.31, M131-02: con las partes que cubre la solicitud.
        lines, amount, plan_amount = [], 0.0, 0.0
        for stage, rows in by_stage.items():
            prices = self._plan_prices(stage)
            versus = self._versus(stage=stage)
            plan_amount += versus['plan_amount']
            exact = {row['product_id']: row['plan'] for row in versus['rows']}
            for product, qty, plan in rows:
                price = prices.get(product, product.standard_price)
                diff = qty - plan
                amount_diff = (qty - exact.get(product.id, plan)) * price
                amount += amount_diff
                lines.append({
                    'product_id': product.id, 'description': product.display_name,
                    'quantity': qty, 'product_uom_id': product.uom_id.id,
                    'construction_change_type': 'quantity' if plan else 'material',
                    'construction_qty_planned': plan, 'construction_qty_diff': min(qty, diff),
                    'construction_diff_pct': diff / plan * 100 if plan else 100.0,
                    'construction_amount_diff': amount_diff,
                })
        percent = amount / plan_amount * 100 if plan_amount else 100.0
        values = {'all': {'percent': percent, 'amount': amount}}
        for change in ('material', 'quantity'):
            own = [line for line in lines if line['construction_change_type'] == change]
            if own:
                values[change] = {
                    'percent': 100.0 if change == 'material' else percent,
                    'amount': sum(line['construction_amount_diff'] for line in own)}
        return {'values': values, 'lines': lines, 'amount': amount, 'percent': percent,
                'reason': self.analysis_comment or ''}

    def _construction_awaiting_approval(self):
        self.ensure_one()
        return 'pending' in (self.analysis_state, self.assembly_deviation_state)

    def _construction_approval_granted(self, request):
        self.ensure_one()
        approver = request.approver_ids.filtered(lambda a: a.status == 'approved')[-1:].user_id
        if self.assembly_deviation_state == 'pending':
            self._assembly_deviation_approved(
                approver or self.env.user, self.env._('Aprobado en %s.', request.name),
                channel='approvals')
            return
        if self.analysis_state != 'pending':
            return
        self.sudo()._analysis_set_approved(
            approver or self.env.user, self.sudo()._analysis_excess(),
            self.env._('Aprobado en %s.', request.name), channel='approvals')

    def _construction_approval_refused(self, request):
        self.ensure_one()
        if not self._construction_awaiting_approval():
            return
        if request.request_status == 'refused':
            body = self.env._('Desvío rechazado en %(request)s: %(reason)s', request=request.name,
                              reason=request.construction_refuse_reason or self.env._('sin motivo'))
        else:
            body = self.env._('La solicitud %s se canceló.', request.name)
        if self.assembly_deviation_state == 'pending':
            self._assembly_deviation_clear(body)
            return
        # Paquete 1.33, M133-08: rechazada, el pedido ya no espera.
        self.sudo().write({'analysis_state': 'analysis', 'cut_pending_request': False})
        self.message_post(body=body)

    def _cut_mark_preapproved(self, cut):
        """Paquete 1.28, M128-03: la orden de corte lleva los datos de la
        aprobación del análisis. Sin el monto aprobado, el recálculo del exceso
        al terminar el corte devolvería la orden a «excede»."""
        super()._cut_mark_preapproved(cut)
        # sudo: la aprobación la registra el sistema con los datos del análisis.
        cut_sudo = cut.sudo()
        cut_sudo._construction_refresh_versus()
        cut_sudo.write({
            'construction_exceed_state': 'approved',
            'construction_excess_approved_amount': cut_sudo.construction_excess_amount,
            'construction_excess_approved_by': self.analysis_approved_by.id,
            'construction_excess_approved_date': self.analysis_approved_date,
        })

    def _assembly_mark_preapproved(self, orders):
        """Paquete 1.31, M131-02: cada orden de armado lleva aprobado el exceso
        que le toca del reparto, con quién y cuándo. Lo que consuma de más
        después vuelve al control de la orden."""
        super()._assembly_mark_preapproved(orders)
        approver, date = self._assembly_approval_data()
        # sudo: la aprobación la registra el sistema con los datos del requerimiento.
        for order_sudo in orders.sudo().filtered('construction_plan_id'):
            order_sudo._construction_refresh_versus()
            if not order_sudo.construction_excess_amount \
                    and order_sudo.construction_exceed_state == 'ok':
                continue
            order_sudo.write({
                'construction_exceed_state': 'approved',
                'construction_excess_approved_amount': order_sudo.construction_excess_amount,
                'construction_excess_approved_by': approver.id,
                'construction_excess_approved_date': date,
            })

    def _analysis_pending_info(self):
        """Paquete 1.28, M128-05: la solicitud de Aprobaciones, su tramo y
        quién la tiene."""
        approval_sudo = self.sudo().construction_approval_id
        if not approval_sudo:
            return super()._analysis_pending_info()
        step = ''
        if approval_sudo.construction_step_count:
            step = self.env._(' · tramo %(current)s de %(total)s',
                              current=approval_sudo.construction_current_step,
                              total=approval_sudo.construction_step_count)
        # «Tramo 1 de 1: nombres»: el tramo ya va en el texto.
        who = (approval_sudo.construction_todo or '').split(': ', 1)[-1] or ', '.join(
            approval_sudo.approver_ids.filtered(lambda a: a.status in ('new', 'pending'))
            .user_id.mapped('name'))
        return {
            'text': '%s%s%s · %s' % (
                self.env._('En Aprobaciones'), step, ': %s' % who if who else '',
                self.env._('enviado %s', self._event_moment(approval_sudo.create_date))),
            'approval_id': approval_sudo.id,
        }

    def _analysis_open_approval(self):
        return self.construction_approval_id or super()._analysis_open_approval()

    def _analysis_cancel_approval(self):
        self._construction_cancel_open_approvals()
        return super()._analysis_cancel_approval()
