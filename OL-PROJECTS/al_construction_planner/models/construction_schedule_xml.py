# -*- coding: utf-8 -*-
"""El XML de MS Project (paquete 30 de CREVAL, CR-224): su lectura, la partida
del catálogo que eligió quien lo armó y la plantilla que se le entrega."""
import re
from datetime import date, timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

from odoo.addons.al_project_gantt_base.tools import project_xml
from odoo.addons.al_project_gantt_base.tools.project_xlsx import pred_text

from .construction_partida import normalize_name
from .construction_schedule_file import (
    KEY_COLUMN, MAX_ROWS, PARTIDA_COLUMN, QTY_COLUMN, plain)

#: La unidad al final de un nombre.
PARENTHESIS = re.compile(r'\s*\([^()]*\)\s*$')
#: Lo que cubre el calendario de la plantilla, desde el inicio de la obra.
TEMPLATE_DAYS = 730
TEMPLATE_NAME = 'Plantilla_Project.xml'


def with_unit(name, uom):
    return '%s (%s)' % (name, uom.name) if uom else name


class ConstructionScheduleFile(models.AbstractModel):
    _inherit = 'construction.schedule.file'

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------
    @api.model
    def _read_xml(self, data):
        """Las filas del XML, como las del Excel (``_read_book``), con
        ``calendar`` y ``lost`` (lo que Odoo no guarda: ``{dato: filas}``)."""
        try:
            project = project_xml.read_project(data)
        except project_xml.ProjectXmlError as error:
            raise UserError({
                'entities': self.env._(
                    'El archivo XML declara entidades externas: no se lee. Guárdelo de nuevo '
                    'desde Project.'),
                'xml': self.env._('El archivo no es un XML válido o está incompleto.'),
            }.get(error.code) or self.env._(
                'El archivo XML no es de Microsoft Project. En Project: Archivo › Guardar como, '
                'tipo XML.')) from error
        if len(project['tasks']) > MAX_ROWS:
            raise UserError(self.env._('El archivo tiene más de %s filas.', MAX_ROWS))
        result = dict(self._empty_result(), format='xml', lost={},
                      category=project.get('category') or '')
        columns = {plain(name): name for name in project['columns']}
        errors, rows, skipped = result['errors'], [], set()
        numbers, seen = {}, set()
        for task in project['tasks']:
            number = self._number(task['number'])
            if number is None or number in seen:
                errors.append({'row': number or 0, 'message': self.env._(
                    'La fila «%s» no tiene Id.', task['name']) if number is None
                    else self.env._('El Id %s está repetido.', number)})
                continue
            seen.add(number)
            numbers[task['uid']] = number
        for task in project['tasks']:
            number = numbers.get(task['uid'])
            if number is None:
                continue
            if not task['active']:
                skipped.add(number)
                continue
            row = self._xml_row(task, number, numbers, errors)
            self._xml_columns(row, task, columns, errors)
            rows.append(row)
        self._finish(rows, skipped, result)
        lost, leaves = result['lost'], {row['number'] for row in rows if not row['summary']}
        for task in project['tasks']:
            if numbers.get(task['uid']) in leaves:
                # Los títulos solo suman lo de sus tareas.
                for key in task['extra']:
                    lost[key] = lost.get(key, 0) + 1
        calendar = project['calendar']
        result['calendar'] = calendar and {
            'weekdays': sorted(calendar['weekdays']),
            **{key: sorted(day.isoformat() for day in calendar[key]) for key in ('off', 'worked')}}
        return result

    @api.model
    def _xml_row(self, task, number, numbers, errors):
        def error(message):
            errors.append({'row': number, 'message': message})
        row = {'number': number, 'uid': task['uid'], 'name': task['name'],
               'level': task['level'], 'days': 0, 'milestone': task['milestone']}
        if not row['name']:
            error(self.env._('La fila no tiene nombre.'))
        if row['level'] < 1:
            error(self.env._('El nivel de esquema «%s» no es válido.', row['level']))
        days = task['days']
        if days is None or task['elapsed'] or abs(days - round(days)) > 0.001:
            error(self.env._(
                'Duración «%s»: solo se admiten días enteros.',
                '' if days is None else self.env._('%s días', round(days, 2))))
        else:
            row['days'] = round(days)
        for key, label in (('start', self.env._('Comienzo')), ('end', self.env._('Fin'))):
            row[key] = task[key].isoformat() if task[key] else False
            if not row[key]:
                error(self.env._('%(column)s: «%(value)s» no es una fecha.', column=label,
                                 value=''))
        if row['start'] and row['end'] and row['end'] < row['start']:
            error(self.env._('El fin es anterior al comienzo.'))
        for key in ('notes', 'manual', 'constraint'):
            if task[key]:
                row[key] = task[key]
        if row.get('constraint') and task['constraint_date']:
            row['constraint_date'] = task['constraint_date'].isoformat()
        links, texts = [], []
        for link in task['links']:
            source = numbers.get(link['uid'])
            if link['cross'] or source is None:
                error(self.env._('La predecesora %s no está en el archivo.', link['uid']))
                continue
            lag = round(link['lag'])
            text = self._pred_text(source, link['type'], lag)
            if not link['days'] or abs(link['lag'] - lag) > 0.001:
                error(self.env._(
                    'Desfase no admitido en la predecesora %s. Solo se admiten días enteros.',
                    source))
                continue
            if source in [known[0] for known in links]:
                error(self.env._('La predecesora %s está dos veces.', source))
                continue
            links.append([source, link['type'], lag])
            texts.append(text)
        return dict(row, links=links, preds=';'.join(texts))

    @api.model
    def _pred_text(self, source, kind, lag):
        """La predecesora como la escribe Project: «23CC+1 día»."""
        return pred_text(source, kind, lag)

    @api.model
    def _xml_columns(self, row, task, columns, errors):
        def value(name):
            return task['fields'].get(columns.get(plain(name)), {})
        partida = value(PARTIDA_COLUMN)
        if partida.get('value'):
            row['partida'] = {
                'text': partida['value'], 'guid': partida['guid'],
                # «ARQ-0017 · ARQ › Pisos»: el código abre la descripción.
                'code': partida['description'].split(' · ')[0].strip()}
        key = value(KEY_COLUMN).get('value')
        if key:
            row['key'] = key
        if plain(KEY_COLUMN) in columns:
            # Vuelve de una descarga para planificar (CR-225).
            row.update(uom=value('Und').get('value') or '', item=value('Ítem').get('value') or '')
        qty = value(QTY_COLUMN).get('value')
        if qty:
            try:
                row['qty'] = float(qty.replace(',', '.'))
            except ValueError:
                errors.append({'row': row['number'], 'message': self.env._(
                    'Metrado «%s»: no es un número.', qty)})
            else:
                if row['qty'] < 0:
                    errors.append({'row': row['number'], 'message': self.env._(
                        'El metrado no puede ser negativo.')})
                elif not row['qty']:
                    # Project escribe 0 en la columna vacía.
                    row.pop('qty')

    @api.model
    def _lost_text(self, data):
        """«El archivo trae recursos en 12 filas. Odoo no los guarda.»"""
        labels = {
            'resource': self.env._('recursos'), 'cost': self.env._('costos'),
            'work': self.env._('trabajo'), 'complete': self.env._('% completado'),
            'baseline': self.env._('líneas base'), 'deadline': self.env._('fecha límite'),
            'calendar': self.env._('calendario propio')}
        lost = data.get('lost') or {}
        parts = [self.env._('%(what)s en 1 fila', what=label) if lost[key] == 1 else self.env._(
            '%(what)s en %(count)s filas', what=label, count=lost[key])
            for key, label in labels.items() if lost.get(key)]
        return self.env._('El archivo trae %s. Odoo no los guarda.', ', '.join(parts)) \
            if parts else ''

    @api.model
    def _calendar_notes(self, data, target, start, end):
        """En qué no coinciden los días hábiles del archivo con los de la obra."""
        given = data.get('calendar')
        if not given:
            return []
        calendar = target._construction_work_days()
        weekdays = target._construction_site_weekdays()
        names = [self.env._('lunes'), self.env._('martes'), self.env._('miércoles'),
                 self.env._('jueves'), self.env._('viernes'), self.env._('sábado'),
                 self.env._('domingo')]
        notes = []
        for days, text in (
                (sorted(set(given['weekdays']) - weekdays),
                 self.env._('En Project se trabaja y en la obra no: %s.')),
                (sorted(weekdays - set(given['weekdays'])),
                 self.env._('En la obra se trabaja y en Project no: %s.'))):
            if days:
                notes.append(text % ', '.join(names[day] for day in days))
        found, day = {True: [], False: []}, start
        while day <= end:
            text = day.isoformat()
            usual = day.weekday() in given['weekdays']
            works = (usual and text not in given['off']) or text in given['worked']
            if usual == (day.weekday() in weekdays) and works != calendar.is_work_day(day):
                found[works].append(day.strftime('%d/%m'))
            day += timedelta(days=1)
        if found[True]:
            notes.append(self.env._(
                'No laborables en la obra y laborables en Project: %s.', ', '.join(found[True])))
        if found[False]:
            notes.append(self.env._(
                'No laborables en Project y laborables en la obra: %s.', ', '.join(found[False])))
        return notes

    # ------------------------------------------------------------------
    # La partida elegida en Project
    # ------------------------------------------------------------------
    @api.model
    def _resolve_partidas(self, data, company):
        """La partida vigente de cada fila que eligió una. La lista de Project
        es una copia: una renombrada, unida o archivada después se reconoce y se
        dice. Escribe ``partida_id`` en la fila.

        :return: avisos
        """
        chosen = [row for row in data['rows'] if row.get('partida')]
        if not chosen:
            return []
        Partida = self.env['construction.partida']
        partidas = Partida.with_context(active_test=False).search(
            [('company_id', '=', company.id)])
        by_guid = {partida._construction_project_guid(): partida for partida in partidas}
        by_code = {partida.code: partida for partida in partidas if partida.code}
        labels = partidas.filtered(
            lambda p: p.state == 'approved')._construction_project_labels()
        by_text = {normalize_name(label): Partida.browse(key) for key, label in labels.items()}
        for partida in Partida.browse(labels):
            # Los archivos de antes repetían la unidad de las variantes.
            by_text.setdefault(normalize_name(with_unit(partida.name, partida.uom_id)), partida)
        notes = {}
        for row in chosen:
            text = row['partida']['text']
            partida = by_guid.get(row['partida']['guid']) or by_code.get(row['partida']['code']) \
                or by_text.get(normalize_name(text)) or Partida
            current, steps = partida, 0
            while current.merged_into_id and steps < 20:
                current, steps = current.merged_into_id, steps + 1
            if not current or current.state != 'approved':
                row.pop('partida_id', None)
                notes[text] = self.env._(
                    '«%s» ya no está en el catálogo: elija otra partida en la hoja.', text)
                continue
            row['partida_id'] = current.id
            label = labels.get(current.id) or current.name
            if current != partida:
                notes[text] = self.env._('«%(old)s» se unió a «%(new)s».', old=text, new=label)
            elif not current._construction_project_same(text):
                notes[text] = self.env._('«%(old)s» ahora es «%(new)s».', old=text, new=label)
        return list(notes.values())

    # ------------------------------------------------------------------
    # La plantilla
    # ------------------------------------------------------------------
    @api.model
    def _partida_field(self, company):
        """La columna «Partida del catálogo», con su lista."""
        partidas = self.env['construction.partida']._construction_project_list(company)
        labels = partidas._construction_project_labels()
        return {'key': 'partida', 'id': project_xml.TEXT_FIELDS[1], 'name': 'Text1',
                'alias': PARTIDA_COLUMN, 'choices': [{
                    'value': labels[partida.id], 'guid': partida._construction_project_guid(),
                    'description': partida._construction_project_detail()}
                    for partida in partidas]}

    @api.model
    def _qty_field(self):
        return {'key': 'qty', 'id': project_xml.NUMBER_FIELDS[1], 'name': 'Number1',
                'alias': QTY_COLUMN}

    @api.model
    def _template(self, name, company, calendar, start=None):
        """La plantilla de Project: el calendario, la obra y la lista de
        partidas aprobadas de la compañía.

        :param calendar: la cotización, la obra o la compañía.
        """
        field = self._partida_field(company)
        if not field['choices']:
            raise UserError(self.env._('El catálogo no tiene partidas aprobadas.'))
        today = fields.Date.context_today(self)
        start = start or today
        weekdays = set(calendar._construction_site_weekdays())
        works = calendar._construction_work_days().is_work_day \
            if hasattr(calendar, '_construction_work_days') \
            else lambda day: day.weekday() in weekdays \
            and not calendar._construction_is_holiday(day)
        reasons = calendar._construction_days_off() \
            if hasattr(calendar, '_construction_days_off') else {}
        days_off = []
        for offset in range(-30, TEMPLATE_DAYS):
            day = start + timedelta(days=offset)
            if day.weekday() in weekdays and not works(day):
                days_off.append((day, reasons.get(day) or self.env._(
                    'Feriado %s', day.strftime('%d/%m'))))
        first = next((start + timedelta(days=offset) for offset in range(60)
                      if works(start + timedelta(days=offset))), start)
        return project_xml.write_project(
            name, [{'number': 1, 'uid': 1, 'name': name, 'level': 1, 'days': 1, 'start': first,
                    'end': first, 'notes': self.env._(
                        'Lista de partidas descargada de Odoo el %(day)s: %(count)s partidas.',
                        day=format_date(self.env, today), count=len(field['choices']))}],
            {'name': self.env._('Calendario de la obra'), 'weekdays': weekdays,
             'days_off': days_off},
            [field, self._qty_field()], title=self.env._('Plantilla de obra'))

    @api.model
    def _template_action(self, content, record):
        attachment = self.env['ir.attachment'].create({
            'name': TEMPLATE_NAME, 'raw': content, 'res_model': record._name,
            'res_id': record.id, 'mimetype': 'application/xml'})
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': '/web/content/%s?download=true' % attachment.id}


class ConstructionPartida(models.Model):
    _inherit = 'construction.partida'

    def _construction_project_guid(self):
        """Identificador de la partida en la lista de Project: el mismo en cada
        descarga de esta base."""
        self.ensure_one()
        # sudo: un parámetro del sistema; no se muestra.
        base = self.env['ir.config_parameter'].sudo().get_param('database.uuid') or ''
        return project_xml.guid('partida', base, self.id)

    def _construction_project_name(self):
        """«Tabique de drywall (m²)». El nombre de una variante ya termina en su
        unidad: va tal cual (paquete 30, correcciones, punto 1)."""
        self.ensure_one()
        return self.name if self._construction_project_named() \
            else with_unit(self.name, self.uom_id)

    def _construction_project_named(self):
        """¿Es una variante cuyo nombre ya dice su unidad?"""
        self.ensure_one()
        return bool(self.base_id and PARENTHESIS.search(self.name or ''))

    def _construction_project_same(self, text):
        """¿``text``, elegido en Project, sigue siendo el nombre de la partida? La
        unidad no cuenta: «(global)» y «(glb)» son la misma."""
        self.ensure_one()
        name = self.name or ''
        if self._construction_project_named():
            name = PARENTHESIS.sub('', name)
        code = ' · %s' % self.code if self.code else ''
        text = (text or '').strip()
        if code and text.endswith(code):
            text = text[:-len(code)]
        wanted = normalize_name(name)
        # Una variante de un archivo de antes trae dos veces la unidad.
        for _unit in range(3 if self.base_id else 2):
            if normalize_name(text) == wanted:
                return True
            text = PARENTHESIS.sub('', text)
        return False

    def _construction_project_labels(self):
        """{id: «Tabique de drywall (m²)»}; con el código si dos quedan iguales."""
        names = {partida.id: partida._construction_project_name() for partida in self}
        repeated = {}
        for name in names.values():
            repeated[normalize_name(name)] = repeated.get(normalize_name(name), 0) + 1
        return {partida.id: names[partida.id] if repeated[normalize_name(names[partida.id])] == 1
                else ' · '.join(filter(None, [names[partida.id], partida.code]))
                for partida in self}

    def _construction_project_detail(self):
        """«ARQ-0017 · ARQ › Pisos»."""
        self.ensure_one()
        specialty = self.specialty_account_id
        return ' · '.join(filter(None, [self.code, ' › '.join(filter(None, [
            specialty.construction_prefix or specialty.name, self.group_id.name]))]))

    @api.model
    def _construction_project_list(self, company):
        """Las aprobadas de la compañía, por especialidad, sub-especialidad y
        nombre."""
        return self.search(self._construction_catalog_domain(company)).sorted(lambda p: (
            plain(p.specialty_account_id.construction_prefix or p.specialty_account_id.name),
            plain(p.group_id.name or ''), plain(p.name), p.code or ''))

    def action_download_project_template(self):
        """«Plantilla de Project» del catálogo: con el calendario de la
        compañía."""
        company = self[:1].company_id or self.env.company
        Reader = self.env['construction.schedule.file']
        # sudo: feriados y días laborables de la compañía, que quien cotiza
        # puede no leer.
        return Reader._template_action(Reader._template(
            self.env._('Escriba aquí la obra'), company, company.sudo()), self[:1])


class ProjectTask(models.Model):
    _inherit = 'project.task'

    # Lo que Project decide y Odoo no usa: vuelve igual al descargarlo.
    construction_project_manual = fields.Boolean(
        string='Programación manual en Project', readonly=True, copy=False)
    construction_project_constraint = fields.Integer(
        string='Restricción de Project', readonly=True, copy=False)
    construction_project_constraint_date = fields.Date(
        string='Fecha de la restricción de Project', readonly=True, copy=False)

    @api.model
    def _construction_project_values(self, row):
        """De una fila del cronograma a los campos de su tarea."""
        vals = {}
        if row.get('notes'):
            vals['description'] = row['notes'].replace('&', '&amp;').replace(
                '<', '&lt;').replace('\n', '<br/>')
        if row.get('manual'):
            vals['construction_project_manual'] = True
        if row.get('constraint'):
            vals['construction_project_constraint'] = row['constraint']
            if row.get('constraint_date'):
                vals['construction_project_constraint_date'] = date.fromisoformat(
                    row['constraint_date'])
        return vals
