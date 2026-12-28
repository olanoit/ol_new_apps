# -*- coding: utf-8 -*-
"""Cálculo de fechas con los cuatro tipos de dependencia y desfase.

Python puro, sin ORM: lo usan «Encadenar», la ruta crítica y la comprobación de
un cronograma importado. Trabaja en una de dos unidades, según el calendario del
proyecto de cada tarea:

* **días hábiles** (``WorkDays``): fechas inclusivas, como MS Project; una
  actividad de D días termina el día hábil número D contando desde su inicio;
* **tiempo natural** (sin calendario): instantes, como trabaja el Gantt de los
  proyectos que no llevan días hábiles; el desfase son días corridos.
"""
from datetime import timedelta

#: Tipos de dependencia del contrato del Gantt.
FS, SS, FF, SF = 'FS', 'SS', 'FF', 'SF'
LINK_TYPES = (FS, SS, FF, SF)

ONE_DAY = timedelta(days=1)
#: Días seguidos sin uno hábil tras los que se deja de buscar: un calendario
#: sin días laborables no puede colgar el servidor.
MAX_IDLE_DAYS = 400


class WorkDays:
    """Días hábiles de un proyecto.

    :param is_work_day: ``date -> bool``.
    :param to_day: ``datetime UTC -> date`` en la zona de la obra.
    :param to_datetime: ``(date, end) -> datetime UTC`` del inicio o fin del día.
    """

    def __init__(self, is_work_day, to_day=None, to_datetime=None):
        self._is_work_day = is_work_day
        self._cache = {}
        self.to_day = to_day
        self.to_datetime = to_datetime

    def is_work_day(self, day):
        if day not in self._cache:
            self._cache[day] = bool(self._is_work_day(day))
        return self._cache[day]

    def _walk(self, day, step):
        for _attempt in range(MAX_IDLE_DAYS):
            if self.is_work_day(day):
                return day
            day += step
        return day

    def on_or_after(self, day):
        return self._walk(day, ONE_DAY)

    def add(self, day, count):
        """Avanza (o retrocede) ``count`` días hábiles desde ``day``."""
        step = ONE_DAY if count >= 0 else -ONE_DAY
        for _number in range(abs(count)):
            day = self._walk(day + step, step)
        return day

    def count(self, start, end):
        """Días hábiles entre dos fechas, las dos incluidas."""
        total, day = 0, start
        while day <= end:
            total += self.is_work_day(day)
            day += ONE_DAY
        return total

    def finish(self, start, days):
        """Último día de una actividad de ``days`` días (un hito, su día)."""
        return start if days <= 0 else self.add(start, days - 1)

    def required_start(self, days, kind, lag, pred_start, pred_end):
        """Primer inicio que cumple la dependencia (reglas de MS Project)."""
        if days <= 0:
            day = {
                FS: lambda: self.add(pred_end, lag if lag >= 0 else lag + 1),
                SS: lambda: self.add(pred_start, lag),
                FF: lambda: self.add(pred_end, lag),
                SF: lambda: self.add(pred_start, lag - 1),
            }[kind]()
            return self.on_or_after(day)
        if kind == FS:
            return self.add(pred_end, 1 + lag)
        if kind == SS:
            return self.on_or_after(self.add(pred_start, lag))
        if kind == FF:
            return self.add(self.add(pred_end, lag), -(days - 1))
        return self.add(self.add(pred_start, lag - 1), -(days - 1))


class Node:
    """Una tarea en memoria. ``start`` y ``end`` van en la unidad de su
    calendario: ``date`` con días hábiles, ``datetime`` sin ellos."""

    __slots__ = ('id', 'start', 'end', 'days', 'calendar', 'parent', 'children',
                 'closed', 'locked', 'group', 'preds', 'succs')

    def __init__(self, node_id, start, end, days=None, calendar=None, parent=None,
                 closed=False, locked=False, group=None):
        self.id = node_id
        self.start, self.end = start, end
        self.calendar = calendar
        self.days = days
        self.parent = parent
        self.closed, self.locked, self.group = closed, locked, group
        self.children, self.preds, self.succs = [], [], []

    @property
    def is_summary(self):
        """Título: sus fechas salen de sus tareas. Solo con días hábiles; sin
        calendario, una tarea con subtareas conserva las suyas, como siempre."""
        return bool(self.children) and self.calendar is not None and not self.locked

    def dates_for(self, other):
        """Sus fechas en la unidad de ``other``."""
        if (self.calendar is None) == (other.calendar is None):
            return self.start, self.end
        if other.calendar is not None:
            return other.calendar.to_day(self.start), other.calendar.to_day(self.end)
        return (self.calendar.to_datetime(self.start, False),
                self.calendar.to_datetime(self.end, True))

    def required_start(self, kind, lag, pred):
        start, end = pred.dates_for(self)
        if self.calendar is not None:
            return self.calendar.required_start(self.days, kind, lag, start, end)
        length, delay = self.end - self.start, timedelta(days=lag)
        return {FS: end + delay, SS: start + delay,
                FF: end + delay - length, SF: start + delay - length}[kind]

    def move_to(self, start):
        if self.calendar is not None:
            self.start, self.end = start, self.calendar.finish(start, self.days)
        else:
            self.start, self.end = start, start + (self.end - self.start)


class Network:
    """Las tareas y dependencias de un cronograma."""

    def __init__(self, nodes, links):
        """:param nodes: iterable de ``Node``; :param links: ``(predecesora,
        sucesora, tipo, desfase)``."""
        self.nodes = {node.id: node for node in nodes}
        for node in self.nodes.values():
            if node.parent in self.nodes:
                self.nodes[node.parent].children.append(node.id)
        self.links = [link for link in links if link[0] in self.nodes and link[1] in self.nodes]
        for source, target, kind, lag in self.links:
            self.nodes[target].preds.append((source, kind, lag))
            self.nodes[source].succs.append((target, kind, lag))

    def leaves(self, node_id):
        """Tareas de un título, a cualquier nivel (o la propia tarea)."""
        node = self.nodes[node_id]
        if not node.is_summary:
            return [node_id]
        result = []
        for child in node.children:
            result += self.leaves(child)
        return result

    def inherited_preds(self, node):
        """Sus predecesoras y las de los títulos que la contienen."""
        preds, current, seen = list(node.preds), node, set()
        while current.parent in self.nodes and current.parent not in seen:
            seen.add(current.parent)
            current = self.nodes[current.parent]
            if current.is_summary:
                preds += current.preds
        return preds

    def order(self):
        """Orden en que se calculan: las predecesoras antes que la tarea y las
        tareas antes que su título. ``None`` si hay un círculo."""
        needs = {}
        for node in self.nodes.values():
            needs[node.id] = set(node.children) if node.is_summary else {
                source for source, _kind, _lag in self.inherited_preds(node)}
        users = {node_id: [] for node_id in self.nodes}
        for node_id, sources in needs.items():
            for source in sources:
                users[source].append(node_id)
        pending = {node_id: len(sources) for node_id, sources in needs.items()}
        queue = [node_id for node_id, count in pending.items() if not count]
        result = []
        for node_id in queue:
            result.append(node_id)
            for user in users[node_id]:
                pending[user] -= 1
                if not pending[user]:
                    queue.append(user)
        return result if len(result) == len(self.nodes) else None

    # ------------------------------------------------------------------
    # Encadenar
    # ------------------------------------------------------------------
    def roll_up(self, node):
        """Fechas de un título: el inicio más temprano y el fin más tardío de
        sus tareas. True si cambiaron."""
        dated = [self.nodes[child] for child in node.children
                 if self.nodes[child].start and self.nodes[child].end]
        if not dated:
            return False
        dates = [child.dates_for(node) for child in dated]
        start, end = min(d[0] for d in dates), max(d[1] for d in dates)
        if (start, end) == (node.start, node.end):
            return False
        node.start, node.end = start, end
        node.days = node.calendar.count(start, end)
        return True

    def push(self, changed, chain=True, can_move=None):
        """Empuja lo que depende de ``changed`` (tareas ya puestas en su fecha
        nueva) y recalcula los títulos.

        Solo empuja: una sucesora que cumple su condición no se toca. Cada
        tarea se calcula una vez, en orden de dependencia.

        :param can_move: ``(tarea, inicio nuevo) -> bool``; la que no puede ir a
            ese inicio se queda y sale entre los conflictos.
        :return: ``(movidas, títulos, conflictos)``; cada conflicto es
            ``(tarea, predecesora)`` de una tarea que no se mueve (terminada o
            con fechas que salen de otro lado).
        """
        order = self.order()
        if order is None:
            raise ValueError('cycle')
        fixed, touched = set(changed), set(changed)
        moved, summaries, conflicts = [], [], []
        for node_id in order:
            node = self.nodes[node_id]
            if node.is_summary:
                if touched.intersection(node.children) and self.roll_up(node):
                    summaries.append(node_id)
                    touched.add(node_id)
                continue
            if not chain or node_id in fixed or not node.start or not node.end:
                continue
            preds = [(self.nodes[source], kind, lag)
                     for source, kind, lag in self.inherited_preds(node)]
            preds = [pred for pred in preds if pred[0].start and pred[0].end]
            late = [pred[0].id for pred in preds if pred[0].id in touched
                    and node.required_start(pred[1], pred[2], pred[0]) > node.start]
            if not late:
                continue
            start = max(node.required_start(kind, lag, pred) for pred, kind, lag in preds)
            if node.closed or node.locked or (can_move and not can_move(node, start)):
                conflicts.append((node_id, late[0]))
                continue
            node.move_to(start)
            moved.append(node_id)
            touched.add(node_id)
        return moved, summaries, conflicts

    # ------------------------------------------------------------------
    # Ruta crítica
    # ------------------------------------------------------------------
    def slack(self):
        """Holgura total de cada tarea que no es título, contra el fin de su
        grupo: días hábiles (entero) o ``timedelta``. ``None`` con un círculo."""
        order = self.order()
        if order is None:
            return None
        tasks = {node_id: node for node_id, node in self.nodes.items()
                 if node.start and node.end and not node.is_summary}
        begin, finish = {}, {}
        for node_id, node in tasks.items():
            begin[node_id], finish[node_id] = self._instants(node)
        successors = {node_id: [] for node_id in tasks}
        for source, target, kind, lag in self.links:
            if source == target:
                continue
            sources = [leaf for leaf in self.leaves(source) if leaf in tasks]
            if len(sources) > 1 and kind in (SS, SF):
                # De un título cuenta su inicio: el de su tarea más temprana.
                first = min(begin[leaf] for leaf in sources)
                sources = [leaf for leaf in sources if begin[leaf] == first]
            for leaf in self.leaves(target):
                if leaf in tasks:
                    for origin in sources:
                        successors[origin].append((leaf, kind, lag))
        # Lo más temprano que puede ir cada tarea sin adelantar la de hoy.
        shift = {}
        predecessors = {node_id: [] for node_id in tasks}
        for source, targets in successors.items():
            for target, kind, lag in targets:
                predecessors[target].append((source, kind, lag))
        for node_id in order:
            if node_id not in tasks:
                continue
            shift[node_id] = max([self._zero(tasks[node_id])] + [
                self._limit(tasks[node_id], begin, finish, source, node_id, kind, lag, shift)
                for source, kind, lag in predecessors[node_id]
                if source in shift and self._same_unit(tasks[source], tasks[node_id])])
        for node_id, delta in shift.items():
            begin[node_id], finish[node_id] = begin[node_id] + delta, finish[node_id] + delta
        last = {}
        for node_id, node in tasks.items():
            last[node.group] = max(last.get(node.group, finish[node_id]), finish[node_id]) \
                if self._comparable(last.get(node.group), finish[node_id]) else finish[node_id]
        #: Fin de cada grupo, en la unidad del cálculo.
        self.last = last
        result = {}
        for node_id in reversed(order):
            if node_id not in tasks:
                continue
            node = tasks[node_id]
            limits = [last[node.group] - finish[node_id]] \
                if self._comparable(last[node.group], finish[node_id]) else []
            for target, kind, lag in successors[node_id]:
                if target not in result or not self._same_unit(node, tasks[target]):
                    continue
                delay = self._lag(node, lag)
                left = finish[node_id] if kind in (FS, FF) else begin[node_id]
                right = begin[target] if kind in (FS, SS) else finish[target]
                limits.append(right + result[target] - delay - left)
            result[node_id] = min(limits) if limits else self._zero(node)
        return result

    @staticmethod
    def _same_unit(one, other):
        return (one.calendar is None) == (other.calendar is None)

    @staticmethod
    def _comparable(one, other):
        return one is None or type(one) is type(other)

    @staticmethod
    def _zero(node):
        return timedelta(0) if node.calendar is None else 0

    @staticmethod
    def _lag(node, lag):
        return timedelta(days=lag) if node.calendar is None else lag

    def _limit(self, node, begin, finish, source, target, kind, lag, shift):
        """Cuánto tendría que moverse ``target`` para cumplir con ``source``."""
        left = (finish if kind in (FS, FF) else begin)[source] + shift[source]
        right = (begin if kind in (FS, SS) else finish)[target]
        return left + self._lag(node, lag) - right

    def _instants(self, node):
        """Comienzo y fin de la tarea como puntos de una recta. Con días
        hábiles, el punto n es el comienzo del día hábil n: una actividad de D
        días va de n a n + D, y un hito, según lo que lo fija, cae al comienzo
        de su día o al final (como MS Project: con FC sin desfase negativo o
        con FF, al final)."""
        if node.calendar is None:
            return node.start, node.end
        first = self._number(node.calendar, node.start)
        if (node.days or 0) > 0:
            return first, first + node.days
        at_end = any(kind == FF or (kind == FS and lag >= 0)
                     for _source, kind, lag in self.inherited_preds(node))
        return first + at_end, first + at_end

    def _number(self, calendar, day):
        """Número del día hábil ``day`` contado desde el inicio de la red."""
        if not hasattr(self, '_numbers'):
            self._numbers = {}
            self._origin = min(node.start for node in self.nodes.values()
                               if node.calendar is not None and node.start)
        table = self._numbers.setdefault(id(calendar), {})
        if day not in table:
            table[day] = calendar.count(self._origin, day - ONE_DAY)
        return table[day]
