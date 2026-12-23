# -*- coding: utf-8 -*-
"""Paquete 22 de CREVAL, CR-168: el ítem en Odoo se lee igual que en el Excel."""
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase

from odoo.addons.al_construction_planner.models.common import (
    budget_code_levels, budget_item_texts,
)

from .tienda_common import TIENDA_COST, TIENDA_ITEMS, TIENDA_LEVELS, TiendaMixin


@tagged('post_install', '-at_install')
class TestCrevalPackage22Import(TiendaMixin, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        # Quien cotiza: sin derechos de administrador ni de configuración.
        cls.seller = new_test_user(
            env, 'zz22_cotiza', name='Cotiza ZZ (test)',
            groups='sales_team.group_sale_salesman_all_leads,'
                   'al_construction_planner.group_planner_plan_planner')
        partner = env['res.partner'].create({'name': 'CLIENTE ZZ-TIENDA (test)'})
        cls.order = env['sale.order'].create({'partner_id': partner.id, 'user_id': cls.seller.id})

    def _texts(self, *cells):
        return budget_item_texts([cell if isinstance(cell, tuple) else (cell, 'General')
                                  for cell in cells])[0]

    def test_cr168_reading(self):
        """Tabla de casos de la lectura."""
        # Texto: igual, con uno o dos dígitos por nivel (criterio 7).
        for items in (['1.1', '1.1.1', '1.1.10'], ['01', '01.01', '01.01.01'], ['1.10']):
            self.assertEqual(self._texts(*items), items)
        # Número sin pares: un solo dígito (criterio 8).
        self.assertEqual(self._texts(1, 1.1, 1.2, 2, 2.1), ['1', '1.1', '1.2', '2', '2.1'])
        # Con pares, el impar se completa.
        self.assertEqual(self._texts(2.01, 2.1, 2.099999999999998, 2.100099999999998),
                         ['2.01', '2.10', '2.10', '2.1001'])
        # Con decimales fijos, como se ve en la celda.
        self.assertEqual(self._texts((2.1, '0.00'), (2.0199999999999996, '0.00'), (3, '0.00')),
                         ['2.10', '2.02', '3.00'])
        self.assertEqual(self._texts((2.0103000000000004, '#,##0.0000')), ['2.0103'])
        # Vacío y residuos.
        texts, adjusted = budget_item_texts([(None, ''), (2.0199999999999996, 'General'), (3.01, '')])
        self.assertEqual(texts, ['', '2.02', '3.01'])
        self.assertEqual(adjusted, [('2.0199999999999996', '2.02')])

    def test_cr168_tienda(self):
        """Criterios 1, 2, 3, 5 y 6 en la cotización."""
        self._tienda_uoms()
        wizard = self._tienda_wizard(self.order, self.seller)
        wizard.action_preview()
        # openpyxl escribe 16 cifras: en el archivo de prueba quedan dos con residuo.
        self.assertIn('Se ajustaron 2 ítems con residuo decimal; p. ej. 2.099999999999998 → 2.10.',
                      wizard.preview_html)
        self.assertIn('3 secciones, 5 subsecciones y 8 partidas', wizard.preview_html)
        self.assertAlmostEqual(wizard.amount_file, TIENDA_COST, 2)
        entries, _warnings = wizard._parse()
        self.assertEqual([entry['item'] for entry in entries], TIENDA_ITEMS)
        self.assertEqual([len(budget_code_levels(item)) for item in TIENDA_ITEMS], TIENDA_LEVELS)
        wizard.action_import()
        names = self.order.order_line.sorted('sequence').mapped('name')
        self.assertEqual([name.split(' ')[0] for name in names], TIENDA_ITEMS)
        self.assertAlmostEqual(self.order.amount_untaxed, TIENDA_COST, 2)
