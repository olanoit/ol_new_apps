# -*- coding: utf-8 -*-
"""Paquete 13 de CREVAL, CR-108: listas en OBRA, filas por el parámetro de la
compañía y «Total con IGV» de INICIO desde PIE DE PRESUPUESTO. Datos
ficticios."""
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner_spreadsheet.models.project_project import (
    OBRA_LABELS,
)
from odoo.addons.al_construction_planner_suite.tests.test_budget_book_creval import (
    TestBudgetBook,
)


@tagged('post_install', '-at_install')
class TestPackage13Sheet(TestBudgetBook):

    def _sheets(self, project=None):
        Project = self.env['project.project']
        if hasattr(self, 'p13_user'):
            Project = Project.with_user(self.p13_user)
        data = Project._construction_budget_spreadsheet_data(self.order, project)
        return {sheet['name']: sheet for sheet in data['sheets']}

    def test_obra_lists(self):
        """Criterio 1: flecha y bloqueo en Moneda, Tipo de contrato y Formato
        de impresión."""
        sheets = self._sheets(self.project)
        rules = {rule['ranges'][0]: rule for rule in sheets['OBRA']['dataValidationRules']}
        for label, expected in (('Tipo de contrato', ['Suma alzada', 'Precios unitarios']),
                                ('Formato de impresión', ['Solo precios', 'Desglosado'])):
            rule = rules['B%s' % (OBRA_LABELS.index(label) + 1)]
            self.assertTrue(rule['isBlocking'])
            self.assertEqual(rule['criterion']['displayStyle'], 'arrow')
            self.assertEqual(rule['criterion']['values'], expected)
        currencies = rules['B%s' % (OBRA_LABELS.index('Moneda') + 1)]['criterion']['values']
        self.assertIn(self.env.company.currency_id.name, currencies)

    def test_rows_from_company(self):
        """Criterio 2: 600 filas por defecto; la fila 601 de PRESUPUESTO tiene
        su lista; con el parámetro en 900, 900 filas."""
        self.project.construction_spreadsheet_rows = 0
        self.env.company.construction_worksheet_rows = 600
        sheets = self._sheets()
        mode = next(rule for rule in sheets['PRESUPUESTO']['dataValidationRules']
                    if rule['id'] == 'PRESUPUESTO_mode')
        self.assertTrue(mode['ranges'][0].endswith('601'))
        self.env.company.construction_worksheet_rows = 900
        sheets = self._sheets()
        mode = next(rule for rule in sheets['PRESUPUESTO']['dataValidationRules']
                    if rule['id'] == 'PRESUPUESTO_mode')
        self.assertTrue(mode['ranges'][0].endswith('901'))
        # «Filas» de la obra manda si está lleno.
        self.project.construction_spreadsheet_rows = 700
        sheets = self._sheets(self.project)
        mode = next(rule for rule in sheets['PRESUPUESTO']['dataValidationRules']
                    if rule['id'] == 'PRESUPUESTO_mode')
        self.assertTrue(mode['ranges'][0].endswith('701'))

    def test_start_total_from_footer(self):
        """Criterio 3: «Total con IGV» de INICIO es el total del pie."""
        self.p13_user = new_test_user(
            self.env, 'p13_presupuestador', name='Presupuestador P13 (test)',
            groups='base.group_user,sales_team.group_sale_salesman,'
                   'al_construction_planner.group_planner_plan_planner')
        sheets = self._sheets()
        self.assertEqual(sheets['INICIO']['cells']['A20'], 'Total con IGV')
        self.assertEqual(sheets['INICIO']['cells']['B20'], "='PIE DE PRESUPUESTO'!$B$11")
        self.assertEqual(sheets['PIE DE PRESUPUESTO']['cells']['A11'], 'Total')
