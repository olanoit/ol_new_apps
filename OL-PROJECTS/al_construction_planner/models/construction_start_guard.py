# -*- coding: utf-8 -*-
"""Fechas de lo comprometido y de lo empezado (paquete 30 de CREVAL, CR-222,
puntos 16 a 19).

Una sola regla para todos los caminos que cambian una fecha:

* con orden emitida, la partida conserva su inicio y su fin solo se amplía;
* empezada y sin orden, cambiar su inicio pide un motivo.

Quién tiene orden y quién empezó lo dicen los puentes
(``_construction_issued_orders`` y ``_construction_record_days``). Rige en las
obras cuya plantilla de niveles lo pide (``protect_dates``)."""
from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.project.models.project_task import CLOSED_STATES

from .construction_single_schedule import ENGINE, NAMED

#: Contexto: motivo con el que se cambia el inicio de una partida empezada.
REASON = 'construction_start_reason'


def day_text(day):
    return day.strftime('%d/%m/%Y') if day else '—'


class StartHeld(UserError):
    """La orden emitida que fija las fechas: el Cronograma muestra ``data``
    debajo de la barra de herramientas; por otro camino se ve como un aviso."""

    def __init__(self, message, data):
        super().__init__(message)
        self.data = data


class StartQuestion(UserError):
    """El inicio de una partida empezada: el Cronograma abre la ventana con
    ``data``; por otro camino se ve como un aviso."""

    def __init__(self, message, data):
        super().__init__(message)
        self.data = data


class ConstructionResourcePlanAllocation(models.Model):
    _inherit = 'construction.resource.plan.allocation'

    def _construction_issued_orders(self):
        """Las órdenes de compra o de contrata confirmadas de la asignación,
        aunque ya estén recibidas. Las dan los puentes."""
        return []


class ProjectTask(models.Model):
    _inherit = 'project.task'

    # ------------------------------------------------------------------
    # Quién tiene orden y quién empezó
    # ------------------------------------------------------------------
    def _construction_issued_orders(self):
        """{id de la partida: [órdenes emitidas]}"""
        # sudo: las órdenes son de Compras; aquí solo se nombran.
        lines_sudo = self.env['construction.resource.plan.line'].sudo().search(
            [('space_task_id', 'in', self.ids)])
        result = {}
        for line in lines_sudo:
            orders = result.setdefault(line.space_task_id.id, [])
            for allocation in line.allocation_ids:
                orders += [order for order in allocation._construction_issued_orders()
                           if order not in orders]
        return {task_id: orders for task_id, orders in result.items() if orders}

    def _construction_record_days(self):
        """{id de la partida: [fechas con avance, horas o consumo]}"""
        result = {}
        # sudo: lo registrado por otros también cuenta.
        for task, day in self.env['construction.task.progress'].sudo()._read_group(
                [('space_task_id', 'in', self.ids), ('state', '!=', 'rejected')],
                ['space_task_id', 'date:day']):
            result.setdefault(task.id, []).append(fields.Date.to_date(day))
        for line, day in self.env['construction.equipment.usage'].sudo()._read_group(
                [('plan_line_id.space_task_id', 'in', self.ids)], ['plan_line_id', 'date:day']):
            result.setdefault(line.space_task_id.id, []).append(fields.Date.to_date(day))
        return result

    def _construction_date_holds(self):
        """{id: {'orders': [órdenes], 'days': [fechas registradas]}} de las
        partidas cuyo inicio se cuida."""
        # sudo: la plantilla de niveles de la obra.
        tasks = self.filtered(lambda t: t.construction_has_apu and t.sudo().project_id
                              .construction_level_template_id.protect_dates)
        if not tasks:
            return {}
        orders, days = tasks._construction_issued_orders(), tasks._construction_record_days()
        return {task_id: {'orders': orders.get(task_id, []), 'days': sorted(days.get(task_id, []))}
                for task_id in {*orders, *days}}

    def _construction_hold_text(self, hold):
        """Por qué la partida conserva su inicio."""
        self.ensure_one()
        if hold['orders']:
            return self.env._(
                '%(task)s tiene la orden %(orders)s emitida: su inicio no se cambia. El fin se '
                'puede ampliar.', task=self.name, orders=self._construction_order_names(hold))
        return self.env._(
            '%(task)s ya empezó (primer registro del %(day)s): conserva su inicio.',
            task=self.name, day=day_text(hold['days'][0]))

    def _construction_order_names(self, hold):
        return ', '.join(order.display_name for order in hold['orders'][:NAMED])

    # ------------------------------------------------------------------
    # La regla
    # ------------------------------------------------------------------
    def _construction_check_dates(self, before, after=None, context=None):
        """Comprueba el cambio de fechas de las partidas.

        :param before, after: ``{id: (primer día, último día)}``; ``after``, por
            defecto, las de ahora.
        :param context: para la ventana, ``late`` (actividades que quedarían antes
            de lo que pide su predecesora) y ``finish`` (fin de obra, antes y
            después).
        """
        after = after or self._construction_partida_days()
        changed = self.filtered(lambda t: t.id in before and all(before[t.id])
                                and before[t.id] != after.get(t.id, before[t.id]))
        holds = changed._construction_date_holds()
        reason = (self.env.context.get(REASON) or '').strip()
        for task in changed.filtered(lambda t: t.id in holds):
            hold = holds[task.id]
            (start, end), (new_start, new_end) = before[task.id], after[task.id]
            if hold['orders']:
                if new_start != start:
                    raise StartHeld(*task._construction_held_answer(
                        hold, task._construction_hold_text(hold)))
                if not new_end or new_end < end:
                    raise StartHeld(*task._construction_held_answer(hold, self.env._(
                        '%(task)s tiene la orden %(orders)s emitida: su fin se puede ampliar, no '
                        'adelantar.', task=task.name,
                        orders=task._construction_order_names(hold))))
            elif new_start != start:
                if not reason:
                    raise StartQuestion(
                        self.env._(
                            '%(why)s Para cambiarlo, use Planificación › Cronograma, que pide el '
                            'motivo.', why=task._construction_hold_text(hold)),
                        task._construction_start_question(
                            hold, before[task.id], after[task.id], **(context or {})))
                self.env['al.gantt.data']._reschedule_log(task.project_id, self.env._(
                    'Se cambió el inicio de «%(task)s», que ya había empezado: %(before)s → '
                    '%(after)s. Motivo: %(reason)s', task=task.name, before=day_text(start),
                    after=day_text(new_start), reason=reason))

    def _construction_held_answer(self, hold, text):
        """``(mensaje, datos)`` de lo que fija una orden; la orden se abre si la
        persona la puede leer."""
        order = hold['orders'][0].with_env(self.env)
        readable = order.has_access('read')
        return text, {'text': text, 'model': order._name if readable else '',
                      'id': order.id if readable else False}

    def _construction_start_question(self, hold, before, after, late=(), finish=()):
        """Lo que muestra «Cambiar el inicio»."""
        self.ensure_one()
        plan = self.project_id._construction_current_plan()
        documents, needs = [], []
        if plan:
            # sudo: solo se nombran los documentos abiertos y sus fechas.
            lines_sudo = self.env['construction.resource.plan.line'].sudo().search(
                [('plan_id', '=', plan.id), ('space_task_id', '=', self.id)])
            documents = [
                {'name': document.display_name, 'date': day_text(doc_date)}
                for document, (doc_date, _need)
                in plan.sudo()._get_open_documents(lines_sudo).items()]
            needs = [day for day in lines_sudo.mapped('date_needed') if day]
        earlier = [day for day in hold['days'] if after[0] and day < after[0]]
        shift = after[0] - before[0]
        text = lambda day: day.strftime('%d/%m') if day else '—'  # noqa: E731
        finish = [day_text(day) for day in finish]
        return {
            'task_id': self.id,
            # La partida que nace de la venta ya lleva su código en el nombre.
            'name': self.name if self.name.startswith(self.construction_item or '')
            else '%s %s' % (self.construction_item, self.name),
            'start': [day_text(before[0]), day_text(after[0])],
            'end': [day_text(before[1]), day_text(after[1])],
            'days': self.gantt_work_days,
            'earlier': [day_text(day) for day in earlier[:NAMED]], 'earlier_count': len(earlier),
            'late': list(late)[:NAMED], 'late_count': len(late),
            'needs_count': len(needs),
            'needs': [text(min(needs)), text(min(needs) + shift)] if needs else [],
            'documents': documents[:NAMED], 'documents_count': len(documents),
            'finish': finish, 'postponed': shift.days > 0,
        }

    def _construction_held_dates(self, dates):
        """Las fechas que quedan de unas pedidas en bloque (la hoja, «Cambiar
        fechas»): lo pedido y lo empezado conserva su inicio, y con orden el fin
        solo se amplía.

        :param dates: ``{partida: (inicio, fin)}``
        :return: ``(fechas, [avisos])``
        """
        current = self._construction_partida_days()
        holds, notes, result = self._construction_date_holds(), [], dict(dates)
        for task in self.filtered(lambda t: t.id in holds and all(current[t.id])):
            start, end = current[task.id]
            wanted_start, wanted_end = dates[task]
            new_end = wanted_end or end
            if holds[task.id]['orders']:
                new_end = max(new_end, end)
            result[task] = (start, max(new_end, start))
            if wanted_start and wanted_start != start or wanted_end and new_end != wanted_end:
                notes.append(task._construction_hold_text(holds[task.id]))
        return result, notes

    def _construction_notify_orders(self, before, after):
        """Aviso al comprador con el fin nuevo: la orden no cambia. Devuelve los
        documentos avisados."""
        changed = self.filtered(lambda t: t.id in before and before[t.id] != after[t.id])
        notified = []
        for task_id, orders in changed._construction_issued_orders().items():
            task = self.browse(task_id)
            plan = task.project_id._construction_current_plan() \
                or self.env['construction.resource.plan']
            for order in orders:
                plan._schedule_logistics_note(order, self.env._(
                    '%(task)s ahora termina el %(new)s (antes, el %(old)s) en el Cronograma de '
                    '%(site)s. La orden no cambió: revise su fecha con el proveedor.',
                    task=task.name, new=day_text(after[task_id][1]),
                    old=day_text(before[task_id][1]), site=task.project_id.display_name))
                notified.append(order.display_name)
        return notified


class GanttData(models.AbstractModel):
    _inherit = 'al.gantt.data'

    # ------------------------------------------------------------------
    # «Encadenar» y las fechas directas
    # ------------------------------------------------------------------
    @api.model
    def _construction_network_partidas(self, by_id):
        """Las partidas de un solo cronograma que hay en la red."""
        tasks = self.env['project.task'].browse(list(by_id))
        return tasks._construction_in_single_schedule().filtered('construction_level')

    @api.model
    def _reschedule_guard(self, network, by_id, changed):
        guard = super()._reschedule_guard(network, by_id, changed)
        partidas = self._construction_network_partidas(by_id).filtered('construction_has_apu')
        holds = partidas._construction_date_holds()
        starts, owner = {}, {}
        for task_id in holds:
            node = network.nodes[task_id]
            leaves = network.leaves(task_id)
            if not node.start or self.env.context.get(REASON) and set(leaves) & set(changed):
                continue
            starts[task_id] = node.start
            owner.update({leaf: task_id for leaf in leaves})
        if not owner:
            return guard

        def can_move(node, start):
            if guard and not guard(node, start):
                return False
            partida = owner.get(node.id)
            if partida is None:
                return True
            others = [network.nodes[leaf].start for leaf in network.leaves(partida)
                      if leaf != node.id and network.nodes[leaf].start]
            return min([start, *others]) == starts[partida]
        return can_move

    @api.model
    def _reschedule_check(self, network, by_id, before, changed, result):
        super()._reschedule_check(network, by_id, before, changed, result)
        partidas = self._construction_network_partidas(by_id)
        after = {task.id: (network.nodes[task.id].start, network.nodes[task.id].end)
                 for task in partidas}
        moved = partidas.filtered(lambda t: before[t.id][:2] != after[t.id])
        if not moved:
            return
        late = []
        for node in network.nodes.values():
            if node.is_summary or not node.start or not node.end:
                continue
            for source, kind, lag in network.inherited_preds(node):
                pred = network.nodes[source]
                if pred.start and pred.end and node.required_start(kind, lag, pred) > node.start:
                    late.append(by_id[node.id].name)
                    break
        group = {node.id for node in network.nodes.values()
                 if by_id[node.id].project_id in moved.project_id}
        finish = [max([end for end in ends if end], default=False) for ends in (
            [before[task_id][1] for task_id in group],
            [network.nodes[task_id].end for task_id in group])]
        moved._construction_check_dates(
            {task.id: before[task.id][:2] for task in moved}, after,
            {'late': late, 'finish': finish})

    @api.model
    def _reschedule_done(self, network, by_id, before, written, result):
        super()._reschedule_done(network, by_id, before, written, result)
        partidas = self._construction_network_partidas(by_id)
        tasks = self.env['project.task'].browse(written)
        partidas &= tasks | tasks._construction_partida()
        self._construction_follow(
            partidas._construction_partida(), {task.id: before[task.id][:2] for task in partidas},
            result)

    @api.model
    def _construction_follow(self, partidas, before, result=None):
        """Después de mover filas: la etapa de cada partida se ajusta a ella, sus
        fechas quedan confirmadas y compras recibe un solo aviso."""
        after = partidas._construction_partida_days()
        moved = partidas.filtered(lambda t: before.get(t.id) != after[t.id] and all(after[t.id]))
        # sudo: quien movió la fila ya pasó sus permisos; las etapas, las fechas
        # de necesidad y los avisos la siguen.
        partidas_sudo, moved_sudo = partidas.sudo(), moved.sudo()
        partidas_sudo._construction_mark_dates('planner')
        single = moved_sudo.filtered(lambda t: len(t.construction_stage_ids) == 1)
        old = {stage.id: stage.date_start for stage in single.construction_stage_ids}
        Stage_sudo = self.env['construction.space.stage'].sudo().with_context(
            construction_keep_date_source=True)
        stages_sudo = Stage_sudo._fit_to_dates({task: after[task.id] for task in single})
        notified = stages_sudo._notify_shift(old)
        notified += moved_sudo._construction_notify_orders(before, after)
        children = moved._construction_schedule_children()
        warnings = [self.env._('%(task)s tiene %(count)s etapas: revise sus fechas.', task=task.name,
                               count=len(task.construction_stage_ids))
                    for task in moved_sudo
                    if len(task.construction_stage_ids) > 1 and task.id in children]
        if result is None:
            return
        result['warnings'] += warnings
        if result.get('chain') and moved:
            names = ['%s %s–%s' % (task.name, *(day.strftime('%d/%m') for day in after[task.id]))
                     for task in moved[:NAMED]]
            if len(moved) > NAMED:
                names.append(self.env._('y %s más', len(moved) - NAMED))
            text = self.env._('Partidas: %s.', ', '.join(names))
            if notified:
                text += ' ' + self.env._(
                    'Aviso a compras: %s.', ', '.join(dict.fromkeys(notified)))
            result['chain']['text'] = ' '.join(filter(None, [result['chain']['text'], text]))

    @api.model
    def _reschedule_conflict_text(self, task, predecessor):
        partida = task._construction_in_single_schedule()._construction_partida()
        if not partida or task.state in CLOSED_STATES:
            return super()._reschedule_conflict_text(task, predecessor)
        hold = partida._construction_date_holds().get(partida.id)
        if hold:
            why = partida._construction_hold_text(hold)
            return why if task == partida else self.env._(
                '«%(task)s» no se movió. %(why)s', task=task.name, why=why)
        return self.env._(
            'La partida «%(task)s» depende de «%(before)s» y no se movió: tiene %(count)s etapas y '
            'sus fechas salen de ellas.', task=task.name, before=predecessor.name,
            count=len(partida.construction_stage_ids))

    # ------------------------------------------------------------------
    # Ventana «Cambiar el inicio»
    # ------------------------------------------------------------------
    @api.model
    def _construction_ask(self, call):
        """El resultado de ``call`` o, si hay que preguntar, la pregunta sin
        haber guardado nada."""
        try:
            with self.env.cr.savepoint():
                return call()
        except StartQuestion as question:
            return {'ok': False, 'question': question.data}
        except StartHeld as held:
            return {'ok': False, 'held': held.data}

    @api.model
    def apply_changes(self, changeset=None):
        return self._construction_ask(lambda: super(GanttData, self).apply_changes(changeset))

    @api.model
    def edit_cell(self, task_id, field, value, seen=None, chain=True):
        return self._construction_ask(
            lambda: super(GanttData, self).edit_cell(task_id, field, value, seen, chain))

    @api.model
    def _reschedule(self, *args, **kwargs):
        return super(GanttData, self.with_context(**{ENGINE: True}))._reschedule(*args, **kwargs)

    @api.model
    def undo_changes(self, changes):
        """«Deshacer» también devuelve las etapas. Una orden emitida después del
        cambio ya fija su inicio."""
        tasks = self.env['project.task'].browse(
            self._normalize_ids([change['id'] for change in changes or []])).exists()
        partidas = tasks._construction_in_single_schedule()._construction_partida()
        before = partidas._construction_partida_days()
        result = super(GanttData, self.with_context(**{ENGINE: True})).undo_changes(changes)
        after = partidas._construction_partida_days()
        holds = partidas._construction_date_holds()
        for partida in partidas.filtered(lambda t: holds.get(t.id, {}).get('orders')):
            if before[partida.id][0] != after[partida.id][0]:
                raise UserError(partida._construction_hold_text(holds[partida.id]))
        self._construction_follow(partidas, before, result)
        return result

    # ------------------------------------------------------------------
    # Mover varias filas los mismos días
    # ------------------------------------------------------------------
    @api.model
    def _construction_shift(self, tasks, place, result, title='', notice=''):
        """Mueve cada fila con fechas propias al inicio que diga ``place``
        (``(calendario, inicio) -> inicio``) y conserva sus días hábiles. Lo que
        se cuida, lo cerrado y lo que sale de sus etapas se queda y se nombra."""
        field_map = self.env['al.gantt.field.map'].get_map()
        start_field, end_field = field_map['date_start'], field_map['date_end']
        dated = tasks.filtered(lambda t: t[start_field] and t[end_field])
        own = dated._construction_own_dates()
        partidas = own._construction_partida()
        holds = partidas._construction_date_holds()
        closed = own.filtered(lambda t: t.state in CLOSED_STATES)
        held = own.filtered(lambda t: t._construction_partida().id in holds)
        calendar = tasks.project_id._construction_work_days()
        wanted, placed = {}, {}
        for task in own - closed - held:
            start, end = self._schedule_day_range(calendar, task[start_field], task[end_field])
            days = task.gantt_work_days
            start = place(calendar, start)
            wanted[task.id] = (task[start_field], task[end_field])
            placed[task.id] = (start, calendar.finish(start, days), days)
        for partida in partidas.filtered(lambda t: t.id in holds):
            result['warnings'].append(partida._construction_hold_text(holds[partida.id]))
            rows = (held - closed).filtered(lambda t: t._construction_partida() == partida)
            if holds[partida.id]['orders'] and rows:
                extended = self._construction_extend(rows, calendar, place, field_map)
                placed.update(extended)
                wanted.update((task_id, (rows.browse(task_id)[start_field],
                                         rows.browse(task_id)[end_field])) for task_id in extended)
        result['warnings'] += [self.env._('«%s» está cerrada y no se movió.', task.name)
                               for task in closed - held]
        staged = dated.filtered(lambda t: len(t.construction_stage_ids) > 1)
        result['warnings'] += [self.env._(
            '%(task)s tiene %(count)s etapas: revise sus fechas.', task=task.name,
            count=len(task.construction_stage_ids))
            for task in staged if task.id not in staged._construction_schedule_children()]
        if wanted:
            self._reschedule(wanted, False, field_map, result, placed=placed, title=title,
                             notice=notice)
        return result

    @api.model
    def _construction_extend(self, rows, calendar, place, field_map):
        """Una partida con orden conserva su inicio y amplía su fin: se mueven
        las actividades que empiezan después o, si todas empiezan con ella, se
        alarga la que termina última. Nada, si se adelanta."""
        days = {task: self._schedule_day_range(
            calendar, task[field_map['date_start']], task[field_map['date_end']]) for task in rows}
        first = min(start for start, _end in days.values())
        later = [task for task in rows if days[task][0] > first]
        result = {}
        for task in later or [max(rows, key=lambda t: days[t][1])]:
            start, end = days[task]
            new_start = place(calendar, start)
            new_end = calendar.finish(new_start, task.gantt_work_days)
            if new_end <= end:
                continue
            if not later:
                new_start = start
            result[task.id] = (new_start, new_end, task.gantt_work_days if later
                               else calendar.count(new_start, new_end))
        return result

    @api.model
    def construction_move_schedule(self, project_id):
        """«Mover todo el cronograma al ‹fecha›» (CR-222, punto 10): la fila más
        temprana pasa al inicio de la obra; las demás, los mismos días hábiles."""
        self._check_gantt_access()
        site = self.env['project.project'].browse(int(project_id)).exists()
        site.check_access('read')
        first = site._construction_schedule_start()
        if not site.construction_single_schedule or not first or not site.date_start:
            raise UserError(self.env._('La obra no tiene un cronograma que mover.'))
        calendar = site._construction_work_days()
        first, target = calendar.on_or_after(first), calendar.on_or_after(site.date_start)
        steps = calendar.count(first, target) - 1 if target >= first \
            else 1 - calendar.count(target, first)
        result = {'ok': True, 'updated': [], 'rescheduled': [], 'warnings': []}
        tasks = self.env['project.task'].search([('project_id', '=', site.id)])
        self._construction_shift(
            tasks, lambda cal, day: cal.add(cal.on_or_after(day), steps), result,
            title=self.env._('Todo el cronograma se movió al %s.', day_text(target)),
            notice=self.env._('El cronograma se movió al %s.', day_text(target)))
        return self._construction_result_term(result)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_schedule_start(self):
        """Primer día del cronograma único."""
        self.ensure_one()
        start_field, _end_field = self.env['project.task']._gantt_date_fields()
        # sudo: el inicio es el de todas las filas, las vea o no el usuario.
        first_sudo = start_field and self.env['project.task'].sudo().search(
            [('project_id', '=', self.id), (start_field, '!=', False)],
            order=start_field, limit=1)
        return self._construction_work_days().to_day(first_sudo[start_field]) \
            if first_sudo else False

    def construction_move_gantt_schedule(self):
        self.ensure_one()
        return self.env['al.gantt.data'].construction_move_schedule(self.id)


class ConstructionSpaceStage(models.Model):
    _inherit = 'construction.space.stage'

    def _construction_span(self):
        """{id de la partida: (inicio, fin)} de todas sus etapas."""
        result = {}
        for space in self.space_task_id:
            stages = self.search([('space_task_id', '=', space.id)]).filtered(
                lambda s: s.date_start and s.date_end)
            if stages:
                result[space.id] = (min(stages.mapped('date_start')), max(stages.mapped('date_end')))
        return result

    def _construction_check_followed(self):
        """La etapa de una partida con actividades sigue a sus actividades."""
        spaces = self.space_task_id._construction_in_single_schedule()
        children = spaces._construction_schedule_children() if spaces else {}
        for space in spaces.filtered(
                lambda t: t.id in children and len(t.construction_stage_ids) == 1):
            raise UserError(self.env._(
                'Las fechas de esta etapa salen de las actividades de «%s»: muévalas en «Tareas».',
                space.name))

    def _construction_after_move(self, before):
        after = self._construction_span()
        spaces = self.space_task_id.filtered(lambda t: t.id in before and t.id in after)
        spaces._construction_check_dates(before, after)
        # sudo: la orden es de Compras; solo se deja el aviso.
        spaces.sudo()._construction_notify_orders(before, after)

    def write(self, vals):
        if not {'date_start', 'date_end'} & set(vals) or {
                'construction_stage_keep_lines', ENGINE} & {
                    key for key, value in self.env.context.items() if value}:
            return super().write(vals)
        self._construction_check_followed()
        before = self._construction_span()
        res = super(ConstructionSpaceStage, self.with_context(**{ENGINE: True})).write(vals)
        self._construction_after_move(before)
        return res

    def action_gantt_reschedule(self, date_start, date_end, chain=False):
        self.ensure_one()
        self._construction_check_followed()
        before = self._construction_span()

        def move():
            result = super(ConstructionSpaceStage, self).action_gantt_reschedule(
                date_start, date_end, chain=chain)
            self._construction_after_move(before)
            return result
        return self.env['al.gantt.data']._construction_ask(move)

    @api.model
    def _schedule_by_pace(self, plan, spaces, date_start, mode, pace, order='asc', stage_days=None):
        holds = spaces._construction_date_holds()
        held = spaces.filtered(lambda t: t.id in holds and t.construction_stage_ids)
        if held:
            plan.message_post(body=self.env._(
                'El ritmo de programación no movió %s partidas con orden emitida o ya empezadas: '
                '%s.', len(held), ', '.join(held[:NAMED].mapped('name'))))
        return super()._schedule_by_pace(
            plan, spaces - held, date_start, mode, pace, order=order, stage_days=stage_days)

