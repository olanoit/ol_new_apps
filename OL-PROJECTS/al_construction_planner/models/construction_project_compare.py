# -*- coding: utf-8 -*-
"""Qué cambia al volver de Project (paquete 30 de CREVAL, CR-225).

Compara tres cosas: el archivo, la foto de cuando se descargó y la obra de hoy.
No escribe nada: dice qué fila es cada una, qué se hace con ella según las
reglas y qué falta responder. ``ConstructionProjectLoad`` guarda las respuestas
y aplica lo que aquí se decidió (``operations``)."""
from datetime import date

from odoo import fields
from odoo.addons.project.models.project_task import CLOSED_STATES
from odoo.addons.al_project_gantt_base.tools.schedule_engine import Network, Node

from .construction_partida import normalize_name
from .construction_project_file import PARTIDAS, ROOT_KEY

#: Lo que la persona no cambia desde Project en un nivel que ya existe.
OWNED = ('name', 'uom', 'qty', 'partida', 'item', 'parent')
#: Lo que se aplica en una fila que solo lleva tiempo.
PLACE_KEYS = ('name', 'parent')
TIME_KEYS = ('start', 'end', 'zero')
#: Qué filas esperan una respuesta.
ASKING = ('conflict', 'place', 'confirm')


def short(day):
    return fields.Date.to_date(day).strftime('%d/%m') if day else '—'


def number_text(value):
    return '%.2f' % (value or 0.0)


class Comparison:

    def __init__(self, load, answers=None):
        self.load, self.env = load, load.env
        self._ = self.env._
        self.site = load.project_id
        # sudo: la foto de la descarga no se lee directamente; aquí solo se compara.
        self.download_sudo = load.download_id.sudo()
        self.photo = self.download_sudo.rows or {}
        self.answers = (load.answers if answers is None else answers) or {}
        self.calendar = self.site._construction_work_days()
        self.file = [dict(row) for row in load.rows or []]
        self.by_number = {row['number']: row for row in self.file}
        self.root = next((row['number'] for row in self.file
                          if (row.get('key') or '').startswith(ROOT_KEY + '|')), None)
        self.rows = [row for row in self.file if row['number'] != self.root]
        self._read_site()
        self._match()
        self._classify()
        self._decide()
        self._hold()
        self._links()
        self._check_late()
        self._missing()

    # ------------------------------------------------------------------
    # La obra de hoy
    # ------------------------------------------------------------------
    def _read_site(self):
        Task = self.env['project.task']
        self.tasks = Task.search([
            ('project_id', '=', self.site.id), ('construction_waiting_plan_id', '=', False)],
            order='gantt_number, id')
        self.today = self.tasks._construction_project_today()
        self.origins = self.tasks._construction_schedule_origins()
        self.by_id = {task.id: task for task in self.tasks}
        self.children = {}
        for task in self.tasks:
            self.children.setdefault(task.parent_id.id, []).append(task.id)
        self.staged = {task.id for task in self.tasks if len(task.construction_stage_ids) > 1}
        self.partidas = self.tasks.filtered(lambda t: self.origins[t.id] in PARTIDAS)
        self.holds = self.partidas._construction_date_holds()
        self.closed = {task.id for task in self.tasks if task.state in CLOSED_STATES}

    def _partida_of(self, task_id):
        """La partida de una fila: ella misma o de la que cuelga."""
        while task_id and self.origins.get(task_id) not in PARTIDAS:
            task_id = self.by_id[task_id].parent_id.id if task_id in self.by_id else False
        return task_id or False

    def _takes_partidas(self, task_id):
        """¿Es una sub-especialidad: un título del que cuelgan partidas?"""
        if self.origins.get(task_id) != 'title':
            return False
        levels = [child for child in self.children.get(task_id, [])
                  if self.by_id[child].construction_level]
        if levels:
            return all(self.origins[child] in PARTIDAS for child in levels)
        lines = self.site.construction_level_template_id.line_ids.sorted(
            lambda line: (line.sequence, line.id))
        line = self.by_id[task_id].construction_level_line_id
        position = list(lines).index(line) + 1 if line in lines else len(lines)
        return position < len(lines) and lines[position].role == 'space'

    def places(self):
        """Las sub-especialidades donde se puede ubicar una fila."""
        return [task for task in self.tasks if self._takes_partidas(task.id)]

    # ------------------------------------------------------------------
    # Qué tarea es cada fila
    # ------------------------------------------------------------------
    def _task_of_key(self, key):
        head, _sep, tail = (key or '').rpartition('-')
        return int(tail) if head and tail.isdigit() and tail in self.photo else False

    def _match(self):
        created = self.download_sudo.created or {}
        claims = {}
        if self.root is not None:
            self.by_number[self.root]['task'] = False
        for row in self.rows:
            row.update(id='u%s' % row['uid'], task=False, sure=True)
            row['zero'] = not row['days'] and not row['summary']
            task_id = created.get(str(row['uid'])) or self._task_of_key(row.get('key'))
            if task_id:
                claims.setdefault(int(task_id), []).append(row)
        for task_id, rows in claims.items():
            if len(rows) > 1:
                # Copiada y pegada: es la que sigue bajo la misma partida.
                photo = self.photo.get(str(task_id)) or {}
                rows.sort(key=lambda row: (
                    self._parent_task(row) != photo.get('parent'),
                    row['uid'] != str(photo.get('number')), row['name'] != photo.get('name'),
                    row['number']))
            if task_id in self.by_id:
                rows[0]['task'] = task_id
            else:
                # Se quitó en Odoo después de descargar.
                rows[0]['gone'] = task_id
        taken = {row['task'] for row in self.rows if row['task']}
        for row in self.rows:
            if row['task'] or row.get('gone') or row.get('key'):
                continue
            parent = self._parent_task(row)
            name = normalize_name(row['name'])
            for task_id in self.children.get(parent, []) if parent else []:
                if task_id not in taken and str(task_id) in self.photo \
                        and normalize_name(self.photo[str(task_id)]['name']) == name:
                    taken.add(task_id)
                    answer = self.answer(row).get('confirm')
                    if answer != 'new':
                        row.update(task=task_id, sure=answer == 'same')
                    break

    def _parent_task(self, row):
        """La tarea de la fila de arriba, por su clave."""
        parent = self.by_number.get(row['parent'])
        if not parent or parent['number'] == self.root:
            return False
        return parent.get('task') or self._task_of_key(parent.get('key'))

    def answer(self, row):
        return self.answers.get(row['id']) or {}

    # ------------------------------------------------------------------
    # Qué es cada fila
    # ------------------------------------------------------------------
    def _holder(self, row):
        """De qué cuelga: ``(qué es, tarea)`` o ``(qué es, fila nueva)``."""
        up = self.by_number.get(row['parent'])
        while up and up['number'] != self.root:
            if up['task']:
                origin = self.origins[up['task']]
                if origin in PARTIDAS:
                    return 'partida', up['task']
                if origin == '':
                    return 'group', up['task']
                if origin == 'title':
                    return ('titled' if self._takes_partidas(up['task']) else 'title'), up['task']
            elif up.get('what') in ('sub', 'outside', 'place', 'refused'):
                return 'new', up
            up = self.by_number.get(up['parent'])
        return 'top', False

    def _below(self, row):
        return [other for other in self.rows if other['parent'] == row['number']]

    def _classify(self):
        """``what`` de las filas nuevas y ``holder`` de todas."""
        for row in self.rows:
            kind, holder = row['holder_kind'], row['holder'] = self._holder(row)
            if row['task']:
                row['what'] = self.origins[row['task']] or 'group'
                continue
            measured = row.get('qty') or any(
                child.get('qty') or child.get('partida') for child in self._below(row))
            carries = kind in ('partida', 'new')
            if row.get('gone'):
                row['what'] = 'gone'
            elif row['summary'] and not row.get('qty') and (
                    carries or kind == 'group' or measured):
                # Un título del archivo no se crea: sus filas suben un nivel.
                row['what'] = 'flat'
            elif carries:
                row['what'] = 'sub' if row.get('qty') else 'activity'
            elif kind == 'group' or row['zero'] and not row.get('qty'):
                row['what'] = 'control'
            else:
                row['what'] = 'outside' if kind == 'titled' else 'place'
                if row['what'] == 'place':
                    place = self.answer(row).get('place')
                    if place in self.by_id and self._takes_partidas(place):
                        row.update(what='outside', placed=True, holder_kind='titled', holder=place)

    # ------------------------------------------------------------------
    # Qué se hace con cada una
    # ------------------------------------------------------------------
    def _decide(self):
        self.unlike = 0
        for row in self.rows:
            row.update(changes=[], refused=[], notes=[], warnings=[], values={}, kind='same')
            self._fit(row)
            if row['task']:
                self._decide_known(row)
            else:
                self._decide_new(row)

    def _fit(self, row):
        """Manda el calendario de la obra: el inicio pasa al día hábil siguiente y
        el fin sale de los días."""
        photo = self.photo.get(str(row['task'])) or {}
        if row['summary'] or (row['start'], row['end']) == (photo.get('start'), photo.get('end')):
            return
        start = self.calendar.on_or_after(date.fromisoformat(row['start']))
        end = self.calendar.finish(start, row['days'])
        fitted = {'start': start.isoformat(), 'end': end.isoformat()}
        if any(row[key] != fitted[key] for key in fitted):
            self.unlike += 1
            row.update(fitted)

    def _applies(self, row):
        """¿Está marcada?"""
        return self.answer(row).get('apply', True)

    def _decide_known(self, row):
        task_id, origin = row['task'], row['what']
        now = self.today[task_id]
        photo = self.photo.get(str(task_id)) or now
        photo = dict(photo, zero=photo['zero'] if 'zero' in photo else not photo.get('days'))
        level = origin in PARTIDAS or origin == 'title'
        given = {'name': row['name'], 'parent': self._given_parent(row), 'uom': row.get('uom', ''),
                 'qty': row.get('qty') or '', 'item': row.get('item', ''),
                 'partida': (row.get('partida') or {}).get('text', ''),
                 **{key: row[key] for key in TIME_KEYS}}
        # Lo que el archivo ya pedía en la carga anterior y no quedó así (la fila
        # se ubicó a mano o conservó su inicio) no se pregunta otra vez.
        given.update({key: photo.get(key) for key, value in (photo.get('given') or {}).items()
                      if given[key] == value})
        asked = set()
        if level:
            for key in OWNED if origin != 'title' else ('name', 'parent'):
                old = photo.get(key) or ''
                if (given[key] or '') != old and not (
                        key == 'qty' and number_text(given[key] or 0) == number_text(old or 0)):
                    row['refused'].append(self._owned_text(row, key, old, given[key]))
        else:
            asked |= {key for key in PLACE_KEYS if given[key] != photo.get(key)}
        # Las fechas de una partida o de un título salen de sus filas.
        own = not row['summary'] and not self.children.get(task_id)
        if own and origin != 'group':
            asked |= {key for key in TIME_KEYS if given[key] != photo.get(key)}
        links = self._given_links(row, photo)
        if links != self._link_set(photo.get('links')):
            asked.add('links')
        row['given'], row['given_links'] = given, links
        changed = {key for key in asked if (
            self._link_set(now['links']) if key == 'links' else now.get(key)) != (
            links if key == 'links' else given[key])}
        if (row.get('notes') or '').split() != (photo.get('notes') or '').split() and not level \
                and (row.get('notes') or '').split() != (now.get('notes') or '').split():
            changed.add('notes')
        if 'parent' in changed and not self._move_allowed(row, given['parent']):
            changed.discard('parent')
        if not row['sure']:
            row['kind'] = 'confirm'
        if not changed:
            if row['refused']:
                row['kind'] = 'refused'
            return
        if task_id in self.closed or self._partida_of(task_id) in self.closed:
            row['refused'].append(self._('Está terminada: no cambia.'))
            row['kind'] = 'refused'
            return
        if task_id in self.staged and changed & set(TIME_KEYS):
            row['refused'].append(self._(
                'Tiene %s etapas: sus fechas salen de ellas.',
                len(self.by_id[task_id].construction_stage_ids)))
            changed -= set(TIME_KEYS)
        seen = (self.load.seen or {}).get(str(task_id))
        if seen and self._differs(now, seen, level):
            # Cambió entre la carga y la aprobación (punto 12).
            row.update(kind='kept', changed=changed)
            return
        both = self._differs(seen or now, photo, level)
        row['changed'] = changed
        if both and row['sure']:
            row['kind'] = 'conflict'
            choice = self.answer(row).get('choose')
            row['chosen'] = choice if choice in ('file', 'odoo') else ''
            if choice != 'file':
                return
        elif row['sure']:
            row['kind'] = 'change' if changed else 'refused'
        if row['sure'] and self._applies(row):
            row['values'] = {key: links if key == 'links' else
                             row.get('notes') or '' if key == 'notes' else given[key]
                             for key in changed}

    def _given_parent(self, row):
        """La tarea de la que cuelga en el archivo; una fila nueva, con su
        clave de fila."""
        kind, holder = row['holder_kind'], row['holder']
        if kind == 'new':
            return holder['id']
        if row['what'] in PARTIDAS + ('title', 'group') or kind == 'partida':
            parent = self.by_number.get(row['parent'])
            if row['what'] in PARTIDAS + ('title', 'group') and parent and not parent['task']:
                return parent['id'] if parent['number'] != self.root else False
            return holder or False
        if kind == 'group':
            return holder
        # Una actividad suelta en un título no cambia de partida.
        if row['what'] in ('activity', 'milestone') and self._parent_task(row) != (
                self.photo.get(str(row['task'])) or {}).get('parent'):
            row['refused'].append(self._('Una actividad cuelga de una partida.'))
        return self.today[row['task']]['parent']

    def _move_allowed(self, row, parent):
        """Una actividad pasa a otra partida si ninguna de las dos tiene una
        orden ni está terminada."""
        target = parent if parent in self.by_id else False
        for partida in {self._partida_of(row['task']), self._partida_of(target)} - {False}:
            hold = self.holds.get(partida)
            if hold or partida in self.closed:
                row['refused'].append(
                    self.by_id[partida]._construction_hold_text(hold) if hold
                    else self._('Está terminada: no cambia.'))
                return False
        return True

    def _differs(self, now, other, level):
        """¿La fila de hoy no es la de ``other``? El nombre y el título de una
        partida no los cambia Project."""
        zero = other['zero'] if 'zero' in other else not other.get('days')
        return any(now[key] != other.get(key) for key in (
            ('start', 'end') if level else ('name', 'parent', 'start', 'end'))) \
            or now['zero'] != zero \
            or self._link_set(now['links']) != self._link_set(other.get('links'))

    @staticmethod
    def _link_set(links):
        return {(source, kind, lag) for source, kind, lag in links or []}

    def _given_links(self, row, photo):
        """Las predecesoras del archivo por tarea (o fila nueva). La de una fila
        que falta en el archivo se conserva."""
        found = set()
        for source, kind, lag in row['links']:
            for origin in self._sources(source):
                found.add((origin, kind, lag))
        here = {other['task'] for other in self.rows if other['task']}
        return found | {link for link in self._link_set((photo or {}).get('links'))
                        if link[0] not in here and link[0] in self.by_id}

    def _sources(self, number):
        row = self.by_number.get(number)
        if not row or number == self.root or row.get('what') == 'gone':
            return []
        if row['task']:
            return [row['task']]
        if row.get('what') == 'flat':
            # La predecesora de un título que no se crea pasa a sus filas.
            return [origin for child in self._below(row) for origin in self._sources(child['number'])]
        return [row['id']]

    def _owned_text(self, row, key, old, new):
        sold = row['what'] in ('sold', 'title')
        if key == 'qty':
            text = '%s → %s %s' % (number_text(old), number_text(new), row.get('uom') or '')
            why = self._('Viene de la venta. Use «Metrado de obra» en la hoja.') if sold \
                else self._('Cámbielo en la hoja de planificación.')
        else:
            names = {'name': self._('Nombre'), 'uom': self._('Unidad'), 'item': self._('Ítem'),
                     'partida': self._('Partida del catálogo'), 'parent': self._('Título')}
            text = self._('Título distinto') if key == 'parent' else '%s: %s → %s' % (
                names[key], old or '—', new or '—')
            why = self._('Viene de la venta.') if sold else self._(
                'Cámbielo en la hoja de planificación.')
        row['changes'].append(text.strip())
        return why

    # ------------------------------------------------------------------
    # Filas nuevas
    # ------------------------------------------------------------------
    def _decide_new(self, row):
        what = row['what']
        if what == 'gone':
            row['kind'] = 'refused'
            row['refused'].append(self._('Se quitó en Odoo después de descargar el archivo.'))
            return
        if what == 'flat':
            row['kind'] = 'refused'
            row['refused'].append(self._(
                'No se crean títulos desde el archivo: sus filas se cargan sin él.'))
            return
        row['kind'] = 'place' if what == 'place' else 'new'
        holder = row['holder']
        if row['holder_kind'] == 'partida':
            reason = self._closed_to_new(row, holder)
            if reason:
                row.update(kind='refused', what='refused')
                row['refused'].append(reason)
                return
        if row['holder_kind'] == 'new' and holder['kind'] == 'refused':
            row.update(kind='refused', what='refused')
            row['refused'].append(self._('Cuelga de «%s», que no se crea.', holder['name']))
            return
        if what == 'sub' and not self._sublevel(row):
            row.update(kind='refused', what='refused')
            row['refused'].append(self._(
                'La plantilla «%s» de la obra no tiene un nivel debajo de esa partida.',
                self.site.construction_level_template_id.name))
            return
        if what in ('outside', 'place'):
            self._homologate(row)
            if not row.get('qty'):
                row['warnings'].append(self._('Sin metrado: complételo en la hoja.'))
        row['given_links'] = self._given_links(row, None)
        if self._applies(row) and what != 'place':
            above = holder if row['holder_kind'] == 'new' else None
            if above is None or above.get('create'):
                row['create'] = True
            else:
                row['notes'].append(self._('Su partida no está marcada.'))

    def _closed_to_new(self, row, partida):
        """Por qué una partida no recibe una fila nueva."""
        task, hold = self.by_id[partida], self.holds.get(partida)
        if partida in self.closed:
            return self._('La partida está terminada.')
        if not hold:
            return False
        if row['what'] == 'sub':
            return self._(
                'La partida tiene la orden %s emitida: no se divide.',
                task._construction_order_names(hold)) if hold['orders'] else self._(
                    'La partida ya empezó: no se divide.')
        start = self.today[partida]['start']
        if start and row['start'] < start:
            return self._('Empieza antes que su partida. %s', task._construction_hold_text(hold))
        return False

    def _sublevel(self, row):
        """El nivel de la plantilla de una subpartida nueva."""
        lines = list(self.site.construction_level_template_id.line_ids.sorted(
            lambda line: (line.sequence, line.id)))
        depth, holder = 1, row['holder']
        while isinstance(holder, dict):
            depth += 1
            holder = holder['holder']
        task = self.by_id.get(holder)
        line = task.construction_level_line_id if task else False
        if not line or line not in lines:
            return False
        position = lines.index(line) + depth
        return lines[position] if position < len(lines) else False

    def _homologate(self, row):
        """La partida del catálogo de una fila fuera de la venta."""
        Partida = self.env['construction.partida']
        company = self.site.company_id or self.env.company
        if not Partida._construction_homologation_applies(company):
            return
        record = Partida.browse(row.get('partida_id') or []).exists()
        if not record:
            record = Partida.browse(self.answer(row).get('partida_id') or []).exists().filtered(
                lambda p: p.state in ('approved', 'proposed') and p.company_id == company)
        if not record:
            record, _match = Partida._construction_match(
                row['name'], None, self.site.partner_id, company, similar=False)
            record = record.filtered(lambda p: p.state == 'approved')
        if record:
            row['catalog'] = record
            if record.state == 'proposed':
                row['warnings'].append(self._('Su partida del catálogo espera aprobación.'))
            return
        row['homologate'] = True
        if not hasattr(self, 'index'):
            self.index = Partida._construction_keyword_index(company)
        similar = Partida._construction_suggest(row['name'], None, company, limit=1,
                                                index=self.index)
        row['similar'] = similar.name or ''

    # ------------------------------------------------------------------
    # Lo pedido y lo empezado
    # ------------------------------------------------------------------
    def _hold(self):
        """Con orden emitida la partida conserva su inicio y su fin solo se
        amplía; empezada, su inicio cambia con un motivo."""
        self.asked, self.reasons = {}, {}
        for partida, hold in self.holds.items():
            before = self.today[partida]
            rows = [row for row in self.rows if row['task'] and self._partida_of(row['task'])
                    == partida and set(TIME_KEYS) & set(row['values'])]
            if not rows or not before['start']:
                continue
            fresh = [row for row in self.rows if row.get('create') and row['holder'] == partida]
            moving = {row['task']: row for row in rows}
            family = [task for task in self.today if self._partida_of(task) == partida
                      and not self.children.get(task)]
            spans = [(self._value(moving.get(task), task, 'start'),
                      self._value(moving.get(task), task, 'end')) for task in family]
            spans += [(row['start'], row['end']) for row in fresh]
            starts = [start for start, _end in spans if start]
            ends = [end for _start, end in spans if end]
            wanted = min(starts) if starts else before['start']
            if wanted != before['start']:
                self._hold_start(partida, hold, rows, wanted, before)
            if hold['orders'] and ends and max(ends) < before['end']:
                for row in rows:
                    now = self.today[row['task']]
                    if now['end'] == before['end'] and row['values'].get('end', now['end']) < now['end']:
                        row['values']['end'] = now['end']
                        row['limited'] = True
                        row['notes'].append(self._(
                            'Tiene la orden %s emitida: su fin no se adelanta.',
                            self.by_id[partida]._construction_order_names(hold)))
            for row in rows:
                now = self.today[row['task']]
                for key in TIME_KEYS:
                    if row['values'].get(key, now[key]) == now[key]:
                        row['values'].pop(key, None)
                if not row['values'] and not row.get('held'):
                    row['kind'] = 'same'
                elif not row['values']:
                    row['kind'] = 'same' if hold['orders'] and row['held'] != 'ask' else 'change'

    def _value(self, row, task_id, key):
        return row['values'].get(key, self.today[task_id][key]) if row else self.today[task_id][key]

    def _hold_start(self, partida, hold, rows, wanted, before):
        reason = '' if hold['orders'] else next(
            (self.answer(row).get('start') for row in rows if self.answer(row).get('start')), '')
        task = self.by_id[partida]
        moved = [row for row in rows if 'start' in row['values'] and (
            row['values']['start'] < before['start']
            or self.today[row['task']]['start'] == before['start'])]
        if reason:
            self.reasons[partida] = {'start': wanted, 'reason': reason}
            for row in moved:
                row['held'] = 'changed'
                row['reason'] = reason
            return
        for row in moved:
            now = self.today[row['task']]
            row['asked_start'] = row['values'].pop('start')
            end = row['values'].get('end', now['end'])
            row['values']['end'] = max(end, now['start'])
            row['held'] = 'order' if hold['orders'] else 'ask'
            if hold['orders']:
                self.asked[partida] = wanted
                row['notes'].append(self._(
                    'El archivo pedía empezar el %(asked)s. Tiene la orden %(orders)s emitida: '
                    'conserva su inicio del %(start)s. Se avisa al coordinador.',
                    asked=short(row['asked_start']), orders=task._construction_order_names(hold),
                    start=short(now['start'])))
            else:
                row['notes'].append(self._(
                    'El archivo pedía empezar el %(asked)s. Ya empezó: conserva su inicio del '
                    '%(start)s.', asked=short(row['asked_start']), start=short(now['start'])))

    # ------------------------------------------------------------------
    # Predecesoras y fechas que quedan
    # ------------------------------------------------------------------
    def _links(self):
        """Quita las predecesoras de filas que no se crean y las que vinculan una
        fila con la suya."""
        alive = {row['id'] for row in self.rows if row.get('create')}
        for row in self.rows:
            links = row['values'].get('links') if row['task'] else \
                row.get('given_links') if row.get('create') else None
            if links is None:
                continue
            kept = {link for link in links if link[0] in alive or link[0] in self.by_id}
            up = self._ancestors(row)
            kept = {link for link in kept if link[0] not in up}
            if len(kept) < len(links):
                row['notes'].append(self._('Pierde la predecesora de una fila que no se carga.'))
            if row['task']:
                row['values']['links'] = kept
                if kept == self._link_set(self.today[row['task']]['links']):
                    row['values'].pop('links')
                    if not row['values'] and row['kind'] == 'change':
                        row['kind'] = 'same'
            else:
                row['given_links'] = kept

    def _ancestors(self, row):
        found, holder = {row['task'] or row['id']}, row['holder']
        while isinstance(holder, dict):
            found.add(holder['id'])
            holder = holder['holder']
        while holder and holder in self.by_id:
            found.add(holder)
            holder = self.by_id[holder].parent_id.id
        return found

    def result(self):
        """``{fila: {'start', 'end', 'days', 'parent', 'links'}}`` de la obra como
        quedaría; las filas nuevas, con su clave de fila."""
        moving = {row['task']: row['values'] for row in self.rows if row['task']}
        final = {}
        removed = {row['task'] for row in getattr(self, 'missing', []) if row.get('remove')}
        for task_id, now in self.today.items():
            if task_id in removed:
                continue
            values = moving.get(task_id) or {}
            final[task_id] = {key: values.get(key, now[key])
                              for key in ('start', 'end', 'zero', 'parent')}
            final[task_id]['links'] = values['links'] if 'links' in values \
                else self._link_set(now['links'])
        for row in self.rows:
            if row.get('create'):
                holder = row['holder']
                final[row['id']] = {
                    'start': row['start'], 'end': row['end'], 'zero': row['zero'],
                    'parent': holder['id'] if isinstance(holder, dict) else holder,
                    'links': row['given_links']}
        return final

    def _check_late(self):
        """Dice qué fila cargada queda antes de lo que pide su predecesora, y si
        las predecesoras forman un círculo."""
        final = self.result()
        nodes = []
        for key, row in final.items():
            start, end = (date.fromisoformat(row[name]) if row[name] else None
                          for name in ('start', 'end'))
            days = 0 if row['zero'] else max(self.calendar.count(start, end), 1) \
                if start and end else None
            nodes.append(Node(key, start, end, days, self.calendar,
                              row['parent'] if row['parent'] in final else None))
        network = Network(nodes, [
            (source, key, kind, lag) for key, row in final.items()
            for source, kind, lag in row['links'] if source in final])
        self.circle = network.order() is None
        self.finish = [self._last_day(self.today), self._last_day(final)]
        self.late = []
        if self.circle:
            return
        for row in self.rows:
            key = row['task'] if row['values'] else row['id'] if row.get('create') else None
            node = key and network.nodes.get(key)
            if not node or node.is_summary or not node.start:
                continue
            for source, kind, lag in network.inherited_preds(node):
                pred = network.nodes[source]
                if pred.start and pred.end and node.required_start(kind, lag, pred) > node.start:
                    row['warnings'].append(self._(
                        'Queda antes de lo que pide su predecesora «%s».', self.name_of(source)))
                    self.late.append(row)
                    break

    @staticmethod
    def _last_day(rows):
        """Fin de obra: lo de los títulos sale de sus filas."""
        parents = {row['parent'] for row in rows.values()}
        return max((row['end'] for key, row in rows.items() if row['end'] and key not in parents),
                   default=False)

    def name_of(self, key):
        if key in self.by_id:
            return self.by_id[key].name
        return next((row['name'] for row in self.rows if row['id'] == key), '')

    # ------------------------------------------------------------------
    # Lo que falta en el archivo
    # ------------------------------------------------------------------
    def _missing(self):
        """Se conserva; lo que no viene de la venta ni tiene trabajo se puede
        marcar para eliminar."""
        here = {row['task'] for row in self.rows if row['task']}
        gone = self.tasks.filtered(lambda t: str(t.id) in self.photo and t.id not in here)
        self.missing = []
        used = gone._construction_project_in_use() if gone else gone
        for task in gone:
            origin = self.origins[task.id]
            row = {'id': 't%s' % task.id, 'task': task.id, 'name': task.name, 'what': origin or 'group',
                   'kind': 'missing', 'number': task.gantt_number, 'values': {}, 'changes': [],
                   'refused': [], 'notes': [], 'warnings': []}
            row['removable'] = origin in ('activity', 'milestone', 'control') \
                and task not in used and not self.holds.get(self._partida_of(task.id)) \
                and self._partida_of(task.id) not in self.closed
            row['remove'] = row['removable'] and bool(self.answer(row).get('remove'))
            row['notes'].append(self._('No está en el archivo, ni su actividad')
                                if self.children.get(task.id) else self._('No está en el archivo'))
            self.missing.append(row)
        if any(row['remove'] for row in self.missing):
            self.finish[1] = self._last_day(self.result())

    # ------------------------------------------------------------------
    # Lo que falta responder y lo que se aplica
    # ------------------------------------------------------------------
    def pending(self):
        """``{'place', 'homologate', 'choose'}``: cuántas filas esperan."""
        rows = [row for row in self.rows if row['kind'] in ASKING or row.get('homologate')]
        marked = [row for row in rows if self._applies(row)]
        return {
            'place': sum(row['kind'] == 'place' for row in marked),
            'homologate': sum(bool(row.get('homologate')) for row in marked
                              if row['kind'] != 'refused'),
            'choose': sum(row['kind'] == 'conflict' and not row['chosen']
                          or row['kind'] == 'confirm' for row in marked)}

    def given_again(self, row):
        """Lo que esta fila dirá si el mismo archivo se carga otra vez y no es lo
        que quedó en la obra."""
        if row.get('create'):
            above = self.by_number.get(row['parent'])
            if row['what'] not in ('sub', 'outside') or above and (
                    above['task'] or above.get('create')):
                return {}
            return {'parent': above['id'] if above and above['number'] != self.root else False}
        if not (row.get('asked_start') or row.get('limited')) or not self._applies(row):
            return {}
        return {key: row['given'][key] for key in ('start', 'end')
                if row['given'][key] != self._value(row, row['task'], key)}

    def created(self):
        return [row for row in self.rows if row.get('create')]

    def written(self):
        return [row for row in self.rows if row['task'] and row['values']]

    def removed(self):
        return [row for row in self.missing if row['remove']]

    def kept(self):
        return [row for row in self.rows if row['kind'] == 'kept']
