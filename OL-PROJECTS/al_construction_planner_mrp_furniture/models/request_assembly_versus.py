# -*- coding: utf-8 -*-
"""Paquete 1.31, M131-02: los accesorios de armado en la comparación con el
plan.

El versus tiene dos bloques, corte y armado, y una sola aprobación los cubre.
Lo que cambie en el armado después de aprobado se compara al pedirlo y, con
«Aprobación adicional», espera su propia solicitud; el pedido se crea al
aprobarse. Las órdenes de armado heredan la aprobación."""
from collections import defaultdict

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import formatLang

from odoo.addons.al_construction_planner.models.construction_exceed import EXCEED_POLICIES

from .global_order_config import PLANT_MANAGER_GROUP
from .request_global import ACTIVITY, PROJECT_HEAD
from .request_global_production import ASSEMBLY_PREAPPROVED


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    assembly_deviation_state = fields.Selection(
        [('pending', 'Por aprobar desvío'), ('approved', 'Aprobado')],
        string='Desvío del armado', readonly=True, copy=False, index='btree_not_null',
        help='Solo cuando los accesorios pasan la tolerancia después de aprobado el '
             'requerimiento: el pedido de armado espera su propia aprobación.')
    assembly_deviation_by = fields.Many2one(
        'res.users', string='Desvío del armado aprobado por', readonly=True, copy=False)
    assembly_deviation_date = fields.Datetime(
        string='Desvío del armado aprobado el', readonly=True, copy=False)
    assembly_deviation_request = fields.Json(
        string='Pedido de armado por crear', readonly=True, copy=False,
        help='Fecha, contratas, comentario y quién pidió: el pedido se crea al aprobarse.')

    @api.model
    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {
            'assembly_deviation_state', 'assembly_deviation_by', 'assembly_deviation_date',
            'assembly_deviation_request'}

    # ------------------------------------------------------------------
    # Qué se compara
    # ------------------------------------------------------------------
    def _assembly_is_compared(self):
        """Con el paso «Analizar y aprobar» y un plan contra qué medir."""
        self.ensure_one()
        return bool(self.plan_id and self.company_id.construction_block_analysis)

    def _analysis_stages(self):
        """Las partes que cubre la aprobación en curso: las dos al analizar;
        solo el armado si cambió después de aprobado."""
        self.ensure_one()
        if self.assembly_deviation_state == 'pending':
            return ['assembly']
        stages = ['cut']
        if not self._stage_requested('assembly'):
            stages.append('assembly')
        return stages

    def _stage_approved_qty(self, stage):
        """{producto: cantidad aprobada} del material de una parte."""
        approved = defaultdict(float)
        for line in self._stage_lines(stage):
            approved[line.product_id] += line.qty_approved
        return approved

    def _assembly_uncovered(self):
        """Accesorios sobre la tolerancia que ninguna aprobación cubre."""
        self.ensure_one()
        if not self._assembly_is_compared():
            return []
        approved = self._stage_approved_qty('assembly')
        return [row for row in self.sudo()._excess_rows('assembly')
                if row[0].uom_id.compare(row[1], approved.get(row[0], 0.0)) > 0]

    def _analysis_excess_by_stage(self):
        """{parte: [(producto, real, plan)]} sobre la tolerancia."""
        self.ensure_one()
        if not self.plan_id:
            return {}
        request = self.sudo()
        if self.assembly_deviation_state == 'pending':
            return {'assembly': request._assembly_uncovered()}
        return {stage: request._excess_rows(stage) for stage in self._analysis_stages()}

    def _analysis_excess(self):
        return [row for rows in self._analysis_excess_by_stage().values() for row in rows]

    # ------------------------------------------------------------------
    # Al pedir el armado
    # ------------------------------------------------------------------
    def _assembly_policy(self):
        """Regla de la obra, o ``False`` si la parte de armado no la pide."""
        rows = self._assembly_uncovered()
        return (self._analysis_policy()[0] if rows else False), rows

    def action_request_assembly(self, date=None, contracts=None, comment=None):
        self.ensure_one()
        if self.assembly_deviation_state == 'pending':
            raise UserError(self.env._(
                'El pedido de armado espera la aprobación del desvío de los accesorios.'))
        self._check_stage_editable('assembly')
        policy, rows = self._assembly_policy()
        if policy == 'block':
            raise UserError(self.env._('La obra bloquea el desvío sobre la tolerancia: %s',
                                       self.sudo()._analysis_rows_text(rows)))
        if policy == 'approval':
            if self._in_analysis():
                raise UserError(self.env._(
                    'Los accesorios pasan la tolerancia de la obra: van con «Enviar a '
                    'aprobación» del requerimiento. Cuando se apruebe, pide el material para '
                    'armado.'))
            return self._assembly_send_to_approval(date, contracts, comment, rows)
        res = super().action_request_assembly(date, contracts)
        if rows:
            # «Solo alerta»: el pedido sale y la jefatura lo sabe.
            request = self.sudo()
            request._log_analysis_excess(rows, self.env.user, comment)
            request._analysis_alert_heads(rows, comment)
        return res

    def _assembly_send_to_approval(self, date, contracts, comment, rows):
        """«Enviar a aprobación» solo con la parte de armado."""
        partners = self._check_contracts(contracts or [])
        self.lock_for_update()
        request = self.sudo()
        date = fields.Date.to_date(date) or fields.Date.context_today(self)
        request.write({
            'assembly_deviation_state': 'pending', 'analysis_comment': comment or False,
            'assembly_deviation_request': {
                'date': fields.Date.to_string(date), 'user_id': self.env.user.id,
                'contracts': [{'partner_id': partner.id, 'space_ids': spaces.ids}
                              for partner, spaces in partners]}})
        self.message_post(body='%s: %s' % (self.env.user.name, self.env._(
            'Envió el requerimiento a aprobación del desvío del armado: %s',
            request._analysis_rows_text(rows))))
        request._add_event(self.env._(
            'Envió el requerimiento a aprobación del desvío del armado: %s',
            request._excess_count_text(rows)),
            role=self._event_role(self.env.user), rows=request._event_rows(rows))
        if not request._analysis_submit_approval():
            request._analysis_schedule_heads('analysis_approval', rows, comment)
        return {'state': 'pending'}

    def _assembly_deviation_approved(self, approver, reason=None, channel='view'):
        """La jefatura aprobó los accesorios: se registra y sale el pedido."""
        self.ensure_one()
        request = self.sudo()
        rows = request._assembly_uncovered()
        data = request.assembly_deviation_request or {}
        for line in request._stage_lines('assembly'):
            line.qty_approved = line.qty
        request.write({
            'assembly_deviation_state': 'approved', 'assembly_deviation_by': approver.id,
            'assembly_deviation_date': fields.Datetime.now(), 'assembly_deviation_request': False})
        request._log_analysis_excess(rows, approver, reason)
        request.message_post(body=Markup('%s<br/>%s%s') % (
            self.env._('%s aprobó el desvío del armado.', approver.name),
            request._analysis_rows_text(rows),
            Markup('<br/>%s') % escape(reason) if reason else ''))
        request._add_event(
            self.env._('Aprobó el desvío del armado en Aprobaciones') if channel == 'approvals'
            else self.env._('Aprobó el desvío del armado'),
            role=self._event_role(approver), rows=request._event_rows(rows))
        request.activity_feedback([ACTIVITY % 'analysis_approval'])
        requester = self.env['res.users'].browse(data.get('user_id') or []).exists()
        try:
            # El pedido es de quien lo envió, con sus permisos; un fallo no
            # anula la aprobación.
            with self.env.cr.savepoint():
                request.with_user(requester or self.env.user).action_request_assembly(
                    data.get('date'), data.get('contracts'))
        except (UserError, AccessError) as error:
            request._schedule('analysis_assembly', request._plant_managers('assembly'), note=self.env._(
                'El desvío del armado se aprobó, pero el pedido no se pudo crear: %s '
                'Pide el material para armado.', error))

    def _assembly_deviation_clear(self, body=None):
        """Rechazada, cancelada o retirada: el armado vuelve a editarse."""
        request = self.sudo()
        request.write({'assembly_deviation_state': False, 'assembly_deviation_request': False})
        request.activity_unlink([ACTIVITY % 'analysis_approval'])
        if body:
            request.message_post(body=body)

    def action_assembly_withdraw(self):
        """«Retirar la solicitud» para corregir los accesorios."""
        self.ensure_one()
        self._check_stage_manager('assembly')
        if self.assembly_deviation_state != 'pending':
            raise UserError(self.env._('%s no tiene un desvío por aprobar.', self.name))
        request = self.sudo()
        request._analysis_cancel_approval()
        request._assembly_deviation_clear()
        self._log_event(self.env._('Retiró la solicitud del desvío del armado.'))
        return True

    def action_analysis_approve_deviation(self, reason=None):
        if self.assembly_deviation_state != 'pending':
            return super().action_analysis_approve_deviation(reason)
        self._check_deviation_head()
        self._assembly_deviation_approved(self.env.user, reason)
        return True

    def _analysis_cleared_values(self):
        if self._stage_requested('assembly'):
            # El armado ya se pidió con su aprobación: el corte no la anula.
            return super()._analysis_cleared_values()
        return dict(super()._analysis_cleared_values(), assembly_deviation_state=False,
                    assembly_deviation_by=False, assembly_deviation_date=False,
                    assembly_deviation_request=False)

    def _check_stage_editable(self, stage):
        super()._check_stage_editable(stage)
        if stage == 'assembly' and self.assembly_deviation_state == 'pending':
            raise UserError(self.env._(
                'Los accesorios esperan la aprobación del desvío: retira la solicitud para '
                'cambiarlos.'))

    # ------------------------------------------------------------------
    # Lo aprobado, en cada orden de armado
    # ------------------------------------------------------------------
    def _confirm_assembly(self, orders, date):
        if not self._assembly_is_compared():
            return super()._confirm_assembly(orders, date)
        # El control ya se hizo en el requerimiento, sobre el total.
        marked = orders.with_context(construction_assembly_preapproved=ASSEMBLY_PREAPPROVED,
                                     construction_excess_preapproved=True)
        return super()._confirm_assembly(marked, date)

    def _after_assembly_request(self, orders):
        super()._after_assembly_request(orders)
        if self._assembly_is_compared():
            self._assembly_mark_preapproved(orders)

    def _assembly_approval_data(self):
        """(quién, cuándo) de la aprobación que heredan las órdenes: la del
        armado, la del requerimiento o, dentro de la regla, quien pidió."""
        self.ensure_one()
        if self.assembly_deviation_date:
            return self.assembly_deviation_by, self.assembly_deviation_date
        if self.analysis_approved_date:
            return self.analysis_approved_by, self.analysis_approved_date
        return self.assembly_requested_by, self.assembly_requested_date

    def _assembly_mark_preapproved(self, orders):
        """Cada orden queda aprobada por el exceso que le toca del reparto. El
        puente con Aprobaciones anota cuánto, quién y cuándo."""
        for order in orders:
            if order.construction_plan_id:
                order._construction_sync_allocations()
                if order._construction_get_excess():
                    order.construction_exceed_state = 'approved'

    # ------------------------------------------------------------------
    # Pantalla
    # ------------------------------------------------------------------
    def _versus_by_stage(self, space_ids=None):
        """El versus del corte con los dos bloques y los totales."""
        result = self._versus(space_ids)
        blocks = [self._versus_block('cut', result)]
        if self.sudo()._assembly_spaces():
            assembly = self._versus(space_ids, 'assembly')
            blocks.append(self._versus_block('assembly', assembly))
        plan = sum(block['plan_amount'] for block in blocks)
        real = sum(block['real_amount'] for block in blocks)
        result['blocks'] = blocks
        result['all'] = {
            'count': sum(block['count'] for block in blocks),
            'over': sum(block['over'] for block in blocks),
            'plan_amount': plan, 'real_amount': real,
            'pct': (real - plan) / plan * 100 if plan else (100.0 if real else 0.0)}
        return result

    def _versus_block(self, stage, versus):
        titles = {'cut': self.env._('Para corte'), 'assembly': self.env._('Para armado')}
        count, over = len(versus['rows']), versus['over']
        texts = [self.env._('1 material') if count == 1 else self.env._('%s materiales', count)]
        if over and not versus['no_budget']:
            texts.append(self.env._('%s sobre la tolerancia', over))
        return {
            'key': stage, 'count': count, 'over': 0 if versus['no_budget'] else over,
            'title': ' · '.join(filter(None, [titles[stage], self._warehouse_label(stage)])),
            'summary': ' · '.join(texts), 'rows': versus['rows'], 'own_real': versus['own_real'],
            'plan_amount': versus['plan_amount'], 'real_amount': versus['real_amount'],
            'pct': versus['pct'],
        }

    def _analysis_rule_text(self):
        """«Tolerancia de la obra 5 % · regla «Aprobación adicional»»."""
        policy, tolerance, _source = self._analysis_policy()
        return self.env._('Tolerancia de la obra %(tol)s %% · regla «%(policy)s»',
                          tol=formatLang(self.env, tolerance, digits=0),
                          policy=dict(EXCEED_POLICIES).get(policy, ''))

    def get_assembly_dialog_data(self):
        data = super().get_assembly_dialog_data()
        policy, rows = self._assembly_policy()
        data['deviation'] = False
        if rows:
            in_analysis = policy == 'approval' and self._in_analysis()
            data['deviation'] = {
                'policy': policy, 'rows': self._excess_table(rows),
                'rule': self._analysis_rule_text(),
                'count': self._excess_count_text(rows),
                'blocked': policy == 'block' or in_analysis,
                'effect': self.env._(
                    'Van con «Enviar a aprobación» del requerimiento: cuando se apruebe, pide '
                    'el material para armado.') if in_analysis else {
                    'warn': self.env._('El pedido sale y la jefatura recibe el aviso.'),
                    'approval': self.env._('El pedido se crea cuando la jefatura lo apruebe.'),
                    'block': self.env._('La obra no deja pedir sobre la tolerancia: corrige '
                                        'los accesorios.')}.get(policy, '')}
        return data

    def get_work_data(self):
        data = super().get_work_data()
        pending = self.assembly_deviation_state == 'pending'
        manager = self.env.user.has_group(PLANT_MANAGER_GROUP)
        analysis = data['analysis']
        analysis['rule'] = self._analysis_rule_text() if self.plan_id else ''
        analysis['assembly_pending'] = self._analysis_pending_info() if pending else False
        analysis['can_withdraw'] = bool(pending and manager)
        if pending and self.env.user.has_group(PROJECT_HEAD) \
                and not self._analysis_open_approval():
            analysis['can_approve_deviation'] = True
        if 'assembly' in data['stages']:
            data['stages']['assembly']['locked'] = pending or self.analysis_state == 'pending'
        return data

    def _home_card(self, step):
        card = super()._home_card(step)
        if self.assembly_deviation_state == 'pending':
            card['alerts'].insert(0, self.env._('Desvío del armado por aprobar'))
        return card
