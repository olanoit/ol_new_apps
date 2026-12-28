# -*- coding: utf-8 -*-
"""Cronograma de MS Project de la cotización (paquete 20, CR-163): se guarda en
la oferta y, al confirmar la venta, la obra crea sus tareas y dependencias."""
import base64
import logging
from datetime import date

import psycopg2
from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # Las filas leídas del Excel (`construction.schedule.file._read_book`). Al
    # duplicar la cotización se copian con ella.
    construction_schedule_data = fields.Json(
        string='Filas del cronograma de Project', readonly=True, copy=True)
    construction_schedule_filename = fields.Char(
        string='Archivo del cronograma', readonly=True, copy=True)
    construction_schedule_date = fields.Datetime(
        string='Fecha de carga del cronograma', readonly=True, copy=True)
    # {'day': instante de la carga, 'items': {N° de Project: [ítem]}}: qué partida
    # es cada actividad, como pasó de la hoja (paquete 30, CR-221).
    construction_schedule_items = fields.Json(
        string='Partidas de las actividades de Project', readonly=True, copy=True)
    construction_schedule_text = fields.Char(
        string='Cronograma de Project', compute='_compute_construction_schedule_text')
    construction_schedule_loadable = fields.Boolean(
        compute='_compute_construction_schedule_loadable')

    @api.depends('construction_schedule_data', 'construction_schedule_filename',
                 'construction_schedule_date')
    def _compute_construction_schedule_text(self):
        for order in self:
            data = order.construction_schedule_data
            order.construction_schedule_text = self.env._(
                '%(file)s · cargado el %(day)s · %(rows)s filas, %(links)s vínculos',
                file=order.construction_schedule_filename, day=order._construction_schedule_day(),
                rows=len(data['rows']),
                links=sum(len(row['links']) for row in data['rows'])) if data else False

    @api.depends('state')
    def _compute_construction_schedule_loadable(self):
        for order in self:
            order.construction_schedule_loadable = order._construction_schedule_can_load()

    def _construction_schedule_can_load(self):
        """¿Se le carga un cronograma? Mientras es cotización; después, el
        cronograma se carga en la obra."""
        self.ensure_one()
        return self.state in ('draft', 'sent')

    def _construction_schedule_day(self):
        self.ensure_one()
        return fields.Datetime.context_timestamp(
            self, self.construction_schedule_date).strftime('%d/%m/%Y')

    # ------------------------------------------------------------------
    # Cargar en la cotización
    # ------------------------------------------------------------------
    def action_construction_load_schedule(self):
        """«Cargar cronograma de Project» de la cotización."""
        self.ensure_one()
        self.check_access('read')
        wizard = self.env['construction.project.schedule.wizard'].create(
            {'sale_order_id': self.id})
        wizard._construction_check_planner()
        return wizard._reopen()

    def _construction_schedule_dates(self, data):
        """Plazo que llena el cronograma.

        :return: (valores que se escriben, avisos)
        """
        self.ensure_one()
        summary = self.env['construction.schedule.file']._summary(data)
        found = {'construction_date_start': summary['start'],
                 'construction_date_end': summary['end']}
        labels = {name: self._fields[name].string for name in found}
        text = lambda day: day.strftime('%d/%m/%Y')  # noqa: E731
        found = {name: day and date.fromisoformat(day) for name, day in found.items()}
        vals = {name: day for name, day in found.items() if day and not self[name]}
        notes = [self.env._(
            '«%(field)s» de la cotización: %(mine)s; el archivo dice %(file)s. No se cambia.',
            field=labels[name], mine=text(self[name]), file=text(day))
            for name, day in found.items() if day and self[name] and self[name] != day]
        start = vals.get('construction_date_start') or self.construction_date_start
        end = vals.get('construction_date_end') or self.construction_date_end
        if vals and start and end and end < start:
            notes.append(self.env._(
                'No se llena «%(field)s» con el archivo (%(day)s): el fin quedaría antes del '
                'inicio.', field=labels[next(iter(vals))], day=text(next(iter(vals.values())))))
            vals = {}
        return vals, notes

    def _construction_store_schedule(self, data, filename, content=None):
        """Guarda el cronograma leído (reemplaza el anterior) y llena el plazo
        vacío."""
        self.ensure_one()
        self.check_access('read')
        if not self._construction_schedule_can_load():
            raise UserError(self.env._(
                'La venta ya está confirmada: el cronograma se carga en la obra.'))
        if not data or data['errors']:
            raise UserError(self.env._('El archivo tiene errores: corríjalos en Project.'))
        vals, _notes = self._construction_schedule_dates(data)
        filename = filename or self.env._('Cronograma')
        previous = self.construction_schedule_data and self._construction_schedule_day()
        # sudo: el presupuestador o el planificador pueden no escribir en la
        # venta; solo se guardan el cronograma y el plazo vacío, y el historial
        # dice quién.
        order_sudo = self.sudo()
        order_sudo.write(dict(
            vals, construction_schedule_data=data, construction_schedule_filename=filename,
            construction_schedule_date=fields.Datetime.now()))
        lines = [self.env._('%(user)s cargó el cronograma de Project: %(text)s.',
                            user=self.env.user.name, text=order_sudo.construction_schedule_text)]
        if previous:
            lines.append(self.env._('Reemplaza el cargado el %s.', previous))
        order_sudo.message_post(
            body=Markup('<br/>').join(escape(line) for line in lines),
            author_id=self.env.user.partner_id.id, subtype_xmlid='mail.mt_note',
            attachments=[(filename, base64.b64decode(content))] if content else None)

    def _construction_store_schedule_items(self, items):
        self.ensure_one()
        self.construction_schedule_items = {
            'day': fields.Datetime.to_string(self.construction_schedule_date),
            'items': items} if items and self.construction_schedule_data else False

    def _construction_schedule_partidas(self):
        """``{N° de Project: [ítem]}`` del cronograma vigente; vacío si se cargó
        otro y no se pasó."""
        self.ensure_one()
        saved = self.construction_schedule_items or {}
        return {int(number): items for number, items in saved['items'].items()} if (
            saved and self.construction_schedule_data and saved['day'] ==
            fields.Datetime.to_string(self.construction_schedule_date)) else {}

    # ------------------------------------------------------------------
    # Pasar a la obra
    # ------------------------------------------------------------------
    def action_confirm(self):
        """La obra que ya tomó su plazo crea las tareas del cronograma."""
        res = super().action_confirm()
        for order in self.filtered(lambda o: o.state == 'sale' and o.construction_schedule_data):
            order._construction_load_site_schedule()
        return res

    def _construction_load_site_schedule(self):
        """La venta se confirma siempre: si las tareas no se pueden crear, no
        queda ninguna y se avisa en la venta y en la obra."""
        self.ensure_one()
        # sudo: quien confirma puede no tener permisos en la obra, como con el
        # plazo; el historial dice quién confirmó.
        project_sudo = self._construction_linked_site().sudo()
        if not project_sudo:
            return False
        note = {'subtype_xmlid': 'mail.mt_note'}
        if project_sudo.construction_single_schedule and \
                project_sudo.construction_sale_order_id == self:
            # Confirmada otra vez: la obra ya tiene su cronograma (CR-222).
            return False
        if project_sudo._construction_schedule_load() or \
                project_sudo.construction_sale_order_id not in (self, self.browse()):
            self.message_post(body=self.env._(
                'La obra %s ya tiene un cronograma de Project; no se reemplazó por el de la '
                'cotización.', project_sudo.display_name) if
                project_sudo._construction_schedule_load() else self.env._(
                'La obra %s es de otra venta; no se cargó el cronograma de esta.',
                project_sudo.display_name), **note)
            return False
        try:
            with self.env.cr.savepoint():
                order_sudo = self.sudo()
                if order_sudo._construction_born_single(project_sudo):
                    return order_sudo._construction_create_single_schedule(project_sudo)
                return self.env['construction.schedule.load'].sudo()._load(
                    project_sudo, self.construction_schedule_data,
                    self.construction_schedule_filename)
        except psycopg2.OperationalError:
            # Bloqueos y reintentos: los resuelve quien llama.
            raise
        except Exception as error:  # noqa: BLE001
            _logger.warning('Cronograma de Project de la venta %s: %s', self.id, error,
                            exc_info=not isinstance(error, UserError))
            reason = str(error) if isinstance(error, UserError) else self.env._(
                'error al crear las tareas')
            body = self.env._(
                'No se cargó el cronograma de Project de la cotización %(order)s en la obra '
                '%(site)s: %(reason)s. Cárguelo desde la obra con «Cargar cronograma de '
                'Project» › «Usar el de la cotización».', order=self.name,
                site=project_sudo.display_name, reason=reason.rstrip('.'))
            self.message_post(body=body, **note)
            project_sudo.message_post(body=body, **note)
            return False

    # ------------------------------------------------------------------
    # Un solo cronograma (paquete 30, CR-222)
    # ------------------------------------------------------------------
    def _construction_born_single(self, project):
        """¿El presupuesto se armó desde Project y la obra todavía no tiene
        partidas ni plan?"""
        self.ensure_one()
        return bool(self._construction_schedule_partidas()
                    and not project._construction_current_plan()
                    and not self.env['construction.resource.plan'].search_count(
                        [('project_id', '=', project.id)], limit=1)
                    and not self.env['project.task'].search_count(
                        [('project_id', '=', project.id), ('construction_level', '!=', False)],
                        limit=1))

    def _construction_create_single_schedule(self, project):
        """Las partidas de la venta con las actividades de Project debajo."""
        self.ensure_one()
        if not self.project_id:
            self.project_id = project
        self.action_construction_create_levels()
        lines = self.order_line.filtered('construction_budget_item')
        by_line = self.env['project.task']._construction_partida_by_line(project, lines)
        by_item = {line.construction_budget_item: task for line, task in by_line.items()}
        partidas = {}
        for number, items in self._construction_schedule_partidas().items():
            tasks = self.env['project.task'].union(
                *(by_item[item] for item in items if item in by_item))
            if tasks:
                partidas[number] = tasks
        activities, controls, links = project._construction_create_single_schedule(
            self.construction_schedule_data, partidas)
        project.message_post(body=self.env._(
            'La obra nació con el cronograma de Project de la cotización %(order)s (%(file)s): '
            '%(partidas)s partidas, %(activities)s actividades, %(controls)s hitos y controles y '
            '%(links)s predecesoras.', order=self.name, file=self.construction_schedule_filename,
            partidas=len(by_line), activities=activities, controls=controls, links=links),
            subtype_xmlid='mail.mt_note')
        return project
