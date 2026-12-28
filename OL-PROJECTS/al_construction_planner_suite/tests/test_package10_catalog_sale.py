# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-84: el libro de APU y presupuesto con el catálogo
de partidas (importación del Excel estándar y envío de la hoja), con los
datos de ejemplo del requerimiento [E]: Arquitectura (ARQ) › Tabiquería ›
«Tabique tipo 1» y «Tabique tipo 3» en m2, y el alias «Tabique acústico» de
«Tabique tipo 3» para el cliente ZZ."""
import base64
from io import BytesIO

from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase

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
        cls.group = env['construction.partida.group'].create({
            'name': 'Tabiquería', 'specialty_account_id': cls.arq.id})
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
                   'al_construction_planner.group_planner_plan_planner')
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
        return base64.b64encode(output.getvalue())

    def _review(self, rows):
        wizard = self.env['construction.budget.book.wizard'].create({
            'sale_order_id': self.order.id, 'target': 'budget', 'file': self._book(rows),
            'filename': 'zz05.xlsx', 'accept_warnings': True})
        wizard.action_preview()
        return wizard

    def _answer(self, wizard, answers):
        """Responde la ventana «Homologar partidas»: {nombre: partida o None
        (nueva)}."""
        data = wizard.homologation_data()
        self.assertEqual({row['name'] for row in data['rows']}, set(answers))
        wizard.homologation_apply([dict(
            {key: row[key] for key in ('key', 'sheet', 'item', 'name', 'uom_id')},
            **({'answer': 'catalog', 'partida_id': answers[row['name']].id}
               if answers[row['name']] else {'answer': 'new', 'values': {
                   'name': row['name'], 'uom_id': row['uom_id'], 'specialty_id': self.arq.id,
                   'group_id': self.group.id}})) for row in data['rows']])
        return data

    def _send(self, rows):
        wizard = self._review(rows)
        self.assertTrue(wizard.can_send, wizard.homologation_html or wizard.preview_html)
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
        wizard = self._review(self._rows())
        # Paquete 30, CR-226: lo que el catálogo no reconoce se pregunta.
        self.assertFalse(wizard.can_send)
        self.assertEqual(wizard.homologation_count, 2)
        data = self._answer(wizard, {'Tabique tipo uno': self.tipo1,
                                     'Tabique acústico doble placa': None})
        suggested = {row['name']: row['suggestions'][0]['name'] for row in data['rows']
                     if row['suggestions']}
        self.assertIn(suggested['Tabique tipo uno'], ('Tabique tipo 1', 'Tabique tipo 3'))
        alias = self.tipo1.alias_ids.filtered(lambda a: a.name == 'Tabique tipo uno')
        self.assertEqual(alias.partner_id, self.customer)
        proposal = self.env['construction.partida'].search([
            ('name', '=', 'Tabique acústico doble placa')])
        self.assertEqual((proposal.state, proposal.code[:5]), ('proposed', 'PROP-'))
        self.assertEqual(proposal.specialty_account_id, self.arq)
        # Con la propuesta pendiente, no pasa; la misma al volver a cargarlo.
        self.assertFalse(wizard.can_send)
        with self.assertRaises(UserError):
            wizard.action_import()
        again = self._review(self._rows())
        self.assertEqual((again.homologation_count, again.homologation_pending), (0, 1))
        self.assertEqual(self.env['construction.partida'].search_count([
            ('name', '=', 'Tabique acústico doble placa')]), 1)
        # Unida a «Tabique tipo 3», el libro pasa.
        proposal.with_user(self.catalog_admin).action_merge(self.tipo3)
        self._send(self._rows())
        self.assertEqual(self._line('02.03').construction_catalog_partida_id, self.tipo3)
        # Criterio 2 y 6: «Tabique acústico» es alias del cliente → ARQ tipo 3;
        # la descripción para el cliente es el nombre del cliente.
        first = self._line('02.01')
        self.assertEqual(first.construction_catalog_partida_id, self.tipo3)
        self.assertEqual(first.construction_catalog_match, 'alias')
        self.assertEqual(first.name, '02.01 Tabique acústico')
        self.assertEqual(self._line('02.02').construction_catalog_partida_id, self.tipo1)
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
        self.order._construction_check_catalog_pending()

    def test_task_gets_catalog_and_item(self):
        """La tarea de la partida hereda la partida del catálogo y el ítem."""
        self._send(self._rows()[:1])
        line = self._line('02.01')
        values = self.order._construction_partida_values(line, self.project, {})
        self.assertEqual(values['construction_partida_id'], self.tipo3.id)
        self.assertEqual(values['construction_item'], '02.01')
