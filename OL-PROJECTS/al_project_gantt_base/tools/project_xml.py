# -*- coding: utf-8 -*-
"""El XML de Microsoft Project (``http://schemas.microsoft.com/project``), sin
Odoo: escribe un proyecto y lee uno guardado desde Project.

Los dos sentidos usan los mismos datos: filas con su nivel, días hábiles,
fechas, predecesoras (tipo y desfase en días), modo, restricción, notas y
columnas propias. Lo que este módulo no traduce (recursos, costos, avance…)
solo se cuenta, para decirlo."""
import re
import uuid
from datetime import date, timedelta

from lxml import etree

from .schedule_engine import FF, FS, SF, SS

NAMESPACE = 'http://schemas.microsoft.com/project'
#: Tipos de vínculo del formato.
LINK_TYPES = {0: FF, 1: FS, 2: SF, 3: SS}
LINK_NUMBERS = {kind: number for number, kind in LINK_TYPES.items()}
#: Restricción «Lo antes posible»: es no tener restricción.
AS_SOON_AS_POSSIBLE = 0
#: Restricciones que miran el fin de la tarea.
FINISH_CONSTRAINTS = (3, 6, 7)
#: Números de las columnas propias que usa la suite.
TEXT_FIELDS = {number: 188743731 + (number - 1) * 3 for number in range(1, 6)}
NUMBER_FIELDS = {number: 188743767 + number - 1 for number in range(1, 6)}
#: Unidades de tiempo corrido: no son días hábiles.
ELAPSED_FORMATS = (4, 6, 8, 10, 12, 20, 36, 38, 40, 42, 44, 52)
PERCENT_FORMATS = (19, 20, 51, 52)
DAY_FORMAT = '7'
MINUTES_PER_DAY = 480
#: Domingo es 1 en el archivo y 6 en Python.
DAY_TYPES = {number: (number + 5) % 7 for number in range(1, 8)}
#: Espacio de los identificadores que se calculan de un texto.
GUID_SPACE = uuid.UUID('5f0c2b7e-6a0e-5b8b-9a55-1d2f7f0c30a4')


class ProjectXmlError(ValueError):
    """El archivo no es un XML de Project; ``code``: xml | entities | format."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def guid(*parts):
    """Identificador estable del mismo dato, como lo escribe Project."""
    return str(uuid.uuid5(GUID_SPACE, '|'.join(map(str, parts)))).upper()


# ----------------------------------------------------------------------
# Escribir
# ----------------------------------------------------------------------
def _add(parent, tag, value=None):
    node = etree.SubElement(parent, '{%s}%s' % (NAMESPACE, tag))
    if value is not None:
        text = str(int(value)) if isinstance(value, bool) else str(value)
        # Caracteres que el formato no admite.
        node.text = re.sub('[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]', '', text)
    return node


def _moment(day, end=False):
    return '%sT%s' % (day.isoformat(), '17:00:00' if end else '08:00:00')


def _write_table(parent, field):
    table = _add(parent, 'OutlineCode')
    _add(table, 'Guid', field['guid'])
    _add(table, 'FieldID', field['id'])
    values = _add(table, 'Values')
    for number, choice in enumerate(field['choices'], start=1):
        value = _add(values, 'Value')
        _add(value, 'ValueID', number)
        _add(value, 'FieldGUID', choice['guid'])
        _add(value, 'Type', 21)
        _add(value, 'IsCollapsed', 0)
        _add(value, 'Value', choice['value'])
        _add(value, 'Description', choice.get('description') or '')
    for tag, value in (('Enterprise', 0), ('ResourceSubstitutionEnabled', 0), ('LeafOnly', 0),
                       ('AllLevelsRequired', 0), ('OnlyTableValuesAllowed', 1),
                       ('ShowIndent', 0)):
        _add(table, tag, value)
    mask = _add(_add(table, 'Masks'), 'Mask')
    for tag, value in (('Level', 1), ('Type', 3), ('Length', 0), ('Separator', '.')):
        _add(mask, tag, value)


def _write_hours(parent):
    times = _add(parent, 'WorkingTimes')
    for start, end in (('08:00:00', '12:00:00'), ('13:00:00', '17:00:00')):
        time = _add(times, 'WorkingTime')
        _add(time, 'FromTime', start)
        _add(time, 'ToTime', end)


def _write_calendar(root, calendar):
    node = _add(_add(root, 'Calendars'), 'Calendar')
    for tag, value in (('UID', 1), ('Name', calendar.get('name') or 'Calendario'),
                       ('IsBaseCalendar', 1), ('BaseCalendarUID', -1)):
        _add(node, tag, value)
    days = _add(node, 'WeekDays')
    for day_type, weekday in DAY_TYPES.items():
        day = _add(days, 'WeekDay')
        works = weekday in calendar['weekdays']
        _add(day, 'DayType', day_type)
        _add(day, 'DayWorking', works)
        if works:
            _write_hours(day)
    if calendar.get('days_off'):
        exceptions = _add(node, 'Exceptions')
        for off, reason in calendar['days_off']:
            item = _add(exceptions, 'Exception')
            _add(item, 'EnteredByOccurrences', 0)
            period = _add(item, 'TimePeriod')
            _add(period, 'FromDate', '%sT00:00:00' % off.isoformat())
            _add(period, 'ToDate', '%sT23:59:00' % off.isoformat())
            _add(item, 'Occurrences', 1)
            _add(item, 'Name', reason or '')
            _add(item, 'Type', 1)
            _add(item, 'DayWorking', 0)


def _write_task(tasks, row, outline, uids, fields):
    task = _add(tasks, 'Task')
    summary, milestone = bool(row.get('summary')), not row.get('summary') and not row['days']
    # Un hito va al cierre de su día: lo que le sigue empieza al día siguiente.
    begin, end = _moment(row['start'], milestone), _moment(row['end'], True)
    duration = 'PT%sH0M0S' % (row['days'] * MINUTES_PER_DAY // 60)
    for tag, value in (
            ('UID', row['uid']), ('ID', row['number']), ('Name', row['name']), ('Active', 1),
            ('Manual', bool(row.get('manual'))), ('Type', 1), ('IsNull', 0), ('WBS', outline),
            ('OutlineNumber', outline), ('OutlineLevel', row['level']),
            ('Start', begin), ('Finish', end), ('Duration', duration)):
        _add(task, tag, value)
    if row.get('manual'):
        _add(task, 'ManualStart', begin)
        _add(task, 'ManualFinish', end)
        _add(task, 'ManualDuration', duration)
    for tag, value in (('DurationFormat', DAY_FORMAT), ('Milestone', milestone),
                       ('Summary', summary)):
        _add(task, tag, value)
    if row.get('complete') is not None:
        _add(task, 'PercentComplete', int(row['complete']))
    constraint = row.get('constraint') or AS_SOON_AS_POSSIBLE
    if constraint:
        _add(task, 'ConstraintType', constraint)
    _add(task, 'CalendarUID', -1)
    if constraint and row.get('constraint_date'):
        _add(task, 'ConstraintDate',
             _moment(row['constraint_date'], milestone or constraint in FINISH_CONSTRAINTS))
    if row.get('notes'):
        _add(task, 'Notes', row['notes'])
    for source, kind, lag in row.get('links') or []:
        link = _add(task, 'PredecessorLink')
        for tag, value in (
                ('PredecessorUID', uids[source]), ('Type', LINK_NUMBERS[kind]),
                ('CrossProject', 0), ('LinkLag', lag * MINUTES_PER_DAY * 10),
                ('LagFormat', DAY_FORMAT)):
            _add(link, tag, value)
    for key, value in (row.get('fields') or {}).items():
        if value in (None, False, ''):
            continue
        attribute = _add(task, 'ExtendedAttribute')
        _add(attribute, 'FieldID', fields[key]['id'])
        _add(attribute, 'Value', value)
    base = row.get('baseline')
    if base:
        node = _add(task, 'Baseline')
        for tag, value in (('Number', 0), ('Start', _moment(base['start'], milestone)),
                           ('Finish', _moment(base['end'], True))):
            _add(node, tag, value)


def write_project(name, rows, calendar, fields=(), title='', category=''):
    """El archivo, en bytes.

    :param rows: filas en orden, con ``number, uid, name, level, days, start,
        end`` y, si los hay, ``summary, manual, constraint, constraint_date,
        notes, links [(N°, tipo, desfase)], fields {clave: valor}, complete,
        baseline {start, end}``.
    :param calendar: ``{'name', 'weekdays': {0..6}, 'days_off': [(fecha,
        motivo)]}``.
    :param fields: columnas propias: ``{'key', 'id', 'name' (Text1), 'alias',
        'choices': [{'value', 'description', 'guid'}]}``; con ``choices``, la
        celda solo admite uno de esos textos.
    :param category: «Categoría» de las propiedades del proyecto; Project la
        conserva al guardar.
    """
    root = etree.Element('{%s}Project' % NAMESPACE, nsmap={None: NAMESPACE})
    today = date.today()
    start = min((row['start'] for row in rows), default=today)
    end = max((row['end'] for row in rows), default=today)
    for tag, value in (
            ('SaveVersion', 14), ('Name', name), ('Title', title or name),
            *([('Category', category)] if category else []),
            ('ScheduleFromStart', 1), ('StartDate', _moment(start)),
            ('FinishDate', _moment(end, True)), ('CalendarUID', 1),
            ('DefaultStartTime', '08:00:00'), ('DefaultFinishTime', '17:00:00'),
            ('MinutesPerDay', MINUTES_PER_DAY),
            ('MinutesPerWeek', MINUTES_PER_DAY * (len(calendar['weekdays']) or 5)),
            ('DaysPerMonth', 20), ('DurationFormat', DAY_FORMAT),
            ('CurrentDate', _moment(today)), ('NewTasksAreManual', 0)):
        _add(root, tag, value)
    fields = [dict(field, guid=guid('table', field['id'])) for field in fields]
    tables = [field for field in fields if field.get('choices')]
    if tables:
        codes = _add(root, 'OutlineCodes')
        for field in tables:
            _write_table(codes, field)
    if fields:
        attributes = _add(root, 'ExtendedAttributes')
        for field in fields:
            node = _add(attributes, 'ExtendedAttribute')
            _add(node, 'FieldID', field['id'])
            _add(node, 'FieldName', field['name'])
            _add(node, 'Alias', field['alias'])
            if field.get('choices'):
                # La lista de la columna es la tabla de arriba.
                _add(node, 'Ltuid', field['guid'])
    _write_calendar(root, calendar)
    tasks = _add(root, 'Tasks')
    by_key = {field['key']: field for field in fields}
    uids = {row['number']: row['uid'] for row in rows}
    counters = []
    for row in rows:
        counters = counters[:row['level']] + [0] * (row['level'] - len(counters))
        counters[-1] += 1
        _write_task(tasks, row, '.'.join(map(str, counters)), uids, by_key)
    return etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True)


# ----------------------------------------------------------------------
# Leer
# ----------------------------------------------------------------------
def is_xml(data):
    """¿El archivo es un XML (con o sin marca de orden de bytes)?"""
    head = data[:200]
    for mark in (b'\xef\xbb\xbf', b'\xff\xfe', b'\xfe\xff'):
        head = head.removeprefix(mark)
    return head.replace(b'\x00', b'').lstrip()[:1] == b'<'


class _Node:
    """Lectura de un elemento sin repetir el espacio de nombres."""
    __slots__ = ('node',)

    def __init__(self, node):
        self.node = node

    def text(self, tag, default=''):
        return (self.node.findtext('{%s}%s' % (NAMESPACE, tag)) or default).strip()

    def number(self, tag, default=0):
        try:
            return int(float(self.text(tag) or default))
        except (ValueError, OverflowError):
            return default

    def amount(self, tag):
        try:
            return float(self.text(tag) or 0)
        except ValueError:
            return 0.0

    def all(self, path):
        steps = '/'.join('{%s}%s' % (NAMESPACE, step) for step in path.split('/'))
        return [_Node(node) for node in self.node.iterfind(steps)]


def _minutes(text):
    """Minutos de ``PT8H0M0S``; ``None`` si no se entiende."""
    match = re.fullmatch(
        r'P(?:(\d+)D)?(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?',
        text or '')
    if not match or text in ('P', 'PT'):
        return None
    days, hours, minutes, seconds = (float(part or 0) for part in match.groups())
    return days * 1440 + hours * 60 + minutes + seconds / 60


def _day(text):
    try:
        return date.fromisoformat((text or '')[:10])
    except ValueError:
        return None


def _read_calendar(root):
    """Días de la semana que se trabajan y excepciones del calendario del
    proyecto; ``None`` si el archivo no lo trae."""
    wanted = root.text('CalendarUID')
    calendars = {node.text('UID'): node for node in root.all('Calendars/Calendar')}
    calendar = calendars.get(wanted) or next(iter(calendars.values()), None)
    if calendar is None:
        return None
    weekdays, off, worked = set(), set(), set()
    days = calendar.all('WeekDays/WeekDay')
    if not days:
        # Sin detalle, el calendario estándar de Project.
        weekdays = {0, 1, 2, 3, 4}

    def add_period(node, works):
        for period in node.all('TimePeriod'):
            first, last = _day(period.text('FromDate')), _day(period.text('ToDate'))
            if first and last and first <= last and (last - first).days <= 366:
                span = {first + timedelta(days=offset) for offset in range((last - first).days + 1)}
                (worked if works else off).update(span)
    for day in days:
        works = day.text('DayWorking') == '1'
        day_type = day.number('DayType')
        if day_type in DAY_TYPES:
            if works:
                weekdays.add(DAY_TYPES[day_type])
        else:
            add_period(day, works)
    for item in calendar.all('Exceptions/Exception'):
        # Las que se repiten cada semana, mes o año no se expanden.
        if item.number('Type', 1) == 1:
            add_period(item, item.text('DayWorking') == '1')
    return {'weekdays': weekdays, 'off': off, 'worked': worked}


def _read_columns(root):
    """Columnas propias por su nombre: ``{nombre: {'id', 'values'}}``, con la
    lista de la que las tiene."""
    tables = {}
    for table in root.all('OutlineCodes/OutlineCode'):
        choices = [{'id': value.text('ValueID'), 'guid': value.text('FieldGUID').upper(),
                    'value': value.text('Value'), 'description': value.text('Description')}
                   for value in table.all('Values/Value')]
        tables[table.text('Guid').upper()] = tables[table.text('FieldID')] = choices
    columns = {}
    for node in root.all('ExtendedAttributes/ExtendedAttribute'):
        field, link = node.text('FieldID'), node.text('Ltuid').upper()
        columns[node.text('Alias') or node.text('FieldName')] = {
            'id': field, 'choices': tables.get(link) or tables.get(field) or []}
    return columns


def _read_task(node, columns, minutes_day, calendar_uid):
    links = []
    for link in node.all('PredecessorLink'):
        lag, lag_format = link.amount('LinkLag'), link.number('LagFormat', 7)
        links.append({
            'uid': link.text('PredecessorUID'), 'type': LINK_TYPES.get(link.number('Type', 1), FS),
            'lag': lag / 10 / minutes_day, 'cross': link.text('CrossProject') == '1',
            'days': not lag or lag_format not in ELAPSED_FORMATS + PERCENT_FORMATS})
    values = {}
    for attribute in node.all('ExtendedAttribute'):
        field = attribute.text('FieldID')
        name = next((name for name, column in columns.items() if column['id'] == field), None)
        if name is None:
            continue
        ref = (attribute.text('ValueGUID').upper(), attribute.text('ValueID'))
        text = attribute.text('Value')
        choice = next((choice for choice in columns[name]['choices']
                       if (ref[0] and choice['guid'] == ref[0])
                       or (ref[1] and choice['id'] == ref[1])
                       or (text and choice['value'] == text)), None)
        values[name] = {'value': choice['value'] if choice else text,
                        'description': choice['description'] if choice else '',
                        'guid': choice['guid'] if choice else ''}
    minutes = _minutes(node.text('Duration'))
    calendar = node.text('CalendarUID') or '-1'
    return {
        'uid': node.text('UID'), 'number': node.text('ID'), 'name': node.text('Name'),
        'active': node.text('Active') != '0', 'manual': node.text('Manual') == '1',
        'level': node.number('OutlineLevel'), 'start': _day(node.text('Start')),
        'end': _day(node.text('Finish')),
        'days': None if minutes is None else minutes / minutes_day,
        'elapsed': bool(minutes) and node.number('DurationFormat', 7) in ELAPSED_FORMATS,
        'milestone': node.text('Milestone') == '1', 'summary': node.text('Summary') == '1',
        'constraint': node.number('ConstraintType'),
        'constraint_date': _day(node.text('ConstraintDate')), 'notes': node.text('Notes'),
        'links': links, 'fields': values,
        # Lo que nadie más guarda: se cuenta para decirlo.
        'extra': {key for key, found in (
            ('cost', node.amount('Cost') or node.amount('FixedCost')),
            ('work', _minutes(node.text('Work'))), ('complete', node.number('PercentComplete')),
            ('baseline', node.all('Baseline')), ('deadline', node.text('Deadline')),
            ('calendar', calendar not in ('-1', calendar_uid))) if found},
    }


def read_project(data):
    """Un XML guardado desde Project.

    :return: ``{'name', 'title', 'category', 'columns', 'calendar', 'tasks'}``. La duración
        y los desfases, en días de las horas del archivo, con su fracción.
    :raises ProjectXmlError: si no es un XML de Project o declara entidades.
    """
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False,
                             dtd_validation=False, huge_tree=False, remove_comments=True)
    try:
        document = etree.fromstring(data, parser)
    except (etree.XMLSyntaxError, ValueError) as error:
        raise ProjectXmlError('xml') from error
    if document.getroottree().docinfo.doctype:
        # Project no declara tipos ni entidades: quien lo hace trae otra cosa.
        raise ProjectXmlError('entities')
    if document.tag != '{%s}Project' % NAMESPACE:
        raise ProjectXmlError('format')
    root = _Node(document)
    minutes_day = root.amount('MinutesPerDay')
    minutes_day = minutes_day if minutes_day > 0 else MINUTES_PER_DAY
    columns = _read_columns(root)
    calendar_uid = root.text('CalendarUID')
    # -65535: la tarea sin recurso.
    assigned = {node.text('TaskUID') for node in root.all('Assignments/Assignment')
                if node.text('ResourceUID') not in ('', '-65535')}
    tasks = []
    for node in root.all('Tasks/Task'):
        # Filas en blanco y la fila 0, el resumen que Project calcula solo.
        if node.text('IsNull') == '1' or not node.number('OutlineLevel') \
                and node.text('ID') == '0':
            continue
        task = _read_task(node, columns, minutes_day, calendar_uid)
        if task['uid'] in assigned:
            task['extra'].add('resource')
        tasks.append(task)
    return {'name': root.text('Name'), 'title': root.text('Title'),
            'category': root.text('Category'), 'columns': columns,
            'calendar': _read_calendar(root), 'tasks': tasks}
