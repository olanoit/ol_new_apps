# -*- coding: utf-8 -*-
"""«Pasar a PRESUPUESTO» (paquete 30 de CREVAL, CR-221): de la pestaña
«CRONOGRAMA DE PROJECT» a las partidas del presupuesto. El servidor dice qué se
escribe y la hoja lo escribe de una vez."""
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

from odoo.addons.al_construction_planner.models.construction_partida import normalize_name

from .budget_sheet import SHEET_LAYOUT, text_of
from .excel_sheet import all_keys
from .project_rows import groups_of, number_text, passage, signature
from .project_schedule_sheet import PROJECT_SHEET
from .sheet_work import keyed_rows

#: Una persona pasa el cronograma a la vez.
PASS_TIME = timedelta(minutes=1)


class ConstructionPartida(models.Model):
    _inherit = 'construction.partida'

    def _construction_sheet_label(self):
        """La partida como la guarda una fila de la hoja."""
        self.ensure_one()
        uom = self.uom_id.name or ''
        return {'name': self.name, 'uom': uom,
                'label': ' · '.join(filter(None, [self.name, uom, self.code]))
                if self.state == 'approved' else ''}


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    # Quién está pasando el cronograma a PRESUPUESTO y desde cuándo.
    construction_passage_uid = fields.Many2one('res.users', readonly=True, copy=False)
    construction_passage_date = fields.Datetime(readonly=True, copy=False)

    def _construction_passage_order(self):
        self.ensure_one()
        self.check_access('write')
        order = self._construction_schedule_order()
        if not order:
            raise UserError(self.env._('Solo la hoja de presupuesto recibe el cronograma.'))
        order.check_access('read')
        if order._construction_offer_locked():
            raise UserError(self.env._(
                'La cotización ya está confirmada: el cronograma no pasa a PRESUPUESTO.'))
        return order

    def _construction_passage_rows(self, sheets):
        """(filas del cronograma, filas de PRESUPUESTO)."""
        Project = self.env['project.project']
        rows = Project._construction_project_previous(sheets)
        for row in rows:
            if text_of(row.get('state')) in ('Elija la partida', 'Por confirmar'):
                raise UserError(self.env._(
                    'Falta revisar la fila %s.', number_text(row['number'])))
        budget = [dict(row, title=text_of(row.get('state')) == 'Título',
                       catalog=text_of(row.get('partida_catalog')))
                  for row in keyed_rows(all_keys(sheets), 'PRESUPUESTO')
                  if text_of(row.get('item'))]
        return rows, budget

    def _construction_passage_match(self, wizard, groups):
        """La partida del catálogo de cada grupo y los que faltan homologar."""
        issues = []
        for group in groups:
            uom = wizard._uom(group['uom']) if group['uom'] else False
            record, _match = wizard._homologation_match(
                group['partida'], group['catalog'], uom)
            group['partida_record'] = record
            if not record:
                issues.append({
                    'kind': 'answer', 'sheet': PROJECT_SHEET, 'row': group['rows'][0]['_row'],
                    'item': '', 'name': group['partida'], 'uom': uom, 'partida': record,
                    'reason': '', 'number': number_text(group['rows'][0]['number'])})
        return issues

    def _construction_passage_catalog(self, sheets):
        """``catalog(grupo)`` para ``passage``."""
        apus = {text_of(row.get('code')) for row in keyed_rows(sheets, 'APU')}

        def catalog(group):
            record = group['partida_record']
            if not record:
                return {'name': group['partida'], 'uom': group['uom'], 'label': '', 'apu': '',
                        'specialty': '', 'group': '', 'group_code': '', 'whole': False}
            recipe = record.recipe_id
            return dict(
                record._construction_sheet_label(),
                specialty=record.specialty_account_id.name or '',
                group=record.group_id.name or '', group_code=record.group_id.code or '',
                # El APU base, si está en la biblioteca de la hoja.
                apu='%s · %s' % (recipe.name, recipe.code)
                if recipe.code and recipe.code in apus else '',
                whole=record.uom_id.construction_is_global)
        return catalog

    @api.model
    def _construction_passage_ungrouped(self, groups):
        """Las partidas reconocidas que no tienen sub-especialidad, con las que se
        les puede poner (paquete 30, correcciones, punto 2)."""
        rows = {}
        for group in groups:
            record = group['partida_record']
            # Una propuesta la completa quien la resuelve.
            if record.state != 'approved' or record.group_id:
                continue
            [option] = record._construction_options()
            if option['groups']:
                numbers = rows.setdefault(record.id, dict(option, numbers=[]))['numbers']
                numbers += [number_text(row['number']) for row in group['rows']]
        return [dict(row, number=', '.join(row.pop('numbers'))) for row in rows.values()]

    def _construction_passage_complete(self, order, groups, sections):
        """Guarda en el catálogo las sub-especialidades elegidas en la ventana."""
        chosen = {section['partida_id']: section['group_id'] for section in sections}
        Group = self.env['construction.partida.group']
        for row in self._construction_passage_ungrouped(groups):
            group = Group.browse(chosen.get(row['id']) or []).exists()
            if not group:
                raise UserError(self.env._(
                    'Elija la sub-especialidad de «%s» antes de pasarla.', row['name']))
            self.env['construction.partida'].browse(row['id'])._construction_complete_group(
                group, self.env._('la cotización %s', order.name))

    def _construction_passage_wizard(self):
        # sudo: como «Validar», la revisión lee recetas y cuentas que quien
        # presupuesta no administra; el permiso ya se comprobó.
        document_sudo = self.sudo()
        order_sudo = document_sudo._construction_schedule_order()
        return self.env['construction.budget.book.wizard'].sudo().create({
            'sale_order_id': order_sudo.id, 'project_id': order_sudo.project_id.id,
            'target': 'budget', 'spreadsheet_id': self.id})

    def construction_passage_review(self, sheets):
        """La ventana del botón: qué entra, qué ya estaba, qué se junta, qué no
        pasa y los nombres por homologar. No escribe nada."""
        self._construction_passage_order()
        rows, budget = self._construction_passage_rows(sheets)
        wizard = self._construction_passage_wizard()
        groups = groups_of(rows)
        issues = self._construction_passage_match(wizard, groups)
        found = {id(group['rows'][0]): group['partida_record'] for group in groups}
        catalog = self._construction_passage_catalog(sheets)
        result = passage(rows, budget, lambda group: catalog(dict(
            group, partida_record=found[id(group['rows'][0])])))
        data = wizard._homologation_data(
            {'catalog_issues': issues, 'partidas': [], 'titles': {}})
        numbers = {issue['row']: issue['number'] for issue in issues}
        for row in data['rows']:
            row['number'] = ', '.join(numbers[place['row']] for place in row['places'])
        wizard.unlink()
        charged = {number_text(row['number']) for group in groups
                   for row in group['rows'] + group['activities']}
        return {
            'new': result['new'], 'known': result['known'], 'titles': result['titles'],
            'joined': [{'name': group['name'], 'numbers': [
                number_text(row['number']) for row in group['rows']]}
                for group in result['joined']],
            'free': len({number_text(row['number']) for row in rows
                         if text_of(row.get('what')) in ('Control', 'No va')} - charged),
            'orphans': ['%s %s' % (row['item'], row['name']) for row in result['orphans']],
            'homologation': data,
            'ungrouped': self._construction_passage_ungrouped(groups),
        }

    def construction_passage(self, sheets, answers=(), sections=()):
        """«Pasar»: guarda lo homologado y lo confirmado, y devuelve lo que la
        hoja escribe.

        :param sections: ``[{'partida_id', 'group_id'}]``, la sub-especialidad de
            las del catálogo que no la tienen.
        :return: ``{'updates', 'inserts', 'rows': [{'row', 'values', 'item'}],
            'done', 'partidas', 'new', 'known'}``
        """
        order = self._construction_passage_order()
        self._construction_passage_claim()
        rows, budget = self._construction_passage_rows(sheets)
        wizard = self._construction_passage_wizard()
        applied = wizard._homologation_apply(answers) if answers else {}
        by_name = {(normalize_name(answer['name']), answer.get('uom_id') or False):
                   applied[answer['key']] for answer in answers}
        groups = groups_of(rows)
        for group in groups:
            uom = wizard._uom(group['uom']) if group['uom'] else False
            value = by_name.get((normalize_name(group['partida']), uom and uom.id or False))
            if value and not group['catalog']:
                for row in group['rows']:
                    row.update(partida=value['name'], uom=value['uom'],
                               catalog=value['partida_catalog'])
        # Homologadas, dos filas pueden ser ya la misma partida.
        groups = groups_of(rows)
        if self._construction_passage_match(wizard, groups):
            raise UserError(self.env._('Falta homologar partidas: responda cada una.'))
        wizard.unlink()
        self._construction_passage_complete(order, groups, sections or ())
        found = {id(group['rows'][0]): group['partida_record'] for group in groups}
        catalog = self._construction_passage_catalog(sheets)
        result = passage(rows, budget, lambda group: catalog(dict(
            group, partida_record=found[id(group['rows'][0])])))
        self._construction_passage_remember(order, result['groups'], found)
        written, passed = [], set()
        for group in result['groups']:
            record = group['record']
            for row in group['rows']:
                passed.add(row['_row'])
                written.append({'row': row['_row'], 'item': group['code'], 'values': {
                    'partida': record['name'], 'uom': record['uom'], 'catalog': record['label'],
                    'confirmed': 'TRUE', 'passed': signature(
                        text_of(row['what']), record['name'], record['uom'], row['start'],
                        row['end'])}})
        for row in rows:
            # Dejó de ser partida: ya no se compara con lo que pasó.
            if row['_row'] not in passed and text_of(row.get('passed')):
                written.append({'row': row['_row'], 'item': '', 'values': {'passed': ''}})
        today = fields.Date.context_today(self).strftime('%d/%m/%Y')
        return {
            'updates': result['updates'], 'inserts': result['inserts'], 'rows': written,
            'done': self.env._('%(day)s · %(count)s partidas', day=today,
                               count=len(result['groups'])),
            'new': result['new'], 'known': result['known'],
            'partidas': self._construction_partida_list(),
        }

    def _construction_passage_claim(self):
        """Dos personas en la hoja: pasa una y la otra la espera."""
        # sudo: solo se anota quién lo está pasando.
        document_sudo = self.sudo()
        self.env.cr.execute(SQL(
            'SELECT id FROM documents_document WHERE id = %s FOR UPDATE', self.id))
        document_sudo.invalidate_recordset(
            ['construction_passage_uid', 'construction_passage_date'])
        now, other = fields.Datetime.now(), document_sudo.construction_passage_uid
        if other and other != self.env.user and \
                now - document_sudo.construction_passage_date < PASS_TIME:
            raise UserError(self.env._(
                '%s está pasando el cronograma a PRESUPUESTO. Espere un momento.', other.name))
        document_sudo.write({'construction_passage_uid': self.env.uid,
                             'construction_passage_date': now})

    @api.model
    def _construction_passage_remember(self, order, groups, found):
        """Las actividades confirmadas, para el siguiente cronograma; la que va
        en varias partidas no dice cuál es."""
        partidas, unclear = {}, set()
        for group in groups:
            for row in group['rows']:
                name = text_of(row.get('name'))
                key = normalize_name(name)
                record = found[id(group['rows'][0])]
                if key in partidas and partidas[key][1] != record:
                    unclear.add(key)
                partidas[key] = (name, record)
        self.env['construction.partida.equivalence']._construction_remember(
            order.company_id, dict(value for key, value in partidas.items()
                                   if key not in unclear))

    @api.model
    def _construction_passage_items(self, sheets):
        """``{N° de Project: [ítem]}`` de lo que ya pasó a PRESUPUESTO; vacío si
        el cronograma quedó solo como consulta."""
        result = {}
        for group in groups_of(self.env['project.project']._construction_project_previous(
                sheets or {})):
            item = next(iter(group['items']), '')
            if not item or not any(text_of(row.get('passed')) for row in group['rows']):
                continue
            for row in group['rows'] + group['activities']:
                items = result.setdefault(number_text(row['number']), [])
                if item not in items:
                    items.append(item)
        return result

    def construction_partida_suggest(self, name):
        """Las etiquetas de LISTAS de las partidas parecidas a ``name``, para
        abrir la lista de su fila."""
        self.ensure_one()
        self.check_access('read')
        order = self._construction_order()
        company = self.construction_project_id.company_id or order.company_id or self.env.company
        Partida = self.env['construction.partida']
        if not Partida._construction_homologation_applies(company):
            return []
        return [partida._construction_sheet_label()['label'] for partida in
                Partida._construction_suggest(name, None, company, order.partner_id)]

    # ------------------------------------------------------------------
    # Validar
    # ------------------------------------------------------------------
    def action_construction_validate(self, sheets):
        result = super().action_construction_validate(sheets)
        if not self._construction_schedule_order() or not sheets.get(PROJECT_SHEET):
            return result
        wrong, waiting = [], 0
        for row in keyed_rows(sheets, PROJECT_SHEET):
            state = text_of(row.get('state'))
            if not text_of(row.get('number')):
                continue
            if state.startswith(('Cambió', 'Se borró')):
                wrong.append([PROJECT_SHEET, row['_row'], 'Estado', '%s: %s' % (
                    text_of(row.get('name')), state), self.env._('Error')])
            elif state and not state.startswith('En '):
                waiting += 1
        result['rows'] = wrong + result['rows']
        result['errors'] += len(wrong)
        if wrong:
            # La hoja con errores no queda validada.
            self._construction_set_state(
                'imported' if self.construction_sheet_state == 'imported' else 'draft',
                construction_validate_errors=result['errors'])
            result['state'] = self._construction_state_label()
        if waiting:
            result['rows'].append([PROJECT_SHEET, '', '', self.env._(
                'El cronograma de Project tiene %s filas sin pasar a PRESUPUESTO.', waiting),
                self.env._('Aviso')])
            result['warnings'] += 1
        return result

    def _construction_send_sheet_names(self):
        names = super()._construction_send_sheet_names()
        if self._construction_by_levels() and self._construction_schedule_order():
            names.append(PROJECT_SHEET)
        return names


class ConstructionProjectScheduleWizard(models.TransientModel):
    _inherit = 'construction.project.schedule.wizard'

    def _construction_quote_sheet(self):
        """La hoja de presupuesto que ya tiene la cotización."""
        # sudo: solo se pregunta con qué plantilla se hizo.
        return self.env['documents.document'].sudo().search([
            ('construction_sale_order_id', '=', self.sale_order_id.id),
            ('construction_source_id', '=', False), ('construction_budget_role', '=', 'sale'),
            ('handler', '=', 'spreadsheet')], limit=1) if self.sale_order_id \
            else self.env['documents.document']

    @api.depends('sale_order_id.construction_work_week',
                 'sale_order_id.construction_holiday_mode',
                 'sale_order_id.construction_day_off_ids', 'sale_order_id', 'data')
    def _compute_order_note(self):
        super()._compute_order_note()
        for wizard in self:
            sheet_sudo = wizard._construction_quote_sheet()
            if sheet_sudo and (sheet_sudo.construction_sheet_layout or 0) < SHEET_LAYOUT:
                wizard.order_note = '\n'.join(filter(None, [self.env._(
                    'La hoja de presupuesto usa una plantilla anterior: ábrala y use '
                    '«Planificación de obra › Actualizar a la plantilla vigente…» antes de '
                    'cargar.'), wizard.order_note]))
            order = wizard.sale_order_id
            if not order or not wizard.can_load or order.construction_work_week:
                continue
            check = self.env['construction.schedule.file']._check(
                wizard.data, order._construction_work_days())
            total = check['ok'] + check['later'] + len(check['review'])
            if check['review']:
                wizard.order_note = '\n'.join(filter(None, [self.env._(
                    'Calendario de la obra: el de la compañía, %(week)s. %(wrong)s de %(total)s '
                    'fechas no coinciden con Project: revíselo con «Cambiar calendario» antes de '
                    'cargar.', week=order._construction_calendar_summary(False, False)['week'],
                    wrong=len(check['review']), total=total), wizard.order_note]))

    def action_load(self):
        """Al terminar, la hoja en la pestaña del cronograma."""
        self.ensure_one()
        if not self.sale_order_id:
            return super().action_load()
        sheet_sudo = self._construction_quote_sheet()
        if sheet_sudo and (sheet_sudo.construction_sheet_layout or 0) < SHEET_LAYOUT:
            raise UserError(self.env._(
                'La hoja de presupuesto usa una plantilla anterior. Ábrala y use '
                '«Planificación de obra › Actualizar a la plantilla vigente…»; después, cargue '
                'el cronograma.'))
        super().action_load()
        action = self.sale_order_id.action_construction_open_budget_sheet()
        action['params'] = dict(action.get('params') or {}, construction_sheet=PROJECT_SHEET)
        return action
