# -*- coding: utf-8 -*-
"""Documento que se aprueba en la aplicación Aprobaciones con la tabla de rutas
(M132-01; viene del planificador de obra, M19-07).

El documento sigue con su flujo (borrador, en aprobación, aprobado): en lugar
de pedir las revisiones por niveles, al enviarlo se busca su escalera en la
tabla de rutas y se crea la solicitud con sus líneas. Sin tramos que
apliquen, se aprueba como antes. El resultado de la solicitud vuelve al
documento: aprobada lo libera y rechazada lo devuelve a borrador con el
motivo."""
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from .res_company import APPROVAL_ENGINES

#: Marca con que la solicitud ya aprobada libera su documento. Es un objeto
#: del servidor y se compara por identidad: un contexto enviado por el cliente
#: (JSON) no puede reproducirlo, así que pedir la aprobación con
#: ``construction_approval_granted`` en el contexto no se salta la ruta.
APPROVAL_GRANTED = object()


class ApprovalRouteMixin(models.AbstractModel):
    """Lo que implementa cada documento:

    * ``_construction_approval_document_type``: su valor en la tabla;
    * ``_construction_approval_info``: los valores, las líneas y el monto;
    * ``_construction_approval_pending_state``: su estado «en aprobación»;
    * ``_construction_approval_release``: qué hace al aprobarse;
    * ``_construction_approval_back``: qué hace al rechazarse o cancelarse."""
    _name = 'approval.route.mixin'
    _description = 'Documento aprobado con rutas de aprobación'

    # Tipo de documento en la tabla de rutas.
    _construction_approval_document_type = None
    # Estado del documento mientras espera su solicitud.
    _construction_approval_pending_state = 'to_approve'

    construction_approval_engine = fields.Selection(
        APPROVAL_ENGINES, string='Motor de aprobación', copy=False, readonly=True,
        help='Con qué se envió a aprobación: lo enviado con la validación por niveles termina '
             'con ese flujo.')
    construction_approval_ids = fields.Many2many(
        'approval.request', string='Solicitudes de aprobación',
        compute='_compute_construction_approval', compute_sudo=True)
    construction_approval_count = fields.Integer(
        string='Aprobaciones', compute='_compute_construction_approval', compute_sudo=True)
    construction_approval_id = fields.Many2one(
        'approval.request', string='Solicitud de aprobación',
        compute='_compute_construction_approval', compute_sudo=True)
    construction_approval_todo = fields.Char(
        string='Pendiente de aprobación', compute='_compute_construction_approval',
        compute_sudo=True)
    construction_approval_can_review = fields.Boolean(
        string='Puede aprobar', compute='_compute_construction_approval', compute_sudo=True)

    construction_approval_step_label = fields.Char(
        string='Tramo de la aprobación', compute='_compute_construction_approval', compute_sudo=True,
        help='El tramo vigente de su solicitud o cómo terminó la última.')

    construction_approval_status = fields.Selection([
        ('new', 'Por enviar'),
        ('pending', 'Enviado'),
        ('approved', 'Aprobado'),
        ('refused', 'Rechazado'),
        ('cancel', 'Cancelado'),
    ], string='Estado de la aprobación', compute='_compute_construction_approval',
        compute_sudo=True, help='El de la última solicitud del documento.')

    construction_approval_user_ids = fields.Many2many(
        'res.users', string='Aprobadores', compute='_compute_construction_approval',
        search='_search_construction_approval_user_ids', compute_sudo=True)

    def _search_construction_approval_user_ids(self, operator, value):
        if operator != 'in':
            return NotImplemented
        # Las reglas de acceso del documento preguntan si el usuario es
        # aprobador de una de sus solicitudes, que quizá no puede leer.
        approvers_sudo = self.env['approval.approver'].sudo().search([
            ('user_id', 'in', list(value)),
            ('request_id.construction_res_model', '=', self._name)])
        return [('id', 'in', approvers_sudo.request_id.mapped('construction_res_id'))]

    @classmethod
    def _approval_route_document_types(cls):
        """Los valores de la tabla de rutas que usa el modelo."""
        return (cls._construction_approval_document_type,) \
            if cls._construction_approval_document_type else ()

    def _construction_document_type(self):
        """El valor de este documento en la tabla de rutas."""
        self.ensure_one()
        return self._construction_approval_document_type

    # ------------------------------------------------------------------
    # Responsables del documento (paquete 23 de CREVAL, CR-183)
    # ------------------------------------------------------------------
    def _construction_role_user(self, role):
        """Gancho: la persona que ocupa la función ``role`` en el documento."""
        self.ensure_one()
        return self.env['res.users']

    def _construction_requester_roles(self, user):
        """Gancho: las funciones cuyo tramo cumple ``user`` al enviar el
        documento, porque ocupa esa función o una superior."""
        self.ensure_one()
        return set()

    def _construction_role_skipped(self, role):
        """Gancho: por qué el tramo de esa función no corre en este documento
        («No aplica: …»), o falso si corre."""
        self.ensure_one()
        return False

    def _construction_fulfilled_note(self, owner, roles):
        """Lo que dice el tramo que se cumplió con el envío de ``owner``."""
        self.ensure_one()
        labels = dict(self.env['construction.approval.route.approver']._selection_document_role())
        if len(roles) == 1 and self._construction_role_user(roles[0]) == owner:
            return self.env._('Cumplido: lo pidió el mismo %s', labels[roles[0]].lower())
        return self.env._('Cumplido con el envío de %s', owner.name)

    def _construction_split_ladder(self, ladder, done_roles):
        """Los tramos que corren y {motivo: tramos} de los que no: todos sus
        aprobadores son de una función que el documento no tiene."""
        self.ensure_one()
        skipped = {}
        for route in ladder:
            notes = [approver.document_role and approver.document_role not in done_roles
                     and self._construction_role_skipped(approver.document_role)
                     for approver in route.approver_ids]
            if notes and all(notes):
                skipped.setdefault(notes[0], ladder.browse())
                skipped[notes[0]] |= route
        return ladder - ladder.browse().concat(*skipped.values()), skipped

    def _construction_escalation_role(self, user):
        """Gancho: quién aprueba si el único tramo lo cumple quien envía."""
        self.ensure_one()
        return False

    @api.depends_context('uid')
    def _compute_construction_approval(self):
        Request = self.env['approval.request']
        requests = Request.search([
            ('construction_res_model', '=', self._name),
            ('construction_res_id', 'in', self.ids)], order='id desc') if self.ids else Request
        by_record = {}
        for request in requests:
            by_record.setdefault(request.construction_res_id, Request)
            by_record[request.construction_res_id] |= request
        for record in self:
            own = by_record.get(record.id, Request)
            current = own.filtered(lambda r: r.request_status in ('new', 'pending'))[:1]
            record.construction_approval_ids = own
            record.construction_approval_user_ids = own.approver_ids.user_id
            record.construction_approval_count = len(own)
            record.construction_approval_id = current
            record.construction_approval_todo = current.construction_todo
            last = current or own[:1]
            if current and current.construction_step_count:
                record.construction_approval_step_label = self.env._(
                    'Tramo %(step)s de %(count)s', step=current.construction_current_step,
                    count=current.construction_step_count)
            else:
                record.construction_approval_step_label = dict(
                    record._fields['construction_approval_status'].selection
                ).get(last.request_status, False)
            record.construction_approval_status = last.request_status
            record.construction_approval_can_review = bool(
                current and (current._construction_active_approvers(self.env.user)
                             or current._construction_active_backups(self.env.user)))

    def _construction_invalidate_approval(self):
        self.invalidate_recordset([
            name for name, field in self._fields.items()
            if field.compute == '_compute_construction_approval'])

    # ------------------------------------------------------------------
    # Envío
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            vals_list = [{key: value for key, value in vals.items()
                          if key != 'construction_approval_engine'} for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        # Con el motor escrito a mano, un documento en espera se aprobaría por
        # el otro camino.
        if 'construction_approval_engine' in vals and not self.env.su:
            raise UserError(self.env._(
                'El motor de aprobación lo fija el sistema al enviar el documento.'))
        return super().write(vals)

    def _construction_set_approval_engine(self):
        """Al enviar: el motor de la compañía queda fijo en el documento."""
        for record in self:
            # sudo: el motor lo fija el sistema, no quien envía.
            record.sudo().construction_approval_engine = \
                record.company_id.construction_approval_engine
        if 'need_validation' in self._fields:
            self.invalidate_recordset(['need_validation'])

    def _construction_is_approval_granted(self):
        """La llamada viene de la solicitud ya aprobada (no del cliente)."""
        return self.env.context.get('construction_approval_granted') is APPROVAL_GRANTED

    def _construction_uses_approvals(self):
        return self.filtered(lambda r: r.construction_approval_engine == 'approvals')

    def _construction_routes_apply(self):
        """Los que se aprueban con la tabla de rutas: en espera, según el motor
        con que se enviaron; si no, según el de su compañía."""
        return self.filtered(lambda r: (
            r.construction_approval_engine if r._construction_awaiting_approval()
            else r.company_id.construction_approval_engine) == 'approvals')

    def _construction_approval_info(self):
        """Hook del documento: {'values': {tipo de cambio: {'percent': %,
        'amount': monto}}, 'lines': [valores de approval.product.line],
        'amount': exceso total, 'reason': texto}. Sin ``values``, no hay nada
        que aprobar. Opcional ``percent``: el «Exceso %» del documento con su
        regla (M111-05); si falta, el de ``values['all']``."""
        self.ensure_one()
        return {'values': {}, 'lines': [], 'amount': 0.0, 'reason': ''}

    def _construction_submit_approval(self):
        """Crea la solicitud de los documentos con tramos que aplican y
        devuelve esos documentos (los demás se aprueban directamente)."""
        submitted = self.browse()
        Route = self.env['construction.approval.route']
        for record in self:
            info = record._construction_approval_info()
            if not info['values']:
                continue
            # La tabla de rutas la administra la jefatura: quien envía solo
            # la consulta para armar su solicitud.
            ladder = Route.sudo()._construction_ladder(
                record.company_id, record._construction_document_type(), info['values'], record)
            missing = set(info['values']) - set(ladder.mapped('change_type')) - {'all'}
            if not ladder.filtered(lambda r: r.change_type == 'all') and missing:
                labels = dict(Route._fields['change_type']._description_selection(self.env))
                raise UserError(self.env._(
                    '%(doc)s tiene cambios sin ruta de aprobación (%(types)s). Configure la '
                    'tabla en Aprobaciones › Configuración › Rutas de aprobación.',
                    doc=record.display_name,
                    types=', '.join(labels[t] for t in sorted(missing))))
            if not ladder:
                continue
            record._construction_create_approval(ladder, info)
            submitted |= record
        return submitted

    def _construction_awaiting_approval(self):
        """El documento sigue esperando lo que diga su solicitud (paquete
        1.10, M110-08): si ya siguió con la aprobación, la solicitud aprobada
        no se rechaza desde Aprobaciones."""
        self.ensure_one()
        return self.state == self._construction_approval_pending_state

    def _construction_create_approval(self, ladder, info):
        self.ensure_one()
        owner = self.env.user
        done_roles = self._construction_requester_roles(owner)
        tokens_by_user, backups_by_user, fulfilled = {}, {}, []
        open_steps = set()
        category = ladder[0].category_id
        last_route = ladder[-1]
        followers = ladder._construction_follower_partners(self)
        ladder, skipped = self._construction_split_ladder(ladder, done_roles)
        for step, route in enumerate(ladder, start=1):
            slot_of = {a: '%s-%s' % (route.id, a.id) for a in route.approver_ids}
            mine = route.approver_ids.filtered(lambda a: a.document_role in done_roles)
            for approver in mine:
                # El tramo que le tocaría a quien pide se da por cumplido.
                fulfilled.append((step, route, approver, slot_of[approver]))
            if mine and (route.approval_rule == 'any' or mine == route.approver_ids):
                continue
            open_steps.add(step)
            users_by_slot = route._construction_users(exclude=owner, record=self)
            backups_by_slot = route._construction_users(exclude=owner, record=self, backup=True)
            if not users_by_slot and not backups_by_slot:
                self._construction_raise_no_approver(route)
            for users_map, target in ((users_by_slot, tokens_by_user),
                                      (backups_by_slot, backups_by_user)):
                for slot, users in users_map.items():
                    for user in users:
                        if target is backups_by_user and user in users_by_slot.get(slot, user.browse()):
                            continue
                        target.setdefault(user, []).append(
                            (step, route, '%s:%s:%s' % (step, route.approval_rule, slot)))
        if (fulfilled or skipped) and not open_steps:
            # No queda otro tramo: aprueba quien sigue en la obra.
            role = self._construction_escalation_role(owner)
            user = self._construction_role_user(role) if role else False
            if role and not user:
                raise UserError(self.env._(
                    'Falta %(who)s en %(doc)s: %(owner)s no puede aprobar lo que pidió.',
                    who=dict(self.env['construction.approval.route.approver']
                             ._selection_document_role())[role],
                    doc=self.display_name, owner=owner.name))
            if user and user != owner:
                step, route = len(ladder) + 1, last_route
                tokens_by_user.setdefault(user, []).append(
                    (step, route, '%s:any:%s-%s' % (step, route.id, role)))
        approver_values = [{
            'user_id': user.id,
            'sequence': tokens[0][0] * 1000 + index,
            'construction_step': tokens[0][0],
            'construction_route_id': tokens[0][1].id,
            'construction_slots': ','.join(token for _step, _route, token in tokens),
            'construction_backup_slots': ','.join(
                token for _step, _route, token in backups_by_user.pop(user, [])),
            'status': 'new',
        } for index, (user, tokens) in enumerate(tokens_by_user.items())]
        approver_values += [{
            'user_id': user.id,
            'sequence': tokens[0][0] * 1000 + 500 + index,
            'construction_step': tokens[0][0],
            'construction_route_id': tokens[0][1].id,
            'construction_backup_slots': ','.join(token for _step, _route, token in tokens),
            'construction_note': self.env._('Respaldo'),
            'status': 'waiting',
        } for index, (user, tokens) in enumerate(backups_by_user.items())]
        note = False
        if fulfilled:
            note = self._construction_fulfilled_note(owner, list(dict.fromkeys(
                approver.document_role for _step, _route, approver, _slot in fulfilled)))
            approver_values.append({
                'user_id': owner.id,
                'sequence': fulfilled[0][0] * 1000 - 1,
                'construction_step': fulfilled[0][0],
                'construction_route_id': fulfilled[0][1].id,
                'construction_slots': ','.join(
                    '%s:%s:%s' % (step, route.approval_rule, slot)
                    for step, route, _approver, slot in fulfilled),
                'construction_note': note,
                'status': 'approved',
                'construction_date_approved': fields.Datetime.now(),
            })
        request = self._construction_open_approval(
            category, approver_values, info,
            self._construction_approval_summary(ladder or last_route), followers)
        if skipped:
            # sudo: enviado, quien pidió puede no escribir ya el documento.
            text = '; '.join('%s: %s' % (', '.join(routes.mapped('name')), reason)
                             for reason, routes in skipped.items())
            request.sudo().construction_skipped_steps = text
            self.sudo().message_post(body=text)
        if fulfilled:
            # sudo: enviado, quien pidió puede no escribir ya el documento.
            self.sudo().message_post(body='%s (%s).' % (note, ', '.join(
                dict.fromkeys(route.name for _s, route, _a, _slot in fulfilled))))
            # Lo que quien pide ya cumplió puede dejar el documento aprobado.
            request._construction_after_change()
        return request

    def _construction_raise_no_approver(self, route):
        self.ensure_one()
        roles = dict(self.env['construction.approval.route.approver']._selection_document_role())
        missing = [roles[a.document_role] for a in route.approver_ids if a.document_role]
        if missing:
            raise UserError(self.env._(
                'Falta %(who)s en %(doc)s: el tramo «%(route)s» no tiene quién lo apruebe.',
                who=', '.join(missing), doc=self.display_name, route=route.name))
        raise UserError(self.env._(
            'El tramo «%s» no tiene aprobadores (aparte de quien envía).', route.name))

    # ------------------------------------------------------------------
    # Cambio de un responsable (CR-183, punto 9)
    # ------------------------------------------------------------------
    def _construction_reassign_approvals(self):
        """Lo pendiente de los responsables del documento pasa a quien ocupa
        hoy la función; lo ya aprobado no cambia."""
        # sudo: la solicitud es de otras personas y la mueve el sistema.
        for record in self.sudo():
            record.construction_approval_ids.filtered(
                lambda r: r.request_status == 'pending')._construction_reassign_roles(record)

    def _construction_approval_summary(self, ladder):
        self.ensure_one()
        return self.env._(
            '%(doc)s · %(steps)s tramo(s): %(names)s.', doc=self.display_name,
            steps=len(ladder), names=', '.join(ladder.mapped('name')))

    def _construction_request_vals(self, info):
        """Valores propios del documento en la solicitud."""
        self.ensure_one()
        return {'construction_amount': info.get('amount', 0.0), **info.get('extra_vals', {})}

    def _construction_approval_name(self, category):
        self.ensure_one()
        # sudo: quien envía puede ser un usuario del portal de obra, que no
        # lee los tipos de aprobación; el nombre lo arma el sistema.
        category_sudo = category.sudo()
        return '%s · %s' % (category_sudo.name, self.display_name)

    def _construction_open_approval(self, category, approver_values, info, summary,
                                    followers=None):
        """Crea y confirma la solicitud con sus aprobadores ya armados."""
        self.ensure_one()
        reason = Markup('<p>%s</p>') % summary
        if info.get('reason'):
            reason += Markup('<p>%s</p>') % info['reason']
        # Quien envía no administra Aprobaciones (no crea aprobadores): la
        # solicitud y sus aprobadores salen de la ruta, no de su elección.
        request_sudo = self.env['approval.request'].sudo().create({
            'name': self._construction_approval_name(category),
            'category_id': category.id,
            'request_owner_id': self.env.user.id,
            'company_id': self.company_id.id,
            'reference': self.display_name,
            'reason': reason,
            'construction_res_model': self._name,
            'construction_res_id': self.id,
            'construction_origin_name': self.display_name,
            'product_line_ids': [fields.Command.create(vals) for vals in info['lines']],
            **self._construction_request_vals(info),
        })
        request_sudo.write({'approver_ids': [fields.Command.clear()] + [
            fields.Command.create(vals) for vals in approver_values]})
        request_sudo.with_context(construction_sync_steps=True).action_confirm()
        request_sudo.with_context(construction_sync_steps=True)._construction_sync_steps()
        # Una solicitud que nace aprobada avisa a su documento después.
        request_sudo.construction_notified_status = 'pending'
        # Los campos de la solicitud no tienen dependencias: se recalculan.
        self.invalidate_recordset()
        if followers:
            request_sudo.message_subscribe(partner_ids=followers.ids)
            self.sudo().message_subscribe(partner_ids=followers.ids)
        # sudo: enviado, quien pidió puede no escribir ya el documento.
        self.sudo().message_post(body=Markup('%s <a href="#" data-oe-model="approval.request" '
                                      'data-oe-id="%s">%s</a> · %s') % (
            self.env._('Enviado a Aprobaciones:'), request_sudo.id, request_sudo.name,
            request_sudo.construction_todo or ''))
        return request_sudo

    # ------------------------------------------------------------------
    # Resultado
    # ------------------------------------------------------------------
    def _construction_approval_granted(self, request):
        """La solicitud vigente quedó aprobada: se libera el documento."""
        self.ensure_one()
        if not self._construction_awaiting_approval():
            return
        self.message_post(body=self.env._('Aprobado en %s.', request.name))
        self.with_context(
            construction_approval_granted=APPROVAL_GRANTED)._construction_approval_release()

    def _construction_approval_release(self):
        """Hook del documento: sigue su curso ya aprobado (con la marca de
        servidor en el contexto)."""
        raise NotImplementedError()

    def _construction_approval_back(self):
        """Hook del documento: rechazado o cancelado, vuelve a borrador."""
        self.write({'state': 'draft'})

    def _construction_approval_refused(self, request):
        """Rechazada o cancelada: el documento vuelve a borrador con el motivo."""
        self.ensure_one()
        if not self._construction_awaiting_approval():
            return
        if request.request_status == 'refused':
            body = self.env._('Rechazado en %(request)s: %(reason)s', request=request.name,
                              reason=request.construction_refuse_reason or self.env._('sin motivo'))
        else:
            body = self.env._('La solicitud %s se canceló.', request.name)
        self._construction_approval_back()
        self.message_post(body=body)

    def _construction_approval_steps(self):
        """Los tramos de la última solicitud del documento, para el impreso y
        los registros: [{'route', 'user', 'date'}] en orden; sin usuario, el
        tramo que aún no se aprueba."""
        self.ensure_one()
        # sudo: quien imprime el documento quizá no lee la solicitud.
        request_sudo = self.sudo().construction_approval_ids.filtered(
            lambda r: r.request_status in ('pending', 'approved'))[:1]
        return request_sudo._construction_step_results() if request_sudo else []

    def _construction_cancel_open_approvals(self):
        """Volver a borrador o cancelar el documento cancela su solicitud abierta."""
        # Quien devuelve el documento a borrador no administra Aprobaciones.
        requests_sudo = self.sudo().construction_approval_ids.filtered(
            lambda r: r.request_status in ('new', 'pending'))
        if requests_sudo:
            # La solicitud cancelada no debe devolver el documento otra vez.
            requests_sudo.construction_notified_status = 'cancel'
            requests_sudo.action_cancel()

    # ------------------------------------------------------------------
    # Botones
    # ------------------------------------------------------------------
    def action_construction_approve(self):
        self.ensure_one()
        request = self.construction_approval_id
        if not request:
            raise UserError(self.env._('%s no tiene una solicitud de aprobación abierta.',
                                       self.display_name))
        request.action_approve()
        return True

    def action_construction_refuse(self):
        self.ensure_one()
        if not self.construction_approval_id:
            raise UserError(self.env._('%s no tiene una solicitud de aprobación abierta.',
                                       self.display_name))
        return self.construction_approval_id.action_construction_refuse()

    def action_view_construction_approvals(self):
        self.ensure_one()
        requests = self.construction_approval_ids
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Aprobaciones'),
            'res_model': 'approval.request',
            'domain': [('id', 'in', requests.ids)],
            'view_mode': 'list,form',
        }
        if len(requests) == 1:
            action.update(view_mode='form', res_id=requests.id)
        return action
