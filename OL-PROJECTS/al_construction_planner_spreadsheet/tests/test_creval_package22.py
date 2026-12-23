# -*- coding: utf-8 -*-
"""Paquete 22 de CREVAL: la hoja de planificación completa (CR-167), los ítems
del Excel (CR-168) y lo que se corrige en la hoja."""
import json
import uuid

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, no_retry, tagged

from odoo.addons.al_construction_planner_sale.tests.tienda_common import (
    TIENDA, TiendaMixin,
)
from odoo.addons.al_construction_planner_spreadsheet.models.project_project import OBRA_LABELS

from .sede_common import COMPLETE, FULL, SEDE, SedeCommon
from .test_creval_package14_levels import TABS


def _tabs(document):
    return {sheet['name']: sheet for sheet in
            json.loads(document._get_spreadsheet_serialized_snapshot())['sheets']}


@tagged('post_install', '-at_install')
class TestCrevalPackage22Session(SedeCommon):

    def _message(self, kind, base, data=None):
        revision = str(uuid.uuid4())
        message = {'type': kind, 'serverRevisionId': base, 'nextRevisionId': revision,
                   'version': 1}
        if kind == 'SNAPSHOT':
            message['data'] = dict(data, revisionId=revision)
        else:
            message.update(clientId='zz', commands=[], timestamp=0)
        return message

    def _browser_setup(self, document, user):
        """Lo que hace la sesión del navegador al abrir la hoja por armar:
        devuelve su revisión y la copia que se queda en memoria."""
        document = document.with_user(user)
        memory = json.loads(document.sudo()._get_spreadsheet_serialized_snapshot())
        base = document.current_revision_uuid
        action = document.construction_plan_sheet_setup(memory, self._sede_sheets())
        return document, base, memory, action

    def test_cr167_old_session_cannot_write(self):
        """La sesión que armó la hoja se cierra y guarda su copia: no entra. Lo
        que se escribe en la hoja ya armada, sí."""
        self._sell()
        self.order.company_id = self.env.company
        document = self._browser_plan('Hoja ZZ-SEDE sesión')
        self.assertTrue(document.construction_plan_setup)
        document, base, memory, action = self._browser_setup(document, self.planner)
        self.assertFalse(document.construction_plan_setup)
        self.assertEqual(action['params']['construction_sheet'], 'CRONOGRAMA')
        self.assertIn('CRONOGRAMA', _tabs(document.sudo()))
        for kind in ('SNAPSHOT', 'REMOTE_REVISION'):
            self.assertFalse(document.dispatch_spreadsheet_message(
                self._message(kind, base, memory)), kind)
            self.assertIn('CRONOGRAMA', _tabs(document.sudo()))
        # La sesión nueva escribe, y otra que parte de esa revisión también.
        first = self._message('REMOTE_REVISION', document.current_revision_uuid)
        self.assertTrue(document.dispatch_spreadsheet_message(first))
        self.assertTrue(document.dispatch_spreadsheet_message(
            self._message('REMOTE_REVISION', first['nextRevisionId'])))
        # La segunda pestaña que abrió la hoja por armar no la rehace.
        data = document.sudo().spreadsheet_data
        document.construction_plan_sheet_setup(memory, self._sede_sheets())
        self.assertEqual(document.sudo().spreadsheet_data, data)

    def test_cr167_upgrade_leaves_sessions_behind(self):
        self._sell()
        self.order.company_id = self.env.company
        document = self._sede_plan().with_user(self.planner)
        base = document.current_revision_uuid
        memory = json.loads(document.sudo()._get_spreadsheet_serialized_snapshot())
        document.construction_budget_upgrade(self._sede_sheets(schedule={}), {'sheets': []})
        self.assertNotEqual(document.current_revision_uuid, base)
        self.assertFalse(document.dispatch_spreadsheet_message(
            self._message('SNAPSHOT', base, memory)))

    def _rebuild(self, sheets):
        document = self._sede_plan().with_user(self.planner)
        before = len(document.construction_versions())
        action = document.construction_plan_rebuild(sheets, {'sheets': []})
        self.assertEqual(action['params']['construction_sheet'], 'CRONOGRAMA')
        self.assertEqual(len(document.construction_versions()), before + 1)
        tabs = _tabs(document.sudo())
        for name in ('OBRA', 'PRESUPUESTO', 'CRONOGRAMA', 'CONTRATAS', 'CONTROL'):
            self.assertIn(name, tabs)
        cells = tabs['CRONOGRAMA']['cells']
        columns = {}
        for ref, value in cells.items():
            if ref[-1] == '1' and ref[:-1].isalpha():
                columns[value] = ref[:-1]
        return {cells['A%s' % row]: {header: cells.get('%s%s' % (letter, row))
                                     for header, letter in columns.items()}
                for row in range(2, 60) if cells.get('A%s' % row)}

    def test_cr167_rebuild_without_schedule(self):
        """Sin CRONOGRAMA: lo escrito en PRESUPUESTO pasa por su ítem."""
        self._sell()
        self.order.company_id = self.env.company
        rows = self._rebuild(self._sede_sheets())
        self.assertEqual(rows['01.01.01']['Inicio fijo'], '2026-12-07')
        self.assertNotEqual(rows['01.01.01']['Confirmada'], 'TRUE')
        self.assertEqual(rows['01.01.01']['Modalidad final'], 'Contrata solo de mano de obra')
        self.assertEqual(len(rows), len(SEDE))

    def test_cr167_rebuild_keeps_the_schedule(self):
        """Con CRONOGRAMA: conserva tramos, lo fuera de la venta y lo confirmado."""
        self._sell()
        self.order.company_id = self.env.company
        rows = self._rebuild(self._sede_sheets(schedule={
            '01.01.01.01': {'name': 'Tramo 1', 'site_qty': 300, 'partner': 'CONTRATISTA ZZ-1',
                            'fixed': '2026-12-14', 'days': 5},
            '01.01.01.02': {'name': 'Tramo 2', 'site_qty': 300, 'partner': 'CONTRATISTA ZZ-2'},
            '01.02.02': {'name': 'Contrapiso nivelado', 'uom': 'm²', 'site_qty': 500,
                         'unit_cost': 22, 'fixed': '2027-01-11', 'days': 6}}))
        self.assertEqual(rows['01.01.01.01']['Contratista'], 'CONTRATISTA ZZ-1')
        self.assertEqual(rows['01.01.01.01']['Confirmada'], 'TRUE')
        self.assertEqual(rows['01.01.01.02']['Metrado de obra'], '300')
        self.assertEqual(rows['01.02.02']['Costo unitario'], '22')
        self.assertEqual(rows['01.02.02']['Días'], '6')

    def test_cr167_rebuild_only_plan(self):
        document = self._sell()
        with self.assertRaises(UserError):
            document.construction_plan_rebuild({}, {'sheets': []})


class TiendaCommon(TiendaMixin, SedeCommon):
    """La cotización de ZZ-TIENDA, importada de su Excel por quien cotiza."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.construction_worksheet_rows = 60

    def _import_tienda(self):
        self._tienda_uoms()
        wizard = self._tienda_wizard(self.order)
        wizard.action_preview()
        wizard.action_import()
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        document = self._document('sale')
        document.name = 'Hoja ZZ-TIENDA (test)'
        self.env.ref('base.user_admin').write({
            'company_ids': [(4, self.order.company_id.id)],
            'company_id': self.order.company_id.id})
        return document


@tagged('post_install', '-at_install')
class TestCrevalPackage22Screen(TiendaCommon, HttpCase):

    def _check_sheet(self, name):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=120000'
            '&filter=@al_construction_planner_spreadsheet/sheet/%s' % name,
            '', '', login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded')

    @no_retry
    def test_cr168_sheet(self):
        self.order.company_id = self.env.company
        document = self._import_tienda()
        tax = self.env['account.tax'].create({
            'name': 'IGV 18 % (test)', 'amount': 18, 'type_tax_use': 'sale',
            'company_id': self.env.company.id})
        self.order.order_line.filtered(lambda line: not line.display_type).tax_ids = tax
        self.assertAlmostEqual(self.order.amount_total, 34953.02, 2)
        self._check_sheet('tienda')
        # CR-170, criterio 5: el pie, al pasar la hoja.
        wizard = self.env['construction.budget.book.wizard'].search(
            [('spreadsheet_id', '=', document.id)], order='id desc', limit=1)
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        lines = {line.construction_line_role: line for line in self.order.order_line}
        for role in ('overhead', 'profit'):
            lines[role].tax_ids = tax
        self.assertAlmostEqual(lines['overhead'].price_subtotal, 2369.70, 2)
        self.assertAlmostEqual(lines['profit'].price_subtotal, 2073.48, 2)
        self.assertAlmostEqual(self.order.amount_untaxed, 34064.38, 2)
        self.assertAlmostEqual(self.order.amount_tax, 6131.59, 2)
        self.assertAlmostEqual(self.order.amount_total, 40195.97, 2)
        self.assertEqual(self.order.construction_budget_sheet_state, 'passed')

    def _catalog_accounts(self):
        """Plantilla en modo Catálogo con cuentas para 5 de los 8 títulos: faltan
        las de 1, 1.01 y 2.10."""
        env = self.env
        self.order.company_id = env.company
        plans = env['account.analytic.plan'].create([
            {'name': 'Especialidad ZZ (test)'}, {'name': 'Sub-especialidad ZZ (test)'},
            {'name': 'Otro plan ZZ (test)'}])
        template = self.project.construction_level_template_id
        levels = template.line_ids.sorted(lambda line: (line.sequence, line.id))[:2]
        for level, plan in zip(levels, plans):
            level.write({'analytic_plan_id': plan.id, 'analytic_mode': 'catalog'})
        env.company.construction_level_template_id = template
        first = ['ARQUITECTURA', 'INSTALACIONES ELÉCTRICAS', 'OBRAS PROVISIONALES']
        second = ['TABIQUERÍA DE DRYWALL', 'PISOS', 'SALIDAS ELÉCTRICAS', 'SSOMA', 'VARIOS ZZ']
        env['account.analytic.account'].create(
            [{'name': name, 'plan_id': plans[0].id} for name in first] +
            [{'name': name, 'plan_id': plans[1].id} for name in second] +
            [{'name': 'OTROS archivada', 'plan_id': plans[1].id, 'active': False},
             {'name': 'OTROS ajena', 'plan_id': plans[2].id}])
        return levels

    @no_retry
    def test_cr169_window(self):
        self._catalog_accounts()
        document = self._import_tienda()
        self.assertTrue(document._get_spreadsheet_metadata()['construction_catalog_levels'])
        self.order.action_confirm()
        self.project.construction_sale_order_id = self.order
        self.project.action_construction_open_plan_sheet()
        self._document('plan').name = 'Plan ZZ-TIENDA (test)'
        self._check_sheet('title_accounts')
        self._check_sheet('tienda')
        # CR-171, con la misma obra.
        self._document('plan').name = 'Plan ZZ-TIENDA contratistas'
        self._check_sheet('contractors')
        # Criterio 5: guardadas, se proponen en el siguiente presupuesto.
        aliases = self.env['construction.level.account.alias'].search(
            [('company_id', '=', self.env.company.id)])
        self.assertEqual({alias.name: alias.account_id.name for alias in aliases}, {
            TIENDA[0][1]: 'OBRAS PROVISIONALES', TIENDA[1][1]: 'SSOMA', 'OTROS': 'VARIOS ZZ'})


@tagged('post_install', '-at_install')
class TestCrevalPackage22Titles(TiendaCommon):

    _catalog_accounts = TestCrevalPackage22Screen._catalog_accounts

    def _with_accounts(self, sheets, accounts):
        """``accounts`` = {ítem del título: (clave, cuenta)} en PRESUPUESTO."""
        keys = [column[0] for column in TABS['PRESUPUESTO'][0]]
        for row in sheets['PRESUPUESTO']:
            key, account = accounts.get(row[0] if keys[0] == 'item' else row[keys.index('item')]
                                        if len(row) > 1 else '', (None, None))
            if key:
                row[keys.index(key)] = account
        return sheets

    def test_cr169_plan_and_analytics(self):
        """En la venta es un aviso; en la planificación, un error que el
        residente resuelve allí mismo. La cuenta llega a la analítica."""
        levels = self._catalog_accounts()
        self._sell()
        validate = lambda document, user, sheets: document.with_user(  # noqa: E731
            user).action_construction_validate(sheets)
        sale = validate(self._document('sale'), self.budgeter, self._sede_sheets())
        self.assertEqual((sale['errors'], sale['catalog_titles']), (0, 7))
        document = self._sede_plan()
        sheets = lambda: self._sede_sheets(schedule=COMPLETE)  # noqa: E731
        plan = validate(document, self.planner, sheets())
        self.assertEqual((plan['errors'], plan['catalog_titles']), (7, 7))
        self.assertIn('Elija la cuenta con «Elegir cuentas».', plan['rows'][0][3])
        data = document.with_user(self.planner).construction_catalog_titles(sheets())
        self.assertEqual(len(data['titles']), 10)
        accounts = {}
        for title in data['titles']:
            choice = data['choices'][title['depth']][title['depth']]
            accounts[title['item']] = (
                ('specialty_catalog', 'subspecialty_catalog')[title['depth']], choice['text'])
        result = document.with_user(self.planner).action_construction_send_to_planner(
            self._with_accounts(sheets(), accounts), 'plan')
        wizard = self.env['construction.budget.book.wizard'].with_user(self.planner).browse(
            result['res_id'])
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        plan = self.env['construction.resource.plan'].search(
            [('project_id', '=', self.project.id)], order='id desc', limit=1)
        wanted = {str(self.env['project.task']._construction_catalog_account(
            level, accounts[item][1]).id) for level, item in zip(levels, ('01', '01.01'))}
        line = plan.line_ids.filtered(lambda one: one.task_id.construction_item == '01.01.01')[:1]
        self.assertTrue(line)
        self.assertLessEqual(wanted, set(','.join(line.analytic_distribution).split(',')))

    def test_cr169_suggestion_and_memory(self):
        levels = self._catalog_accounts()
        Alias = self.env['construction.level.account.alias']
        company, level = self.env.company, levels[1]
        accounts = level._construction_catalog_accounts(company)
        self.assertEqual(sorted(accounts.mapped('name')), sorted(
            ['TABIQUERÍA DE DRYWALL', 'PISOS', 'SALIDAS ELÉCTRICAS', 'SSOMA', 'VARIOS ZZ']))
        suggest = lambda name: Alias._construction_suggest(level, name, accounts, company).name  # noqa: E731
        self.assertEqual(suggest('OBRAS PROVISIONALES Y SSOMA'), 'SSOMA')
        self.assertEqual(suggest('Salida eléctrica'), 'SALIDAS ELÉCTRICAS')
        self.assertFalse(suggest('OTROS'))
        # Lo elegido antes manda sobre el parecido; un solo registro por título.
        other = accounts.filtered(lambda account: account.name == 'VARIOS ZZ')
        document = self._import_tienda().with_user(self.budgeter)
        for account in (accounts[0], other):
            document.construction_catalog_remember(
                [{'depth': 1, 'name': 'Obras provisionales y SSOMA', 'account': account.id}])
        self.assertEqual(suggest('OBRAS  PROVISIONALES Y SSOMA'), 'VARIOS ZZ')
        self.assertEqual(Alias.search_count([('level_id', '=', level.id)]), 1)
        # Ni una cuenta de otro plan ni la configuración, para quien cotiza.
        foreign = self.env['account.analytic.account'].search([('name', '=', 'OTROS ajena')])
        with self.assertRaises(UserError):
            document.construction_catalog_remember(
                [{'depth': 1, 'name': 'OTROS', 'account': foreign.id}])
        with self.assertRaises(AccessError):
            Alias.with_user(self.budgeter).search([]).write({'account_id': accounts[0].id})


@tagged('post_install', '-at_install')
class TestCrevalPackage22Contractors(TiendaCommon):

    def test_cr171_the_title_makes_no_contract(self):
        """Criterio 7: el envío lee las partidas; el título solo guarda lo
        elegido. Punto 9: la que tiene orden se señala."""
        self._sell()
        document = self._sede_plan()
        schedule = dict(COMPLETE, **{'01.01': {'mode': FULL, 'partner': 'CONTRATISTA ZZ-2'}})
        sheets = self._sede_sheets(schedule=schedule)
        result = document.with_user(self.planner).action_construction_send_to_planner(sheets, 'plan')
        wizard = self.env['construction.budget.book.wizard'].with_user(self.planner).browse(
            result['res_id'])
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        plan = self.project._construction_current_plan()
        lines = plan.line_ids.filtered(lambda line: line.resource_type == 'contract')
        partners = {line.task_id.construction_item: line.partner_id.name for line in lines}
        self.assertNotIn('01.01', partners)
        self.assertEqual(partners['01.01.01'], 'CONTRATISTA ZZ-1')
        self.assertEqual(self.project._construction_ordered_items(), [])
        lines.filtered(lambda line: line.task_id.construction_item == '01.01.01').qty_executed = 1
        self.assertEqual(self.project._construction_ordered_items(), ['01.01.01'])
        data = document.with_user(self.planner)._get_spreadsheet_metadata()
        self.assertEqual(data['construction_ordered_items'], ['01.01.01'])

    def test_cr172_worksheet(self):
        """Al validar, la unidad desconocida de una partida fuera de la venta se
        elige y no vuelve a salir; tampoco en el libro de Excel."""
        self._sell()
        self._tienda_uoms()
        document = self._sede_plan().with_user(self.planner)
        sheets = self._sede_sheets(schedule=COMPLETE)
        keys = [column[0] for column in TABS['PRESUPUESTO'][0]]
        self.assertEqual(document.action_construction_validate(sheets)['unknown_uoms'], [])
        row = next(row for row in sheets['PRESUPUESTO'] if len(row) > 1 and row[
            keys.index('item')] == '02.01.01')
        row[keys.index('uom')] = 'PLG2'
        result = document.action_construction_validate(sheets)
        [unit] = result['unknown_uoms']
        self.assertEqual((unit['name'], unit['line_count']), ('PLG2', 1))
        self.assertIn('02.01.01', unit['first_row'])
        self.assertTrue(result['errors'])
        self.assertIn(unit['suggested_id'], [one['value'] for one in document.construction_uom_choices()])
        document.construction_uom_remember([{'text': 'PLG2', 'uom': unit['suggested_id']}])
        self.assertEqual(document.action_construction_validate(sheets)['unknown_uoms'], [])


@tagged('post_install', '-at_install')
class TestCrevalPackage22Pending(TiendaCommon):
    """CR-170: la cotización dice si lo que tiene es lo de su hoja."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order.company_id = cls.env.company
        cls.order.user_id = cls.budgeter

    def _edit(self, document, *commands, kind='REMOTE_REVISION', **values):
        """Una edición de la hoja, como la manda el navegador; pasa un minuto."""
        revision = str(uuid.uuid4())
        self.assertTrue(document.with_user(self.budgeter).dispatch_spreadsheet_message(dict({
            'type': kind, 'serverRevisionId': document.current_revision_uuid,
            'nextRevisionId': revision, 'version': 1, 'clientId': 'zz', 'timestamp': 0,
            'commands': list(commands)}, **values)))
        self.env.flush_all()
        self.env.cr.execute("UPDATE spreadsheet_revision SET create_date = "
                            "now() at time zone 'utc' + interval '1 minute' "
                            "WHERE revision_uuid = %s", [revision])
        self.env.invalidate_all()
        return revision

    def _cell(self, sheet, col, row, content):
        return {'type': 'UPDATE_CELL', 'sheetId': sheet, 'col': col, 'row': row, 'content': content}

    def _obra(self, label, value):
        return self._cell('sheet_obra', 1, OBRA_LABELS.index(label), value)

    def test_cr170_state_and_control(self):
        order = self.order.with_user(self.budgeter)
        self.assertFalse(order.construction_budget_sheet_state)
        document = self._import_tienda()
        # Criterios 1 y 7: abrir, validar y cambiar el ancho no son cambios.
        self.env.invalidate_all()
        self.assertEqual(order.construction_budget_sheet_state, 'passed')
        self._edit(document, self._cell('sheet_errores', 0, 0, 'Validada'),
                   {'type': 'RESIZE_COLUMNS_ROWS', 'sheetId': 'sheet_presupuesto'},
                   {'type': 'UPDATE_CELL', 'sheetId': 'sheet_presupuesto', 'col': 1, 'row': 3,
                    'format': '0.00'})
        self.assertEqual(order.construction_budget_sheet_state, 'passed')
        self.assertFalse(order.construction_budget_sheet_warning)
        # Criterio 2: los dos porcentajes, nombrados.
        self._edit(document, self._obra('Gastos generales %', '8'))
        last = self._edit(document, self._obra('Utilidad %', '7'))
        self.assertEqual(order.construction_budget_sheet_state, 'pending')
        self.assertIn('En la pestaña OBRA: Gastos generales 8 % y Utilidad 7 %, sin líneas en la '
                      'cotización.', order.construction_budget_sheet_warning)
        # Lo deshecho no cuenta.
        self._edit(document, kind='REVISION_UNDONE', undoneRevisionId=last)
        self.assertNotIn('Utilidad', order.construction_budget_sheet_warning)
        self._edit(document, kind='REVISION_REDONE', redoneRevisionId=last)
        self.assertIn('Utilidad 7 %', order.construction_budget_sheet_warning)
        # Criterio 3: «Detener».
        self.env.company.construction_pending_sheet_policy = 'stop'
        for check in (order.action_confirm, order._sale_approval_check_request):
            with self.assertRaises(UserError) as caught:
                check()
            self.assertIn('• Gastos generales 8 % y Utilidad 7 % en OBRA', str(caught.exception))
            self.assertIn('Último envío: ninguno.', str(caught.exception))
        self.assertEqual(order.state, 'draft')
        # Rehacer la hoja no borra lo pendiente.
        data = json.loads(document._get_spreadsheet_serialized_snapshot())
        document._construction_restart_sheet(data)
        self.env.invalidate_all()
        self.assertEqual(order.construction_budget_sheet_state, 'pending')
        # Criterio 4: «Avisar».
        self.env.company.construction_pending_sheet_policy = 'warn'
        order._sale_approval_check_request()
        self.assertIn('tiene cambios que no están en la cotización', order.message_ids[0].body)
        order.sudo().action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_cr170_approver_and_pass(self):
        """Quien aprueba lo ve sin acceso a la hoja; pasada, el aviso se va."""
        approver = new_test_user(self.env, 'zz22_aprueba', name='Aprueba ZZ (test)',
                                 groups='sales_team.group_sale_salesman_all_leads')
        document = self._import_tienda()
        self._edit(document, self._obra('Gastos generales %', '8'))
        order = self.order.with_user(approver)
        self.assertEqual(order.construction_budget_sheet_state, 'pending')
        self.assertIn('Gastos generales 8 %', order.construction_budget_sheet_warning)
        document._construction_sent('Prueba')
        document.construction_send_date = '2099-01-01'
        self.env.invalidate_all()
        self.assertEqual(order.construction_budget_sheet_state, 'passed')
        # Criterio 6: otra edición, después del envío, vuelve a detener.
        document.construction_send_date = '2020-01-01'
        self.env.company.construction_pending_sheet_policy = 'stop'
        with self.assertRaises(UserError):
            self.order.with_user(self.budgeter).action_confirm()
        # Archivada por la copia guardada, la edición sigue contando.
        document.sudo().spreadsheet_revision_ids.active = False
        self.env.invalidate_all()
        self.assertEqual(order.construction_budget_sheet_state, 'pending')
