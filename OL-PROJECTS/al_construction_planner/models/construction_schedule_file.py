# -*- coding: utf-8 -*-
"""Lectura del cronograma de MS Project: el Excel que exporta (paquete 20,
CR-160) o su XML, que trae además el calendario, el modo, las restricciones y
las columnas propias (paquete 30, CR-224).

No guarda nada: convierte el libro en filas y vínculos, junta todos los errores
con su fila y compara las fechas del archivo con los días hábiles de la obra.
Lo usan la obra y la cotización (CR-163)."""
import base64
import io
import re
import unicodedata
import zipfile
from datetime import date, datetime

from odoo import api, models
from odoo.exceptions import UserError

from odoo.addons.al_project_gantt_base.tools import project_xml
from odoo.addons.al_project_gantt_base.tools.schedule_engine import (
    FF, FS, SF, SS, Network, Node, WorkDays)

SHEET = 'Tabla_Tareas'
SHEET_NAMES = ('tabla_tareas', 'task_table')
#: Dato -> (encabezado en español, encabezado en inglés).
COLUMNS = {
    'number': ('Id', 'ID'), 'active': ('Activo', 'Active'), 'name': ('Nombre', 'Name'),
    'duration': ('Duración', 'Duration'), 'start': ('Comienzo', 'Start'),
    'end': ('Fin', 'Finish'), 'preds': ('Predecesoras', 'Predecessors'),
    'level': ('Nivel de esquema', 'Outline Level'),
}
#: Las que exporta Project y el lector no exige.
OPTIONAL_COLUMNS = {'notes': ('Notas', 'Notes'), 'mode': ('Modo de tarea', 'Task Mode')}
#: Columnas propias del .xml, por su nombre: Project deja moverlas de campo.
PARTIDA_COLUMN, QTY_COLUMN, KEY_COLUMN = 'Partida del catálogo', 'Metrado', 'Clave Odoo'
#: Cabecera de un archivo binario de Office y marca de los de Project (.mpp).
OLE_HEAD, MPP_MARK = b'\xd0\xcf\x11\xe0', 'MSProject'.encode('utf-16-le')
LINK_LETTERS = {FS: 'FC', SS: 'CC', FF: 'FF', SF: 'CF'}
LINK_CODES = {'FC': FS, 'CC': SS, 'FF': FF, 'CF': SF, 'FS': FS, 'SS': SS, 'SF': SF}
MONTHS = {name: number for names in (
    ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre',
     'octubre', 'noviembre', 'diciembre'),
    ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september',
     'october', 'november', 'december')) for number, name in enumerate(names, start=1)}
MONTHS['setiembre'] = 9
DAY_UNITS = {'', 'd', 'dia', 'dias', 'day', 'days', 'dy', 'dys'}
MAX_FILE_BYTES = 10 * 1024 * 1024
#: Tope del libro descomprimido y de filas: un archivo mayor no es un cronograma.
MAX_UNZIPPED_BYTES = 100 * 1024 * 1024
MAX_ROWS = 5000


def plain(value):
    """Texto sin tildes ni mayúsculas, para comparar."""
    text = unicodedata.normalize('NFKD', '' if value is None else str(value))
    return ''.join(c for c in text if not unicodedata.combining(c)).strip().lower()


def read_date(value, month_first=False):
    """Fecha de una celda, sin la hora: fecha, «13 julio 2026 08:00», «lun
    13/07/26» o «July 13, 2026 8:00 AM». False si no es una fecha."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = plain(value).replace(',', ' ').replace(' de ', ' ')
    try:
        match = re.search(r'\b(\d{4})-(\d{1,2})-(\d{1,2})', text)
        if match:
            return date(*map(int, match.groups()))
        match = re.search(r'\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})\b', text)
        if match:
            first, second, year = map(int, match.groups())
            day, month = (second, first) if month_first else (first, second)
            return date(year + 2000 if year < 100 else year, month, day)
        words = re.findall(r'[a-z]+|\d+', text)
        for position, word in enumerate(words):
            month = next((number for name, number in MONTHS.items()
                          if len(word) >= 3 and name.startswith(word)), None)
            if not month:
                continue
            around = words[position - 1:position] + words[position + 1:position + 3]
            numbers = [int(item) for item in around if item.isdigit()]
            if len(numbers) >= 2:
                year = numbers[1]
                return date(year + 2000 if year < 100 else year, month, numbers[0])
    except ValueError:
        return False
    return False


class ConstructionScheduleFile(models.AbstractModel):
    _name = 'construction.schedule.file'
    _description = 'Lectura del cronograma de MS Project'

    # ------------------------------------------------------------------
    # Libro -> filas
    # ------------------------------------------------------------------
    @api.model
    def _read_book(self, content):
        """Lee el archivo (base64).

        :return: ``{'rows': […], 'root': N° o False, 'skipped_rows',
            'skipped_links', 'errors': [{'row', 'message'}]}``. Cada fila:
            ``number, name, level, parent, days, start, end, preds (texto),
            links [[N°, tipo, desfase]], summary``, y si los trae el archivo
            ``notes, manual`` y, solo en el .xml, ``uid, milestone,
            constraint, constraint_date, partida, qty, key``. Solo textos y
            números: la cotización la guarda como JSON."""
        data = self._file_bytes(content)
        if project_xml.is_xml(data):
            return self._read_xml(data)
        return self._read_lines(*self._read_table(content))

    @api.model
    def _read_lines(self, table, english=False):
        """Las filas de la tabla, ``[{dato de COLUMNS: valor}]``, como las devuelve
        ``_read_book``. También las lee así el libro de APU, que trae el
        cronograma en una de sus hojas (paquete 32 de CREVAL, CR-234)."""
        result = self._empty_result()
        errors = result['errors']
        rows, skipped, seen = [], set(), set()
        for line in table:
            number = self._number(line['number'])
            if number is None:
                if any(plain(value) for value in line.values()):
                    errors.append({'row': 0, 'message': self.env._(
                        'La fila «%s» no tiene Id.', line['name'] or '')})
                continue
            if number in seen:
                errors.append({'row': number, 'message': self.env._(
                    'El Id %s está repetido.', number)})
                continue
            seen.add(number)
            if plain(line['active']) in ('no', 'false', 'falso', '0'):
                skipped.add(number)
                continue
            row = {'number': number, 'name': str(line['name'] or '').strip(),
                   'preds': str(self._clean(line['preds'])).strip()}
            if line.get('notes'):
                row['notes'] = str(line['notes']).strip()
            if plain(line.get('mode')).startswith('manual'):
                row['manual'] = True
            if not row['name']:
                errors.append({'row': number, 'message': self.env._('La fila no tiene nombre.')})
            row['level'] = self._number(line['level']) or 0
            if row['level'] < 1:
                errors.append({'row': number, 'message': self.env._(
                    'El nivel de esquema «%s» no es válido.', line['level'] or '')})
            row['days'] = self._days(line['duration'], number, errors)
            for key, label in (('start', COLUMNS['start'][0]), ('end', COLUMNS['end'][0])):
                day = read_date(line[key], month_first=english)
                if not day:
                    errors.append({'row': number, 'message': self.env._(
                        '%(column)s: «%(value)s» no es una fecha.', column=label,
                        value=line[key] or '')})
                row[key] = day.isoformat() if day else False
            if row['start'] and row['end'] and row['end'] < row['start']:
                errors.append({'row': number, 'message': self.env._(
                    'El fin es anterior al comienzo.')})
            row['links'] = self._links(row['preds'], number, errors)
            rows.append(row)
        return self._finish(rows, skipped, result)

    @api.model
    def _empty_result(self):
        return {'rows': [], 'root': False, 'skipped_rows': 0, 'skipped_links': 0, 'errors': []}

    @api.model
    def _file_bytes(self, content):
        data = base64.b64decode(content or b'')
        if len(data) > MAX_FILE_BYTES:
            raise UserError(self.env._('El archivo pesa más de 10 MB.'))
        if data.startswith(OLE_HEAD) and MPP_MARK in data:
            raise UserError(self.env._(
                'Guarde el archivo en Project como XML y vuelva a cargarlo.'))
        return data

    @api.model
    def _finish(self, rows, skipped, result):
        """El árbol, los vínculos y los errores que miran todo el archivo."""
        errors = result['errors']
        self._hierarchy(rows)
        self._check_links(rows, skipped, result)
        result['rows'] = rows
        result['skipped_rows'] = len(skipped)
        result['root'] = self._root(rows)
        if not rows and not errors:
            errors.append({'row': 0, 'message': self.env._(
                'El archivo no tiene filas activas.') if result.get('format') == 'xml'
                else self.env._('La pestaña «%s» no tiene filas activas.', SHEET)})
        if not errors:
            circle = self._circle(rows)
            if circle:
                errors.append({'row': circle[0], 'message': self.env._(
                    'Las predecesoras forman un círculo entre las filas %s.',
                    ', '.join(map(str, circle)))})
        errors.sort(key=lambda error: error['row'])
        return result

    @api.model
    def _read_table(self, content):
        from openpyxl import load_workbook
        data = self._file_bytes(content)
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if sum(item.file_size for item in archive.infolist()) > MAX_UNZIPPED_BYTES:
                    raise UserError(self.env._('El archivo es demasiado grande.'))
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except UserError:
            raise
        except Exception as error:
            raise UserError(self.env._(
                'El archivo no es un Excel (.xlsx) de Project.')) from error
        try:
            title = next((name for name in book.sheetnames
                          if plain(name).replace(' ', '_') in SHEET_NAMES), None)
            if not title:
                other = self._other_book_message(book.sheetnames)
                if other:
                    raise UserError(other)
                raise UserError(self.env._(
                    'El archivo no tiene la pestaña «%s». Expórtelo desde Project con la '
                    'plantilla de tareas.', SHEET))
            lines = book[title].iter_rows(values_only=True, max_row=MAX_ROWS + 1)
            header = {}
            for position, value in enumerate(next(lines, None) or ()):
                header.setdefault(plain(value), position)
            positions, english = {}, False
            for key, (spanish, other) in COLUMNS.items():
                position = header.get(plain(spanish), header.get(plain(other)))
                if position is not None:
                    positions[key] = position
            for key, (spanish, other) in OPTIONAL_COLUMNS.items():
                position = header.get(plain(spanish), header.get(plain(other)))
                if position is not None:
                    positions[key] = position
            missing = [spanish for key, (spanish, _other) in COLUMNS.items()
                       if key not in positions]
            if missing:
                raise UserError(self.env._(
                    'A la pestaña «%(sheet)s» le falta la columna %(columns)s.', sheet=SHEET,
                    columns=', '.join('«%s»' % name for name in missing)))
            english = 'predecessors' in header
            return [{key: self._clean(line[position]) if position < len(line) else ''
                     for key, position in positions.items()} for line in lines], english
        finally:
            book.close()

    @api.model
    def _other_book_message(self, names):
        """Gancho: dónde se carga el Excel que no es de Project."""
        return False

    @api.model
    def _clean(self, value):
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return '' if value is None else value

    @api.model
    def _number(self, value):
        text = str(value).strip()
        return int(text) if re.fullmatch(r'\d+', text) else None

    @api.model
    def _days(self, value, number, errors):
        """Duración en días enteros; una estimada («3 días?») se lee igual."""
        text = plain(value).rstrip('?').strip()
        match = re.fullmatch(r'(\d+)(?:[.,]0+)?\s*([a-z]*)', text)
        if match and match[2] in DAY_UNITS:
            return int(match[1])
        errors.append({'row': number, 'message': self.env._(
            'Duración «%s»: solo se admiten días enteros.', value or '')})
        return 0

    @api.model
    def _links(self, text, number, errors):
        links = []
        for part in filter(None, (item.strip() for item in re.split('[;,]', text))):
            match = re.fullmatch(
                r'(\d+)\s*(FC|CC|FF|CF|FS|SS|SF)?\s*(?:([+-])\s*(\d+(?:\.\d+)?)\s*(\S*))?',
                part, flags=re.IGNORECASE)
            if not match:
                errors.append({'row': number, 'message': self.env._(
                    'Predecesora «%s»: no se entiende.', part)})
                continue
            source, kind, sign, lag, unit = match.groups()
            if sign and (plain(unit) not in DAY_UNITS or float(lag) != int(float(lag))):
                errors.append({'row': number, 'message': self.env._(
                    'Desfase no admitido: «%s». Solo se admiten días enteros.', part)})
                continue
            days = int(float(lag)) * (-1 if sign == '-' else 1) if sign else 0
            if int(source) in [link[0] for link in links]:
                errors.append({'row': number, 'message': self.env._(
                    'La predecesora %s está dos veces.', source)})
                continue
            links.append([int(source), LINK_CODES[(kind or 'FC').upper()], days])
        return links

    @api.model
    def _hierarchy(self, rows):
        """Padre de cada fila por su nivel de esquema."""
        stack = []
        for row in rows:
            while stack and stack[-1]['level'] >= row['level']:
                stack.pop()
            row['parent'] = stack[-1]['number'] if stack else False
            row['summary'] = False
            if stack:
                stack[-1]['summary'] = True
            stack.append(row)

    @api.model
    def _root(self, rows):
        """El resumen del proyecto: la primera fila, si cubre todo el plazo y es
        la única de arriba o no tiene filas debajo."""
        if not rows:
            return False
        first = rows[0]
        dated = [row for row in rows if row['start'] and row['end']]
        covers = dated and first['start'] and first['end'] and \
            first['start'] <= min(row['start'] for row in dated) and \
            first['end'] >= max(row['end'] for row in dated)
        tops = [row for row in rows if not row['parent']]
        return first['number'] if covers and len(rows) > 1 and (
            len(tops) == 1 or not first['summary']) else False

    @api.model
    def _check_links(self, rows, skipped, result):
        known = {row['number'] for row in rows}
        for row in rows:
            kept = []
            for link in row['links']:
                if link[0] in skipped:
                    result['skipped_links'] += 1
                elif link[0] not in known:
                    result['errors'].append({'row': row['number'], 'message': self.env._(
                        'La predecesora %s no está en el archivo.', link[0])})
                else:
                    kept.append(link)
            row['links'] = kept

    @api.model
    def _network(self, rows, calendar):
        nodes = [Node(row['number'], date.fromisoformat(row['start']),
                      date.fromisoformat(row['end']), row['days'], calendar, row['parent'])
                 for row in rows]
        return Network(nodes, [(source, row['number'], kind, lag)
                               for row in rows for source, kind, lag in row['links']])

    @api.model
    def _circle(self, rows):
        """N° de las filas de un círculo de predecesoras (contando que un
        título espera a sus tareas y las tareas, a las predecesoras de su
        título)."""
        network = self._network(rows, WorkDays(lambda day: True))
        if network.order() is not None:
            return []
        # Solo las que quedan al ir quitando las que ya no esperan a nadie y
        # las que nadie espera.
        needs = {node.id: set(node.children) if node.is_summary else {
            source for source, _kind, _lag in network.inherited_preds(node)}
            for node in network.nodes.values()}
        while True:
            used = set().union(*needs.values()) if needs else set()
            loose = {key for key, sources in needs.items()
                     if not (sources & set(needs)) or key not in used}
            if not loose:
                return sorted(needs)
            for key in loose:
                needs.pop(key)

    # ------------------------------------------------------------------
    # Resumen y comprobación
    # ------------------------------------------------------------------
    @api.model
    def _summary(self, data):
        rows, root = data['rows'], data['root']
        plain_rows = [row for row in rows if row['number'] != root]
        kinds = {}
        for row in rows:
            texts = [item.strip() for item in re.split('[;,]', row['preds']) if item.strip()]
            for source, kind, lag in row['links']:
                item = kinds.setdefault((kind, bool(lag)), {'count': 0, 'example': ''})
                item['count'] += 1
                if not item['example']:
                    item['example'] = next(
                        (text for text in texts if re.match(r'%s(\D|$)' % source, text)), '')
        labels = {FS: self.env._('Fin a comienzo'), SS: self.env._('Comienzo a comienzo'),
                  FF: self.env._('Fin a fin'), SF: self.env._('Comienzo a fin')}
        table = []
        for kind in (FS, SS, FF, SF):
            for lagged in (False, True):
                item = kinds.get((kind, lagged))
                if item:
                    table.append(dict(item, label=self.env._('%s con desfase', labels[kind])
                                      if lagged else labels[kind]))
        absent = [labels[kind] for kind in (FS, SS, FF, SF)
                  if (kind, False) not in kinds and (kind, True) not in kinds]
        dated = [row for row in rows if row['start'] and row['end']]
        return {
            'rows': len(rows), 'root': 1 if root else 0,
            'root_name': next((row['name'] for row in rows if row['number'] == root),
                              self.env._('Cronograma de Project')),
            'titles': sum(row['summary'] for row in plain_rows),
            'activities': sum(not row['summary'] and row['days'] > 0 for row in plain_rows),
            'milestones': sum(not row['summary'] and not row['days'] for row in plain_rows),
            'with_preds': sum(bool(row['links']) for row in rows),
            'links': sum(len(row['links']) for row in rows),
            'start': min((row['start'] for row in dated), default=False),
            'end': max((row['end'] for row in dated), default=False),
            'types': table, 'absent': absent,
            'skipped_rows': data['skipped_rows'], 'skipped_links': data['skipped_links'],
        }

    @api.model
    def _check(self, data, calendar):
        """Cada actividad o hito frente a sus predecesoras, con las fechas del
        archivo y sin recalcular en cadena.

        :return: ``{'ok': n, 'later': n, 'review': [{'number', 'name',
            'text'}]}``."""
        network = self._network(data['rows'], calendar)
        names = {row['number']: row['name'] for row in data['rows']}
        result = {'ok': 0, 'later': 0, 'review': []}

        def short(day):
            return day.strftime('%d/%m')
        for number, node in network.nodes.items():
            if number == data['root'] or node.children:
                continue
            days = 0 if node.days == 0 else calendar.count(node.start, node.end)
            required = [node.required_start(kind, lag, network.nodes[source])
                        for source, kind, lag in node.preds]
            text = ''
            if days != node.days:
                text = self.env._('Días: Project %(project)s, Odoo %(odoo)s',
                                  project=node.days, odoo=days)
            elif not calendar.is_work_day(node.start):
                text = self.env._('Empieza el %s, un día no laborable', short(node.start))
            elif required and max(required) > node.start:
                text = self.env._('Inicio: Project %(project)s, Odoo %(odoo)s',
                                  project=short(node.start), odoo=short(max(required)))
            if text:
                result['review'].append({'number': number, 'name': names[number], 'text': text})
            elif required and max(required) < node.start:
                result['later'] += 1
            else:
                result['ok'] += 1
        return result
