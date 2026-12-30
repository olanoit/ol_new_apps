# -*- coding: utf-8 -*-
"""Paquete 1.35: correcciones del requerimiento de fabricación.

Obra del paquete 1.33. Trabajan el encargado de corte, el de armado y la
jefatura de proyectos: ninguno es administrador."""
import json
import os
import re

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tests import HttpCase, tagged
from odoo.tools import file_open, file_path, format_date

from . import test_package_133_e1

REQUEST = 'construction.manufacturing.request'
MODULE = 'al_construction_planner_mrp_furniture'


class Package135(test_package_133_e1.Package133):

    def setUp(self):
        super().setUp()
        self.company.construction_block_board = True
        for user in (self.manager, self.asm_head, self.project_head):
            self.assertFalse(user.has_group('base.group_system'))

    def _space_ids(self, apartment, name=''):
        return self.request.space_task_ids.filtered(
            lambda s: s.construction_apartment_task_id.name == apartment
            and name in s.name).ids

    def _split(self, space_ids, date='2090-01-08'):
        result = self.as_manager.action_split(space_ids, date, 'Se entrega después')
        return self.env[REQUEST].browse(result['id'])

    def _card(self, request=None, user=None):
        card = (request or self.request).with_user(user or self.manager)
        card.invalidate_recordset()
        return card

    def _screens(self):
        """Las pantallas en cada estado: los datos de las pruebas del
        navegador (``request_135_data.js``) salen de aquí."""
        screens = {}
        self.as_manager.action_row_set('cut', self.board.id, 9)
        screens['analysis'] = self.as_manager.get_work_data()
        with self.env.cr.savepoint() as savepoint:
            self.as_manager.action_approve_and_request('2090-01-08', 'Merma alta')
            screens['pending'] = self.as_manager.get_work_data()
            savepoint.close(rollback=True)
        self.env.invalidate_all()
        self.as_manager.action_row_set('cut', self.board.id, 7)
        with self.env.cr.savepoint() as savepoint:
            self.as_manager.action_approve_and_request('2090-01-08')
            screens['requested'] = self.as_manager.get_work_data()
            savepoint.close(rollback=True)
        self.env.invalidate_all()
        new = self._split(self._space_ids('Dpto 302'))
        screens['merge'] = self.as_manager.get_merge_panel()
        self.as_manager.action_merge(new.id, 'Todo el piso se entrega junto')
        screens['merged'] = new.with_user(self.manager).get_work_data()
        self.request.with_user(self.project_head).sudo()._construction_cancel_drafts()
        screens['cancelled'] = self.as_manager.get_work_data()
        return json.loads(json.dumps(screens, default=str))

    def _board_views(self):
        Request = self.env[REQUEST].with_user(self.manager)
        views = Request.get_views([
            (self.env.ref('%s.construction_request_board_view_%s' % (MODULE, name)).id, name)
            for name in ('kanban', 'list', 'search')])
        fields = views['models'][REQUEST]['fields']
        used = {name for view in views['views'].values()
                for name in re.findall(r'<field name="(\w+)"', view['arch'])}
        return {
            'archs': {name: view['arch'] for name, view in views['views'].items()},
            'fields': {name: {key: fields[name][key] for key in (
                'type', 'string', 'selection', 'relation') if key in fields[name]}
                for name in sorted(used)}}

    def _cut_stages(self, request=None):
        request = request or self.request
        return request.space_task_ids.construction_stage_ids.filtered(
            lambda s: s.stage in request._stage_codes('cut'))


@tagged('post_install', '-at_install')
class TestPackage135Merge(Package135):
    """M135-01."""

    def _three(self):
        """Tres candidatos: uno por mueble y uno sin muebles propios."""
        first = self._split(self._space_ids('Dpto 302'))
        second = self._split(self._space_ids('Dpto 301', 'loset'), '2020-01-01')
        third = self.request.sudo().create({
            'project_id': self.request.project_id.id, 'plan_id': self.plan_126.id,
            'company_id': self.company.id, 'is_global': True, 'analysis_state': 'analysis',
            'space_task_ids': [Command.set(first.space_task_ids.ids)]})
        return first, second, third

    def test_the_chosen_one_is_merged(self):
        first, second, third = self._three()
        options = self.as_manager.get_merge_panel()['options']
        self.assertEqual([o['id'] for o in options], (first | second | third).ids)
        self.assertEqual(len({o['number'] for o in options}), 3, 'cada opción, la suya')
        self.assertIn('2 muebles · fecha 01/01, la más próxima', options[1]['result'])
        before = [(r.state, r.space_task_ids, r.material_ids) for r in first | third]
        self.as_manager.action_merge(second.id, 'Se cortan juntos')
        self.assertEqual((second.state, second.merged_into_id), ('cancel', self.request))
        self.assertEqual([(r.state, r.space_task_ids, r.material_ids) for r in first | third],
                         before, 'los otros no cambian')
        self.assertFalse((first | third).merged_into_id)

    def test_no_loop_hides_a_getter(self):
        """Un bucle con el nombre de un getter del componente repite siempre
        el mismo dato: ninguna plantilla del módulo lo hace."""
        checked = 0
        for folder in ('request_work', 'request_board'):
            root = file_path('%s/static/src/%s' % (MODULE, folder))
            scripts, templates = '', ''
            for name in sorted(os.listdir(root)):
                with file_open(os.path.join(root, name)) as source:
                    if name.endswith('.js'):
                        scripts += source.read()
                    elif name.endswith('.xml'):
                        templates += source.read()
            for body in re.split(r'\n(?:export )?class ', scripts)[1:]:
                body = body.split('\n}\n')[0]
                template = re.search(r'static template = "([^"]+)"', body)
                if not template:
                    continue
                getters = set(re.findall(r'\n    get (\w+)\(', body))
                markup = templates.split('t-name="%s"' % template[1])[1].split('t-name=')[0]
                names = set(re.findall(r't-(?:as|set)="(\w+)"', markup))
                self.assertFalse(names & getters, template[1])
                checked += 1
        self.assertGreater(checked, 15)


@tagged('post_install', '-at_install')
class TestPackage135Cancelled(Package135):
    """M135-02."""

    def _merged(self):
        new = self._split(self._space_ids('Dpto 302'))
        self.as_manager.action_merge(new.id, 'Todo el piso se entrega junto')
        return new

    def test_card(self):
        new = self._merged()
        for user in (self.manager, self.asm_head, self.project_head):
            card = self._card(new, user)
            self.assertEqual((card.board_approval, card.board_target_id),
                             ('cancel', self.request))
            self.assertEqual(card.board_content, 'Piso 3 · 1 mueble')
            for name in ('board_plan_status', 'board_date', 'board_date_text', 'board_late',
                         'board_plant', 'board_head_id', 'board_can_priority', 'board_step',
                         'board_passed', 'board_next'):
                self.assertFalse(card[name], name)
            self.assertEqual((card.board_plan_qty, card.board_real_qty, card.board_plan), (0, 0, 0))
            action = card.action_open_target()
            self.assertEqual(action['params']['request_id'], self.request.id)

    def test_open_merged(self):
        new = self._merged()
        for user in (self.manager, self.asm_head, self.project_head):
            as_user = new.with_user(user)
            self.assertEqual(as_user.action_open_board_work()['tag'],
                             'al_construction_request_work')
            data = as_user.get_work_data()['cancelled']
            self.assertEqual(data['target'], {'id': self.request.id, 'number': self.request.name})
            self.assertEqual((data['number'], data['label']), (new.name, 'Cancelado'))
            self.assertRegex(data['notice'], r'^Se fusionó con %s el \w{3} \d\d/\d\d, \d\d:\d\d\.$'
                             % re.escape(self.request.name))
            self.assertEqual(data['rest'], 'Su mueble y su material siguen allí.')
            self.assertEqual(data['detail'], 'Motivo: Todo el piso se entrega junto')
            self.assertEqual(data['groups_title'], 'Muebles que pasaron')
            self.assertEqual([(g['name'], len(g['items'])) for g in data['groups']],
                             [('Dpto 302', 1)])
            plants = {item['text']: item.get('strong') for item in data['data']}
            self.assertEqual(plants, {
                '1 mueble': None, 'Corte: ': self.request._warehouse_label('cut'),
                'Armado: ': self.request._warehouse_label('assembly')})
            self.assertEqual([e['name'].split(':')[0].split(' RQF')[0] for e in data['events']],
                             ['Se partió', 'Se fusionó'])
            self.assertTrue(as_user.get_history())

    def test_chain_goes_to_the_last_one(self):
        first = self._split(self._space_ids('Dpto 302'))
        second = self._split(self._space_ids('Dpto 301', 'loset'))
        first.with_user(self.manager).action_merge(second.id, 'Juntos')
        self.as_manager.action_merge(first.id, 'Todos juntos')
        self.assertEqual(second.merged_into_id, first)
        self.assertEqual(self._card(second).board_target_id, self.request)
        data = second.with_user(self.asm_head).get_work_data()['cancelled']
        self.assertEqual(data['target']['id'], self.request.id)

    def test_cancelled_without_merging(self):
        head = self.request.with_user(self.project_head).sudo()
        head.with_user(self.project_head).sudo()._construction_cancel_drafts()
        self.assertEqual(self.request.state, 'cancel')
        card = self._card()
        self.assertEqual(card.board_approval, 'cancel')
        self.assertFalse(card.board_target_id)
        self.assertFalse(card.action_open_target())
        for user in (self.manager, self.asm_head, self.project_head):
            data = self.request.with_user(user).get_work_data()['cancelled']
            self.assertFalse(data['target'])
            self.assertRegex(data['notice'], r'^Se canceló el \w{3} \d\d/\d\d, \d\d:\d\d\.$')
            self.assertEqual(data['detail'], 'Lo canceló %s.' % self.project_head.name)
            self.assertEqual((data['groups_title'], data['rest']), ('Muebles', ''))
            self.assertEqual([item['text'] for item in data['data']],
                             ['3 muebles', 'Corte: ', 'Armado: '])
            self.assertEqual(sum(len(g['items']) for g in data['groups']), 3)
            self.assertEqual(data['events'][-1]['name'], 'Canceló el requerimiento')

    def test_every_action_is_refused(self):
        new = self._merged()
        for user in (self.manager, self.asm_head, self.project_head):
            as_user = new.with_user(user)
            for call in (
                    lambda r: r.action_set_priority('3'),
                    lambda r: r.action_analysis_approve(),
                    lambda r: r.action_approve_and_request('2090-01-08'),
                    lambda r: r.action_request_cut('2090-01-08'),
                    lambda r: r.action_request_assembly('2090-01-08', []),
                    lambda r: r.action_row_set('cut', self.board.id, 3),
                    lambda r: r.action_row_add('cut', self.board.id, 3),
                    lambda r: r.action_split([], '2090-01-08', 'x'),
                    lambda r: r.action_merge(self.request.id, 'x'),
                    lambda r: r.get_split_panel(), lambda r: r.get_merge_panel(),
                    lambda r: r.get_work_refresh()):
                with self.assertRaises(UserError):
                    call(as_user)
        self.assertEqual((new.state, new.priority), ('cancel', '0'))


@tagged('post_install', '-at_install')
class TestPackage135Search(Package135):
    """M135-03."""

    def test_closed(self):
        new = self._split(self._space_ids('Dpto 302'))
        self.as_manager.action_merge(new.id, 'Juntos')
        Request = self.env[REQUEST].with_user(self.manager)
        base = Domain('is_global', '=', True)
        found = Request.get_board_closed(list(base & Domain('name', 'ilike', new.name)))
        self.assertEqual(found, {'exists': True, 'count': 1, 'text': '%s · %s · Cancelado' % (
            new.name, self.request._site_label())})
        found = Request.get_board_closed(list(base & Domain('name', 'ilike', '99999')))
        self.assertEqual(found, {'exists': True, 'count': 0, 'text': ''})
        Closed = self.env['construction.request.stage']
        self.assertTrue(Request.get_board_columns()['columns'][
            Closed._row(self.company, 'closed').id]['closed'])
        view = self.env.ref(MODULE + '.action_construction_request_board_planner')
        self.assertIn('Aún no hay requerimientos en bloque', view.help)


@tagged('post_install', '-at_install')
class TestPackage135List(Package135):
    """M135-04."""

    def _figures(self, user, request=None):
        """Plan, real y soles sumados de la vista de trabajo."""
        work = (request or self.request).with_user(user).get_work_data()['work']
        rows = [(family['kind'], row) for stage in work['stages'].values()
                for family in stage['families'] for row in family['rows']]
        boards = [row for kind, row in rows if kind == 'board']
        result = [sum(r['plan'] for r in boards), sum(r['qty'] for r in boards)]
        if work['see_amounts']:
            result += [sum(r[key] * r['price'] for _kind, r in rows) for key in ('plan', 'qty')]
        return result

    def _assert_same(self, user, request=None):
        card, figures = self._card(request, user), self._figures(user, request)
        listed = [card.board_plan_qty, card.board_real_qty, card.board_plan, card.board_real]
        for own, work in zip(listed, figures):
            self.assertAlmostEqual(own, work, 2)

    def test_same_figures_as_the_work_view(self):
        self.as_manager.action_row_set('cut', self.board.id, 9)
        second = self._split(self._space_ids('Dpto 302'))
        third = self._split(self._space_ids('Dpto 301', 'loset'))
        for request in (self.request, second, third):
            for user in (self.manager, self.project_head):
                self._assert_same(user, request)
        fourth, fifth = self._split_again(second), self.request
        for request in (fourth, fifth):
            self._assert_same(self.manager, request)

    def _split_again(self, request):
        request.with_user(self.manager).action_row_add('cut', self.board.id, 2)
        return request

    def test_whole_sheets_without_real(self):
        card = self._card()
        self.assertEqual((card.board_plan_qty, card.board_real_qty), (7, 7))
        self.assertEqual(card.board_plan_status, 'in')
        self.assertFalse(card.board_over_names)
        self.assertAlmostEqual(card.board_pct, 0.0, 2)
        self.as_manager.action_row_set('cut', self.board.id, 9)
        card = self._card()
        self.assertEqual((card.board_plan_qty, card.board_real_qty), (7, 9))
        self.assertGreater(self._card(user=self.project_head).board_pct, 0)

    def test_excess_names(self):
        """Solo exceden accesorios: el desvío en planchas es 0 y la etiqueta
        dice cuáles."""
        rows = self.as_asm.get_work_data()['work']['stages']['assembly']['families']
        row = next(r for family in rows if family['kind'] != 'board' for r in family['rows'])
        self.as_asm.action_row_set('assembly', row['product_id'], row['qty'] * 3)
        card = self._card()
        self.assertEqual(card.board_plan_status, 'over')
        self.assertEqual(card.board_over_names, 'Exceden: %s' % row['name'])
        self.assertEqual(card.board_plan_qty, card.board_real_qty)

    def test_without_plan(self):
        self.request.sudo().plan_id = False
        card = self._card()
        self.assertEqual((card.board_plan_status, card.board_plan_qty), ('none', 0))
        self.assertGreater(card.board_real_qty, 0)


@tagged('post_install', '-at_install')
class TestPackage135Dates(Package135):
    """M135-05."""

    ORDER = 'priority desc, date_needed, name'

    def _names(self):
        Request = self.env[REQUEST].with_user(self.manager)
        return Request.search([
            ('project_id', '=', self.request.project_id.id), ('board_stage', '=', 'analysis')],
            order=self.ORDER)

    def test_views_use_the_order(self):
        for name in ('kanban', 'list'):
            view = self.env.ref('%s.construction_request_board_view_%s' % (MODULE, name))
            self.assertIn('default_order="%s"' % self.ORDER, view.arch_db)

    def test_order(self):
        self.request.sudo().date_cut = '2090-03-01'
        first = self._split(self._space_ids('Dpto 302'), '2090-01-08')
        second = self._split(self._space_ids('Dpto 301', 'loset'), '2090-01-08')
        self.assertEqual(self._names(), first | second | self.request,
                         'a igual fecha, el número menor')
        self.as_head.action_set_priority('1')
        self.assertEqual(self._names()[0], self.request, 'la prioridad manda')
        self.as_head.action_set_priority('0')
        # Sin fecha, al final.
        first.sudo().date_cut = False
        self._cut_stages(first).sudo().unlink()
        self.assertFalse(first.date_needed)
        self.assertEqual(self._names()[-1], first)

    def test_moving_the_plan_moves_the_card(self):
        self.request.sudo().date_cut = False
        new = self._split(self._space_ids('Dpto 302'), '2090-01-08')
        stages = self._cut_stages()
        self.assertTrue(stages)
        self.assertEqual(self.request.date_needed, min(stages.mapped('date_end')))
        self.assertEqual(self._names()[0], self.request)
        stages.write({'date_start': '2091-05-01', 'date_end': '2091-05-04'})
        self.assertEqual(str(self.request.date_needed), '2091-05-04')
        self.assertEqual(self._names(), new | self.request)

    def test_confirm_split_and_merge(self):
        plan = self.request._needed_date()
        self.assertEqual(self.request.date_needed, plan)
        new = self._split(self._space_ids('Dpto 302'), '2020-01-08')
        self.assertEqual((str(new.date_needed), self.request.date_needed), ('2020-01-08', plan))
        self.as_manager.action_merge(new.id, 'Juntos')
        self.assertEqual(str(self.request.date_needed), '2020-01-08')
        self.as_manager.action_approve_and_request('2090-12-30')
        self.assertEqual(str(self.request.date_needed), '2090-12-30')

    def test_merge_without_confirmed_dates_follows_the_plan(self):
        new = self._split(self._space_ids('Dpto 302'))
        (new | self.request).sudo().date_cut = False
        self.as_manager.action_merge(new.id, 'Juntos')
        self.assertFalse(self.request.date_cut)
        self.assertEqual(self.request.date_needed, self.request._needed_date())
        self.assertFalse(self._card().board_plan_date_text)

    def test_the_plan_date_survives_the_request(self):
        """Pedir el corte mueve la etapa del plan a la fecha confirmada."""
        plan = self.request._needed_date()
        text = 'plan %s' % self.request._board_day(plan)
        self.as_manager.action_approve_and_request('2090-12-30')
        self.assertEqual(str(self.request._needed_date()), '2090-12-30', 'el plan se movió')
        self.assertEqual(self.request.date_cut_plan, plan)
        self.assertEqual(self._card().board_plan_date_text, text)
        header = self.as_manager.get_work_data()['work']['header']['data'][1]
        self.assertEqual(header['plan'], 'plan %s' % self.request._long_day(plan))
        # Si alguien mueve el plan después, vale la fecha nueva.
        self._cut_stages().sudo().write({'date_start': '2091-05-01', 'date_end': '2091-05-04'})
        self.assertEqual(self._card().board_plan_date_text, 'plan 04/05/91')
        self.as_manager.action_cancel_cut()
        self.assertFalse(self.request.date_cut_plan)

    def test_the_plan_date_is_recovered(self):
        plan = self.request._needed_date()
        self.as_manager.action_approve_and_request('2090-12-30')
        request = self.request.sudo()
        self.env.flush_all()
        self.env.cr.execute(
            'UPDATE construction_space_stage SET write_date = %s WHERE id = ANY(%s)',
            [request.cut_requested_date, self._cut_stages().ids])
        notes = self.env['mail.message'].search([
            ('model', '=', request.plan_id._name), ('res_id', '=', request.plan_id.id),
            ('body', 'like', 'movida')])
        self.env.cr.execute('UPDATE mail_message SET create_date = %s WHERE id = ANY(%s)',
                            [request.cut_requested_date, notes.ids])
        self.env.invalidate_all()
        request.date_cut_plan = False
        request._recover_cut_plan_date()
        self.assertEqual(request.date_cut_plan, plan)
        # Sin la nota de cada etapa no se puede saber.
        request.date_cut_plan = False
        name = self._cut_stages()[0].display_name
        notes.filtered(lambda m: name in (m.body or ''))[0].unlink()
        request._recover_cut_plan_date()
        self.assertFalse(request.date_cut_plan)

    @freeze_time('2026-12-22 15:00:00')
    def test_texts(self):
        stages, request = self._cut_stages().sudo(), self.request.sudo()

        def show(plan, confirmed):
            stages.write({'date_start': plan, 'date_end': plan})
            request.date_cut = confirmed
            card = self._card()
            header = self.as_manager.get_work_data()['work']['header']['data'][1]
            return ((card.board_date_text, card.board_late, card.board_plan_date_text,
                     card.board_plan_late),
                    (header['text'], header['late'], header['plan'], header['plan_late']))

        def day(date):
            return format_date(self.as_manager.env, date, date_format='EEE').replace('.', '')

        wed, fri = day('2026-12-23'), day('2026-08-14')
        self.assertEqual(show('2027-02-03', False), (
            ('para el 03/02/27', False, False, False),
            ('Se necesita el %s 03/02/2027' % wed, False, '', False)))
        self.assertEqual(show('2026-08-14', '2026-12-23'), (
            ('para el 23/12', False, 'plan 14/08', True),
            ('Se necesita el %s 23/12' % wed, False, 'plan %s 14/08' % fri, True)))
        self.assertEqual(show('2026-12-30', '2026-12-23'), (
            ('para el 23/12', False, 'plan 30/12', False),
            ('Se necesita el %s 23/12' % wed, False, 'plan %s 30/12' % wed, False)))
        self.assertEqual(show('2026-12-23', '2026-12-23')[0],
                         ('para el 23/12', False, False, False))
        self.assertEqual(show('2026-08-14', '2026-12-18'), (
            ('venció el 18/12', True, 'plan 14/08', True),
            ('Vencido: se necesitaba el %s 18/12' % fri, True, 'plan %s 14/08' % fri, True)))


@tagged('post_install', '-at_install')
class TestPackage135Fixed(Package135):
    """Lo corregido el 22-dic que no tenía prueba."""

    def test_a_level_has_no_rounding_excess(self):
        """La parte de un nivel no carga con el redondeo a planchas enteras."""
        rows = self.request.with_user(self.manager)._work_shares('cut')
        self.assertTrue(rows)
        for by_product in rows.values():
            for plan, real in by_product.values():
                self.assertAlmostEqual(plan, real, 4)

    def test_every_state_opens(self):
        for name, screen in self._screens().items():
            if name in ('analysis', 'pending', 'requested'):
                self.assertTrue(screen['work']['header']['number'], name)
            elif name != 'merge':
                self.assertTrue(screen['cancelled']['number'], name)


@tagged('post_install', '-at_install')
class TestPackage135Data(Package135):

    def _shape(self, value):
        """Las claves, sin los valores: los identificadores cambian."""
        if isinstance(value, dict):
            return {('#' if key.isdigit() else key): self._shape(item)
                    for key, item in value.items()}
        if isinstance(value, list):
            return [self._shape(value[0])] if value else []
        return None

    def test_browser_data_comes_from_the_server(self):
        """Los datos con que se prueban las pantallas tienen la forma de los
        del servidor, y las vistas son las del módulo."""
        with file_open('%s/static/tests/request_135_data.js' % MODULE) as source:
            data = json.loads(source.read().split('export const DATA = ')[1].rstrip().rstrip(';'))
        for name, screen in self._screens().items():
            self.assertEqual(self._shape(data['screens'][name]), self._shape(screen), name)
        views = self._board_views()
        for name, arch in views['archs'].items():
            own, module = [re.sub(r'\s+', ' ', text) for text in (data['archs'][name], arch)]
            self.assertEqual(own, module, name)
        self.assertEqual(set(data['fields']), set(views['fields']))


@tagged('post_install', '-at_install')
class TestScreens135(HttpCase):

    def _run(self, suite):
        """Los clics de cada pantalla, en un navegador de 1280 × 720."""
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=20000'
            '&filter=@%s/%s' % (MODULE, suite), '', '',
            login='admin', timeout=240, success_signal='[HOOT] Test suite succeeded')

    def test_work_screens(self):
        self._run('request_work')

    def test_board_screens(self):
        self._run('request_board')


# Las pruebas de los paquetes anteriores corren en sus propias clases.
for _class in (Package135, TestPackage135Merge, TestPackage135Cancelled, TestPackage135Search,
               TestPackage135List, TestPackage135Dates, TestPackage135Fixed,
               TestPackage135Data):
    for _name in dir(test_package_133_e1.Package133):
        if _name.startswith('test_') and callable(
                getattr(test_package_133_e1.Package133, _name, None)):
            setattr(_class, _name, None)
