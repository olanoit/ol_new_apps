# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL: cartera de obras en una tabla (CR-175), pendientes en
una franja (CR-176) y señales y colores (CR-177). Datos ficticios
(``data/cartera_zz.json``)."""
import json
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tools import file_open

from odoo.addons.web.tests import test_js

GROUP = 'al_construction_planner.group_planner_'
HOME_ACTION = '/odoo/action-al_construction_planner.action_construction_planner_home'
TODAY = date(2026, 12, 14)


class PortfolioCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with file_open('al_construction_planner_sale/tests/data/cartera_zz.json') as data_file:
            cls.works = json.load(data_file)['works']
        cls.company = cls.env.company
        cls.company.write({'construction_index_green': 0.95, 'construction_index_amber': 0.90,
                           'construction_margin_green': 10.0, 'construction_margin_amber': 5.0})

    @classmethod
    def _status(cls, work, **changes):
        """Señales de una obra del archivo, con cambios por ruta («budget.cost»)."""
        values = json.loads(json.dumps(work))
        for path, value in changes.items():
            target, _sep, key = path.rpartition('__')
            (values[target] if target else values)[key] = value
        end = fields.Date.to_date(values['date_end'])
        values['date_estimated_end'] = fields.Date.to_string(
            end + timedelta(days=values['days_late'])) if end and values['days_late'] else False
        return cls.company._construction_work_status(
            values, fields.Date.to_date(values['date_start']), end, values['state'], TODAY)


@tagged('post_install', '-at_install')
class TestPortfolioSignals(PortfolioCommon):

    def test_signals_and_light(self):
        """CR-177: tabla de casos (archivo de prueba y límites)."""
        office, trial, lights, room = self.works
        cases = [
            # caso, obra, cambios, semáforo, señales
            ('Oficina 306', office, {}, 'amber', ['Vencida hace 161 d', 'Sin costo programado']),
            ('Oficina de prueba', trial, {}, 'red', []),
            ('Cambio de luminarias', lights, {}, 'red', ['Fin estimado +69 d']),
            ('Sala de reuniones', room, {}, False, ['Plan aprobado, sin avance']),
            ('vence hoy: no está vencida', office, {'date_end': '2026-12-14'}, False, []),
            ('venció ayer', office, {'date_end': '2026-12-13'}, 'amber',
             ['Vencida hace 1 d', 'Sin costo programado']),
            ('terminada y sin costo', office, {'executed__physical': 1.0}, 'amber',
             ['Sin costo programado']),
            ('terminada con costo', office, {'executed__physical': 1.0, 'budget__cost': 10.0},
             'green', []),
            ('vencida en rojo sigue en rojo', office, {'executed__close_margin_pct': 0.01}, 'red',
             ['Vencida hace 161 d', 'Sin costo programado']),
            ('vencida: no repite el fin estimado', lights, {'date_end': '2026-12-12'}, 'red',
             ['Vencida hace 2 d']),
            ('como mucho dos', office, {'state': 'approved'}, 'amber',
             ['Vencida hace 161 d', 'Sin costo programado']),
            ('aprobado y atrasado', trial, {'state': 'approved', 'days_late': 5}, 'red',
             ['Fin estimado +5 d', 'Plan aprobado, sin avance']),
            ('sin fechas', room, {'date_end': False, 'state': 'in_progress'}, False, []),
            ('sin venta', trial, {'executed__close_margin_pct': False, 'spi': False}, False, []),
            ('margen en ámbar', trial, {'spi': 1.0, 'executed__close_margin_pct': 0.07}, 'amber',
             []),
        ]
        for name, work, changes, light, signals in cases:
            with self.subTest(name):
                status = self._status(work, **changes)
                self.assertEqual([signal['label'] for signal in status['signals']], signals)
                self.assertEqual(status['light'], light)

    def test_signal_tones_and_help(self):
        office, _trial, lights, room = self.works
        self.assertEqual([s['tone'] for s in self._status(office)['signals']], ['red', 'amber'])
        self.assertEqual(self._status(room)['signals'][0]['tone'], 'muted')
        self.assertEqual(
            self._status(lights)['signals'][0]['help'],
            'Proyección: inicio + duración ÷ SPI. Fin de contrato 18/12/2026, fin estimado '
            '25/02/2027.')

    def test_threshold_applies_at_once(self):
        lights = self.works[2]
        self.assertEqual(self._status(lights)['lights']['spi'], 'red')
        self.company.construction_index_amber = 0.10
        status = self._status(lights)
        self.assertEqual(status['lights']['spi'], 'amber')
        self.assertEqual(status['thresholds']['index_amber'], 0.10)

    def test_pending_role_names(self):
        """CR-176: ningún texto nombra un grupo técnico."""
        Home = self.env['construction.planner.home']
        self.assertEqual(Home._pending_role_label('planner'),
                         'Plan: planificador + Ejecución: valida')
        self.assertEqual(Home._pending_role_label('invoicing'),
                         'Ingresos: factura valorizaciones')
        self.assertEqual(Home._pending_role_label('catalog_admin'),
                         'Administra el catálogo de partidas')
        self.assertEqual(Home._pending_role_label('no_existe'), '')
        for login, group, attends in (('zz_planificador', 'planner', True),
                                      ('zz_factura', 'invoicing', True),
                                      ('zz_reporta', 'progress', False)):
            user = new_test_user(self.env, login, groups=GROUP + group)
            home = Home.with_user(user)
            self.assertEqual(home._attends_pending(TODAY), attends, group)
            pending = home._get_pending(TODAY)
            self.assertEqual(bool(pending), attends, group)
            for item in pending:
                self.assertTrue(item['role'])
                self.assertNotIn('anterior', item['role'])
                self.assertNotIn('Planificación de obra', item['role'])


@tagged('post_install', '-at_install')
class TestPortfolioScreen(PortfolioCommon, HttpCase):
    browser_size = '1280x720'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['res.lang']._activate_lang('es_PE')
        # Gerencia con «Ve montos» y residente sin él; ninguno es administrador.
        cls.manager = new_test_user(cls.env, 'zz_gerencia', name='Gerencia (test)', lang='es_PE',
                                    groups=f'{GROUP}project_head')
        cls.resident = new_test_user(cls.env, 'zz_residente', name='Residente (test)',
                                     lang='es_PE', groups=f'{GROUP}user')
        # Solo las obras de la prueba.
        for plan in cls.env['construction.resource.plan'].search([]):
            plan.state = 'cancel'
        cls.env['project.project'].search([('is_construction_site', '=', True)]).active = False
        cls.data_by_project = {}
        for work in cls.works:
            cls._create_site(work)

    @classmethod
    def _create_site(cls, work):
        partner = cls.env['res.partner'].search([('name', '=', work['partner'])], limit=1) \
            or cls.env['res.partner'].create({'name': work['partner']})
        site = cls.env['project.project'].create({
            'name': work['name'], 'is_construction_site': True, 'company_id': cls.company.id,
            'partner_id': partner.id, 'date_start': work['date_start'], 'date': work['date_end']})
        plan = cls.env['construction.resource.plan'].create({
            'project_id': site.id, 'date_start': work['date_start'],
            'date_end': work['date_end']})
        plan.state = work['state']
        cls.data_by_project[site.id] = work
        return site

    @contextmanager
    def _portfolio(self, pending=None):
        """La cartera de la prueba al 14/12/2026: los indicadores salen del
        archivo; lo demás (etapa, permisos, montos, señales) es lo real."""
        data_by_project = self.data_by_project

        def indicators(project, month=None, today=None, plan=None):
            work = data_by_project[project.id]
            budget, executed = dict(work['budget']), dict(work['executed'])
            first = (month or TODAY).replace(day=1)
            if first != TODAY.replace(day=1):
                for side in (budget, executed):
                    side.update(month_valuation=2000.0, month_cost=0.0, month_margin=2000.0)
            end = fields.Date.to_date(work['date_end'])
            return {
                'budget': budget, 'executed': executed, 'cpi': work['cpi'], 'spi': work['spi'],
                'ev': 0.0, 'bac': work['bac'], 'eac': work['eac'], 'pv': budget['cost'],
                'target_approved': False, 'date_start': fields.Date.to_date(work['date_start']),
                'date_end': end, 'days_late': work['days_late'],
                'date_estimated_end': end + timedelta(days=work['days_late'])
                if work['days_late'] else False,
                'lights': {}, 'light': work['light'], 'month': first, 'plan': plan,
                'physical_lines': {}, 'forecast_rows': [], 'forecast_factor': 1.0,
                'cost_by_day': {}, 'valuations': self.env['construction.valuation'],
            }
        Home = self.env.registry['construction.planner.home']
        Project = self.env.registry['project.project']
        self.env['project.project'].browse(data_by_project).write(
            {'construction_indicators_stale': True})
        with patch.object(Project, '_construction_indicators', indicators), \
                patch.object(fields.Date, 'context_today', lambda *args, **kwargs: TODAY), \
                patch.object(Home, '_get_pending', lambda home, today: pending() if pending
                             else []):
            yield

    def _pending_items(self, counts):
        """Pendientes con esos casos: [(área, texto, cantidad)]."""
        labels = dict(site='Obra', planning='Planificación', purchase='Compras',
                      contracts='Contratas', revenue='Ingresos', other='Otros')
        action = self.env['ir.actions.actions']._for_xml_id(
            'al_construction_planner_sale.action_construction_valuation_to_invoice')
        action = dict(action, context={})
        return [{'key': 'zz_%s' % index, 'label': label, 'where': labels[area], 'count': count,
                 'action': action, 'area': area, 'area_label': labels[area],
                 'role': 'Plan: planificador'}
                for index, (area, label, count) in enumerate(counts)]

    def _screen_payload(self):
        """Lo que recibe la pantalla (``get_home_data``), con números de obra
        fijos para compararlo con el archivo de las pruebas de pantalla."""
        with self._portfolio():
            data = self.env['construction.planner.home'].with_user(
                self.manager).with_context(lang='es_PE').get_home_data(
                    month='2026-12-01', defer=True)
        data = json.loads(json.dumps(data))
        for number, work in enumerate(data['works'], 1):
            work.update(project_id=number, plan_id=number)
            for key in ('plan_name', 'period', 'milestone', 'milestone_date', 'currency_symbol'):
                work.pop(key)
        return data

    def test_screen_data_is_what_the_server_sends(self):
        """Las pruebas de pantalla (``home_portfolio.test.js``) parten de lo
        que de verdad envía el servidor."""
        with file_open('al_construction_planner_sale/static/tests/home_portfolio_data.js') as js:
            content = js.read()
        start = content.index('export const HOME_DATA = ') + len('export const HOME_DATA = ')
        expected = json.loads(content[start:content.rindex(';')])
        self.assertEqual(self._screen_payload(), expected)

    def test_menu_actions(self):
        """CR-175, criterio 9: las pantallas del menú «⋯», con un usuario sin
        derechos de administrador."""
        Home = self.env['construction.planner.home'].with_user(self.manager)
        with self._portfolio():
            data = Home.get_home_data(defer=True)
        self.assertTrue(data['has_schedule'])
        self.assertTrue(data['has_schedule_report'])
        work = data['works'][0]
        site = self.env['project.project'].with_user(self.manager).browse(work['project_id'])
        self.assertEqual(site.action_construction_open_schedule()['tag'],
                         'al_construction_planner.schedule')
        self.assertEqual(Home.action_open_plan(work['plan_id'])['res_id'], work['plan_id'])
        reporter = new_test_user(self.env, 'zz_reporta_menu', groups=GROUP + 'progress')
        data = Home.with_user(reporter).get_home_data(defer=True)
        self.assertEqual(
            data['has_schedule_report'],
            self.env['construction.schedule.report'].with_user(reporter).has_access('read'))

    def test_sheet_matches_the_row(self):
        """CR-177, criterio 7: la ficha lleva las señales y colores de la fila,
        también sin «Ve montos»."""
        for user in (self.manager, self.resident):
            with self._portfolio():
                works = self.env['construction.planner.home'].with_user(
                    user).get_home_data(defer=True)['works']
                self.assertEqual(len(works), 4)
                for work in works:
                    sheet = self.env['construction.project.indicators'].with_user(
                        user).get_indicator_sheet(work['project_id'])
                    for key in ('signals', 'light', 'lights', 'thresholds'):
                        self.assertEqual(sheet[key], work['indicators'][key],
                                         (user.login, work['project_name'], key))

    def test_without_amounts(self):
        """CR-175, criterio 7: al residente no le llega ningún monto."""
        with self._portfolio():
            data = self.env['construction.planner.home'].with_user(
                self.resident).get_home_data(defer=True)
        self.assertFalse(data['show_amounts'])
        for work in data['works']:
            for side in ('budget', 'executed'):
                for key in ('sale', 'cost', 'to_value', 'month_valuation', 'close_sale'):
                    self.assertIs(work['indicators'][side][key], False)

    def test_screen(self):
        """Pruebas de pantalla de CR-175 a CR-177 (Hoot), a 1280 × 720."""
        suite = test_js.HOOTCommon._generate_hash(self, '@al_construction_planner_sale')
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=15000&id=%s' % suite, '', '',
            login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded',
            error_checker=test_js.unit_test_error_checker)

    def test_real_screens_tour(self):
        """La cartera, la ficha y cada pantalla del menú «⋯» en el cliente web."""
        with self._portfolio(lambda: self._pending_items([
                ('revenue', 'Valorizaciones confirmadas por facturar', 2)])):
            self.start_tour(HOME_ACTION, 'al_planner_p23_portfolio', login='zz_gerencia',
                            timeout=120)
