# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-186 a CR-190: las filas de CRONOGRAMA, la división
de partidas, lo que se agrega fuera de la venta, las fechas y contratistas entre
la hoja y el plan, y la carga desde Excel."""
import json
from base64 import b64encode
from datetime import date
from unittest.mock import patch

from lxml import etree

from odoo import Command
from odoo.tests import HttpCase, no_retry, tagged

from odoo.addons.al_construction_planner_spreadsheet.models import budget_sheet
from odoo.addons.al_construction_planner_spreadsheet.models.project_project import (
    LEVELS_LAYOUT, SHEET_LAYOUT,
)

from .sede_common import COMPLETE, FULL, LABOR, OWN, SEDE, TOTAL, SedeCommon

PHOTO = b64encode(b'GIF89a\x01\x00\x01\x00\x00\xff\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x00;')


@tagged('post_install', '-at_install')
class TestCrevalPackage24(SedeCommon):

    def test_sede_is_sold(self):
        self._sell()
        partidas = self.order.order_line.filtered(
            lambda l: not l.display_type and l.construction_line_role == 'partida')
        self.assertEqual(len(partidas), 6)
        self.assertAlmostEqual(sum(partidas.mapped('construction_amount_real')), TOTAL, 2)

    # ------------------------------------------------------------------
    # CR-186
    # ------------------------------------------------------------------
    def test_cr186_columns_and_old_sheets(self):
        """La hoja nueva trae las columnas; una de la plantilla anterior sigue
        por niveles y las recibe al actualizarse, con lo escrito confirmado."""
        self._sell()
        self.order.company_id = self.env.company
        document = self._sede_plan()
        self.assertEqual(document.construction_sheet_layout, SHEET_LAYOUT)
        headers = [column[1] for column in budget_sheet.CRONOGRAMA]
        self.assertEqual(headers[9:17], [
            'Inicio', 'Fin', 'Confirmada', 'Origen', 'Und', 'Metrado vendido',
            'Metrado de obra', 'Costo unitario'])
        document.construction_sheet_layout = LEVELS_LAYOUT
        self.assertTrue(document._construction_by_levels())
        sheets = self._sede_sheets(schedule={
            '01.01.01': {'partner': 'CONTRATISTA ZZ-1', 'fixed': '2026-12-14', 'days': 20}})
        # Una hoja anterior no tiene las columnas nuevas.
        new = {'confirmed', 'date_source', 'unit_cost', 'root', 'apu', 'qty', 'sub_qty'}
        sheets['_CLAVES'] = [row for row in sheets['_CLAVES']
                             if row[0] != 'CRONOGRAMA' or row[1] not in new]
        book = self.env['project.project']._construction_sheet_to_book(sheets)
        self.assertNotIn('Confirmada', book['PLAN'][0])
        document.with_user(self.planner).construction_budget_upgrade(sheets, {'sheets': []})
        self.assertEqual(document.construction_sheet_layout, SHEET_LAYOUT)
        tab = next(sheet for sheet in json.loads(document.spreadsheet_data)['sheets']
                   if sheet['name'] == 'CRONOGRAMA')
        letters = {key: next(ref[:-1] for ref, value in tab['cells'].items()
                             if value == header and ref[-1] == '1' and ref[:-1].isalpha())
                   for key, header, _kind, _width in (
                       budget_sheet.CRONOGRAMA + budget_sheet.CRONOGRAMA_HIDDEN)}
        cells = {key: tab['cells'].get('%s4' % letters[key])
                 for key in ('item', 'partner', 'fixed', 'days', 'confirmed', 'date_source')}
        self.assertEqual(cells, {
            'item': '01.01.01', 'partner': 'CONTRATISTA ZZ-1', 'fixed': '2026-12-14', 'days': '20',
            'confirmed': 'TRUE', 'date_source': 'Planificador'})

    def test_cr186_row_without_code(self):
        """Punto 7: descripción sin código, o el código repetido, son errores."""
        self._sell()
        sheets = self._sede_sheets(schedule=COMPLETE)
        width = len(sheets['CRONOGRAMA'][0])
        # Dentro de la tabla: la leyenda de debajo no es una fila suelta.
        sheets['CRONOGRAMA'][-2:-2] = [(['', '', 'Pegada (test)'] + [''] * width)[:width],
                                       list(sheets['CRONOGRAMA'][3])]
        sheets['_CLAVES'][-1][2] += 2
        result = self._sede_plan().with_user(self.planner).action_construction_validate(sheets)
        errors = [row for row in result['rows'] if row[4] == 'Error']
        self.assertEqual([(row[0], row[1]) for row in errors],
                         [('CRONOGRAMA', 18), ('CRONOGRAMA', 19)])
        self.assertIn('Fila sin código', errors[0][3])
        self.assertIn('01.01.01', errors[1][3])

    def test_cr186_six_levels(self):
        """Criterio 8, con un residente sin derechos de administrador."""
        self._sell()
        schedule = dict(COMPLETE)
        dates = schedule.pop('01.03.01')
        for item, qty in (('01.03.01.01', 200), ('01.03.01.01.01', 200),
                          ('01.03.01.01.01.01', 120), ('01.03.01.01.01.02', 80)):
            schedule[item] = {'name': 'Tramo %s' % item, 'mode': OWN, 'site_qty': qty, **dates}
        self._send(schedule, self._resident())
        tasks = self._tasks()
        for item in ('01.03.01.01', '01.03.01.01.01', '01.03.01.01.01.01', '01.03.01.01.01.02'):
            self.assertEqual(tasks[item].parent_id, tasks[item.rpartition('.')[0]], item)
        self.assertEqual(tasks['01.03.01.01.01.02'].construction_qty, 80)

    # ------------------------------------------------------------------
    # CR-187
    # ------------------------------------------------------------------
    def _split(self, item, *quantities, **values):
        """COMPLETE con la partida dividida en tramos con esos metrados."""
        schedule = {key: dict(row) for key, row in COMPLETE.items()}
        base = schedule.pop(item)
        for index, qty in enumerate(quantities, start=1):
            code = '%s.%02d' % (item, index)
            schedule[code] = dict(base, name='Tramo %s' % index, site_qty=qty,
                                  mode=OWN if item == '01.03.01' else LABOR, **values)
        return schedule

    def test_cr187_plan_costs_what_control_says(self):
        """Criterios 1, 2 y 6, con un residente sin derechos de administrador."""
        self._sell()
        schedule = self._split('01.01.01', 300, 300)
        schedule.update({key: row for key, row in self._split('01.02.01', 300, 200).items()
                         if key.startswith('01.02')})
        schedule.pop('01.02.01')
        resident = self._resident()
        _wizard, plan = self._send(schedule, resident)
        control = self._sede_plan().with_user(resident).construction_plan_control()['items']
        self.assertEqual({item: round(control[item], 2) for item in control}, {
            '01.01.01': 31968.0, '01.01.01.01': 15984.0, '01.01.01.02': 15984.0,
            '01.02.01': 28300.0, '01.02.01.01': 16980.0, '01.02.01.02': 11320.0,
            '01.03.01': 13553.0, '02.01.01': 17559.08, '03.01.01': 4854.4, '04.01.01': 8060.0})
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL, 2)
        # Un segundo envío cuelga de las mismas tareas y no cambia el costo.
        before = {item: task.id for item, task in self._tasks().items()}
        _wizard, plan = self._send(schedule, resident)
        self.assertEqual({item: task.id for item, task in self._tasks().items()}, before)
        self.assertEqual(self._tasks()['01.01.01'].sale_line_id.construction_budget_item, '01.01.01')
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL, 2)
        material = plan.line_ids.filtered(lambda l: l.product_id.default_code == 'ZM-PLA')
        self.assertEqual(sum(material.mapped('qty_planned')), 600)

    def test_cr187_two_contractors_two_orders(self):
        """Criterio 7: un contratista en cada tramo, dos órdenes de 300 m²,
        aunque la actividad tenga una etapa que no es del perfil de la obra."""
        if 'construction.plan.contract.wizard' not in self.env:
            self.skipTest('Sin el módulo de contratas')
        self._sell()
        Stage = self.env['construction.stage']
        Stage.create({'name': 'Trazo (test)', 'code': 'p24_other_stage', 'sequence': 1,
                      'kind': 'field'})
        own = Stage._by_code(['p14_sheet_stage'])
        profile = self.project.construction_profile_id
        if profile:
            profile.write({'stage_ids': [Command.set(own.ids)], 'default_stage_id': own.id})
        else:
            self.project.construction_profile_id = self.env['construction.vertical.profile'].create({
                'name': 'Perfil (test)', 'code': 'p24_profile',
                'level_template_id': self.project.construction_level_template_id.id,
                'stage_ids': [Command.set(own.ids)],
                'default_stage_id': own.id})
        self.env['construction.labor.activity'].search(
            [('code', '=', 'ZC-DRY')]).stage = 'p24_other_stage'
        schedule = self._split('01.01.01', 300, 300)
        partners = self.env['res.partner'].create([
            {'name': 'CONTRATISTA TRAMO A'}, {'name': 'CONTRATISTA TRAMO B'}])
        items = ('01.01.01.01', '01.01.01.02')
        for item, partner in zip(items, partners):
            schedule[item] = dict(schedule[item], partner=partner.name)
        _wizard, plan = self._send(schedule)
        stages = self.env['construction.stage']._field_codes(self.project)
        self.assertNotIn('p24_other_stage', stages)
        self.assertLessEqual(set(plan.line_ids.mapped('stage')), set(stages))
        plan.sudo().write({'state': 'approved'})
        # Condiciones con otro corte semanal: mueven la semana de la obra, que
        # el residente no edita.
        partners.construction_condition_id = self.env['construction.contract.condition'].create({
            'name': 'Semanal (test)', 'frequency': 'weekly', 'cutoff_weekday': '4'})
        self.assertNotEqual(self.project.construction_week_start_day, '5')
        tasks, orders = self._tasks(), self.env['purchase.order'].sudo()
        resident = self._resident()
        # Con «Toda la obra», el tramo del otro no entra y se avisa.
        wizard = self.env['construction.plan.contract.wizard'].with_user(resident).create(
            {'plan_id': plan.id, 'partner_id': partners[0].id, 'whole_project': True})
        self.assertNotIn(tasks[items[1]], wizard.line_ids.plan_line_ids.task_id)
        self.assertIn(tasks[items[0]], wizard.line_ids.plan_line_ids.task_id)
        self.assertIn(partners[1].name, wizard.note)
        for item, partner in zip(items, partners):
            wizard = self.env['construction.plan.contract.wizard'].with_user(
                resident).create({
                    'plan_id': plan.id, 'partner_id': partner.id, 'whole_project': False,
                    'task_ids': [Command.set(tasks[item].ids)]})
            wizard.action_assign()
            orders |= orders.search([('partner_id', '=', partner.id)])
        self.assertEqual([(order.partner_id, sum(order.order_line.mapped('product_qty')))
                          for order in orders], [(partners[0], 300.0), (partners[1], 300.0)])
        self.assertEqual(self.project.construction_week_start_day, '5')
        # Quien lee órdenes sin leer facturas abre la que acaba de crear.
        resident.group_ids += self.env.ref('stock.group_stock_user')
        self.assertFalse(self.env['account.move'].with_user(resident).has_access('read'))
        arch = etree.fromstring(orders.with_user(resident).get_view(
            self.env.ref('purchase.purchase_order_form').id, 'form')['arch'])
        self.assertFalse(arch.xpath(
            "//field[@name='invoice_ids' or @name='invoice_lines']"))

    def test_cr187_half_done(self):
        """Criterio 8: terminar el primer tramo deja la partida en 50 %."""
        self._sell()
        self.env['construction.labor.activity'].search(
            [('code', '=', 'ZC-DRY')]).driver_source = 'level'
        _wizard, plan = self._send(self._split('01.01.01', 300, 300))
        plan.sudo().write({'state': 'approved'})
        tasks = self._tasks()
        line = plan.line_ids.filtered(lambda l: l.task_id == tasks['01.01.01.01']
                                      and l.resource_type == 'contract')
        progress = self.env['construction.task.progress'].create({
            'task_id': tasks['01.01.01.01'].id, 'activity_id': line.activity_id.id, 'qty': 300,
            'attachment_ids': [Command.create({'name': 'avance.png', 'datas': PHOTO})]})
        progress.action_validate()
        tasks['01.01.01'].invalidate_recordset()
        self.assertAlmostEqual(tasks['01.01.01.01'].construction_driver_progress_pct, 1.0)
        self.assertAlmostEqual(tasks['01.01.01'].construction_driver_progress_pct, 0.5)

    def test_cr187_undo_the_split(self):
        """Quitar los tramos de la hoja devuelve el costo a la partida, también
        en una contrata sin análisis de precios unitarios."""
        self._sell()
        schedule = self._split('01.01.01', 300, 300)
        schedule.update({
            '02.01.01.%02d' % index: dict(COMPLETE['02.01.01'], name='Tablero %s' % index,
                                          mode=FULL, site_qty=2) for index in (1, 2)})
        schedule.pop('02.01.01')
        _wizard, plan = self._send(schedule)
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL, 2)
        self.assertEqual(sorted(plan.line_ids.filtered(
            lambda l: (l.task_id.construction_item or '').startswith('02')).mapped('amount_planned')),
            [8779.54, 8779.54])
        _wizard, plan = self._send(COMPLETE)
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL, 2)
        self.assertNotIn('01.01.01.01', self._tasks())
        self.assertTrue(self._tasks()['01.01.01'].construction_has_apu)

    def test_cr187_an_approved_plan_does_not_change(self):
        """Criterio 9: el plan aprobado conserva costo y estado."""
        self._sell()
        _wizard, plan = self._send(COMPLETE)
        plan.sudo().write({'state': 'approved'})
        before = (plan.state, sum(plan.line_ids.mapped('amount_planned')), len(plan.line_ids))
        self.env.invalidate_all()
        self._sede_plan().with_user(self.planner).construction_plan_control()
        self.assertEqual((plan.state, sum(plan.line_ids.mapped('amount_planned')),
                          len(plan.line_ids)), before)

    # ------------------------------------------------------------------
    # CR-189
    # ------------------------------------------------------------------
    def _contractors(self, plan):
        return {(line.task_id.construction_item
                 or line.task_id.sale_line_id.construction_budget_item): line.partner_id
                for line in plan.line_ids if line.resource_type == 'contract'}

    def _site_day(self, task, name):
        return self.env.company._construction_site_date(task[name]) if task[name] else False

    def test_cr189_contractor_and_dates_to_the_plan(self):
        """Criterios 4 y 5, con un residente sin derechos de administrador; un
        reenvío con el contratista vaciado lo quita, también de su etapa."""
        self._sell()
        schedule = {item: dict(row) for item, row in COMPLETE.items()}
        schedule['01.03.01'].update(confirmed='', date_source='Presupuesto')
        resident = self._resident()
        _wizard, plan = self._send(schedule, resident)
        one, two = self.contractors
        wanted = {'01.01.01': one, '01.02.01': two, '02.01.01': one, '03.01.01': one,
                  '04.01.01': one}
        self.assertEqual(self._contractors(plan), wanted)
        tasks = self._tasks()
        self.assertEqual(
            (tasks['01.02.01'].construction_date_source,
             tasks['01.02.01'].construction_dates_confirmed), ('planner', True))
        self.assertEqual(
            (tasks['01.03.01'].construction_date_source,
             tasks['01.03.01'].construction_dates_confirmed), ('budget', False))
        stages = self.env['construction.space.stage'].search(
            [('space_task_id', '=', tasks['01.02.01'].id)])
        self.assertIn(two, stages.partner_id)
        # Confirmadas en las tarjetas, siguen confirmadas aunque la hoja abierta
        # aún no tenga la casilla.
        tasks['01.03.01']._construction_mark_dates('budget', confirmed=True)
        _wizard, plan = self._send(schedule, resident)
        self.assertEqual(self._contractors(plan), wanted)
        self.assertTrue(tasks['01.03.01'].construction_dates_confirmed)
        for row in schedule.values():
            row.pop('partner', None)
        _wizard, plan = self._send(schedule, resident)
        self.assertFalse(any(self._contractors(plan).values()))
        self.assertFalse(stages.exists().partner_id)

    def test_cr189_namesakes(self):
        """Criterio 8, y los avisos del nombre repetido o desconocido."""
        self._sell()
        twins = self.env['res.partner'].create([
            {'name': 'CONTRATISTA ZZ-GEMELO', 'supplier_rank': 1, 'vat': vat}
            for vat in ('20000000011', '20000000012')])
        labels = twins.mapped('construction_sheet_name')
        self.assertEqual(labels, ['CONTRATISTA ZZ-GEMELO · 20000000011',
                                  'CONTRATISTA ZZ-GEMELO · 20000000012'])
        self.assertEqual(self.contractors[0].construction_sheet_name, 'CONTRATISTA ZZ-1')
        schedule = {item: dict(row) for item, row in COMPLETE.items()}
        schedule['01.01.01']['partner'], schedule['01.02.01']['partner'] = labels
        _wizard, plan = self._send(schedule)
        found = self._contractors(plan)
        self.assertEqual(found['01.01.01'] | found['01.02.01'], twins)
        self.assertNotEqual(found['01.01.01'], found['01.02.01'])
        schedule['01.01.01']['partner'] = 'CONTRATISTA ZZ-GEMELO'
        schedule['01.02.01']['partner'] = 'NADIE (test)'
        wizard, _plan = self._send(schedule, accept=False)
        self.assertIn('Hay varios proveedores con el nombre', wizard.warnings_html)
        self.assertIn('«NADIE (test)» no está entre los proveedores', wizard.warnings_html)

    def test_cr189_new_sheet_from_the_plan(self):
        """Criterio 6: la hoja que se crea con un plan trae lo decidido, con sus
        tramos."""
        self._sell()
        schedule = self._split('01.01.01', 350, 250)
        schedule['01.02.01']['pred'] = '01.01.01'
        schedule['01.03.01'].update(confirmed='', date_source='Presupuesto')
        self._send(schedule, self._resident())
        rows = self.project.with_user(self.planner)._construction_schedule_from_plan(self.order)
        keys = ('mode', 'partner', 'fixed', 'days', 'pred', 'confirmed', 'site_qty')

        def row(item):
            return tuple(rows[item].get(key) or '' for key in keys)
        # Dividida, lo suyo lo dicen los tramos; la modalidad sale de la venta.
        self.assertEqual(row('01.01.01'), ('', '', '', '', '', '', ''))
        self.assertEqual(row('01.01.01.01'), (
            LABOR, 'CONTRATISTA ZZ-1', '2026-12-07', '31', '', True, 350.0))
        self.assertEqual(rows['01.01.01.02']['name'], 'Tramo 2')
        self.assertEqual(row('01.02.01')[1:6], ('CONTRATISTA ZZ-2', '', '35', '01.01.01', True))
        self.assertEqual(row('01.03.01'), (OWN, '', '2027-02-01', '23', '', '', ''))
        self.assertEqual(rows['01.03.01']['date_source'], 'Presupuesto')
        # La hoja nueva las lleva.
        self._document('plan').unlink()
        data = self.project._construction_budget_sheet_data(self.order, self.project, 'plan')
        tab = next(sheet for sheet in data['sheets'] if sheet['name'] == 'CRONOGRAMA')
        written = set(tab['cells'].values())
        self.assertLessEqual({'01.01.01.02', 'CONTRATISTA ZZ-1', 'CONTRATISTA ZZ-2'}, written)

    def test_cr189_differences_unmarked(self):
        """Punto 8: «Traer la venta…» dice en qué difiere el plan, sin marcar."""
        self._sell()
        self._send(self._split('01.01.01', 350, 250))
        schedule = {item: dict(row) for item, row in COMPLETE.items()}
        schedule['01.02.01'].update(partner='CONTRATISTA ZZ-1', fixed='2027-01-11', days=35)
        for item, row in schedule.items():
            if item != '01.02.01':
                row.update(fixed=row['start'], days=self.project._construction_count_site_days(
                    date.fromisoformat(row['start']), date.fromisoformat(row['end'])))
        data = self._sede_plan().with_user(self.planner).construction_sheet_bring(
            self._sede_sheets(schedule=schedule))
        tab = next(tab for tab in data['tabs'] if tab['name'] == 'CRONOGRAMA')
        items = {item['code']: item for item in tab['items'] if item.get('code')}
        self.assertEqual({code: item['kind'] for code, item in items.items()}, {
            '01.01.01.01': 'new', '01.01.01.02': 'new', '01.02.01': 'change'})
        self.assertFalse(any(item['marked'] for item in items.values()))
        self.assertEqual(items['01.02.01']['differs'], ['partner', 'fixed'])

    def _resend_without(self, item, **kwargs):
        schedule = {key: dict(row) for key, row in COMPLETE.items()}
        schedule[item].pop('partner')
        return self._send(schedule, **kwargs)

    def _contract_line(self, plan, item):
        return plan.line_ids.filtered(lambda l: l.resource_type == 'contract'
                                      and l.task_id == self._tasks()[item])

    def test_cr189_emptied_in_the_sheet(self):
        """Vaciar el contratista en la hoja lo quita del plan si vino de la
        hoja; el que se asignó en el plan se conserva."""
        self._sell()
        one, two = self.contractors
        _wizard, plan = self._send(COMPLETE)
        self.assertEqual(self._contract_line(plan, '01.02.01').sheet_partner_id, two)
        wizard, _plan = self._resend_without('01.02.01', accept=False)
        self.assertIn('se quita también del plan en 01.02.01 (CONTRATISTA ZZ-2)',
                      wizard.warnings_html)
        _wizard, plan = self._resend_without('01.02.01')
        found = self._contractors(plan)
        self.assertFalse(found['01.02.01'])
        self.assertEqual(found['01.01.01'], one)
        # Asignado en el plan: ni vaciarlo ni repetirlo en la hoja lo cambia.
        self._contract_line(plan, '01.02.01').partner_id = one
        wizard, plan = self._resend_without('01.02.01')
        self.assertEqual(self._contractors(plan)['01.02.01'], one)
        self.assertIn('conservan el que se asignó en el plan: 01.02.01', '%s %s' % (wizard.warnings_html, wizard.preview_html))
        schedule = {key: dict(row) for key, row in COMPLETE.items()}
        schedule['01.02.01']['partner'] = 'CONTRATISTA ZZ-1'
        self._send(schedule)
        _wizard, plan = self._resend_without('01.02.01')
        self.assertEqual(self._contractors(plan)['01.02.01'], one)
        # Un nombre que no se reconoce tampoco lo quita.
        schedule['01.01.01']['partner'] = 'NADIE CON ESE NOMBRE'
        _wizard, plan = self._send(schedule)
        self.assertEqual(self._contractors(plan)['01.01.01'], one)

    def test_cr189_resident_creates_the_activity(self):
        """El residente crea la actividad de contrata, no la edita ni la borra."""
        resident = self._resident()
        wizard = self.env['construction.budget.book.wizard'].with_user(resident).create({
            'sale_order_id': self.order.id, 'project_id': self.project.id, 'target': 'plan'})
        activity = wizard._contract_activity(
            {'uom': self.env.ref('uom.product_uom_unit')},
            {'code': 'ZC-NUEVA', 'name': 'Contrata nueva (test)', 'uom': '', 'cost': 12})
        self.assertEqual((activity.name, activity.create_uid, activity.default_price),
                         ('Contrata nueva (test)', resident, 12))
        self.assertTrue(activity.product_id)
        self.assertFalse(activity.has_access('write'))
        self.assertFalse(activity.has_access('unlink'))

    def test_cr189_the_order_keeps_its_contractor(self):
        """Criterio 7: con orden emitida la línea no cambia, y se avisa."""
        if 'construction.plan.contract.wizard' not in self.env:
            self.skipTest('Sin el puente de contratas')
        self._sell()
        _wizard, plan = self._send(COMPLETE)
        line = plan.line_ids.filtered(lambda l: l.resource_type == 'contract'
                                      and l.task_id == self._tasks()['01.02.01'])
        two = self.contractors[1]
        order = self.env['purchase.order'].create({
            'partner_id': two.id, 'construction_is_service_order': True,
            'construction_project_id': self.project.id,
            'order_line': [Command.create({
                'product_id': line.product_id.id, 'name': 'Contrata ZZ', 'product_qty': 500,
                'price_unit': 25})]})
        self.env['construction.resource.plan.allocation'].create({
            'plan_line_id': line.id, 'kind': 'service_order', 'qty_allocated': 500,
            'purchase_line_id': order.order_line.id})
        self.assertEqual(line._construction_held_partner(), two)
        schedule = {item: dict(row) for item, row in COMPLETE.items()}
        schedule['01.02.01']['partner'] = 'CONTRATISTA ZZ-1'
        schedule['01.01.01']['partner'] = 'CONTRATISTA ZZ-2'
        wizard, plan = self._send(schedule)
        self.assertIn('01.02.01 ya tiene orden con CONTRATISTA ZZ-2; se conserva.',
                      wizard.warnings_html or '' if wizard.state != 'done' else ' '.join(
                          wizard._parse()[2]))
        self.assertEqual(self._contractors(plan)['01.02.01'], two)
        self.assertEqual(self._contractors(plan)['01.01.01'], two)

    def test_cr189_cards_open_and_confirm(self):
        """Los datos de las tarjetas de la obra (CR-184 y CR-185): la celda que
        falta y las casillas que se confirmaron fuera de la hoja."""
        self._sell()
        self.project.construction_level_template_id.planning_by_content = True
        schedule = {item: dict(row) for item, row in COMPLETE.items()}
        schedule['01.03.01'].update(confirmed='', date_source='Presupuesto')
        self._send(schedule)
        task = self._tasks()['01.03.01']
        project = self.project.with_user(self._resident())
        action = project.action_construction_content_open(task.id, 'time', 'start')
        self.assertEqual(action['params']['construction_cell'],
                         {'item': '01.03.01', 'key': 'fixed', 'apu': False})
        document = self._document('plan')
        self.project._construction_confirm_dates(task)
        self.assertTrue(task.construction_dates_confirmed)
        self.assertEqual(document.construction_confirm_items, '01.03.01')
        document.with_user(self.planner).construction_confirmed_in_sheet()
        self.assertFalse(document.construction_confirm_items)
        self.assertFalse(self.project._construction_content_sheet_changed())

    # ------------------------------------------------------------------
    # CR-188
    # ------------------------------------------------------------------
    OUTSIDE = {'name': 'Contrapiso nivelado', 'mode': OWN, 'site_qty': 500, 'uom': 'm²',
               'start': '2027-02-15', 'end': '2027-02-26'}

    def _amounts(self, plan, item):
        task = self._tasks()[item]
        return task, plan.line_ids.filtered(lambda l: l.task_id == task)

    def test_cr188_from_the_catalog(self):
        """Criterio 3, con un residente sin derechos de administrador."""
        self._sell()
        partida = self._catalog()
        amount = self.order.amount_untaxed
        schedule = dict(COMPLETE, **{'01.02.02': dict(self.OUTSIDE, apu='ZA9', unit_cost=22)})
        resident = self._resident()
        _wizard, plan = self._send(schedule, resident)
        task, lines = self._amounts(plan, '01.02.02')
        self.assertTrue(task.construction_out_of_sale)
        self.assertFalse(task.sale_line_id)
        self.assertEqual(task.construction_partida_id, partida)
        self.assertEqual(task.construction_uom_id, partida.uom_id)
        self.assertEqual(sorted(lines.mapped('resource_type')), ['labor', 'material'])
        self.assertAlmostEqual(sum(lines.mapped('amount_planned')), 11000, 2)
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL + 11000, 2)
        self.assertEqual(self._site_day(task, 'planned_date_begin'), date(2027, 2, 15))
        self.assertEqual(task.parent_id, self._tasks()['01.02.01'].parent_id)
        # Otra vez no la duplica ni cambia su costo.
        _wizard, plan = self._send(schedule, resident)
        self.assertEqual(self._amounts(plan, '01.02.02')[0], task)
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL + 11000, 2)
        self.assertEqual(self.order.amount_untaxed, amount)
        # La hoja que se crea después la trae con su unidad y su APU.
        row = self.project._construction_schedule_from_plan(self.order)['01.02.02']
        self.assertEqual((row['origin'], row['apu'], row['uom']), (
            'Fuera de la venta', 'ZA9', partida.uom_id.name))
        # Quitarla de la hoja la quita del plan.
        _wizard, plan = self._send(COMPLETE, resident)
        self.assertNotIn('01.02.02', self._tasks())
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL, 2)

    def test_cr188_is_not_valued(self):
        """Criterio 6: la valorización al cliente solo trae lo vendido."""
        self._sell()
        row = dict(self.OUTSIDE, name='Limpieza final (test)', unit_cost=22)
        _wizard, plan = self._send(dict(COMPLETE, **{'01.02.02': row}), self._resident())
        plan.sudo().write({'state': 'approved'})
        delivery = self.env['construction.weekly.delivery'].create({
            'project_id': self.project.id, 'period_start': '2027-02-18'})
        delivery._refresh_lines()
        rows = self.env['construction.valuation']._get_line_values(
            self.project, delivery, date(2027, 2, 28))
        items = self.env['sale.order.line'].browse(
            [row['sale_line_id'] for row in rows]).mapped('construction_budget_item')
        self.assertEqual(sorted(items), sorted(COMPLETE))

    def test_cr188_by_hand(self):
        """Punto 2: sin catálogo, su costo unitario es una línea del plan; con
        contratista, una contrata suya. Dividida, reparte ese costo."""
        self._sell()
        resident = self._resident()
        row = dict(self.OUTSIDE, name='Limpieza final (test)', unit_cost=22)
        _wizard, plan = self._send(dict(COMPLETE, **{'01.02.02': row}), resident)
        _task, lines = self._amounts(plan, '01.02.02')
        self.assertEqual([(line.resource_type, line.amount_planned) for line in lines],
                         [('service', 11000.0)])
        # El residente crea la actividad de la contrata.
        row.update(mode=FULL, partner='CONTRATISTA ZZ-2')
        schedule = dict(COMPLETE, **{'01.02.02': row})
        wizard, plan = self._send(schedule, resident)
        self.assertNotIn('entró como servicio', wizard.preview_html)
        _task, lines = self._amounts(plan, '01.02.02')
        self.assertEqual([(line.resource_type, line.partner_id, line.amount_planned)
                          for line in lines], [('contract', self.contractors[1], 11000.0)])
        part = dict(row, origin='Fuera de la venta', mother='01.02.02')
        _wizard, plan = self._send(dict(COMPLETE, **{
            '01.02.02': row, '01.02.02.01': dict(part, name='Tramo 1', site_qty=300),
            '01.02.02.02': dict(part, name='Tramo 2', site_qty=200)}), resident)
        self.assertFalse(self._amounts(plan, '01.02.02')[1])
        self.assertEqual([sum(self._amounts(plan, item)[1].mapped('amount_planned'))
                          for item in ('01.02.02.01', '01.02.02.02')], [6600.0, 4400.0])
        self.assertFalse(self._tasks()['01.02.02.01'].sale_line_id)

    def test_cr188_title_without_sold_rows(self):
        """Criterio 7: llega al plan debajo de su título; sin costo, sin líneas."""
        self._sell()
        tree = SEDE + [('05', 'Obras exteriores', '', '', '', '', '', ''),
                       ('05.01', 'Veredas', '', '', '', '', '', '')]
        schedule = dict(COMPLETE, **{'05.01.01': dict(self.OUTSIDE, name='Vereda (test)')})
        _wizard, plan = self._send(schedule, self._resident(), tree=tree)
        task, lines = self._amounts(plan, '05.01.01')
        self.assertFalse(lines)
        self.assertIn('Veredas', task.parent_id.name)
        self.assertIn('Obras exteriores', task.parent_id.parent_id.name)
        self.assertEqual(task.construction_qty, 500)
        self.assertEqual(task.construction_level_line_id,
                         self._tasks()['01.03.01'].construction_level_line_id)
        self._send(schedule, tree=tree)
        self.assertEqual(self._tasks()['05.01.01'], task)


@tagged('post_install', '-at_install')
class TestCrevalPackage24Screen(SedeCommon, HttpCase):
    """La hoja con su modelo de cálculo (``static/tests/sheet``)."""

    def _check_sheet(self, name):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=120000'
            '&filter=@al_construction_planner_spreadsheet/sheet/%s' % name,
            '', '', login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded')

    def test_cr222_started_partida_in_an_older_site(self):
        """Paquete 30, CR-222, punto 18: en una obra con las fechas en la hoja,
        el envío conserva el inicio de la partida empezada y lo avisa."""
        self._sell()
        self._send({item: dict(row) for item, row in COMPLETE.items()})
        self.assertFalse(self.project.construction_single_schedule)
        Task, company = type(self.env['project.task']), self.env.company
        tasks = self._tasks()
        started = tasks['01.03.01']
        again = {item: dict(row) for item, row in COMPLETE.items()}
        again['01.03.01'].update(start='2027-02-08', end='2027-03-05')
        again['03.01.01'].update(start='2027-02-22', end='2027-03-12')
        with patch.object(Task, '_construction_record_days',
                          lambda self: {started.id: [date(2027, 2, 2)]} if started in self else {}):
            _wizard, plan = self._send(again)
        begin = started._gantt_date_fields()[0]
        self.assertEqual(company._construction_site_date(started[begin]), date(2027, 2, 1))
        self.assertEqual(company._construction_site_date(tasks['03.01.01'][begin]),
                         date(2027, 2, 22))
        self.assertTrue(any('conserva su inicio' in (body or '')
                            for body in (plan | plan).message_ids.mapped('body')))

    @no_retry
    def test_cr222_schedule_dates(self):
        """Paquete 30, CR-222: con un solo cronograma, la hoja muestra las
        fechas de Odoo y no las cambia."""
        self._sell()
        document = self._browser_plan('Hoja ZZ-SEDE cronograma')
        self._send({item: dict(row) for item, row in COMPLETE.items()})
        site, company = self.project, self.env.company
        site.construction_single_schedule = True
        task = self._tasks()['01.03.01']
        task.with_context(construction_schedule_engine=True).write(dict(zip(
            task._gantt_date_fields(), (
                company._construction_site_datetime(date(2027, 2, 8)),
                company._construction_site_datetime(date(2027, 2, 12), end=True)))))
        dates = document.with_user(self.planner)._get_spreadsheet_metadata()[
            'construction_schedule_dates']
        self.assertEqual(dates['01.03.01'], {'fixed': '2027-02-08', 'days': '5'})
        # El envío de la hoja no cambia las fechas que ya están en Odoo.
        again = {item: dict(row) for item, row in COMPLETE.items()}
        again['01.03.01'].update(start='2027-03-01', end='2027-03-05')
        self._send(again)
        self.assertEqual(site._construction_schedule_dates(self.order), dates)
        # Punto 7: «Traer la venta…» no propone fechas, y Excel dice por qué no.
        rows = {item: dict(row) for item, row in COMPLETE.items()}
        for index, row in enumerate(rows.values()):
            row.update(item='', fixed='2027-01-04', days=2, _row=index + 2)
        self.assertFalse([
            line for line in site._construction_plan_differences(self.order, rows)
            if set(line['differs']) & {'fixed', 'days', 'pred'}])
        row = {'title': False, 'kids': False, 'origin': 'Venta', 'mother': '',
               'date_source': 'Cronograma'}
        self.assertFalse({'fixed', 'days', 'pred'}
                         & document._construction_excel_editable('plan', row))
        self.assertIn('Planificación › Cronograma',
                      document._construction_excel_reason('plan', row, 'days'))
        self.assertFalse(document._construction_edits_data([
            {'type': 'UPDATE_CELL', 'sheetId': 'sheet_cronograma', 'content': 'Cronograma'}]))
        self._check_sheet('schedule_dates')

    @no_retry
    def test_cr225_project_rows(self):
        """Paquete 30, CR-225, punto 13: lo nuevo de Project entra a la hoja."""
        self._sell()
        self._browser_plan('Hoja ZZ-SEDE carga de Project')
        self._send({item: dict(row) for item, row in COMPLETE.items()})
        download = self.env['construction.project.download'].create({
            'project_id': self.project.id, 'rows': {}})
        self.env['construction.project.load'].create({
            'project_id': self.project.id, 'download_id': download.id, 'state': 'applied',
            'sheet_state': 'add', 'sheet_rows': [
                {'uid': '1', 'item': '01.02.01.01', 'parent': '01.02.01', 'kind': 'sub',
                 'name': 'Zona A', 'qty': 300, 'uom': 'm²', 'start': '2027-02-08', 'days': 2},
                {'uid': '2', 'item': '01.02.01.02', 'parent': '01.02.01', 'kind': 'sub',
                 'name': 'Zona B', 'qty': 200, 'uom': 'm²', 'start': '2027-02-10', 'days': 2},
                {'uid': '3', 'item': '01.03.09', 'parent': '01.03', 'kind': 'outside',
                 'name': 'Piso vinílico (test)', 'qty': 25, 'uom': 'm²', 'start': '2027-02-08',
                 'days': 3}]})
        self._check_sheet('project_load_rows')

    @no_retry
    def test_cr186_rows(self):
        self._sell()
        self._browser_plan('Hoja ZZ-SEDE filas')
        self._check_sheet('schedule_rows')

    @no_retry
    def test_cr187_split(self):
        self._sell()
        self._browser_plan('Hoja ZZ-SEDE tramos')
        self._check_sheet('subpartidas')

    @no_retry
    def test_cr189_dates(self):
        self._sell()
        self._browser_plan('Hoja ZZ-SEDE fechas')
        self._check_sheet('confirm_dates')

    @no_retry
    def test_cr188_outside(self):
        self._sell()
        self._catalog()
        self._browser_plan('Hoja ZZ-SEDE fuera')
        self._check_sheet('outside')
