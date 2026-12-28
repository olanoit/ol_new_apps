# -*- coding: utf-8 -*-
"""«Cargar desde Project» (paquete 30 de CREVAL, CR-225): la obra vuelve de
Project sin perder la relación con sus partidas ni lo registrado.

La carga guarda lo que trajo el archivo y lo que respondió quien planifica. Con
el plan en borrador se aplica al momento y se puede deshacer; con el plan
aprobado espera en la versión nueva y se aplica al aprobarla."""
import hashlib
import re
from datetime import date, timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import SQL, html2plaintext

from odoo.addons.al_project_gantt_base.models.gantt_project_file import CLIENT_CATEGORY
from odoo.addons.al_project_gantt_base.models.project_task import KEEP_DAYS
from odoo.addons.al_project_gantt_base.tools import project_xml

from .common import PLAN_FORCE
from .construction_baseline import PLANNER_GROUP
from .construction_project_compare import Comparison, number_text, short
from .construction_project_file import ROOT_KEY
from .construction_resource_plan import OPEN_STATES
from .construction_schedule_load import QUIET
from .construction_single_schedule import CONTROL_SEQUENCE, ENGINE

LOAD_STATES = [
    ('draft', 'En revisión'), ('saved', 'Guardada para seguir'),
    ('pending', 'Espera la aprobación del plan'), ('applied', 'Aplicada'),
    ('undone', 'Deshecha'), ('cancel', 'Cancelada'), ('replaced', 'Reemplazada')]
#: Filas que se nombran en «Cambios de Project».
SHOWN = 4
#: Los campos de una fila que la carga cambia y «Deshacer la carga» devuelve.
KEPT_FIELDS = (
    'name', 'parent_id', 'sequence', 'gantt_fixed_days', 'description', 'construction_schedule_row',
    'construction_project_manual', 'construction_project_constraint',
    'construction_project_constraint_date', 'construction_date_source',
    'construction_dates_confirmed')


def next_item(codes, parent):
    """El código siguiente de los que cuelgan de ``parent``; no llena huecos."""
    last, separator, width = 0, '.', 2
    for code in codes:
        match = re.fullmatch(re.escape(parent) + r'(\.?)(\d{1,3})', code or '')
        if match and (match[1] or len(match[2]) == 2):
            separator, width = match[1], len(match[2])
            last = max(last, int(match[2]))
    return '%s%s%s' % (parent, separator, str(last + 1).zfill(width))


class ConstructionProjectDownload(models.Model):
    _inherit = 'construction.project.download'

    #: {UID de Project: id de la tarea que creó una carga de este archivo}
    created = fields.Json(string='Filas creadas al cargar', readonly=True)


class ConstructionProjectLoad(models.Model):
    _name = 'construction.project.load'
    _description = 'Carga del cronograma desde Project'
    _order = 'id desc'
    _rec_name = 'filename'

    project_id = fields.Many2one('project.project', string='Obra', required=True, readonly=True,
                                 ondelete='cascade', index=True)
    company_id = fields.Many2one(related='project_id.company_id', store=True, index=True)
    download_id = fields.Many2one('construction.project.download', string='Descarga',
                                  required=True, readonly=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', string='Cargado por', readonly=True,
                              default=lambda self: self.env.user)
    filename = fields.Char(string='Archivo', readonly=True)
    file = fields.Binary(string='Archivo de Project', readonly=True, attachment=True)
    state = fields.Selection(LOAD_STATES, string='Estado', default='draft', readonly=True,
                             index=True)
    date_applied = fields.Datetime(string='Aplicada el', readonly=True)
    applied_count = fields.Integer(string='Filas aplicadas', readonly=True)
    plan_id = fields.Many2one('construction.resource.plan', string='Versión del plan',
                              readonly=True, ondelete='set null', index='btree_not_null')
    #: Lo que trajo el archivo y lo que se respondió: {fila: {respuesta: valor}}.
    rows = fields.Json(readonly=True)
    calendar = fields.Json(readonly=True)
    answers = fields.Json(readonly=True)
    #: La obra cuando se aplicó sobre un plan aprobado: {id: fila}.
    seen = fields.Json(readonly=True)
    #: Para «Deshacer la carga»: cómo estaba y cómo quedó.
    undo = fields.Json(readonly=True)
    #: Filas con metrado, con su código, que van a la hoja de planificación.
    sheet_rows = fields.Json(readonly=True)
    #: Códigos de una carga anterior que esta ya no trae.
    sheet_drop = fields.Json(readonly=True)
    sheet_state = fields.Selection([
        ('none', 'Nada'), ('add', 'Por agregar'), ('done', 'Agregadas'), ('drop', 'Por quitar')],
        string='Hoja de planificación', default='none', readonly=True)
    #: «Cambios de Project» de la versión aprobada.
    summary = fields.Json(readonly=True)

    # ------------------------------------------------------------------
    # Quién y cuándo
    # ------------------------------------------------------------------
    @api.model
    def _check_site(self, project_id):
        """La obra, si quien pide puede cargarla; bloqueada mientras dure la
        operación: dos personas no la cargan a la vez."""
        site = self.env['project.project'].browse(int(project_id)).exists()
        site.check_access('read')
        if not self.env.user.has_group(PLANNER_GROUP):
            raise AccessError(self.env._('Solo quien planifica la obra la carga desde Project.'))
        if not site.construction_single_schedule:
            raise UserError(self.env._(
                'Esta obra no nació con un solo cronograma: no se carga de regreso.'))
        self.env.cr.execute(SQL(
            'SELECT id FROM project_project WHERE id = %s FOR UPDATE', site.id))
        waiting = self.env['construction.resource.plan'].search([
            ('project_id', '=', site.id), ('state', '=', 'to_approve')], limit=1)
        if waiting:
            raise UserError(self.env._(
                'El plan está en aprobación. Espere la respuesta o retírelo.'))
        return site

    def _checked(self, states=('draft', 'saved')):
        self.ensure_one()
        self.exists().check_access('read')
        self._check_site(self.project_id.id)
        if self.state not in states:
            raise UserError(self.env._('Esta carga ya no se puede cambiar.'))
        return self

    @api.autovacuum
    def _gc_reviews(self):
        """Una revisión que no se guardó ni se aplicó."""
        # sudo: limpieza del sistema.
        self.sudo().search([
            ('state', '=', 'draft'),
            ('write_date', '<', fields.Datetime.now() - timedelta(days=2))]).unlink()

    # ------------------------------------------------------------------
    # Leer el archivo
    # ------------------------------------------------------------------
    @api.model
    def open_site(self, project_id):
        """Lo que muestra la ventana al abrirse: la carga guardada, la última
        aplicada y el historial."""
        site = self._check_site(project_id)
        loads = self.search([('project_id', '=', site.id), ('state', '!=', 'draft')], limit=20)
        saved = loads.filtered(lambda load: load.state == 'saved')[:1]
        last = loads.filtered(lambda load: load.state in ('applied', 'undone'))[:1]
        states = dict(LOAD_STATES)
        return {
            'name': site.name, 'saved': saved and {
                'id': saved.id, 'text': self.env._(
                    '%(file)s, guardado por %(user)s el %(day)s.', file=saved.filename,
                    user=saved.sudo().user_id.name, day=self._moment(saved.write_date))} or False,
            'undo': last.id if last and not last._undo_block() else False,
            'history': [{
                'id': load.id, 'file': load.filename, 'state': states[load.state],
                # sudo: solo el nombre de quien la cargó.
                'user': load.sudo().user_id.name,
                'date': self._moment(load.date_applied or load.create_date),
                'count': load.applied_count} for load in loads if load.state != 'saved']}

    def _moment(self, value):
        return fields.Datetime.context_timestamp(self, value).strftime('%d/%m/%Y %H:%M')

    @api.model
    def read_file(self, project_id, filename, content):
        """Lee el archivo y devuelve la comparación."""
        site = self._check_site(project_id)
        Reader = self.env['construction.schedule.file']
        data = Reader._file_bytes(content)
        if not project_xml.is_xml(data):
            raise UserError(self.env._(
                'En una obra vendida los cambios vuelven con el archivo .xml. Descárguelo en '
                'Exportar › Project.'))
        read = Reader._read_xml(data)
        if read['category'] == CLIENT_CATEGORY:
            raise UserError(self.env._(
                'Este archivo se descargó para el cliente. Descargue uno para planificar.'))
        download = self._download_of(site, read['rows'])
        if read['errors']:
            raise UserError(self.env._('El archivo tiene errores. Corríjalos en Project:') + '\n' +
                            '\n'.join(self._error_text(error) for error in read['errors'][:15]))
        Reader._resolve_partidas(read, site.company_id or self.env.company)
        # sudo: la carga solo la escribe el sistema, por este camino.
        load = self.sudo().create({
            'project_id': site.id, 'download_id': download.id, 'user_id': self.env.user.id,
            'filename': (filename or 'Project.xml')[:200], 'file': content, 'rows': read['rows'],
            'calendar': read.get('calendar') or False, 'answers': {}}).with_env(self.env)
        return load._payload()

    def _error_text(self, error):
        return self.env._('Fila %(row)s: %(text)s', row=error['row'], text=error['message']) \
            if error['row'] else error['message']

    @api.model
    def _download_of(self, site, rows):
        """La descarga de la que salió el archivo; si es de otra obra, dice de
        cuál."""
        key = next((row['key'] for row in rows
                    if (row.get('key') or '').startswith(ROOT_KEY + '|')), '')
        parts = key.split('|')
        if len(parts) < 4:
            raise UserError(self.env._(
                'El archivo no se descargó de Odoo para planificar, o perdió la columna «Clave '
                'Odoo». Descárguelo en Exportar › Project.'))
        number = parts[2].removeprefix('D-')
        # sudo: solo se mira de qué obra es; su nombre no se muestra.
        download_sudo = self.env['construction.project.download'].sudo().browse(
            int(number) if number.isdigit() else []).exists()
        code = self.env['al.gantt.data']._project_file_code(site).replace('|', ' ')
        if parts[1] != code or download_sudo.project_id != site:
            raise UserError(self.env._(
                'El archivo es de la obra %(other)s y esta es %(site)s. Cárguelo en su obra.',
                other=parts[1], site=code) if parts[1] != code else self.env._(
                'El archivo no se descargó de esta obra. Descárguelo en Exportar › Project.'))
        return download_sudo.with_env(self.env)

    # ------------------------------------------------------------------
    # Revisar
    # ------------------------------------------------------------------
    def compare(self):
        """Abre una carga guardada, o la de una versión del plan para leerla."""
        self.ensure_one()
        self.check_access('read')
        self.project_id.check_access('read')
        if self.state in ('draft', 'saved'):
            self._checked()
        return self._payload()

    def answer(self, answers):
        """Guarda respuestas (``{fila: {respuesta: valor}}``) y compara otra vez."""
        self._checked()
        self._store_answers(answers)
        return self._payload()

    def _store_answers(self, answers):
        allowed = {'apply', 'place', 'choose', 'confirm', 'start', 'remove', 'partida_id'}
        known = dict(self.answers or {})
        for key, values in (answers or {}).items():
            known[key] = {**(known.get(key) or {}),
                          **{name: value for name, value in values.items() if name in allowed}}
        # sudo: solo este camino escribe la carga; ya se comprobó quién es.
        self.sudo().answers = known

    def save_for_later(self):
        self._checked()
        # sudo: ídem. Queda una sola guardada por obra.
        self.sudo().search([('project_id', '=', self.project_id.id), ('state', '=', 'saved'),
                            ('id', '!=', self.id)]).write({'state': 'replaced'})
        self.sudo().state = 'saved'
        return True

    def discard(self):
        self._checked()
        # sudo: ídem.
        self.sudo().state = 'cancel'
        return True

    def start_question(self, key):
        """Lo que muestra «Cambiar el inicio» de una fila que ya empezó."""
        self._checked()
        comparison = Comparison(self)
        row = next((row for row in comparison.rows if row['id'] == key), None)
        if not row or row.get('held') != 'ask':
            raise UserError(self.env._('El inicio de esta fila no se cambia desde aquí.'))
        partida = comparison._partida_of(row['task'])
        now = comparison.today[partida]
        # Como quedaría si se elige cambiarlo.
        answers = dict(self.answers or {})
        answers[key] = {**(answers.get(key) or {}), 'start': '…'}
        changed = Comparison(self, answers)
        new_start = date.fromisoformat(changed.reasons[partida]['start'])
        family = [span for key_, span in changed.result().items()
                  if key_ == partida or span['parent'] == partida]
        ends = [span['end'] for span in family if span['end']]
        day = date.fromisoformat
        return comparison.by_id[partida]._construction_start_question(
            comparison.holds[partida], (day(now['start']), day(now['end'])),
            (new_start, day(max(ends)) if ends else new_start),
            late=[row['name'] for row in changed.late],
            finish=[day(end) for end in changed.finish if end])

    # ------------------------------------------------------------------
    # Lo que ve la pantalla
    # ------------------------------------------------------------------
    def _payload(self):
        self.ensure_one()
        comparison = Comparison(self)
        # sudo: solo la fecha de la descarga.
        site, download = self.project_id, self.download_id.sudo()
        rows = comparison.rows + comparison.missing
        pending = comparison.pending()
        before, after = comparison.finish
        blocking = self.env._('Las predecesoras forman un círculo: corríjalas en Project.') \
            if comparison.circle else ''
        editable = self.state in ('draft', 'saved')
        contract = site.construction_contract_end
        plan = site._construction_current_plan()
        return {
            'id': self.id, 'editable': editable, 'saved': self.state == 'saved',
            'title': self.env._('Cargar desde Project · %s', site.name),
            'file': self.env._('%(file)s · descargado el %(day)s', file=self.filename,
                               day=self._moment(download.date)),
            'stamp': comparison_stamp(comparison),
            'finish': {
                'before': self._long(before), 'after': self._long(after),
                'contract': self._long(contract),
                'late': site._construction_contract_excess(fields.Date.to_date(after))
                if after else 0},
            'counts': self._counts(comparison),
            'notes': self._calendar_warnings(comparison),
            'groups': self._groups(comparison, rows),
            'places': [{'id': task.id, 'name': ' › '.join(filter(None, [
                task.parent_id.name, task.name]))} for task in comparison.places()],
            'pending': pending, 'pending_text': self._pending_text(pending),
            'blocking': blocking,
            'can_apply': editable and not blocking and not any(pending.values())
            and bool(comparison.created() or comparison.written() or comparison.removed()
                     or comparison.asked),
            'plan_text': self._plan_text(plan)}

    @staticmethod
    def _long(day):
        return fields.Date.to_date(day).strftime('%d/%m/%Y') if day else ''

    def _plan_text(self, plan):
        if plan.state not in OPEN_STATES:
            return self.env._('Cambia el Cronograma de la obra.')
        version = self.env['construction.resource.plan'].search([
            ('project_id', '=', plan.project_id.id), ('state', '=', 'draft')], limit=1)
        return self.env._(
            'Va a la versión %s del plan, que está en borrador; la obra cambia al aprobarla.',
            version.version) if version else self.env._(
            'Crea la versión %s del plan; la obra cambia al aprobarla.', plan.version + 1)

    def _pending_text(self, pending):
        parts = []
        for key, one, many in (
                ('place', self.env._('ubicar 1 fila'), self.env._('ubicar %s filas')),
                ('homologate', self.env._('homologar 1'), self.env._('homologar %s')),
                ('choose', self.env._('elegir en 1'), self.env._('elegir en %s'))):
            if pending[key]:
                parts.append(one if pending[key] == 1 else many % pending[key])
        if not parts:
            return ''
        return self.env._('Falta %s.', ', '.join(parts[:-1]) + self.env._(' y ') + parts[-1]
                          if len(parts) > 1 else parts[0])

    def _counts(self, comparison):
        kinds = {}
        for row in comparison.rows + comparison.missing:
            kinds[row['kind']] = kinds.get(row['kind'], 0) + 1
        _ = self.env._
        labels = (
            ('new', 'success', _('nueva'), _('nuevas')),
            ('change', 'success', _('cambia'), _('cambian')),
            ('conflict', 'warning', _('cambió también en Odoo'), _('cambiaron también en Odoo')),
            ('confirm', 'warning', _('por confirmar'), _('por confirmar')),
            ('place', 'danger', _('por ubicar'), _('por ubicar')),
            ('refused', 'danger', _('no se aplica'), _('no se aplican')),
            ('kept', 'warning', _('conserva lo de Odoo'), _('conservan lo de Odoo')),
            ('missing', 'secondary', _('falta en el archivo'), _('faltan en el archivo')),
            ('same', 'secondary', _('sin cambios'), _('sin cambios')))
        return [{'key': key, 'color': color, 'count': kinds[key],
                 'text': '%s %s' % (kinds[key], one if kinds[key] == 1 else many)}
                for key, color, one, many in labels if kinds.get(key)]

    def _calendar_warnings(self, comparison):
        if not self.calendar or not comparison.rows:
            return []
        days = [date.fromisoformat(row[key]) for row in comparison.rows for key in ('start', 'end')]
        notes = self.env['construction.schedule.file']._calendar_notes(
            {'calendar': self.calendar}, self.project_id, min(days), max(days))
        if not notes:
            return []
        return [self.env._('Los días laborables del archivo no son los de la obra. %s',
                           ' '.join(notes)) + ' ' + (self.env._(
                               '%s filas pasan al calendario de la obra.', comparison.unlike)
                               if comparison.unlike != 1 else self.env._(
                               '1 fila pasa al calendario de la obra.'))]

    def _groups(self, comparison, rows):
        """Las filas que cambian, por especialidad; las subpartidas nuevas de una
        misma partida, en una."""
        groups, shown = [], {}
        order = {row['id']: position for position, row in enumerate(comparison.rows)}
        for row in sorted(rows, key=lambda row: order.get(
                row['id'], next((order[other['id']] - 0.5 for other in comparison.rows
                                 if other['task'] and comparison.today[other['task']]['number']
                                 > (row.get('number') or 0)), len(order)))):
            name = self._group_name(comparison, row)
            if not groups or groups[-1]['name'] != name:
                known = next((group for group in groups if group['name'] == name), None)
                if known:
                    groups.append(groups.pop(groups.index(known)))
                else:
                    groups.append({'name': name, 'rows': []})
            family = row['kind'] == 'new' and row['what'] == 'sub' and self._holder_key(row)
            if family and family in shown:
                self._join(shown[family], row)
                continue
            item = self._screen_row(comparison, row)
            if family:
                shown[family] = item
                self._sum_text(comparison, row, item)
            groups[-1]['rows'].append(item)
        return groups

    @staticmethod
    def _holder_key(row):
        holder = row['holder']
        return holder['id'] if isinstance(holder, dict) else holder

    def _group_name(self, comparison, row):
        task_id = row['task'] or self._holder_key(row)
        while isinstance(task_id, str):
            holder = next(other for other in comparison.rows if other['id'] == task_id)
            task_id = self._holder_key(holder)
        task = comparison.by_id.get(task_id)
        if not task:
            return self.env._('Hitos y controles') if row['what'] == 'control' \
                else self.env._('Sin título')
        while task.parent_id:
            task = task.parent_id
        return task.name

    def _screen_row(self, comparison, row):
        what, input_, options = self._what_text(row), '', []
        left_out = not comparison._applies(row) and row['kind'] in ('place', 'new')
        if left_out:
            input_ = ''
        elif row['kind'] == 'place':
            input_ = 'place'
        elif row.get('homologate') and row['kind'] != 'refused':
            input_ = 'homologate'
        elif row['kind'] == 'conflict':
            input_ = 'choose'
            now = comparison.today[row['task']]
            task = comparison.by_id[row['task']]
            options = [
                {'value': 'file', 'label': self.env._('Project: %s', self._values_text(
                    comparison, row, row['given'], row['given_links']))},
                {'value': 'odoo', 'label': self.env._(
                    'Odoo: %(values)s', values=self._values_text(comparison, row, now, now['links']))}]
            # sudo: solo el nombre de quien la cambió.
            row['notes'].append(self.env._(
                'En Odoo la cambió %(user)s el %(day)s.', user=task.sudo().write_uid.name,
                day=self._moment(task.write_date)))
        elif row['kind'] == 'confirm':
            input_ = 'confirm'
            options = [{'value': 'same', 'label': self.env._('Es la misma fila')},
                       {'value': 'new', 'label': self.env._('Es una fila nueva')}]
            row['notes'].append(self.env._('Perdió su clave. En la obra hay una con ese nombre.'))
        elif row.get('held') in ('ask', 'changed'):
            input_ = 'start'
        elif row.get('removable'):
            input_ = 'remove'
        answer = comparison.answer(row)
        choice = {'choose': row.get('chosen'), 'confirm': answer.get('confirm')}.get(input_, '')
        return {
            'ids': [row['id']], 'key': row['id'], 'kind': row['kind'], 'name': row['name'],
            'item': row.get('item') or self._item_of(comparison, row), 'what': what,
            'changes': self._change_texts(comparison, row),
            'result': self.env._('Queda fuera') if left_out else self._result_text(row),
            'color': 'secondary' if left_out else self._color(row),
            'checkbox': row['kind'] in ('new', 'change'),
            'checked': comparison._applies(row) and (row['kind'] in ('new', 'change')),
            'input': input_ if self.state in ('draft', 'saved') else '',
            'options': options, 'choice': choice or '', 'remove': bool(row.get('remove')),
            'reason': row.get('reason') or '', 'similar': row.get('similar') or '',
            'placed': bool(row.get('placed')), 'left_out': left_out and row['kind'] == 'place',
            'notes': list(dict.fromkeys(row['refused'] + row['notes'])),
            'warnings': list(dict.fromkeys(row['warnings']))}

    def _item_of(self, comparison, row):
        task = comparison.by_id.get(row['task'])
        return task.construction_item or '' if task else ''

    def _what_text(self, row):
        _ = self.env._
        return {
            'sold': _('Partida vendida'), 'outside': _('Partida nueva') if not row['task']
            else _('Fuera de la venta'), 'sub': _('Subpartida'), 'activity': _('Actividad'),
            'milestone': _('Hito'), 'control': _('Hito') if row.get('zero') else _('Control'),
            'title': _('Título'), 'flat': _('Título'), 'group': _('Título'),
            'place': _('Partida nueva')}.get(row['what'], _('Fila'))

    def _values_text(self, comparison, row, values, links):
        """Las dos versiones de una fila que cambió en los dos lados."""
        changed = row['changed']
        parts = []
        if changed & {'start', 'end', 'zero'} or not changed - {'notes'}:
            parts.append(self._span(values))
        if 'name' in changed:
            parts.append('«%s»' % values['name'])
        if 'links' in changed:
            parts.append(self._links_text(comparison, links))
        if 'parent' in changed:
            parts.append(self.env._('en «%s»', comparison.name_of(values['parent'])))
        return ' · '.join(parts)

    @staticmethod
    def _span(values):
        start, end = short(values['start']), short(values['end'])
        return start if start == end else '%s–%s' % (start, end)

    def _links_text(self, comparison, links):
        Reader = self.env['construction.schedule.file']
        texts = []
        for source, kind, lag in sorted(links, key=str):
            number = comparison.today[source]['number'] if source in comparison.today else \
                comparison.name_of(source)
            texts.append(Reader._pred_text(number, kind, lag))
        return self.env._('predecesoras %s', '; '.join(texts)) if texts \
            else self.env._('sin predecesoras')

    def _change_texts(self, comparison, row):
        texts = list(row['changes'])
        if row['kind'] in ('new', 'place') or row.get('create'):
            if row.get('qty'):
                texts.append('%s %s' % (number_text(row['qty']), self._uom_of(comparison, row)))
            texts.append(self._span(row))
            return texts
        if not row.get('changed'):
            return texts
        now = comparison.today[row['task']]
        shown = {**{key: row['given'][key] for key in ('start', 'end', 'name', 'parent')},
                 **{key: value for key, value in row['values'].items() if key != 'links'}}
        if row.get('held') in ('order', 'ask') and 'start' not in row['values']:
            shown['start'] = now['start']
            shown['end'] = row['values'].get('end', now['end'])
        if row['kind'] == 'conflict' and not row['values']:
            return texts
        if (shown['start'], shown['end']) != (now['start'], now['end']) \
                and row['changed'] & {'start', 'end', 'zero'}:
            texts.append('%s → %s' % (self._span(now), self._span(shown)))
        if 'name' in row['changed']:
            texts.append(self.env._('Nombre: %(old)s → %(new)s', old=now['name'], new=shown['name']))
        if 'parent' in row['changed']:
            texts.append(self.env._('Pasa a «%s»', comparison.name_of(shown['parent'])))
        if 'links' in row['changed']:
            text = self._links_text(comparison, row['values'].get('links', row['given_links']))
            texts.append(text[:1].upper() + text[1:])
        if 'notes' in row['changed']:
            texts.append(self.env._('Notas'))
        return texts

    def _written_line(self, comparison, row):
        """«04.03.01 Suministro: 13/08–19/08 → 13/08–20/08 (solo el fin)»."""
        task = comparison.by_id[row['task']]
        name = comparison.today[row['task']]['name']
        partida = comparison.by_id.get(comparison._partida_of(row['task']))
        code = task.construction_item or (partida.construction_item if partida else '') or ''
        if code and not name.startswith(code):
            name = '%s %s' % (code, name)
        text = '%s: %s' % (name, ' · '.join(self._change_texts(comparison, row)))
        if row.get('held') in ('order', 'ask') and 'start' not in row['values'] \
                and 'end' in row['values']:
            text += ' ' + self.env._('(solo el fin)')
        return text

    def _uom_record(self, comparison, row):
        """La unidad de una fila que entra: la de su partida del catálogo o, en una
        subpartida, la de la partida de la que cuelga."""
        if row.get('catalog'):
            return row['catalog'].uom_id
        holder = row['holder']
        while isinstance(holder, dict):
            if holder.get('catalog'):
                return holder['catalog'].uom_id
            holder = holder['holder']
        task = comparison.by_id.get(holder) if row['what'] == 'sub' else None
        return (task._construction_content_uom() or task.construction_partida_id.uom_id) \
            if task else self.env['uom.uom']

    def _uom_of(self, comparison, row):
        return self._uom_record(comparison, row).name or ''

    def _join(self, item, row):
        """Otra subpartida de la misma partida, en la misma fila."""
        item['ids'].append(row['id'])
        item['name'] = '%s, %s' % (item['name'], row['name'])
        item['parts'].append((number_text(row['qty']), self._span(row)))
        uom = item['uom']
        amounts = [part[0] for part in item['parts']]
        item['changes'] = ['%s y %s %s' % (', '.join(amounts[:-1]), amounts[-1], uom),
                           '; '.join(part[1] for part in item['parts'])]
        item['result'] = self.env._('Nuevas')
        item['what'] = self.env._('%s subpartidas', len(item['ids']))
        for text in row['refused'] + row['notes']:
            if text not in item['notes']:
                item['notes'].append(text)
        if item['sum_warning']:
            item['result'] = self.env._('Nuevas, con aviso')

    def _sum_text(self, comparison, row, item):
        """«Suman 70.00 de 80.00: corríjalo en la hoja antes de enviar.»"""
        item.update(parts=[(number_text(row['qty']), self._span(row))],
                    uom=self._uom_of(comparison, row), sum_warning=False)
        key = self._holder_key(row)
        fresh = sum(other.get('qty') or 0 for other in comparison.rows
                    if other['kind'] == 'new' and other['what'] == 'sub'
                    and comparison._applies(other) and self._holder_key(other) == key)
        if isinstance(key, str):
            total = row['holder'].get('qty') or 0
        else:
            total = comparison.today[key]['qty']
            fresh += sum(comparison.today[child]['qty'] for child in comparison.children.get(key, [])
                         if comparison.origins[child] == 'sub')
        if abs(total - fresh) > 0.005:
            item['sum_warning'] = True
            item['color'] = 'warning'
            item['result'] = self.env._('Nueva, con aviso')
            item['warnings'].append(self.env._(
                'Suman %(done)s de %(total)s: corríjalo en la hoja antes de enviar.',
                done=number_text(fresh), total=number_text(total)))

    def _result_text(self, row):
        _ = self.env._
        if row['kind'] == 'new':
            if row.get('homologate'):
                return _('Por homologar')
            return _('Fuera de la venta') if row['what'] == 'outside' else _('Nueva') \
                if row['what'] != 'control' else _('Nuevo')
        if row['kind'] == 'change':
            if row.get('held') == 'ask':
                return _('Conserva el inicio')
            return _('Cambia el inicio') if row.get('held') == 'changed' else \
                _('Cambia el fin') if row.get('held') == 'order' else _('Cambia')
        if row['kind'] == 'missing':
            return _('Se elimina') if row['remove'] else _('Se conserva')
        return {'conflict': _('Elija uno') if not row.get('chosen') else _('Elegido'),
                'place': _('Por ubicar'), 'refused': _('No se aplica'),
                'confirm': _('Por confirmar'), 'kept': _('Conserva lo de Odoo')}.get(
                    row['kind'], _('Sin cambios'))

    @staticmethod
    def _color(row):
        if row['kind'] in ('new', 'change') and row.get('homologate') or row.get('held') == 'ask' \
                and row['kind'] == 'change':
            return 'warning'
        if row['kind'] == 'new' and row['what'] == 'outside':
            return 'outside'
        return {'new': 'success', 'change': 'success', 'conflict': 'warning', 'confirm': 'warning',
                'kept': 'warning', 'place': 'danger', 'refused': 'danger'}.get(
                    row['kind'], 'secondary')

    # ------------------------------------------------------------------
    # Aplicar
    # ------------------------------------------------------------------
    def apply_load(self, stamp=None):
        """«Aplicar»: con el plan en borrador cambia el Cronograma; aprobado,
        crea o usa la versión en borrador y espera su aprobación."""
        self._checked()
        comparison = Comparison(self)
        payload = self._payload()
        if stamp and stamp != payload['stamp']:
            return dict(payload, moved=self.env._(
                'La obra cambió mientras revisaba: mire otra vez las filas.'))
        if not payload['can_apply']:
            raise UserError(payload['blocking'] or payload['pending_text'] or self.env._(
                'No hay cambios que aplicar.'))
        plan = self.project_id._construction_current_plan()
        if plan.state in OPEN_STATES:
            return self._wait_for_approval(comparison, plan)
        count = self._apply(comparison)
        # Una fila con metrado va también a la hoja.
        measured = len(self.sheet_rows or [])
        text = self.env._('Se aplicaron %s filas al Cronograma.', count) if count != 1 \
            else self.env._('Se aplicó 1 fila al Cronograma.')
        if measured:
            text += ' ' + self.env._(
                '%s entran a la hoja de planificación al abrirla, para completar recursos y '
                'costos.', measured) if measured != 1 else ' ' + self.env._(
                '1 entra a la hoja de planificación al abrirla, para completar recursos y costos.')
        return {'done': True, 'text': text, 'undo': self.id}

    def _wait_for_approval(self, comparison, plan):
        Plan = self.env['construction.resource.plan']
        version = Plan.search([('project_id', '=', self.project_id.id), ('state', '=', 'draft')],
                              limit=1)
        reason = self.env._('Cargado desde Project, %(file)s, %(day)s', file=self.filename,
                            day=fields.Date.context_today(self).strftime('%d/%m/%Y'))
        if not version:
            action = self.env['construction.plan.replan.wizard'].create({
                'plan_id': plan.id, 'reason': reason, 'mode': 'all'}).action_create_version()
            version = Plan.browse(action['res_id'])
        # sudo: solo este camino escribe la carga.
        previous_sudo = self.sudo().search([('plan_id', '=', version.id), ('state', '=', 'pending')])
        dropped = self._give_items(comparison, previous_sudo)
        # Solo salen de la hoja las que ya habían entrado.
        dropped &= {row['item'] for load in previous_sudo if load.sheet_state == 'done'
                    for row in load.sheet_rows or []}
        previous_sudo.write({'state': 'replaced', 'sheet_state': 'none'})
        self.sudo().write({
            'state': 'pending', 'plan_id': version.id,
            'seen': {str(key): dict(row, links=sorted(row['links']),
                                    held=bool(comparison.holds.get(key)))
                     for key, row in comparison.today.items()},
            'sheet_drop': sorted(dropped),
            'sheet_state': 'add' if self.sheet_rows or dropped else 'none'})
        version.message_post(body=reason + '.')
        return {'done': True, 'text': self.env._(
            'Los cambios esperan en %s. El Cronograma cambia al aprobarla.', version.display_name),
            'plan_id': version.id}

    def _used_items(self):
        """Los códigos que ya tiene la obra."""
        # sudo: un código usado por una tarea que no se ve también está usado.
        return {task.construction_item for task in self.env['project.task'].sudo()
                .with_context(active_test=False).search([
                    ('project_id', '=', self.project_id.id), ('construction_item', '!=', False)])}

    def _give_items(self, comparison, previous=()):
        """El código de cada fila con metrado, para la hoja y el Cronograma.

        :return: códigos de una carga anterior que esta ya no trae.
        """
        codes, known = self._used_items(), {}
        for load in previous:
            if load.download_id == self.download_id:
                known.update({row['uid']: row['item'] for row in load.sheet_rows or []})
            codes.update(row['item'] for row in load.sheet_rows or [])
        given, rows = {}, []
        for row in comparison.created():
            if row['what'] not in ('sub', 'outside'):
                continue
            holder = row['holder']
            parent = given[holder['id']] if isinstance(holder, dict) \
                else self._code_of(comparison, holder)
            if not parent:
                raise UserError(self.env._(
                    '«%s» no tiene código: no se le puede agregar «%s».',
                    comparison.name_of(holder), row['name']))
            item = known.get(row['uid']) or next_item(codes, parent)
            codes.add(item)
            given[row['id']] = item
            record = row.get('catalog')
            rows.append({
                'uid': row['uid'], 'item': item, 'parent': parent, 'kind': row['what'],
                'name': record.name if record else row['name'], 'qty': row.get('qty') or 0,
                'uom': self._uom_of(comparison, row), 'partida_id': record.id if record else False,
                'start': row['start'], 'days': max(row['days'], 1)})
        # sudo: ídem.
        self.sudo().sheet_rows = rows
        return set(known.values()) - {row['item'] for row in rows}

    def _code_of(self, comparison, task_id):
        """El código de una partida, o el de un título por el de sus filas o su
        nombre."""
        task = comparison.by_id[task_id]
        if comparison.origins[task_id] != 'title':
            return task.construction_item
        for child in comparison.children.get(task_id, []):
            item = comparison.by_id[child].construction_item
            if item:
                return item[:-2].rstrip('.') if '.' in item else ''
        match = re.match(r'\d+(?:\.\d+)*(?=\s)', task.name or '')
        return task.construction_item or (match[0] if match else '')

    def _apply(self, comparison):
        """Escribe lo que dice la comparación. Devuelve cuántas filas."""
        self.ensure_one()
        Task = self.env['project.task'].with_context(
            construction_plan_force=PLAN_FORCE, **QUIET, **{KEEP_DAYS: True, ENGINE: True})
        if not self.sheet_rows:
            self._give_items(comparison)
        items = {row['uid']: row for row in self.sheet_rows or []}
        site = self.project_id
        waiting = {task.construction_item: task for task in Task.search([
            ('project_id', '=', site.id), ('construction_waiting_plan_id', '!=', False)])}
        before_days = comparison.partidas._construction_partida_days()
        touched = {row['task'] for row in comparison.written() + comparison.removed()}
        made, moved_parents = {}, set()
        # 1. Las filas nuevas, de arriba abajo.
        for row in comparison.created():
            holder = row['holder']
            parent = made[holder['id']] if isinstance(holder, dict) else Task.browse(holder or [])
            item = items.get(row['uid'])
            if item and item['item'] in waiting:
                # La hoja ya la creó mientras la versión esperaba.
                task = waiting[item['item']]
                task.construction_waiting_plan_id = False
            else:
                if row['what'] == 'control':
                    parent = self._control_group(comparison)
                task = Task.create(self._task_values(comparison, row, parent, item))
            made[row['id']] = task
            if parent:
                moved_parents.add(parent.id)
        # 2. Lo que cambia, sin las predecesoras.
        before = {}
        siblings = {child for parent in moved_parents for child in comparison.children.get(parent, [])}
        for row in comparison.written():
            if 'parent' in row['values']:
                new = row['values']['parent']
                new = made[new].id if isinstance(new, str) else new
                moved_parents |= {new, comparison.today[row['task']]['parent']}
                siblings.update(comparison.children.get(new, []))
        rows = Task.browse(sorted(touched | siblings))
        # También sus partidas: aplicar cambia de dónde vienen sus fechas.
        for task in rows | rows._construction_partida():
            before[task.id] = task._construction_kept_values()
        for row in comparison.written():
            Task.browse(row['task']).write(self._change_values(comparison, row, made))
        Task.browse([row['task'] for row in comparison.removed()]).write({'active': False})
        # 3. Las predecesoras, con todas las filas ya en su lugar.
        self._write_links(comparison, made)
        self._place_rows(comparison, made, moved_parents - {False, None})
        # 4. Lo que sale de las filas.
        site._construction_renumber_schedule()
        tasks = Task.browse([task.id for task in made.values()]) | Task.browse(sorted(touched))
        parents = tasks.exists().parent_id | Task.browse(
            [parent for parent in moved_parents if parent])
        self.env['construction.space.stage']._rollup_task_dates(
            parents | tasks.filtered(lambda t: t.construction_level and t.active))
        result = {'warnings': []}
        partidas = comparison.partidas.exists().filtered('active')
        self.env['al.gantt.data']._construction_follow(
            partidas.filtered(lambda t: before_days[t.id] != t._construction_partida_days()[t.id]),
            before_days, result)
        Task.browse([task.id for task in made.values()]).filtered(
            'construction_level')._construction_mark_dates('planner')
        self._tell(comparison)
        count = len(made) + len(comparison.written()) + len(comparison.removed())
        self._close(comparison, made, before, count)
        return count

    def _control_group(self, comparison):
        """«Hitos y controles»; se crea si la obra no lo tiene."""
        Task = self.env['project.task'].with_context(**QUIET, **{ENGINE: True})
        group = Task.search([('project_id', '=', self.project_id.id),
                             ('construction_schedule_row', '=', 'group')], limit=1)
        return group or Task.create({
            'name': self.env._('Hitos y controles'), 'project_id': self.project_id.id,
            'user_ids': False, 'sequence': CONTROL_SEQUENCE, 'construction_schedule_row': 'group',
            **({'sale_line_id': False} if 'sale_line_id' in Task._fields else {})})

    def _task_values(self, comparison, row, parent, item):
        kind = 'control' if row['what'] == 'control' else 'activity'
        values = self.project_id._construction_row_values(row, parent, kind)
        values.pop('construction_project_number', None)
        if not item:
            return values
        values.pop('construction_schedule_row')
        level = comparison._sublevel(row)
        values.update({
            'name': item['name'] if item['name'].startswith(item['item'])
            else '%s %s' % (item['item'], item['name']),
            'construction_item': item['item'], 'construction_qty': item['qty'],
            'construction_level_line_id': level.id,
            'construction_partida_id': item['partida_id'],
            'construction_uom_id': self._uom_record(comparison, row).id})
        return self._measured_values(comparison, row, parent, item, values)

    def _measured_values(self, comparison, row, parent, item, values):
        """Gancho: el puente de Ventas completa lo que va fuera de la venta."""
        return values

    def _change_values(self, comparison, row, made):
        Task = self.env['project.task']
        given, values = row['values'], {}
        calendar = self.project_id._construction_work_days()
        now = comparison.today[row['task']]
        if 'name' in given:
            values['name'] = given['name']
        if 'parent' in given:
            parent = made[given['parent']] if isinstance(given['parent'], str) \
                else Task.browse(given['parent'])
            values.update(parent_id=parent.id, construction_schedule_row='control'
                          if parent.construction_schedule_row == 'group' else 'activity')
        if {'start', 'end', 'zero'} & set(given):
            start_field, end_field = Task._gantt_date_fields()
            zero = given.get('zero', now['zero'])
            start, end = (date.fromisoformat(given.get(key, now[key])) for key in ('start', 'end'))
            values.update({
                start_field: calendar.to_datetime(start, False),
                end_field: calendar.to_datetime(end, not zero),
                'gantt_fixed_days': 0 if zero else max(calendar.count(start, end), 1)})
            # Lo que Project decidió para esas fechas vuelve igual al descargarlo.
            kept = Task._construction_project_values(dict(row, notes=False))
            values.update({'construction_project_manual': False,
                           'construction_project_constraint': 0,
                           'construction_project_constraint_date': False, **kept})
        if 'notes' in given:
            values['description'] = Task._construction_project_values(
                {'notes': given['notes']}).get('description') or False
        return values

    def _write_links(self, comparison, made):
        Link = self.env['al.gantt.link'].with_context(**QUIET, **{ENGINE: True})
        wanted = {row['task']: row['values']['links'] for row in comparison.written()
                  if 'links' in row['values']}
        wanted.update({made[row['id']].id: row['given_links'] for row in comparison.created()})
        for task_id, links in wanted.items():
            new = {(made[source].id if isinstance(source, str) else source): (kind, lag)
                   for source, kind, lag in links if isinstance(source, int) or source in made}
            self.env['al.gantt.data'].with_context(**QUIET, **{ENGINE: True})._write_links(
                self.env['project.task'].browse(task_id),
                Link.search([('successor_id', '=', task_id)]), new)

    def _place_rows(self, comparison, made, parents):
        """El orden de las filas que ganaron o perdieron una: el del archivo; lo
        que tiene código, al final de los suyos."""
        Task = self.env['project.task'].with_context(**QUIET, **{ENGINE: True})
        position = {}
        for index, row in enumerate(comparison.rows):
            task = made.get(row['id']) or (row['task'] and Task.browse(row['task']))
            if task:
                position[task.id] = index
        for parent in Task.browse(sorted(parents)):
            children = Task.search([('parent_id', '=', parent.id)], order='sequence, id')
            last, keys = -1, {}
            for child in children:
                if child.id in position:
                    last = position[child.id]
                fresh = child in made.values() and child.construction_level
                keys[child.id] = (bool(fresh and comparison.origins.get(parent.id) == 'title'),
                                  position.get(child.id, last + 0.5))
            base = min(children.mapped('sequence'), default=0)
            for index, child in enumerate(children.sorted(lambda t: keys[t.id])):
                if child.sequence != base + index:
                    child.sequence = base + index

    def _tell(self, comparison):
        """Los inicios que cambiaron con su motivo, en el historial; los que el
        archivo pedía y no se cambiaron, al coordinador."""
        site = self.project_id
        for partida, change in comparison.reasons.items():
            task = comparison.by_id[partida]
            self.env['al.gantt.data']._reschedule_log(site, self.env._(
                'Se cambió el inicio de «%(task)s», que ya había empezado: %(before)s → '
                '%(after)s. Motivo: %(reason)s', task=task.name,
                before=self._long(comparison.today[partida]['start']),
                after=self._long(change['start']), reason=change['reason']))
        # sudo: el coordinador de la obra; quien carga puede no administrarla.
        site_sudo = site.sudo()
        for partida, wanted in comparison.asked.items():
            task, hold = comparison.by_id[partida], comparison.holds[partida]
            site_sudo.activity_schedule(
                'mail.mail_activity_data_todo', user_id=(site_sudo.user_id or self.user_id).id,
                summary=self.env._('Inicio pedido desde Project: %s', task.name),
                note=self.env._(
                    'El archivo «%(file)s» pedía empezar «%(task)s» el %(wanted)s. Conserva su '
                    'inicio del %(start)s porque tiene la orden %(orders)s emitida: decida si se '
                    'cambia con el proveedor.', file=self.filename, task=task.name,
                    wanted=self._long(wanted), start=self._long(comparison.today[partida]['start']),
                    orders=task._construction_order_names(hold)))

    def _close(self, comparison, made, before, count):
        """La carga aplicada: lo que hace falta para deshacerla, para reconocer
        sus filas si el archivo se carga otra vez, y el historial de la obra."""
        download_sudo = self.download_id.sudo()
        undo = {'before': {str(key): value for key, value in before.items()},
                'created': [task.id for task in made.values()],
                'photo': download_sudo.rows, 'known': download_sudo.created or {}}
        touched = self.env['project.task'].with_context(active_test=False).browse(
            [*before, *undo['created']])
        undo['after'] = {str(task.id): task._construction_kept_values() for task in touched}
        photo = dict(download_sudo.rows or {})
        today = touched.filtered('active')._construction_project_today()
        by_task = {row['task']: row for row in comparison.rows if row['task']}
        for task_id, now in today.items():
            row = by_task.get(task_id)
            if row and not row['values'] and row['kind'] not in ('conflict',):
                continue
            old = photo.get(str(task_id)) or {}
            photo[str(task_id)] = {**{key: (row or {}).get(key) or '' for key in ('uom', 'item')},
                                   'partida': '', **old, **{
                'name': now['name'], 'parent': now['parent'], 'start': now['start'],
                'end': now['end'], 'days': 0 if now['zero'] else 1, 'number': old.get('number'),
                'links': sorted(now['links']), 'notes': now['notes'], 'given': {}}}
        for row in comparison.rows:
            if row.get('chosen') == 'odoo':
                # Ya se eligió: no se pregunta otra vez por lo mismo.
                given = row['given']
                photo[str(row['task'])] = {**photo[str(row['task'])], **{
                    key: given[key] for key in ('name', 'parent', 'start', 'end')},
                    'days': 0 if given['zero'] else 1, 'links': sorted(row['given_links'], key=str)}
        for row in comparison.created():
            # De una fila nueva, lo que dice el archivo: no lleva ítem ni unidad.
            photo[str(made[row['id']].id)].update(
                name=row['name'], qty=row.get('qty') or '', uom=row.get('uom') or '',
                item=row.get('item') or '',
                partida=(row.get('partida') or {}).get('text', ''))
        for row in comparison.rows:
            key = str(row['task'] or row['id'] in made and made[row['id']].id)
            given = comparison.given_again(row)
            if given and key in photo:
                photo[key] = {**photo[key], 'given': given}
        # sudo: solo el sistema escribe la foto y la carga.
        download_sudo.write({'rows': photo, 'created': {
            **(download_sudo.created or {}),
            **{str(row['uid']): made[row['id']].id for row in comparison.created()}}})
        self.sudo().write({
            'state': 'applied', 'date_applied': fields.Datetime.now(), 'applied_count': count,
            'undo': undo, 'summary': self._summary(comparison),
            'sheet_state': self.sheet_state if self.sheet_state == 'done' or not self.sheet_rows
            else 'add'})
        # sudo: el historial de la obra, a nombre de quien cargó.
        self.project_id.sudo().message_post(
            body=self.env._('%(user)s cargó «%(file)s» desde Project: %(count)s filas aplicadas.',
                            user=self.sudo().user_id.name, file=self.filename, count=count),
            author_id=self.sudo().user_id.partner_id.id, subtype_xmlid='mail.mt_note')

    # ------------------------------------------------------------------
    # Deshacer
    # ------------------------------------------------------------------
    def _undo_block(self):
        """Por qué no se deshace, o vacío."""
        self.ensure_one()
        if self.state != 'applied' or not self.undo:
            return self.env._('Esta carga no se puede deshacer.')
        site = self.project_id
        if site._construction_current_plan().state in OPEN_STATES:
            return self.env._('El plan ya está aprobado: la carga no se deshace.')
        # sudo: una carga posterior de otra persona también cuenta.
        if self.sudo().search_count([('project_id', '=', site.id), ('id', '>', self.id),
                                     ('state', 'in', ('applied', 'pending'))], limit=1):
            return self.env._('Hay una carga posterior.')
        tasks = self.env['project.task'].with_context(active_test=False).browse(
            [int(key) for key in self.undo['after']])
        other = tasks - tasks.exists() or tasks.filtered(
            lambda t: t._construction_kept_values() != self.undo['after'][str(t.id)])
        created = self.env['project.task'].browse(self.undo['created']).exists()
        used = created._construction_project_in_use() if created else created
        if other or used:
            return self.env._('Estas filas cambiaron o ya tienen trabajo: %s.', ', '.join(
                (other.exists() | used).mapped('name')[:5]) or self.env._('una fue eliminada'))
        return ''

    def undo_load(self):
        """«Deshacer la carga» (punto 17)."""
        self._checked(('applied',))
        reason = self._undo_block()
        if reason:
            raise UserError(reason)
        Task = self.env['project.task'].with_context(
            active_test=False, construction_plan_force=PLAN_FORCE, **QUIET,
            **{KEEP_DAYS: True, ENGINE: True})
        site = self.project_id
        partidas = self.env['project.task'].search(
            [('project_id', '=', site.id)])._construction_partida()
        days = partidas._construction_partida_days()
        created = Task.browse(self.undo['created'])
        parents = created.parent_id
        self.env['al.gantt.link'].with_context(**QUIET, **{ENGINE: True}).search(
            ['|', ('successor_id', 'in', created.ids), ('predecessor_id', 'in', created.ids)]).unlink()
        # Sin código: queda libre para cuando se cargue otra vez.
        created.write({'active': False, 'construction_item': False})
        for key, values in self.undo['before'].items():
            task = Task.browse(int(key))
            parents |= task.parent_id
            task.write({name: value for name, value in values.items() if name != 'links'})
            parents |= task.parent_id
        for key, values in self.undo['before'].items():
            self.env['al.gantt.data'].with_context(**QUIET, **{ENGINE: True})._write_links(
                Task.browse(int(key)),
                self.env['al.gantt.link'].search([('successor_id', '=', int(key))]),
                {source: (kind, lag) for source, kind, lag in values['links']})
        site._construction_renumber_schedule()
        self.env['construction.space.stage']._rollup_task_dates((parents - created))
        partidas = (partidas - created).exists()
        self.env['al.gantt.data']._construction_follow(partidas.filtered(
            lambda t: days[t.id] != t._construction_partida_days()[t.id]), days, {'warnings': []})
        for key, values in self.undo['before'].items():
            Task.browse(int(key)).write({name: values[name] for name in (
                'construction_date_source', 'construction_dates_confirmed')})
        # sudo: solo el sistema escribe la foto y la carga.
        self.download_id.sudo().write({'rows': self.undo['photo'], 'created': self.undo['known']})
        self.sudo().write({'state': 'undone', 'undo': False, 'sheet_state': 'drop'
                           if self.sheet_state == 'done' else 'none'})
        self.env['al.gantt.data']._reschedule_log(site, self.env._(
            'Se deshizo la carga de «%s»: el Cronograma volvió a como estaba.', self.filename))
        return self.env._('Se deshizo la carga de «%s».', self.filename)

    # ------------------------------------------------------------------
    # La versión del plan
    # ------------------------------------------------------------------
    def _apply_approved(self):
        """Al aprobarse la versión: compara otra vez y aplica (puntos 11 y 12)."""
        self.ensure_one()
        comparison = Comparison(self)
        if comparison.circle:
            raise UserError(self.env._(
                'Los cambios de Project forman un círculo de predecesoras con los de Odoo: '
                'rechace la versión y cargue el archivo otra vez.'))
        self._apply(comparison)

    def _cancel_waiting(self):
        """La versión no se aprobó: lo que la hoja creó para ella sale de la
        obra."""
        for load in self:
            tasks = self.env['project.task'].with_context(
                construction_plan_force=PLAN_FORCE, **QUIET, **{ENGINE: True}).search([
                    ('construction_waiting_plan_id', '=', load.plan_id.id)])
            tasks.write({'active': False})
            load.write({'state': 'cancel',
                        'sheet_state': 'drop' if load.sheet_state == 'done' else 'none'})

    def _summary(self, comparison):
        """«Cambios de Project»: lo que ve quien aprueba."""
        _ = self.env._
        created, written = comparison.created(), comparison.written()
        names = lambda rows: ', '.join(row['name'] for row in rows[:4]) + (  # noqa: E731
            _(' y %s más', len(rows) - 4) if len(rows) > 4 else '')
        rows = []

        def add(label, found, detail=None):
            if found:
                rows.append({'label': label, 'count': len(found),
                             'detail': detail if detail is not None else names(found)})
        add(_('Actividades, subpartidas e hitos nuevos'),
            [row for row in created if row['what'] != 'outside'])
        add(_('Partidas fuera de la venta'), [row for row in created if row['what'] == 'outside'])
        add(_('Fechas y predecesoras'), written)
        if written:
            # Lo que decide quien aprueba: fila por fila, antes y después.
            lines = [self._written_line(comparison, row) for row in written[:SHOWN]]
            if len(written) > SHOWN:
                lines.append(_('y %s más', len(written) - SHOWN))
            rows[-1]['lines'] = lines
        reasons = [{'name': comparison.name_of(partida), **change}
                   for partida, change in comparison.reasons.items()]
        add(_('Inicios cambiados'), reasons, '; '.join(
            '%s → %s: %s' % (row['name'], short(row['start']), row['reason']) for row in reasons))
        add(_('Filas que se eliminan'), comparison.removed())
        before, after = comparison.finish
        excess = self.project_id._construction_contract_excess(fields.Date.to_date(after)) \
            if after else 0
        finish = self._long(after) + _(', sin cambio') if before == after else '%s → %s' % (
            self._long(before), self._long(after))
        contract = self._long(self.project_id.construction_contract_end)
        if contract:
            finish += ' · ' + _('Plazo contractual: %s', contract)
        if excess:
            finish += ' · ' + _('pasa el plazo en %s días', excess)
        rows.append({'label': _('Fin de obra'), 'count': '', 'detail': finish})
        seen = self.seen or {}
        return {'rows': rows, 'kept': [row['name'] for row in comparison.kept()],
                # Recibió una orden después de la carga (punto 12).
                'ordered': [comparison.name_of(partida) for partida in comparison.asked
                            if seen and not (seen.get(str(partida)) or {}).get('held')]}


def comparison_stamp(comparison):
    """Cambia si la obra cambió: se revisó otra."""
    text = repr(sorted(
        (key, row['name'], row['parent'], row['start'], row['end'], sorted(row['links']),
         key in comparison.closed, key in comparison.holds)
        for key, row in comparison.today.items()))
    return hashlib.sha256(text.encode()).hexdigest()


class ProjectTask(models.Model):
    _inherit = 'project.task'

    construction_waiting_plan_id = fields.Many2one(
        'construction.resource.plan', string='Espera la aprobación de', readonly=True, copy=False,
        index='btree_not_null', ondelete='set null',
        help='La agregó una carga desde Project sobre un plan aprobado: entra al Cronograma al '
             'aprobarse esa versión.')

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('construction_plan_force') is PLAN_FORCE \
                and not self.env.context.get(ENGINE):
            self._construction_mark_waiting(vals_list)
        return super().create(vals_list)

    @api.model
    def _construction_mark_waiting(self, vals_list):
        """Lo que la hoja crea para una versión con cambios de Project no se ve
        en el Cronograma hasta que se apruebe (CR-225, punto 11)."""
        projects = {vals.get('project_id') for vals in vals_list if vals.get('construction_item')}
        if not projects - {None, False}:
            return
        # sudo: solo se mira si la obra tiene una versión en espera.
        plans = {load.project_id.id: load.plan_id.id for load in self.env[
            'construction.project.load'].sudo().search([
                ('project_id', 'in', list(projects - {None, False})), ('state', '=', 'pending')])}
        for vals in vals_list:
            if vals.get('construction_item') and vals.get('project_id') in plans:
                vals['construction_waiting_plan_id'] = plans[vals['project_id']]

    def _construction_project_today(self):
        """{id: {'name', 'parent', 'start', 'end', 'zero', 'links', 'qty',
        'number', 'notes'}} de cada fila, como las compara la carga."""
        days = self._construction_partida_days()
        links = {}
        # sudo: una predecesora que no se ve también cuenta.
        for link in self.env['al.gantt.link'].sudo().search([('successor_id', 'in', self.ids)]):
            links.setdefault(link.successor_id.id, set()).add(
                (link.predecessor_id.id, link.link_type, link.lag))
        text = fields.Date.to_string
        return {task.id: {
            'name': task.name or '', 'parent': task.parent_id.id or False,
            'start': text(days[task.id][0]) or False, 'end': text(days[task.id][1]) or False,
            'zero': task.gantt_work_days == 0 and bool(days[task.id][1]),
            'links': links.get(task.id, set()), 'qty': task.construction_qty or 0.0,
            'number': task.gantt_number,
            'notes': html2plaintext(task.description).strip() if task.description else '',
        } for task in self}

    def _construction_kept_values(self):
        """Lo que «Deshacer la carga» devuelve, tal como se guarda."""
        self.ensure_one()
        values = {name: self[name].id if self._fields[name].type == 'many2one'
                  else fields.Date.to_string(self[name]) if self._fields[name].type == 'date'
                  else str(self[name]) if self._fields[name].type == 'html' and self[name]
                  else self[name] for name in KEPT_FIELDS}
        for name in filter(None, self._gantt_date_fields()):
            values[name] = fields.Datetime.to_string(self[name]) if self[name] else False
        # sudo: ídem que ``_construction_project_today``.
        values['links'] = sorted([link.predecessor_id.id, link.link_type, link.lag]
                                 for link in self.env['al.gantt.link'].sudo().search(
                                     [('successor_id', '=', self.id)]))
        return values

    def _construction_project_in_use(self):
        """Las filas con trabajo registrado: horas, documentos, avance o recursos
        en un plan."""
        used = self._construction_schedule_in_use()
        # sudo: lo que registró otro también cuenta.
        lines = self.env['construction.resource.plan.line'].sudo().search(
            [('task_id', 'in', self.ids)])
        progress = self.env['construction.task.progress'].sudo().search(
            [('task_id', 'in', self.ids)])
        return used | ((lines.task_id | progress.task_id).sudo(False) & self)


class ConstructionResourcePlan(models.Model):
    _inherit = 'construction.resource.plan'

    construction_project_origin = fields.Char(
        string='Origen de los cambios', compute='_compute_construction_project_changes')
    construction_project_changes = fields.Html(
        string='Cambios de Project', compute='_compute_construction_project_changes',
        sanitize=False)

    def _construction_project_load(self):
        self.ensure_one()
        return self.env['construction.project.load'].search([
            ('plan_id', '=', self.id), ('state', 'in', ('pending', 'applied'))], limit=1)

    @api.depends_context('uid')
    @api.depends('state')
    def _compute_construction_project_changes(self):
        for plan in self:
            load = plan._construction_project_load() if plan.id else False
            if not load:
                plan.construction_project_changes = plan.construction_project_origin = False
                continue
            day = fields.Datetime.context_timestamp(plan, load.create_date)
            plan.construction_project_origin = self.env._(
                'Cargado desde Project, %(file)s, %(day)s', file=load.filename,
                day=day.strftime('%d/%m/%Y'))
            waiting = load.state == 'pending'
            # sudo: quien aprueba ve el resumen aunque no vea todas las tareas.
            load_sudo = load.sudo()
            data = load_sudo._summary(Comparison(load_sudo)) if waiting else load.summary or {}
            previous = plan.parent_id
            plan.construction_project_changes = self.env['ir.qweb'].sudo()._render(
                'al_construction_planner.project_load_changes', {
                    'waiting': waiting, 'rows': data.get('rows') or [],
                    'kept': data.get('kept') or [], 'ordered': data.get('ordered') or [], 'previous': previous.version or 1})

    def action_construction_project_changes(self):
        """«Ver el detalle de la comparación»."""
        self.ensure_one()
        load = self._construction_project_load()
        return {'type': 'ir.actions.client', 'tag': 'construction_project_load',
                'params': {'load_id': load.id, 'project_id': self.project_id.id}} if load else False

    def _construction_after_approve(self):
        # Con la versión ya vigente: las etapas y los pedidos que siguen a las
        # fechas son los suyos.
        res = super()._construction_after_approve()
        # sudo: el último que aprueba puede no planificar la obra; se aplica lo
        # que cargó y respondió quien sí.
        for load_sudo in self.env['construction.project.load'].sudo().search([
                ('plan_id', '=', self.id), ('state', '=', 'pending')]):
            load_sudo._apply_approved()
        return res

    def action_cancel(self):
        res = super().action_cancel()
        # sudo: quien cancela el plan cancela lo que esperaba en él.
        self.env['construction.project.load'].sudo().search([
            ('plan_id', 'in', self.ids), ('state', '=', 'pending')])._cancel_waiting()
        return res

    def unlink(self):
        # sudo: ídem.
        self.env['construction.project.load'].sudo().search([
            ('plan_id', 'in', self.ids), ('state', '=', 'pending')])._cancel_waiting()
        return super().unlink()
