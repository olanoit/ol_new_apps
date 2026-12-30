# -*- coding: utf-8 -*-
"""Paquete 1.35, M135-02: el requerimiento cancelado o fusionado se abre en
lectura y lleva al que quedó. Las acciones siguen rechazadas en el servidor."""
from odoo import fields, models


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    def _merge_target(self):
        """El último vigente: el que quedó pudo fusionarse después."""
        self.ensure_one()
        seen, target = self, self.merged_into_id
        while target.merged_into_id and target not in seen:
            seen |= target
            target = target.merged_into_id
        return target

    def _warehouse_label(self, stage):
        """Al cancelarse, las órdenes de armado ya no cuentan, pero dicen la planta."""
        name = super()._warehouse_label(stage)
        if name or stage == 'cut' or self.state != 'cancel':
            return name
        # sudo: solo el nombre, como el método base.
        request_sudo = self.sudo()
        codes = set(request_sudo._stage_codes('assembly'))
        orders_sudo = request_sudo.production_ids.filtered(
            lambda p: not p.construction_is_global_cut and not p.construction_is_complement
            and codes & set(p._construction_order_stages()))
        return self._warehouse_name(orders_sudo[:1].picking_type_id.warehouse_id)

    def _construction_cancel_drafts(self):
        drafts = super()._construction_cancel_drafts()
        if self.is_global and self.state == 'cancel':
            self._add_event(self.env._('Canceló el requerimiento'))
        return drafts

    def _cancelled_moment(self):
        """(fecha, quién) del paso a «Cancelado»: del seguimiento del estado,
        que vale por cualquier vía; si no lo hay, del último hecho."""
        # sudo: el seguimiento y los hechos son de quien puede leer el requerimiento.
        request_sudo = self.sudo()
        tracking = self.env['mail.tracking.value'].sudo().search([
            ('mail_message_id.model', '=', self._name), ('mail_message_id.res_id', '=', self.id),
            ('field_id.name', '=', 'state')], order='id desc', limit=1)
        if tracking and not request_sudo.merged_into_id:
            message = tracking.mail_message_id
            return message.date, message.author_id.name or ''
        event = request_sudo.event_ids.sorted(lambda e: (e.date, e.id))[-1:]
        return event.date, event.user_id.name or ''

    def _cancelled_data(self):
        """La pantalla en lectura: qué pasó, qué muebles tenía y sus hechos."""
        self.ensure_one()
        request = self.sudo()
        target, count = request._merge_target(), len(request.space_task_ids)
        date, who = self._cancelled_moment()
        moment = ''
        if date:
            local = fields.Datetime.context_timestamp(self, date)
            moment = '%s, %s' % (self._long_day(local.date()), local.strftime('%H:%M'))
        if target:
            what = self.env._('Se fusionó con %s', target.name)
        else:
            what = self.env._('Se canceló')
        detail = ''
        if target:
            # El motivo va en el hecho de la fusión, el último del requerimiento.
            detail = request.event_ids.sorted(lambda e: (e.date, e.id))[-1:].detail or ''
        elif who:
            detail = self.env._('Lo canceló %s.', who)
        return {
            'number': self.name, 'title': self._title(), 'label': self.env._('Cancelado'),
            'data': [{'text': '%s %s' % (count, self._noun(count))}]
            + self._work_plants(self.browse(target.id)),
            'target': {'id': target.id, 'number': target.name} if target else False,
            'groups_title': self.env._('%s que pasaron', self._noun(2).capitalize())
            if target else self._noun(2).capitalize(),
            'groups': [{'key': group['key'], 'name': group['name'], 'items': [
                {'key': item['key'], 'name': item['name']} for item in group['items']]}
                for group in self._work_groups()['apartment']],
            'notice': self.env._('%(what)s el %(moment)s.', what=what, moment=moment)
            if moment else '%s.' % what,
            'rest': (self.env._('Su %s y su material siguen allí.', self._noun(1)) if count == 1
                     else self.env._('Sus %(count)s %(noun)s y su material siguen allí.',
                                     count=count, noun=self._noun(count))) if target else '',
            'detail': detail, 'events': self._progress_events(),
        }

    def get_work_data(self):
        self.ensure_one()
        self.check_access('read')
        if self.is_global and self.state == 'cancel':
            return {'cancelled': self._cancelled_data()}
        return super().get_work_data()
