# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-185: «Validar» y el envío del plan con la regla de
«completo». Obra ZZ-SEDE, con un residente sin derechos de administrador."""
from odoo.tests import HttpCase, no_retry, tagged

from .sede_common import COMPLETE, OWN, TOTAL, SedeCommon

OUTSIDE = '01.02.02'


@tagged('post_install', '-at_install')
class TestCrevalPackage24Send(SedeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project.construction_level_template_id.planning_by_content = True
        cls.env.company.construction_send_parts = 'scope,time'
        cls.site_resident = cls._resident()
        # El material que la obra agrega ya está en el maestro: el residente no
        # crea productos.
        cls.env['product.product'].create({
            'name': 'Cemento y arena (test)', 'default_code': 'ZM-CEM', 'is_storable': True,
            'uom_id': cls.env['uom.uom'].search([('name', '=', 'm²')], limit=1).id,
            'standard_price': 12.0})

    def _schedule(self, budget=(), without=(), **extra):
        """COMPLETE con unas fechas de presupuestos y otras sin contratista,
        más la partida que la obra agrega."""
        schedule = {item: dict(row) for item, row in COMPLETE.items()}
        schedule[OUTSIDE] = {
            'name': 'Contrapiso nivelado', 'uom': 'm²', 'site_qty': 500, 'unit_cost': 22.0,
            'mode': OWN, 'apu': 'ZA9', 'start': '2026-12-21', 'end': '2027-01-09'}
        for item in budget:
            schedule[item].update(date_source='Presupuesto', confirmed=False)
        for item in without:
            schedule[item].pop('partner')
        for item, values in extra.items():
            schedule.setdefault(item.replace('_', '.')[1:], {}).update(values)
        return schedule

    def _validate(self, schedule, user=None):
        document = self._sede_plan().with_user(user or self.site_resident)
        return document.action_construction_validate(self._sede_sheets(schedule=schedule))

    def test_stopped(self):
        """Criterio 1: las dos filas que detienen, con su pestaña y su celda."""
        self._sell()
        schedule = self._schedule()
        schedule[OUTSIDE].update(start='', end='')
        for code, qty in (('01.01.01.01', 300), ('01.01.01.02', 260)):
            schedule[code] = dict(COMPLETE['01.01.01'], name='Tramo %s' % code, site_qty=qty)
        result = self._validate(schedule)
        self.assertEqual([(row['part_name'], row['item'], row['text'])
                          for row in result['content']['blocking']], [
            ('Alcance', '01.01.01', 'Las subpartidas suman 560.00 de 600.00 m²'),
            ('Tiempo', OUTSIDE, 'Falta fecha')])
        self.assertEqual(result['content']['blocking'][1]['cell'],
                         {'item': OUTSIDE, 'key': 'fixed', 'apu': False})
        self.assertEqual(result['errors'], 2)
        errors = [row for row in result['rows'] if row[4] == 'Error']
        self.assertTrue(all(row[0] == 'CRONOGRAMA' and row[1] and row[2] for row in errors))
        self.assertTrue(errors[0][3].startswith('Alcance · 01.01.01'))
        # Los avisos no repiten lo que ya es un error.
        self.assertFalse([row for row in result['rows'] if row[4] == 'Aviso'
                          and 'subpartidas suman' in row[3]])

    def test_sent_with_warnings(self):
        """Criterios 2, 3 y 8: los avisos, y las tarjetas con la misma cuenta
        después del envío."""
        self._sell()
        resident = self.site_resident
        budget = ('01.03.01', '02.01.01', '03.01.01', '04.01.01')
        schedule = self._schedule(budget, ('02.01.01', '03.01.01', '04.01.01'))
        content = self._validate(schedule)['content']
        self.assertFalse(content['blocking'])
        self.assertEqual([(group['name'], group['text']) for group in content['warnings']], [
            ('Tiempo', '4 partidas con fechas por confirmar'),
            ('Mano de obra', '3 partidas sin contratista')])
        self.assertEqual((content['partidas'], content['outside_count']), (7, 1))
        self._send(schedule, resident)
        self.env.invalidate_all()
        cards = {card['code']: card['text'] for card in self.project.with_user(
            resident).get_construction_planning_matrix()['content']['cards']}
        self.assertEqual((cards['scope'], cards['time'], cards['labor']),
                         ('Completo', '4 por confirmar', 'Faltan 3'))
        self.assertEqual((cards['cost'], cards['materials']), ('Completo', 'Completo'))

    def test_contract_without_service(self):
        """Una contrata a todo costo sin servicio elegido llega al plan con su
        costo: el plan suma lo que dijo la ventana. Al elegirlo, es contrata."""
        self._sell()
        sheets = self._sede_sheets(schedule=COMPLETE)
        picked = [list(row) for row in sheets['CONTRATAS']]
        items = ('02.01.01', '03.01.01', '04.01.01')
        sheets['CONTRATAS'] = [row for row in sheets['CONTRATAS'] if row[0] not in items]

        def send():
            document = self._sede_plan().with_user(self.site_resident)
            result = document.action_construction_send_to_planner(sheets, 'plan')
            wizard = document.env['construction.budget.book.wizard'].browse(result['res_id'])
            wizard.accept_warnings = True
            wizard.action_import()
            return wizard, self.env['construction.resource.plan'].search(
                [('project_id', '=', self.project.id)], order='id desc', limit=1)
        for _again in range(2):
            wizard, plan = send()
            self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL, 2)
            self.assertIn(', '.join(items), '%s %s' % (wizard.warnings_html, wizard.preview_html))
        self.assertEqual({part['code']: part['text'] for part in self.project
                          .get_construction_planning_matrix()['content']['cards']}['cost'], 'Completo')
        sheets['CONTRATAS'] = picked
        _wizard, plan = send()
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL, 2)
        self.assertFalse(plan.line_ids.filtered(lambda l: l.resource_type == 'service'))

    def test_outside_divided(self):
        """Las subpartidas de una partida fuera de la venta también se miden, y
        la partida se cuenta una vez."""
        self._sell()
        schedule = self._schedule()
        for code, qty in ((OUTSIDE + '.01', 300), (OUTSIDE + '.02', 100)):
            schedule[code] = dict(schedule[OUTSIDE], name='Tramo %s' % code, site_qty=qty,
                                  mother=OUTSIDE)
        schedule[OUTSIDE + '.02'].update(start='', end='')
        content = self._validate(schedule)['content']
        self.assertEqual([(row['part_name'], row['item'], row['text'])
                          for row in content['blocking']], [
            ('Alcance', OUTSIDE, 'Las subpartidas suman 400.00 de 500.00 m²'),
            ('Tiempo', OUTSIDE + '.02', 'Falta fecha')])
        self.assertEqual(content['outside_count'], 1)

    def test_amounts(self):
        """Criterio 8: el costo solo con «Ve montos»."""
        self._sell()
        resident = self.site_resident
        group = self.env.ref('al_construction_planner.group_planner_amounts')
        resident.group_ids -= group
        content = self._validate(self._schedule(), resident)['content']
        self.assertFalse(content['cost'])
        self.assertNotIn('11,000.00', content['outside'][0])
        resident.group_ids += group
        content = self._validate(self._schedule(), resident)['content']
        self.assertIn('115,294.48', content['cost'])
        self.assertIn('11,000.00', content['outside'][0])

    def test_setting(self):
        """Criterios 6 y 7: el ajuste decide qué detiene."""
        self._sell()
        schedule = self._schedule(without=('02.01.01',))
        schedule[OUTSIDE].update(start='', end='')
        self.env.company.construction_send_parts = ''
        result = self._validate(schedule)
        self.assertEqual((result['errors'], len(result['content']['warnings'])), (0, 2))
        self.env.company.construction_send_parts = 'labor'
        self.assertEqual([row['item'] for row in self._validate(schedule)['content']['blocking']],
                         ['02.01.01'])

    def test_same_as_always(self):
        """Un error del libro se ve como siempre; la hoja de venta y una obra
        que no se mide por contenido no cambian."""
        self._sell()
        schedule = self._schedule()
        sheets = self._sede_sheets(schedule=schedule)
        sheets['CRONOGRAMA'].append(list(sheets['CRONOGRAMA'][3]))
        result = self._sede_plan().with_user(self.site_resident).action_construction_validate(sheets)
        self.assertEqual((result['content'], result['errors']), (False, 1))
        result = self._document('sale').action_construction_validate(self._sede_sheets())
        self.assertFalse(result['content'])
        self.project.construction_level_template_id.planning_by_content = False
        schedule[OUTSIDE].update(start='', end='')
        result = self._validate(schedule)
        self.assertEqual((result['content'], result['errors']), (False, 0))


@tagged('post_install', '-at_install')
class TestCrevalPackage24SendScreen(HttpCase):

    @no_retry
    def test_send_windows(self):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=30000'
            '&filter=@al_construction_planner_spreadsheet/sheet/plan_send',
            '', '', login='admin', timeout=200, success_signal='[HOOT] Test suite succeeded')
