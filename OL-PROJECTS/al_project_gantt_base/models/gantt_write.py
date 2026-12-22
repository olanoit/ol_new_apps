# -*- coding: utf-8 -*-
"""Capa de escritura del Gantt.

Extiende ``al.gantt.data`` con un único punto de entrada, ``apply_changes``,
que recibe el *changeset* que produce la interfaz y lo traduce a operaciones del
ORM. Igual que en la lectura, **no se usa** ``sudo()``: cada operación se
comprueba contra los permisos reales del usuario sobre esa tarea, de modo que
mandan la ACL y las ``ir.rule`` nativas de ``project``.

Formato del *changeset*::

    {
      "tasks": {
        "update": [{"id": 12, "start": "...Z", "end": "...Z", "name": "...",
                     "progress": 40.0, "parent_id": 8}],
        "create": [{"temp_id": "tmp1", "project_id": 5, "name": "...",
                     "start": "...Z", "end": "...Z", "parent_id": 8}],
        "delete": [13, 14]
      },
      "links": {
        "create": [{"source": 1, "target": 2, "type": "SS"}],
        "delete": [{"source": 1, "target": 2}]
      },
      "reschedule_chain": true
    }
"""
import logging
from datetime import datetime, timezone

from markupsafe import escape

from odoo import _, api, models
from odoo.exceptions import AccessError, UserError

from ..tools.schedule_engine import LINK_TYPES

_logger = logging.getLogger(__name__)

#: Campos de tarea que la interfaz puede escribir directamente.
WRITABLE_TASK_FIELDS = ('name', 'parent_id', 'priority')


class GanttWrite(models.AbstractModel):
    _inherit = 'al.gantt.data'

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    @api.model
    def _parse_datetime(self, value, label):
        """Cadena ISO (UTC) del cliente -> datetime naive UTC del ORM."""
        if not value:
            return False
        if isinstance(value, datetime):
            return value.replace(tzinfo=None)
        text = str(value).strip().replace('Z', '+00:00').replace(' ', 'T', 1)
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            raise UserError(_("Fecha no válida en %(label)s: %(value)s",
                              label=label, value=value))
        if parsed.tzinfo is not None:
            # El ORM guarda datetimes naive en UTC.
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed

    @api.model
    def _check_writable(self, tasks, operation='write'):
        """Permiso real sobre cada tarea; sin esto no se toca nada."""
        if not tasks:
            return
        allowed = tasks._filtered_access(operation)
        forbidden = tasks - allowed
        if forbidden:
            raise AccessError(_(
                "No tiene permiso para modificar estas tareas: %s",
                ", ".join(forbidden.mapped('display_name')),
            ))

    @api.model
    def _require_date_fields(self, field_map):
        """Solo el fin es imprescindible.

        Sin campo de inicio (``deadline_only``: Odoo sin ``project_enterprise``)
        la barra se dibuja con un inicio *estimado*; ese inicio no tiene dónde
        guardarse y se ignora, pero la fecha límite sí se guarda. Rechazar el
        cambio entero dejaba la edición inutilizable en Community.
        """
        if not field_map['date_end']:
            raise UserError(_(
                "No se pueden guardar fechas: la instalación no tiene un campo "
                "de fecha de fin configurado para las tareas."
            ))

    @api.model
    def _check_readable(self, model_name, record_id):
        """Un m2o del changeset no puede apuntar a un registro que el usuario
        no puede leer: el ORM no lo comprueba al escribir la relación."""
        if record_id:
            self.env[model_name].browse(int(record_id)).check_access('read')
        return int(record_id) if record_id else False

    # ------------------------------------------------------------------
    # Punto de entrada
    # ------------------------------------------------------------------
    @api.model
    def apply_changes(self, changeset=None):
        """Aplica el changeset y devuelve el resultado de cada operación."""
        self._check_gantt_access()
        changeset = dict(changeset or {})
        field_map = self.env['al.gantt.field.map'].get_map()

        tasks_changes = changeset.get('tasks') or {}
        links_changes = changeset.get('links') or {}

        result = {
            'ok': True,
            'created': {},
            'updated': [],
            'deleted': [],
            'links_created': [],
            'links_deleted': [],
            'rescheduled': [],
            'warnings': [],
        }

        created = self._apply_task_creates(tasks_changes.get('create') or [], field_map, result)
        result['created'] = created

        wanted = self._apply_task_updates(tasks_changes.get('update') or [], field_map, result)

        self._apply_task_deletes(tasks_changes.get('delete') or [], result)
        self._apply_link_changes(links_changes, result)

        # Las fechas, al final y juntas: lo que se movió y lo que arrastra.
        if wanted:
            self._reschedule(
                wanted, bool(changeset.get('reschedule_chain')), field_map, result)

        return result

    # ------------------------------------------------------------------
    # Tareas
    # ------------------------------------------------------------------
    @api.model
    def _values_from_payload(self, values, field_map, for_create=False):
        """Traduce un elemento del changeset a valores del ORM."""
        orm_values = {}

        if 'name' in values:
            name = (values.get('name') or '').strip()
            if not name:
                raise UserError(_("El nombre de la tarea no puede quedar vacío."))
            orm_values['name'] = name

        has_start = 'start' in values
        has_end = 'end' in values
        if has_start or has_end:
            self._require_date_fields(field_map)
        start = self._parse_datetime(values.get('start'), _("fecha de inicio")) if has_start else None
        end = self._parse_datetime(values.get('end'), _("fecha de fin")) if has_end else None
        if not field_map['date_start']:
            # Inicio estimado en la interfaz: no hay campo donde guardarlo.
            has_start, start = False, None
        if start and end and start > end:
            raise UserError(_("La fecha de inicio no puede ser posterior a la de fin."))
        if has_start:
            orm_values[field_map['date_start']] = start
        if has_end:
            orm_values[field_map['date_end']] = end

        FieldMap = self.env['al.gantt.field.map']
        if 'progress' in values and FieldMap.is_progress_writable(field_map):
            # El avance solo se guarda si el campo existe y admite escritura; el
            # contrato habla en porcentaje y el campo puede guardar fracción.
            percent = max(0.0, min(100.0, float(values['progress'] or 0.0)))
            orm_values[field_map['progress']] = percent / FieldMap.get_progress_factor(field_map)

        if 'parent_id' in values:
            orm_values['parent_id'] = self._check_readable('project.task', values['parent_id'])

        if 'user_ids' in values:
            orm_values['user_ids'] = [(6, 0, [int(user_id) for user_id in values['user_ids'] or []])]

        if 'tag_ids' in values:
            orm_values['tag_ids'] = [(6, 0, [int(tag_id) for tag_id in values['tag_ids'] or []])]

        if 'stage_id' in values:
            orm_values['stage_id'] = self._check_readable('project.task.type', values['stage_id'])

        if 'partner_id' in values:
            orm_values['partner_id'] = self._check_readable('res.partner', values['partner_id'])

        if 'description' in values:
            # El campo es HTML; el formulario del diagrama envía texto plano.
            text = (values.get('description') or '').strip()
            orm_values['description'] = f"<p>{escape(text)}</p>" if text else False

        if 'allocated_hours' in values:
            orm_values['allocated_hours'] = float(values['allocated_hours'] or 0.0)

        if for_create:
            if not values.get('project_id'):
                raise UserError(_("Toda tarea nueva necesita un proyecto."))
            orm_values['project_id'] = values['project_id']
            orm_values.setdefault('name', _("Tarea nueva"))

        for field in WRITABLE_TASK_FIELDS:
            if field in values and field not in orm_values:
                orm_values[field] = values[field]
        return orm_values

    @api.model
    def _apply_task_creates(self, creates, field_map, result):
        if not creates:
            return {}
        Task = self.env['project.task']
        Task.check_access('create')

        temp_ids = []
        values_list = []
        for item in creates:
            temp_ids.append(item.get('temp_id') or item.get('id'))
            values_list.append(self._values_from_payload(item, field_map, for_create=True))

        records = Task.create(values_list)
        # `create` respeta ACL, pero no las ir.rule de escritura: se comprueba
        # que las tareas creadas sean realmente accesibles para este usuario.
        self._check_writable(records, 'write')
        return {str(temp_id): record.id for temp_id, record in zip(temp_ids, records) if temp_id}

    @api.model
    def _apply_task_updates(self, updates, field_map, result):
        """Guarda lo que no son fechas y devuelve las fechas pedidas:
        ``{id: (inicio, fin)}`` (ver ``_reschedule``)."""
        if not updates:
            return {}
        Task = self.env['project.task']
        task_ids = self._normalize_ids([item['id'] for item in updates if item.get('id')])
        tasks = Task.browse(task_ids).exists()
        self._check_writable(tasks, 'write')
        # Una sola consulta de existencia para todo el lote (no una por tarea).
        by_id = {task.id: task for task in tasks}

        start_field, end_field = field_map['date_start'], field_map['date_end']
        wanted = {}
        for item in updates:
            if not item.get('id'):
                continue
            task = by_id.get(int(item['id']))
            if not task:
                result['warnings'].append(_("Una tarea ya no existe y se omitió."))
                continue
            values = self._values_from_payload(item, field_map)
            if not values:
                continue
            result['updated'].append(task.id)
            dates = {name: values[name] for name in (start_field, end_field)
                     if name and name in values}
            start = dates.get(start_field, task[start_field]) if start_field else False
            end = dates.get(end_field, task[end_field]) if end_field else False
            if dates and start and end and task.project_id:
                if start > end:
                    raise UserError(_(
                        "La fecha de inicio no puede ser posterior a la de fin."))
                wanted[task.id] = (start, end)
                values = {name: value for name, value in values.items() if name not in dates}
            # Sin inicio o sin fin no hay barra que mover: se guarda como llega.
            if values:
                task.write(values)
        return wanted

    @api.model
    def _apply_task_deletes(self, deletes, result):
        if not deletes:
            return
        tasks = self.env['project.task'].browse([int(task_id) for task_id in deletes]).exists()
        self._check_writable(tasks, 'unlink')
        deleted_ids = tasks.ids
        tasks.unlink()
        result['deleted'].extend(deleted_ids)

    # ------------------------------------------------------------------
    # Dependencias
    # ------------------------------------------------------------------
    @api.model
    def _apply_link_changes(self, links_changes, result):
        Task = self.env['project.task']
        for link in links_changes.get('create') or []:
            source_id, target_id = int(link['source']), int(link['target'])
            target = Task.browse(target_id).exists()
            source = Task.browse(source_id).exists()
            if not target or not source:
                result['warnings'].append(_("Se omitió una dependencia con tareas inexistentes."))
                continue
            # exists() no mira las reglas: la predecesora también debe ser visible.
            source.check_access('read')
            self._check_writable(target, 'write')
            if source in target.depend_on_ids:
                continue
            kind = link.get('type') or 'FS'
            if kind not in LINK_TYPES:
                raise UserError(_("Tipo de dependencia no válido: %s", kind))
            # El tipo es el que se dibujó, con desfase 0. La detección de
            # ciclos la hace la restricción nativa de project.
            self.env['al.gantt.link'].create({
                'predecessor_id': source.id, 'successor_id': target.id, 'link_type': kind})
            result['links_created'].append(
                {'source': source.id, 'target': target.id, 'type': kind, 'lag': 0})

        for link in links_changes.get('delete') or []:
            source_id, target_id = int(link['source']), int(link['target'])
            target = Task.browse(target_id).exists()
            if not target:
                continue
            self._check_writable(target, 'write')
            target.write({'depend_on_ids': [(3, source_id)]})
            result['links_deleted'].append({'source': source_id, 'target': target_id})
