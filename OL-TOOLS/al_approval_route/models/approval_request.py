# -*- coding: utf-8 -*-
"""Aprobaciones con documento de origen y tramos en escalera (M132-01; viene
del planificador de obra, M19-07).

Lo nativo tiene un mínimo de aprobaciones por tipo y aprobadores en orden
uno por uno. Una solicitud con ruta lleva sus aprobadores por tramo
(``construction_step``): el tramo activo es el primero que no está aprobado,
sus aprobadores están «Por aprobar» y los de los tramos siguientes
«En espera». Dentro del tramo, «basta uno» se cumple con una aprobación y
«todos» con una por cada usuario o grupo de la ruta (``construction_slots``).
Al cambiar el estado de la solicitud, el resultado vuelve al documento."""
from odoo import api, fields, models
from odoo.exceptions import UserError


class ApprovalRequest(models.Model):
    _inherit = 'approval.request'

    construction_res_model = fields.Char(string='Modelo de origen', readonly=True, index=True)
    construction_res_id = fields.Many2oneReference(
        string='Id de origen', model_field='construction_res_model', readonly=True, index=True)
    construction_origin_name = fields.Char(string='Documento de origen', readonly=True)
    construction_amount = fields.Monetary(
        string='Monto', currency_field='construction_currency_id', readonly=True)
    # Lo que muestran las vistas: un puente puede reservar el monto a un grupo.
    construction_amount_shown = fields.Monetary(
        string='Monto del documento', compute='_compute_construction_amount_shown',
        currency_field='construction_currency_id')
    construction_currency_id = fields.Many2one(related='company_id.currency_id')
    # El mínimo del tipo no cuenta en las solicitudes con ruta: cada tramo
    # tiene su regla.
    approval_minimum = fields.Integer(
        related=None, compute='_compute_approval_minimum', readonly=True)
    construction_skipped_steps = fields.Char(string='Tramos que no corren', readonly=True)
    construction_step_count = fields.Integer(
        string='Tramos', compute='_compute_construction_step', compute_sudo=True)
    construction_current_step = fields.Integer(
        string='Tramo actual', compute='_compute_construction_step', compute_sudo=True)
    construction_todo = fields.Char(
        string='Por aprobar', compute='_compute_construction_step', compute_sudo=True)
    construction_step_shown = fields.Char(
        string='Tramo', compute='_compute_construction_step', compute_sudo=True)
    construction_document_label = fields.Char(
        string='Tipo', compute='_compute_construction_document_label', compute_sudo=True)
    construction_refuse_reason = fields.Text(string='Motivo del rechazo', readonly=True)
    # Último estado que se llevó al documento (para no repetirlo).
    construction_notified_status = fields.Char(readonly=True, copy=False)
    construction_my_turn = fields.Boolean(
        string='Me toca aprobar', compute='_compute_construction_my_turn', compute_sudo=True,
        search='_search_construction_my_turn',
        help='Tengo una aprobación pendiente en el tramo vigente.')

    @api.depends_context('lang')
    @api.depends('construction_res_model', 'construction_res_id', 'category_id')
    def _compute_construction_document_label(self):
        """El documento de la tabla de rutas; sin documento, el tipo de
        Aprobaciones."""
        labels = dict(self.env['construction.approval.route']._fields[
            'document_type']._description_selection(self.env))
        for request in self:
            document = self.env[request.construction_res_model].browse(
                request.construction_res_id).exists() \
                if request.construction_res_model in self.env else False
            request.construction_document_label = labels.get(
                document._construction_document_type()) if document \
                else request.category_id.name

    @api.depends_context('uid')
    @api.depends('construction_amount')
    def _compute_construction_amount_shown(self):
        for request in self:
            request.construction_amount_shown = request.construction_amount \
                if request._construction_amount_visible() else False

    def _construction_amount_visible(self):
        """Gancho: si el usuario puede ver el monto del documento."""
        self.ensure_one()
        return True

    @api.depends('category_id.approval_minimum', 'construction_res_model')
    def _compute_approval_minimum(self):
        for request in self:
            request.approval_minimum = 1 if request.construction_res_model \
                else request.category_id.approval_minimum

    @api.depends_context('uid')
    @api.depends('approver_ids.status', 'approver_ids.construction_slots', 'request_status')
    def _compute_construction_my_turn(self):
        for request in self:
            request.construction_my_turn = bool(
                request.construction_res_model and request.request_status == 'pending'
                and request._construction_active_approvers(self.env.user))

    def _search_construction_my_turn(self, operator, value):
        if operator != 'in':
            return NotImplemented
        # sudo: solo los ids de las solicitudes en que el usuario es aprobador;
        # sus reglas de acceso se aplican a la búsqueda que las usa.
        approvers_sudo = self.env['approval.approver'].sudo().search([
            ('user_id', '=', self.env.uid), ('status', '=', 'pending'),
            ('request_id.request_status', '=', 'pending'),
            ('request_id.construction_res_model', '!=', False)])
        ids = approvers_sudo.request_id.ids
        return [('id', 'in' if set(value) == {True} else 'not in', ids)]

    # ------------------------------------------------------------------
    # Tramos
    # ------------------------------------------------------------------
    def _construction_step_map(self):
        """{tramo: {'rule', 'slots', 'approvers'}}: un usuario que está en
        varios tramos tiene un solo aprobador (Odoo no repite usuarios en una
        solicitud) y su aprobación cuenta en cada uno."""
        self.ensure_one()
        steps = {}
        for approver in self.approver_ids:
            for step, rule, slot in approver._construction_slot_list():
                data = steps.setdefault(step, {
                    'rule': rule, 'slots': set(), 'approvers': approver.browse()})
                data['slots'].add(slot)
                data['approvers'] |= approver
        return steps

    def _construction_steps(self):
        self.ensure_one()
        return sorted(self._construction_step_map())

    def _construction_step_done(self, step, step_map=None):
        data = (step_map or self._construction_step_map())[step]
        approved = data['approvers'].filtered(lambda a: a.status == 'approved')
        if not approved:
            return False
        if data['rule'] == 'any':
            return True
        done = {slot for approver in approved
                for slot_step, _rule, slot in approver._construction_slot_list()
                if slot_step == step}
        return data['slots'] <= done

    def _construction_active_step(self):
        """Primer tramo sin aprobar (``None`` si todos lo están)."""
        self.ensure_one()
        step_map = self._construction_step_map()
        for step in sorted(step_map):
            if not self._construction_step_done(step, step_map):
                return step
        return None

    def _construction_step_results(self):
        """[{'route', 'user', 'date'}] por tramo: quién lo cerró y cuándo."""
        self.ensure_one()
        step_map = self._construction_step_map()
        result = []
        for step in sorted(step_map):
            data = step_map[step]
            # La ruta del tramo va en su lugar: «ruta-aprobador».
            route_id = int(next(iter(data['slots'])).split('-')[0])
            done = self.env['approval.approver']
            if self._construction_step_done(step, step_map):
                done = data['approvers'].filtered(lambda a: a.status == 'approved').sorted(
                    lambda a: (a.construction_date_approved or a.write_date, a.id))[-1:]
            result.append({
                'route': self.env['construction.approval.route'].browse(route_id).exists(),
                'user': done.user_id,
                'date': done.construction_date_approved,
            })
        return result

    def _construction_active_approvers(self, user=None):
        """Aprobadores pendientes del tramo activo (de ``user``, si se da)."""
        self.ensure_one()
        active = self._construction_active_step()
        if active is None:
            return self.env['approval.approver']
        approvers = self._construction_step_map()[active]['approvers'].filtered(
            lambda a: a.status == 'pending')
        return approvers.filtered(lambda a: a.user_id == user) if user else approvers

    # ------------------------------------------------------------------
    # Respaldo (paquete 23 de CREVAL, CR-183)
    # ------------------------------------------------------------------
    def _construction_active_backups(self, user):
        """El aprobador de ``user`` si puede aprobar el tramo activo como
        respaldo."""
        self.ensure_one()
        active = self._construction_active_step()
        if active is None or self.request_status != 'pending':
            return self.env['approval.approver']
        return self.approver_ids.filtered(lambda a: a.user_id == user and any(
            step == active for step, _rule, _slot in a._construction_slot_list(backup=True)))

    def _construction_use_backup(self, user):
        """``user`` atiende el tramo activo por respaldo: su línea toma el
        lugar del titular y queda anotado."""
        self.ensure_one()
        # sudo: quien aprueba no administra Aprobaciones; se comprobó que es
        # respaldo del tramo activo.
        approver_sudo = self._construction_active_backups(user).sudo()
        if not approver_sudo or self._construction_active_approvers(user):
            return
        active = self._construction_active_step()
        tokens = [t for t in approver_sudo.construction_backup_slots.split(',')
                  if t.split(':')[0] == str(active)]
        rest = [t for t in approver_sudo.construction_backup_slots.split(',') if t not in tokens]
        slots = [t for t in (approver_sudo.construction_slots or '').split(',') if t]
        approver_sudo.with_context(construction_sync_steps=True).write({
            'construction_slots': ','.join(slots + tokens),
            'construction_backup_slots': ','.join(rest),
            'construction_note': self.env._('Aprobado por respaldo'),
            'status': 'pending'})
        origin = self.sudo()._construction_origin()
        if origin:
            origin.message_post(body=self.env._(
                '%(user)s atiende la aprobación por respaldo.', user=user.name))

    def _construction_reassign_roles(self, origin):
        """Mueve los lugares de los responsables del documento a quien ocupa
        hoy la función."""
        RouteApprover = self.env['construction.approval.route.approver']
        for request in self:
            step_map = request._construction_step_map()
            done = {step for step in step_map if request._construction_step_done(step, step_map)}
            moved = {}
            for approver in request.approver_ids.filtered(lambda a: a.status != 'approved'):
                keep = []
                for token in filter(None, (approver.construction_slots or '').split(',')):
                    step, _rule, slot = token.split(':')
                    line = slot.split('-')[-1]
                    role = line if not line.isdigit() else \
                        RouteApprover.browse(int(line)).exists().document_role
                    user = role and origin._construction_role_user(role)
                    if int(step) in done or not user or user == approver.user_id:
                        keep.append(token)
                    else:
                        moved.setdefault(user, []).append(token)
                if len(keep) != len(list(filter(None, (approver.construction_slots or '').split(',')))):
                    approver.construction_slots = ','.join(keep)
            if not moved:
                continue
            for user, tokens in moved.items():
                own = request.approver_ids.filtered(lambda a: a.user_id == user)[:1]
                slots = [t for t in (own.construction_slots or '').split(',') if t]
                if own:
                    own.construction_slots = ','.join(dict.fromkeys(slots + tokens))
                else:
                    first = min(int(t.split(':')[0]) for t in tokens)
                    request.write({'approver_ids': [fields.Command.create({
                        'user_id': user.id, 'sequence': first * 1000, 'construction_step': first,
                        'construction_slots': ','.join(tokens), 'status': 'waiting'})]})
            request.approver_ids.filtered(
                lambda a: a.status != 'approved' and not a.construction_slots
                and not a.construction_backup_slots).unlink()
            request.invalidate_recordset(['approver_ids'])
            request._construction_after_change()
            names = ', '.join(user.name for user in moved)
            request.message_post(body=self.env._('Cambió el responsable: aprueba %s.', names))
            origin.message_post(body=self.env._('Cambió el responsable: aprueba %s.', names))

    @api.depends('approver_ids.status', 'approver_ids.construction_slots')
    def _compute_construction_step(self):
        for request in self:
            steps = request.construction_res_model and request._construction_steps() or []
            request.construction_step_count = len(steps)
            active = steps and request._construction_active_step()
            request.construction_current_step = steps.index(active) + 1 if active in steps else 0
            todo = False
            if active in steps and request.request_status == 'pending':
                users = request._construction_active_approvers().user_id
                todo = self.env._(
                    'Tramo %(step)s de %(count)s: %(users)s', step=request.construction_current_step,
                    count=len(steps), users=', '.join(users.mapped('name')))
            request.construction_todo = todo
            request.construction_step_shown = self.env._(
                '%(step)s de %(count)s', step=request.construction_current_step,
                count=len(steps)) if todo else False

    def _construction_sync_steps(self):
        """Pone «Por aprobar» a quien tiene el tramo activo, «En espera» a
        quien solo está en los siguientes y cancela a quien ya no hace falta;
        las actividades siguen a los aprobadores pendientes."""
        for request in self.filtered('construction_res_model'):
            if request.request_status in ('new', 'cancel') or not request.date_confirmed:
                continue
            approvers = request.approver_ids
            if 'refused' not in approvers.mapped('status'):
                active = request._construction_active_step()
                for approver in approvers.filtered(lambda a: a.status != 'approved'):
                    steps = {step for step, _rule, _slot in approver._construction_slot_list()}
                    if not steps:
                        # Solo respaldo: no se le pide nada.
                        status = 'cancel' if active is None else 'waiting'
                    elif active in steps:
                        status = 'pending'
                    elif active is None or max(steps) < active:
                        status = 'cancel'
                    else:
                        status = 'waiting'
                    if approver.status != status:
                        approver.status = status
            request._construction_refresh_activities()

    def _construction_refresh_activities(self):
        """Una actividad de aprobación por cada usuario con un aprobador
        pendiente; las demás se quitan."""
        activity_type = self.env.ref('approvals.mail_activity_data_approval')
        for request in self:
            pending = request.approver_ids.filtered(lambda a: a.status == 'pending')
            if request.request_status not in ('pending', 'new'):
                pending = pending.browse()
            activities = request.activity_ids.filtered(
                lambda a: a.activity_type_id == activity_type)
            activities.filtered(lambda a: a.user_id not in pending.user_id).unlink()
            have = activities.exists().user_id
            for approver in pending:
                if approver.user_id not in have:
                    approver._create_activity()
                    have |= approver.user_id

    @api.depends_context('uid')
    @api.depends('approver_ids.status', 'approver_ids.construction_backup_slots')
    def _compute_user_status(self):
        # Un usuario puede estar en más de un tramo: cuenta el del tramo activo.
        managed = self.filtered('construction_res_model')
        super(ApprovalRequest, self - managed)._compute_user_status()
        for request in managed:
            mine = request.approver_ids.filtered(lambda a: a.user_id == self.env.user)
            request.user_status = 'pending' \
                if request._construction_active_backups(self.env.user) else mine[:1].status

    @api.depends('approver_ids.status', 'approver_ids.required')
    def _compute_request_status(self):
        managed = self.filtered('construction_res_model')
        super(ApprovalRequest, self - managed)._compute_request_status()
        for request in managed:
            old_status = request.request_status
            statuses = request.approver_ids.mapped('status')
            if not statuses:
                status = 'new'
            elif all(s == 'cancel' for s in statuses):
                status = 'cancel'
            elif 'refused' in statuses:
                status = 'refused'
            elif 'new' in statuses:
                status = 'new'
            elif request._construction_active_step() is None:
                status = 'approved'
            else:
                status = 'pending'
            request.request_status = status
            if request.id and status != old_status and status in ('approved', 'refused') \
                    and request.request_owner_id.partner_id:
                body = self.env._('Aprobada: %s.', request.construction_origin_name) \
                    if status == 'approved' else \
                    self.env._('Rechazada: %s.', request.construction_origin_name)
                request.message_notify(
                    body=body, subject='%s · %s' % (request.name, body),
                    partner_ids=request.request_owner_id.partner_id.ids)
        managed.filtered_domain(
            [('request_status', 'in', ['approved', 'refused', 'cancel'])])._cancel_activities()

    # ------------------------------------------------------------------
    # Acciones (el resultado vuelve al documento)
    # ------------------------------------------------------------------
    def action_confirm(self):
        for request in self.filtered('construction_res_model'):
            # El primero sin cumplir: quien pide pudo haber cumplido los suyos.
            first = request._construction_active_step()
            # El primer tramo recibe las actividades; los demás esperan.
            request.approver_ids.filtered(
                lambda a: a.status == 'new' and first not in {
                    step for step, _rule, _slot in a._construction_slot_list()}
            ).sudo().write({'status': 'waiting'})
        return super().action_confirm()

    def action_approve(self, approver=None):
        managed = self.filtered('construction_res_model')
        for request in managed:
            request._construction_use_backup(self.env.user)
        if managed and not isinstance(approver, models.BaseModel):
            approver = self.env['approval.approver']
            for request in managed:
                approver |= request._construction_active_approvers(self.env.user)
            if not approver:
                raise UserError(self.env._(
                    'No tiene una aprobación pendiente en el tramo actual de %s.',
                    ', '.join(managed.mapped('name'))))
        elif managed and approver.filtered(lambda a: a.request_id.construction_res_model
                                           and a.status != 'pending'):
            raise UserError(self.env._('Todavía no le toca aprobar: espere al tramo anterior.'))
        res = super().action_approve(approver=approver)
        self._construction_after_change()
        return res

    def action_refuse(self, approver=None):
        self._construction_check_late_change()
        for request in self.filtered('construction_res_model'):
            request._construction_use_backup(self.env.user)
        res = super().action_refuse(approver=approver)
        self._construction_after_change()
        return res

    def action_withdraw(self, approver=None):
        self._construction_check_late_change()
        res = super().action_withdraw(approver=approver)
        self._construction_after_change()
        return res

    def action_cancel(self):
        self._construction_check_late_change()
        res = super().action_cancel()
        self._construction_after_change()
        return res

    def _construction_check_late_change(self):
        """Una solicitud ya aprobada cuyo documento siguió con la aprobación
        no se revierte desde Aprobaciones (paquete 1.10, M110-08): el
        documento quedaría aprobado y consumiendo saldo."""
        if self.env.context.get('construction_sync_steps'):
            return
        # El documento puede ser de otra área: solo se lee su estado.
        for request_sudo in self.sudo().filtered('construction_res_model'):
            if request_sudo.construction_notified_status != 'approved':
                continue
            origin = request_sudo._construction_origin()
            if origin and not origin._construction_awaiting_approval():
                raise UserError(self.env._(
                    'El documento %s ya siguió con la aprobación. Para revertirla, devuélvalo a '
                    'borrador o anúlelo desde el documento.', origin.display_name))

    def action_construction_bulk_approve(self):
        """Aprobar en bloque desde la lista (M110-07): aprueba las solicitudes
        en las que el usuario tiene el tramo activo y avisa las demás."""
        managed = self.filtered('construction_res_model')
        mine = managed.filtered(
            lambda r: r.request_status == 'pending' and (
                r._construction_active_approvers(self.env.user)
                or r._construction_active_backups(self.env.user)))
        others = self - mine
        # Una por una: action_approve de Aprobaciones (y de approvals_purchase)
        # espera una sola solicitud.
        for request in mine:
            request.action_approve()
        messages = []
        if mine:
            messages.append(self.env._('Aprobadas: %s.', ', '.join(mine.mapped('name'))))
        if others:
            messages.append(self.env._('No le toca aprobar: %s.',
                                       ', '.join(others.mapped('name'))))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._('Aprobar'),
                'message': ' '.join(messages),
                'type': 'success' if mine and not others else 'warning',
                'sticky': bool(others),
                'next': {'type': 'ir.actions.act_window_close'} if not mine else
                {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_draft(self):
        res = super().action_draft()
        self._construction_after_change()
        return res

    def _action_force_approval(self):
        res = super()._action_force_approval()
        self._construction_after_change()
        return res

    def _construction_after_change(self):
        # Los tramos y el documento se mueven por la regla de la ruta, no por
        # los permisos de quien aprueba (que no edita el plan ni el
        # requerimiento en aprobación).
        managed_sudo = self.filtered('construction_res_model').sudo()
        if not managed_sudo:
            return
        managed_sudo.with_context(construction_sync_steps=True)._construction_sync_steps()
        for request in managed_sudo:
            status = request.request_status
            origin = request._construction_origin()
            if origin:
                # Lo que el documento muestra de su solicitud no tiene
                # dependencias: se recalcula.
                origin._construction_invalidate_approval()
            if status == request.construction_notified_status:
                continue
            request.construction_notified_status = status
            if not origin:
                continue
            if status == 'approved':
                origin._construction_approval_granted(request)
            elif status in ('refused', 'cancel'):
                origin._construction_approval_refused(request)

    def action_construction_refuse(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Rechazar'),
            'res_model': 'construction.approval.refuse.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_approval_ids': [fields.Command.set(self.ids)]},
        }

    def _construction_origin(self):
        self.ensure_one()
        if not self.construction_res_model or self.construction_res_model not in self.env:
            return None
        return self.env[self.construction_res_model].browse(self.construction_res_id).exists()

    def action_open_construction_origin(self):
        self.ensure_one()
        origin = self._construction_origin()
        if not origin:
            raise UserError(self.env._('El documento de origen ya no existe.'))
        return {
            'type': 'ir.actions.act_window',
            'res_model': origin._name,
            'res_id': origin.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
        }


class ApprovalApprover(models.Model):
    _inherit = 'approval.approver'

    construction_step = fields.Integer(
        string='Tramo', readonly=True, default=0, help='El primer tramo en que aprueba.')
    construction_route_id = fields.Many2one(
        'construction.approval.route', string='Ruta', readonly=True)
    # «tramo:regla:ruta-aprobador» por cada lugar de la ruta que cubre este
    # usuario (puede estar en varios tramos).
    construction_slots = fields.Char(readonly=True)
    # Los lugares que puede atender si falta el titular (CR-183, punto 6).
    construction_backup_slots = fields.Char(readonly=True)
    construction_note = fields.Char(string='Constancia', readonly=True)
    construction_date_approved = fields.Datetime(
        string='Aprobado el', readonly=True, copy=False)

    def write(self, vals):
        # El rechazo desde la lista de aprobadores del formulario pasa por
        # aquí: el mismo control que en la solicitud (M110-08). Lo que
        # escribe el propio sistema al mover los tramos no cuenta.
        if vals.get('status') and vals['status'] != 'approved' \
                and not self.env.context.get('construction_sync_steps'):
            changed = self.filtered(lambda a: a.status != vals['status'])
            changed.request_id._construction_check_late_change()
        if vals.get('status'):
            vals = dict(vals, construction_date_approved=fields.Datetime.now()
                        if vals['status'] == 'approved' else False)
        return super().write(vals)

    def _construction_slot_list(self, backup=False):
        result = []
        slots = self.construction_backup_slots if backup else self.construction_slots
        for token in (slots or '').split(','):
            if token:
                step, rule, slot = token.split(':')
                result.append((int(step), rule, slot))
        return result


class ApprovalProductLine(models.Model):
    _inherit = 'approval.product.line'

    route_subtotal = fields.Monetary(
        string='Subtotal', currency_field='route_currency_id', readonly=True,
        help='El de la línea del documento, sin impuestos, en la moneda de la compañía.')
    route_currency_id = fields.Many2one(
        related='company_id.currency_id', string='Moneda de la compañía')
