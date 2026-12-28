# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-226: «Homologar partidas» en la hoja de presupuesto y
en la de planificación, con quien cotiza y quien planifica."""
import base64
import json

from odoo.tests import HttpCase, no_retry, tagged

from .sede_common import COMPLETE, SEDE, unit_cost
from .test_creval_package30 import Package30Common

LEVELING, CURB = 'Nivelado de piso', 'Sardinel de concreto para base de tabique'
TREE = [(row[0], {'01.02.01': LEVELING, '01.01.01': CURB}.get(row[0], row[1]), *row[2:])
        for row in SEDE]


class HomologationCommon(Package30Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.base = cls._catalog(cls)
        cls.specialty = cls.base.specialty_account_id
        cls.group = env['construction.partida.group'].create({
            'name': 'Obras menores ZZ (test)', 'specialty_account_id': cls.specialty.id})
        cls.company.write({'construction_catalog_approve_new': True,
                           'construction_approval_engine': 'tier'})
        # El catálogo reconoce todo menos los dos nombres de los criterios.
        Wizard = env['construction.budget.book.wizard']
        env['construction.partida'].create([{
            'name': name, 'uom_id': Wizard._uom(uom).id, 'company_id': cls.company.id,
            'specialty_account_id': cls.specialty.id}
            for _item, name, uom, *_rest in TREE if uom and name not in (LEVELING, CURB)])
        cls.known = env['construction.partida'].create({
            'name': 'Nivelación y preparación de piso', 'uom_id': Wizard._uom('m²').id,
            'company_id': cls.company.id, 'specialty_account_id': cls.specialty.id})

    def _sale_document(self):
        if not self._document('sale'):
            self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        return self._document('sale').with_user(self.budgeter)

    def _answers(self, data, chosen):
        return [dict({key: row[key] for key in ('key', 'sheet', 'item', 'name', 'uom_id')}, **(
            {'answer': 'catalog', 'partida_id': chosen[row['name']].id} if chosen[row['name']]
            else {'answer': 'new', 'values': {
                'name': row['name'], 'uom_id': row['uom_id'], 'specialty_id': self.specialty.id,
                'group_id': self.group.id}})) for row in data['rows']]


@tagged('post_install', '-at_install')
class TestCrevalPackage30Homologation(HomologationCommon):

    def test_cr226_sale_sheet(self):
        document = self._sale_document()
        sheets = self._sede_sheets(tree=TREE)
        self.assertTrue(document._get_spreadsheet_metadata()['construction_homologates'])
        result = document.action_construction_validate(sheets)
        data = result['homologation']
        self.assertEqual({row['name'] for row in data['rows']}, {LEVELING, CURB})
        self.assertGreaterEqual(result['errors'], 2)
        leveling = next(row for row in data['rows'] if row['name'] == LEVELING)
        self.assertEqual(leveling['suggestions'][0]['id'], self.known.id)
        place = leveling['places'][0]
        self.assertEqual((place['sheet'], place['item']), ('PRESUPUESTO', '01.02.01'))
        self.assertIn(LEVELING, sheets['PRESUPUESTO'][place['row'] - 1])
        applied = document.construction_homologation_apply(
            sheets, self._answers(data, {LEVELING: self.known, CURB: None}))
        value = applied['values'][leveling['key']]
        self.assertEqual((value['name'], value['client_description'], value['keep_uom']),
                         (self.known.name, LEVELING, True))
        self.assertIn(LEVELING, self.known.alias_ids.mapped('name'))
        proposal = self.env['construction.partida'].search([('name', '=', CURB)])
        self.assertEqual((proposal.state, proposal.proposed_qty), ('proposed', 600))
        self.assertAlmostEqual(proposal.proposed_unit_cost, unit_cost('ZA1'), 2)
        self.assertTrue(any(CURB in row and 'Propuesta' in row
                            for row in applied['partidas']['rows']))
        # Criterio 8: la hoja sigue, pero no pasa.
        result = document.action_construction_validate(sheets)
        self.assertFalse(result['homologation']['rows'])
        self.assertEqual([row['name'] for row in result['homologation']['pending']], [CURB])
        # Criterio 5: aprobada, la reconoce sin tocar la fila.
        proposal._construction_approve()
        result = document.action_construction_validate(sheets)
        self.assertFalse(result['homologation'])
        self._send_budget(sheets)
        line = self._line('01.01.01')
        self.assertEqual(line.construction_catalog_partida_id, proposal)
        self.assertEqual(line.product_uom_qty, 600)

    def test_cr226_plan_sheet(self):
        """Criterio 10: la fila fuera de la venta, por homologar y aprobar."""
        tree = list(SEDE)
        self.env['construction.partida'].create([{
            'name': name, 'uom_id': self.known.uom_id.id, 'company_id': self.company.id,
            'specialty_account_id': self.specialty.id}
            for item, name, *_rest in SEDE if item in ('01.01.01', '01.02.01')])
        self._sell()
        name = 'Letrero luminoso de fachada'
        schedule = {item: dict(values) for item, values in COMPLETE.items()}
        schedule['01.03.02'] = {
            'name': name, 'uom': 'm²', 'apu': 'ZA9', 'site_qty': 1, 'mode': 'Personal propio',
            'unit_cost': 22.0,
            'start': '2027-02-01', 'end': '2027-02-05'}
        # Con la regla de «completo» de la plantilla y sin ella.
        document = self._sede_plan().with_user(self.planner)
        sheets = self._sede_sheets(schedule=schedule, tree=tree)
        result = document.action_construction_validate(sheets)
        data = result['homologation']
        self.assertEqual([row['name'] for row in data['rows']], [name])
        self.assertEqual(data['rows'][0]['places'][0]['sheet'], 'CRONOGRAMA')
        document.construction_homologation_apply(sheets, self._answers(data, {name: None}))
        result = document.action_construction_validate(sheets)
        self.assertEqual([row['name'] for row in result['homologation']['pending']], [name])
        self.assertTrue(result['errors'])
        proposal = self.env['construction.partida'].search([('name', '=', name)])
        self.assertEqual((proposal.proposed_ref, proposal.proposed_qty), (self.project, 1))
        self.project.construction_level_template_id.planning_by_content = True
        content = document.action_construction_validate(sheets)
        self.assertEqual([row['name'] for row in content['homologation']['pending']], [name])
        wizard, _plan = self._send(schedule, accept=False)
        self.assertFalse(wizard.can_send)
        proposal._construction_approve()
        self.assertFalse(document.action_construction_validate(sheets)['homologation'])


@tagged('post_install', '-at_install')
class TestCrevalPackage30HomologationScreen(HomologationCommon, HttpCase):

    @no_retry
    def test_cr226_screen(self):
        """Homologar en la hoja: dos filas, la conocida y la nueva; después, lo
        que falta aprobar."""
        self.env['construction.partida'].create([{
            'name': name, 'uom_id': self.known.uom_id.id, 'company_id': self.company.id,
            'specialty_account_id': self.specialty.id}
            for item, name, *_rest in SEDE if item in ('01.01.01', '01.02.01')])
        self._send_budget()
        self.company.construction_worksheet_rows = 60
        document = self._document('sale')
        document.datas = base64.b64encode(json.dumps(self._sale_sheet_data()).encode())
        document.name = 'Hoja ZZ-SEDE homologar'
        self.env.ref('base.user_admin').write({
            'company_ids': [(4, self.company.id)], 'company_id': self.company.id})
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=120000'
            '&filter=@al_construction_planner_spreadsheet/sheet/homologation',
            '', '', login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded')
