# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-84: el libro de APU y presupuesto con el catálogo
de partidas (importación del Excel estándar y envío de la hoja), con los
datos de ejemplo del requerimiento [E]: Arquitectura (ARQ) › Tabiquería ›
«Tabique tipo 1» y «Tabique tipo 3» en m2, y el alias «Tabique acústico» de
«Tabique tipo 3» para el cliente ZZ."""
from io import BytesIO

from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase
from odoo.tools import BinaryBytes

FEATURE = 'al_construction_planner.group_planner_feature_partida_catalog'


@tagged('post_install', '-at_install')
class TestPackage10CatalogSale(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env.ref('base.group_user').sudo()._apply_group(env.ref(FEATURE))
        env['tier.definition'].search([('model', '=', 'construction.resource.plan')]).active = False
        env.company.construction_catalog_approve_new = True
        cls.m2 = env['uom.uom'].create({'name': 'm2 ZZ10', 'relative_factor': 1.0})
        cls.und = env.ref('uom.product_uom_unit')
        plan = env['account.analytic.plan'].create({'name': 'Especialidad ZZ10 (test)'})
        cls.arq = env['account.analytic.account'].create({
            'name': 'Arquitectura', 'plan_id': plan.id, 'construction_prefix': 'ARQ'})
        Partida = env['construction.partida']
        cls.tipo1 = Partida.create({'name': 'Tabique tipo 1', 'uom_id': cls.m2.id,
                                    'specialty_account_id': cls.arq.id})
        cls.tipo3 = Partida.create({'name': 'Tabique tipo 3', 'uom_id': cls.m2.id,
                                    'specialty_account_id': cls.arq.id})
        cls.customer = env['res.partner'].create({'name': 'Cliente ZZ10 (test)',
                                                  'is_company': True})
        env['construction.partida.alias'].create({
            'partida_id': cls.tipo3.id, 'name': 'Tabique acústico',
            'partner_id': cls.customer.id})
        template = env['construction.level.template'].create({
            'name': 'Catálogo ZZ10 (test)', 'line_ids': [
                (0, 0, {'sequence': 1, 'name': 'Especialidad', 'role': 'group'}),
                (0, 0, {'sequence': 2, 'name': 'Sub-especialidad', 'role': 'group'}),
                (0, 0, {'sequence': 3, 'name': 'Partida', 'role': 'space'})]})
        cls.project = env['project.project'].create({
            'name': 'ZZ-05 (test)', 'is_construction_site': True,
            'construction_level_template_id': template.id, 'allow_billable': True,
            'construction_apu_source': 'excel', 'partner_id': cls.customer.id})
        cls.order = env['sale.order'].create({'partner_id': cls.customer.id,
                                              'project_id': cls.project.id})
        cls.estimator = new_test_user(
            env, 'zz10_presupuestador', name='Presupuestador ZZ10 (test)',
            groups='base.group_user,sales_team.group_sale_salesman,'
                   'al_construction_planner.group_planner_plan_viewer')
        cls.catalog_admin = new_test_user(
            env, 'zz10_admin_catalogo', name='Catálogo ZZ10 (test)',
            groups='base.group_user,al_construction_planner.group_planner_catalog_admin')

    def _book(self, rows):
        from openpyxl import Workbook
        book = Workbook()
        sheet = book.active
        sheet.title = 'OBRA'
        sheet.append(('Obra', 'ZZ-05'))
        for name in ('INSUMOS', 'APU', 'APU_DETALLE'):
            book.create_sheet(name)
        book['INSUMOS'].append(['Código', 'Descripción', 'Tipo de insumo', 'Unidad',
                                'Precio sin IGV', 'Moneda'])
        book['APU'].append(['Código', 'Descripción', 'Unidad', 'Rendimiento por día'])
        book['APU_DETALLE'].append(['Código del APU', 'Código del insumo', 'Cantidad por unidad'])
        sheet = book.create_sheet('PRESUPUESTO')
        sheet.append(['Ítem', 'Especialidad', 'Sub-especialidad', 'Partida', 'Unidad',
                      'Metrado real', 'Costo unitario sin APU',
                      'Partida (catálogo): escriba el nombre', 'Descripción para el cliente',
                      'Guardar como alias'])
        for row in rows:
            sheet.append(row)
        sheet = book.create_sheet('LISTAS')
        sheet.append(['Tipo de insumo', None, 'Modalidad', None, 'Escrito como', 'Unidad'])
        sheet.append([None, None, None, None, 'm2', self.m2.name])
        sheet.append([None, None, None, None, 'und', self.und.name])
        output = BytesIO()
        book.save(output)
        return BinaryBytes(output.getvalue())

    def _send(self, rows):
        wizard = self.env['construction.budget.book.wizard'].create({
            'sale_order_id': self.order.id, 'target': 'budget', 'file': self._book(rows),
            'filename': 'zz05.xlsx', 'accept_warnings': True})
        wizard.action_preview()
        wizard.accept_warnings = True
        wizard.action_import()
        return wizard

    def _line(self, item):
        return self.order.order_line.filtered(lambda l: l.construction_budget_item == item)

    ROWS = [
        ['02.01', 'Arquitectura', 'Tabiquería', 'Tabique acústico', 'm2', 340, 50, None, None,
         None],
        ['02.02', 'Arquitectura', 'Tabiquería', 'Tabique tipo uno', 'm2', 120, 48, None, None,
         None],
        ['02.03', 'Arquitectura', 'Tabiquería', 'Tabique acústico doble placa', 'm2', 80, 70,
         None, None, None],
        ['03.01', 'Obras provisionales', 'Cercos', 'Tabique tipo 1', 'und', 4, 30, None, None,
         None],
        ['02.04', 'Arquitectura', 'Tabiquería', 'Tabique del eje C', 'm2', 60, 52,
         'Tabique tipo 3 · m2 ZZ10 · %s', 'Tabique acústico eje C (color gris)', 'Sí'],
    ]

    def _rows(self):
        rows = [list(row) for row in self.ROWS]
        rows[4][7] = rows[4][7] % self.tipo3.code
        return rows

    def test_book_with_catalog(self):
        wizard = self._send(self._rows())
        # Criterio 2 y 6: «Tabique acústico» es alias del cliente → ARQ tipo 3;
        # la descripción para el cliente es el nombre del cliente.
        first = self._line('02.01')
        self.assertEqual(first.construction_catalog_partida_id, self.tipo3)
        self.assertEqual(first.construction_catalog_match, 'alias')
        self.assertEqual(first.name, '02.01 Tabique acústico')
        # Criterio 6: «Tabique tipo uno» es parecida y queda como alias.
        second = self._line('02.02')
        self.assertEqual(second.construction_catalog_partida_id, self.tipo1)
        self.assertEqual(second.construction_catalog_match, 'similar')
        alias = self.tipo1.alias_ids.filtered(lambda a: a.name == 'Tabique tipo uno')
        self.assertEqual(alias.partner_id, self.customer)
        # Criterio 3: sin coincidencia, partida propuesta con código provisional.
        proposal = self._line('02.03').construction_catalog_partida_id
        self.assertEqual(proposal.state, 'proposed')
        self.assertTrue(proposal.code.startswith('PROP-'))
        self.assertEqual(proposal.specialty_account_id, self.arq)
        self.assertEqual(self._line('02.03').construction_catalog_match, 'proposed')
        # Criterios 12 y 13: «Tabique tipo 1» en «und» bajo otra sección es
        # la variante de la partida transversal.
        variant = self._line('03.01').construction_catalog_partida_id
        self.assertEqual(variant.base_id, self.tipo1)
        self.assertEqual(variant.uom_id, self.und)
        # Elegida de la lista, con descripción para el cliente guardada como
        # alias.
        chosen = self._line('02.04')
        self.assertEqual(chosen.construction_catalog_partida_id, self.tipo3)
        self.assertEqual(chosen.name, '02.04 Tabique acústico eje C (color gris)')
        self.assertIn('Tabique acústico eje C (color gris)', self.tipo3.alias_ids.mapped('name'))
        # Criterio 14: el campo de texto de mobiliario no cambia.
        self.assertFalse(any(self.order.order_line.mapped('construction_partida')))
        # Un segundo envío sin cambios no crea otra propuesta.
        Partida = self.env['construction.partida']
        before = Partida.search_count([('state', '=', 'proposed')])
        self._send(self._rows())
        self.assertEqual(Partida.search_count([('state', '=', 'proposed')]), before)
        # «Traer la venta» espera a que se resuelva la propuesta.
        with self.assertRaises(UserError) as error:
            self.order._construction_check_catalog_pending()
        self.assertIn('Tabique acústico doble placa', str(error.exception))
        # Criterio 4: unirla a «Tabique tipo 3» mueve la línea y libera la venta.
        proposal.with_user(self.catalog_admin).action_merge(self.tipo3)
        self.assertEqual(self._line('02.03').construction_catalog_partida_id, self.tipo3)
        self.order._construction_check_catalog_pending()

    def test_task_gets_catalog_and_item(self):
        """La tarea de la partida hereda la partida del catálogo y el ítem."""
        self._send(self._rows()[:2])
        line = self._line('02.01')
        values = self.order._construction_partida_values(line, self.project, {})
        self.assertEqual(values['construction_partida_id'], self.tipo3.id)
        self.assertEqual(values['construction_item'], '02.01')
