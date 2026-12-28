# -*- coding: utf-8 -*-
"""Un solo cronograma en la obra (paquete 30 de CREVAL, CR-222).

La obra que nace de un presupuesto armado desde Project lleva las actividades de
Project debajo de su partida y, al final, los hitos y controles. Las fechas de
una partida salen de sus actividades; la que no tiene, lleva las suyas y se mueve
como una actividad. Todas las filas tienen N° correlativo, y entre ellas van las
predecesoras."""
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.al_project_gantt_base.models.project_task import KEEP_DAYS

from .construction_schedule_load import QUIET

SCHEDULE_ROWS = [
    ('activity', 'Actividad de una partida'),
    ('control', 'Hito o control'),
    ('group', 'Hitos y controles'),
]
#: Orden de «Hitos y controles»: después de los títulos, también de los nuevos.
CONTROL_SEQUENCE = 1000000
#: Contexto: las fechas las escribe el cálculo del cronograma, que después pone
#: al día partidas y etapas en un solo paso.
ENGINE = 'construction_schedule_engine'
#: Varios documentos o partidas en un mensaje: se nombran estos.
NAMED = 5


class ConstructionLevelTemplate(models.Model):
    _inherit = 'construction.level.template'

    protect_dates = fields.Boolean(
        string='Cuidar el inicio de lo pedido y lo empezado',
        compute='_compute_protect_dates', store=True, readonly=False,
        help='Una partida con orden emitida conserva su inicio, y cambiar el de una partida que ya '
             'empezó pide un motivo (paquete 30, CR-222).')

    @api.depends('apu_any_level')
    def _compute_protect_dates(self):
        for template in self:
            template.protect_dates = template.apu_any_level


class ProjectTask(models.Model):
    _inherit = 'project.task'

    construction_schedule_row = fields.Selection(
        SCHEDULE_ROWS, string='Fila del cronograma', readonly=True, index='btree_not_null',
        help='En una obra con un solo cronograma, lo que no es una partida ni un título. Lleva '
             'solo tiempo: no tiene metrado, costo ni avance.')
    construction_project_number = fields.Integer(
        string='N° en Project', readonly=True,
        help='Número de la fila en el archivo con el que se armó el presupuesto.')
    construction_single_schedule = fields.Boolean(
        related='project_id.construction_single_schedule')

    # ------------------------------------------------------------------
    # Qué es cada fila
    # ------------------------------------------------------------------
    def _construction_in_single_schedule(self):
        """Las tareas de las obras con un solo cronograma."""
        # sudo: solo se mira cómo es la obra.
        sites_sudo = self.sudo().project_id.filtered('construction_single_schedule')
        return self.filtered(lambda task: task.sudo().project_id in sites_sudo) if sites_sudo \
            else self.browse()

    def _construction_schedule_children(self):
        """{id: filas del cronograma debajo} (niveles, actividades y controles)."""
        # sudo: una fila que el usuario no ve también fija las fechas del título.
        children = self.env['project.task'].sudo().search([
            ('parent_id', 'in', self.ids), ('construction_waiting_plan_id', '=', False),
            '|', ('construction_level', '!=', False), ('construction_schedule_row', '!=', False)])
        return children.grouped(lambda task: task.parent_id.id)

    def _construction_own_dates(self):
        """Las filas que llevan sus propias fechas: las que no tienen otras
        debajo ni varias etapas (paquete 30, CR-222, punto 5)."""
        children = self._construction_schedule_children()
        return self.filtered(
            lambda task: task.id not in children and len(task.construction_stage_ids) < 2)

    def _construction_partida(self):
        """La partida o subpartida de la que son las filas: ellas mismas o el
        nivel del que cuelgan."""
        result = self.browse()
        for task in self:
            node = task if task.construction_level else task.parent_id
            if node.construction_level and (
                    node.construction_has_apu or node.construction_stage_ids
                    or task.construction_schedule_row == 'activity'):
                result |= node
        return result

    # ------------------------------------------------------------------
    # Filas creadas, movidas o quitadas fuera del Gantt
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        tasks = super().create(vals_list)
        single = tasks._construction_in_single_schedule()
        if single and not self.env.context.get(ENGINE):
            for task in single.filtered(
                    lambda t: not t.construction_level and not t.construction_schedule_row):
                # Una tarea que se agrega a mano en la obra es una fila más.
                # sudo: el campo lo pone el sistema.
                task.sudo().construction_schedule_row = \
                    'activity' if task.parent_id.construction_level else 'control'
            single.project_id._construction_renumber_schedule()
            self.env['construction.space.stage']._rollup_task_dates(
                single.parent_id | single.filtered('construction_level'))
        return tasks

    def write(self, vals):
        names = {name for name in self._gantt_date_fields() if name}
        context = self.env.context
        moving = not context.get(ENGINE) and not context.get('construction_stage_no_rollup') \
            and (names | {'gantt_fixed_days'}) & set(vals)
        placed = not context.get(ENGINE) and {'parent_id', 'active', 'project_id'} & set(vals)
        followed = self._construction_in_single_schedule() if moving or placed else self.browse()
        if not followed:
            return super().write(vals)
        parents = followed.parent_id
        before = followed._construction_partida()._construction_partida_days()
        res = super().write(vals)
        followed = followed.exists()
        if placed:
            followed.project_id._construction_renumber_schedule()
        self.env['construction.space.stage']._rollup_task_dates(
            parents | followed.parent_id | followed.filtered('construction_level'))
        partidas = self.browse(before).exists()
        partidas._construction_check_dates(before)
        self.env['al.gantt.data']._construction_follow(partidas, before)
        return res

    def unlink(self):
        single = self._construction_in_single_schedule()
        parents, projects = single.parent_id - self, single.project_id
        res = super().unlink()
        if projects and not self.env.context.get(ENGINE):
            projects._construction_renumber_schedule()
            self.env['construction.space.stage']._rollup_task_dates(parents)
        return res

    def _construction_partida_days(self):
        """{id: (primer día, último día)}"""
        start_field, end_field = self._gantt_date_fields()
        result = {}
        for task in self:
            company = task.company_id or task.project_id.company_id or self.env.company
            result[task.id] = tuple(
                company._construction_site_date(task[name]) if name and task[name] else False
                for name in (start_field, end_field))
        return result


class ProjectProject(models.Model):
    _inherit = 'project.project'

    construction_single_schedule = fields.Boolean(
        string='Un solo cronograma', readonly=True,
        help='La obra nació de un presupuesto armado desde Project: sus actividades cuelgan de su '
             'partida y las fechas de la partida salen de ellas.')

    # ------------------------------------------------------------------
    # La obra nace
    # ------------------------------------------------------------------
    def _construction_create_single_schedule(self, data, partidas):
        """Actividades, hitos y predecesoras de ``data`` (filas de Project).

        :param partidas: ``{N° de Project: partidas}`` de cada actividad; las que
            no están van a «Hitos y controles».
        :return: ``(actividades, hitos y controles, predecesoras)``
        """
        self.ensure_one()
        if data['errors']:
            raise UserError(self.env._('El archivo tiene errores: corríjalos en Project.'))
        if not self.allow_task_dependencies:
            self.allow_task_dependencies = True
        self.construction_single_schedule = True
        Task = self.env['project.task'].with_context(
            **QUIET, **{KEEP_DAYS: True, ENGINE: True})
        rows = [row for row in data['rows'] if not row['summary'] and row['number'] != data['root']]
        controls = [row for row in rows if not partidas.get(row['number'])]
        group = Task
        if controls:
            group = Task.create({
                'name': self.env._('Hitos y controles'), 'project_id': self.id,
                'user_ids': False, 'sequence': CONTROL_SEQUENCE,
                'construction_schedule_row': 'group',
                **({'sale_line_id': False} if 'sale_line_id' in Task._fields else {})})
        places, values = [], []
        for row in rows:
            for parent in partidas.get(row['number']) or group:
                places.append(row['number'])
                values.append(self._construction_row_values(
                    row, parent, 'control' if parent == group else 'activity'))
        created = {}
        for number, task in zip(places, Task.create(values)):
            created[number] = created.get(number, Task) | task
        links = self._construction_create_row_links(data, created)
        self._construction_renumber_schedule()
        tasks = Task.browse([task.id for group_ in created.values() for task in group_])
        self.env['construction.space.stage']._rollup_task_dates(tasks.parent_id)
        tasks._construction_partida()._construction_mark_dates('budget', confirmed=False)
        self._construction_auto_baseline('tasks', self.env._(
            'Al nacer la obra · %s', self._construction_today_text()))
        return (len(tasks.filtered(lambda t: t.construction_schedule_row == 'activity')),
                len(controls), len(links))

    def _construction_row_values(self, row, parent, kind):
        """Valores de una fila de Project como tarea de la obra."""
        Task = self.env['project.task']
        calendar = self._construction_work_days()
        start_field, end_field = Task._gantt_date_fields()
        vals = {
            'name': row['name'], 'project_id': self.id, 'parent_id': parent.id,
            'user_ids': False, 'sequence': row['number'],
            'construction_schedule_row': kind, 'construction_project_number': row['number'],
            'gantt_fixed_days': row['days'],
            **({'sale_line_id': False} if 'sale_line_id' in Task._fields else {}),
            **Task._construction_project_values(row)}
        if start_field and row['start']:
            vals[start_field] = calendar.to_datetime(date.fromisoformat(row['start']), False)
        if end_field and row['end']:
            vals[end_field] = calendar.to_datetime(
                date.fromisoformat(row['end']), bool(row['days']))
        return vals

    def _construction_create_row_links(self, data, created):
        """Las predecesoras de Project entre las tareas creadas. La de un título
        pasa a las actividades que tenía debajo; una actividad repartida las
        lleva en cada copia y sus sucesoras dependen de todas."""
        below = {}
        for row in data['rows']:
            below.setdefault(row['parent'] or data['root'] or 0, []).append(row)

        def tasks_of(number):
            if number in created:
                return list(created[number])
            return [task for row in below.get(number, []) if row['number'] != number
                    for task in tasks_of(row['number'])]

        links = {}
        for row in data['rows']:
            for source, kind, lag in row['links']:
                for target in tasks_of(row['number']):
                    for origin in tasks_of(source):
                        if origin != target:
                            links.setdefault((origin.id, target.id), (kind, lag))
        return self.env['al.gantt.link'].with_context(**QUIET, **{ENGINE: True}).create([
            {'predecessor_id': origin, 'successor_id': target, 'link_type': kind, 'lag': lag}
            for (origin, target), (kind, lag) in links.items()])

    # ------------------------------------------------------------------
    # Numeración
    # ------------------------------------------------------------------
    def _construction_renumber_schedule(self):
        """«N°» correlativo en el orden del árbol. Las predecesoras van entre
        tareas, así que su texto cambia con ellas."""
        for site in self.filtered('construction_single_schedule'):
            # sudo: el N° es del cronograma completo, lo vea o no el usuario.
            tasks_sudo = self.env['project.task'].sudo().with_context(
                active_test=True, **QUIET, **{ENGINE: True}).search(
                [('project_id', '=', site.id), ('construction_waiting_plan_id', '=', False)],
                order='sequence, id')
            known, children = set(tasks_sudo.ids), {}
            for task in tasks_sudo:
                parent = task.parent_id.id
                children.setdefault(parent if parent in known else False, []).append(task)
            number, pending = 0, list(reversed(children.get(False, [])))
            while pending:
                task = pending.pop()
                number += 1
                if task.gantt_number != number:
                    task.gantt_number = number
                pending += reversed(children.get(task.id, []))


class ConstructionScheduleLoad(models.Model):
    _inherit = 'construction.schedule.load'

    @api.model
    def _load(self, project, data, filename, content=None):
        if project.construction_single_schedule:
            raise UserError(self.env._(
                'La obra %s tiene un solo cronograma, con las actividades debajo de sus partidas: '
                'no se reemplaza con la carga de Project.', project.display_name))
        return super()._load(project, data, filename, content)
