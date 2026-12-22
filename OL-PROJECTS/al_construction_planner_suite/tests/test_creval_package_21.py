# -*- coding: utf-8 -*-
"""Paquete 21 de CREVAL: código de la obra desde la venta (CR-164). Datos
ficticios."""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, HttpCase, tagged

from odoo.addons.al_construction_planner.tests.project_file import build_file

from .test_creval_package_15 import TestCrevalPackage15Manager


class Package21Common(TestCrevalPackage15Manager):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_code_auto = True
        cls.company.partner_id.tz = 'America/Lima'
        cls.client.write({'name': 'ZZ Banco (test)', 'is_company': True,
                          'construction_abbreviation': 'ZZB'})
        cls.bare = cls.env['res.partner'].create({'name': 'ZZ TIENDAS S.A.C.', 'is_company': True})

    def _code(self, order, year='26', client='ZZB'):
        number = order.name.lstrip('S').lstrip('0')
        return 'SO%s-%s-%s' % (number, year, client)


# Las pruebas del paquete 15 ya corren en su clase.
for _name in dir(TestCrevalPackage15Manager):
    if _name.startswith('test_'):
        setattr(Package21Common, _name, None)


@tagged('post_install', '-at_install')
class TestCrevalPackage21SiteCode(Package21Common):

    def test_code_of_the_new_site(self):
        """Criterios 1, 6, 7 y 8, con un vendedor sin derechos de administrador."""
        with freeze_time('2026-12-22 15:00:00'):
            order = self._quotation('OS-4567')
            code = self._code(order)
            self.assertEqual(order.construction_site_code, code)
            order.action_confirm()
        site = self._site_of(order)
        self.assertEqual((site.construction_code, site.name), (code, code + ' Oficina'))
        self.assertEqual(site.account_id.code, code)
        self.assertEqual(site.construction_location_id.name, code)
        contract = self.env['construction.contract'].search([('project_id', '=', site.id)])
        self.assertEqual(contract.client_order_ref, 'OS-4567')
        self.client.construction_abbreviation = 'OTRO'
        with freeze_time('2027-02-01 15:00:00'):
            order.sudo()._action_cancel()
            order.sudo().action_draft()
            order.action_confirm()
        self.assertEqual(self._site_of(order), site)
        self.assertEqual((site.construction_code, order.construction_site_code), (code, code))

    def test_missing_abbreviation(self):
        """Criterio 2: el aviso y la abreviatura desde la cotización."""
        order = self._quotation(False, partner_id=self.bare.id, construction_site_name=False)
        self.assertTrue(order.construction_site_code.endswith('-?'))
        for check in (order.action_confirm, order._sale_approval_check_request):
            with self.assertRaises(UserError) as caught:
                check()
            self.assertIn('Complete la Abreviatura del cliente ZZ TIENDAS S.A.C.',
                          str(caught.exception))
            self.assertIn('Complete el Nombre de la obra.', str(caught.exception))
            self.assertNotIn('Referencia', str(caught.exception))
        seller_client = self.bare.with_user(self.seller)
        denied = AccessError('sin permiso sobre contactos')
        with patch.object(type(self.bare), 'check_access', autospec=True,
                          side_effect=lambda records, operation: (_ for _ in ()).throw(denied)
                          if operation == 'write' and records._name == 'res.partner'
                          and not records.env.su else None):
            with self.assertRaises(AccessError):
                seller_client.check_access('write')
            with Form(order) as form:
                form.construction_site_name = 'Tienda'
                form.construction_client_abbreviation = ' zzt '
        self.assertEqual(self.bare.construction_abbreviation, 'ZZT')
        order.construction_client_abbreviation = 'XX'
        self.assertEqual(self.bare.construction_abbreviation, 'ZZT', 'Solo mientras está vacía')
        order.action_confirm()
        self.assertTrue(self._site_of(order).construction_code.endswith('-ZZT'))

    def test_abbreviation_format(self):
        """Criterio 3."""
        self.bare.construction_abbreviation = ' bcp '
        self.assertEqual(self.bare.construction_abbreviation, 'BCP')
        for wrong in ('B C P', 'BCP-1', 'ÑANDÚ', 'ABCDEFGHIJK'):
            with self.assertRaises(ValidationError):
                self.bare.construction_abbreviation = wrong

    def test_year_of_the_confirmation(self):
        """Criterios 4 y 5: el año de Lima, no el de la creación ni el de UTC."""
        with freeze_time('2026-12-22 15:00:00'):
            later, eve = self._quotation(False), self._quotation(False)
        with freeze_time('2027-01-04 15:00:00'):
            later.action_confirm()
        with freeze_time('2027-01-01 01:00:00'):
            eve.action_confirm()
        self.assertEqual(self._site_of(later).construction_code, self._code(later, '27'))
        self.assertEqual(self._site_of(eve).construction_code, self._code(eve, '26'))

    def test_format(self):
        """Criterio 9 y las variables."""
        for wrong, reason in (('{aa}-{cliente}', 'Falta {venta}'),
                              ('SO{venta}-{obra}', 'La variable {obra} no existe'),
                              ('SO {venta}', 'No lleva espacios'), ('SO{venta}-{', 'llave')):
            with self.assertRaisesRegex(ValidationError, reason):
                self.company.construction_code_format = wrong
        self.company.construction_code_format = 'OB{venta}.{aaaa}'
        with freeze_time('2026-12-22 15:00:00'):
            order = self._quotation(False, partner_id=self.bare.id)
            order.sudo().name = '2026/VTA-00054'
            self.assertEqual(order.construction_site_code, 'OB54.2026')
            order.action_confirm()  # sin {cliente} no se pide la abreviatura
        settings = self.env['res.config.settings'].new({'company_id': self.company.id})
        settings.construction_code_format = '{cliente}-{venta}'
        self.assertEqual(settings.construction_code_example, 'BCP-54')
        settings.construction_code_format = '{cliente}'
        self.assertIn('Falta {venta}', settings.construction_code_example)

    def test_repeated_code(self):
        """El código de una obra archivada también cuenta."""
        with freeze_time('2026-12-22 15:00:00'):
            order = self._quotation(False)
            self.env['project.project'].create({
                'name': 'Archivada', 'is_construction_site': True, 'active': False,
                'company_id': self.company.id, 'construction_code': self._code(order)})
            with self.assertRaisesRegex(UserError, 'ya lo usa la obra'):
                order.action_confirm()

    def test_linked_and_without_site(self):
        self.site.construction_code = 'ANT-01'
        order = self._quotation('OS-1')
        order.sudo().project_id = self.site
        self.assertEqual(order.construction_site_code, 'ANT-01')
        plain = self.env['sale.order'].with_user(self.seller).create({'partner_id': self.client.id})
        self.assertFalse(plain.construction_site_code_shown)

    def test_switch_off(self):
        """Criterio 10."""
        self.company.construction_code_auto = False
        order = self._quotation('P21-OFF')
        self.assertFalse(order.construction_site_code_shown)
        order.action_confirm()
        site = self._site_of(order)
        self.assertEqual((site.construction_code, site.name), ('P21-OFF', 'P21-OFF Oficina'))
        with self.assertRaisesRegex(UserError, 'Referencia del cliente'):
            self._quotation(False).action_confirm()


@tagged('post_install', '-at_install')
class TestCrevalPackage21PlanNumber(Package21Common):

    def _new_plan(self, project):
        return self.env['construction.resource.plan'].with_user(self.head).create({
            'project_id': project.id})

    def _replan(self, plan):
        wizard = self.env['construction.plan.replan.wizard'].with_user(self.head).create({
            'plan_id': plan.id, 'reason': 'Cambio de alcance'})
        return plan.browse(wizard.action_create_version()['res_id'])

    def setUp(self):
        super().setUp()
        self.old_site = self.env['project.project'].create({
            'name': 'ANT-07 Obra anterior', 'is_construction_site': True,
            'construction_code': 'ANT-07', 'user_id': self.head.id,
            'company_id': self.company.id})
        self.old_plan = self._new_plan(self.old_site)
        self.company.construction_document_code = True

    def test_numbers(self):
        """Criterios 1, 2, 4 y 5, con un planificador sin derechos de administrador."""
        order = self._quotation(False)
        self.company.construction_default_manager_id = self.head
        order.action_confirm()
        site = self._site_of(order)
        code = site.construction_code
        first = self._new_plan(site)
        self.assertEqual(first.name, code + '-PL-v1')
        self.assertEqual(first.display_name, code + '-PL-v1 · Oficina')
        first.sudo().state = 'approved'
        second = self._replan(first)
        self.assertEqual((second.name, second.version), (code + '-PL-v2', 2))
        self.assertIn(code + '-PL-v2 · Oficina', first.message_ids[0].body)
        self.assertNotIn('· v2', first.message_ids[0].body)
        self.assertEqual(second._construction_short_name(), code + '-PL-v2')
        found = second.name_search(code)
        self.assertEqual({row[0] for row in found}, {first.id, second.id})
        titles = [plan['title'] for group in second.get_schedule_plans()['groups']
                  for plan in group['plans'] if plan['id'] == second.id]
        self.assertEqual(titles[0].count('v2'), 1)
        second.sudo().state = 'cancel'
        self.assertEqual(self._replan(first).name, code + '-PL-v3')

    def test_older_plan_keeps_its_number(self):
        """Criterio 3."""
        old = self.old_plan
        self.assertEqual(old.display_name, '%s · v1 · ANT-07 Obra anterior' % old.name)
        old.sudo().state = 'approved'
        second = self._replan(old)
        self.assertEqual((second.name, second.version), (old.name, 2))
        self.assertEqual(second.display_name, '%s · v2 · ANT-07 Obra anterior' % old.name)

    def test_site_without_plan_code_or_switch(self):
        """Criterio 6, la obra anterior sin plan y el interruptor apagado."""
        site = self.old_site.copy({'name': 'ANT-08 Sin plan', 'construction_code': 'ANT-08'})
        self.assertEqual(self._new_plan(site).name, 'ANT-08-PL-v1')
        bare = self.old_site.copy({'name': 'Obra', 'construction_code': False})
        if not bare.construction_code:
            self.assertTrue(self._new_plan(bare).name.startswith('PLR/'))
        self.company.construction_document_code = False
        other = self.old_site.copy({'name': 'ANT-09 Otra', 'construction_code': 'ANT-09'})
        self.assertTrue(self._new_plan(other).name.startswith('PLR/'))


@tagged('post_install', '-at_install')
class TestCrevalPackage21Tour(Package21Common, HttpCase):

    def test_abbreviation_from_the_quotation(self):
        order = self._quotation(False, partner_id=self.bare.id)
        self.start_tour('/odoo/action-sale.action_quotations_with_onboarding/%s' % order.id,
                        'al_planner_creval21_code', login=self.seller.login)
        self.assertEqual(self.bare.construction_abbreviation, 'ZZT')

    def test_schedule_of_project(self):
        order = self._quotation(False, construction_work_week='mon_fri')
        order.with_user(self.head).sudo()._construction_store_schedule(
            self.env['construction.schedule.file']._read_book(build_file()), 'taller.xlsx')
        order.action_confirm()
        action = self.env.ref('al_construction_planner.action_construction_schedule').copy({
            'context': {'construction_schedule_project_id': self._site_of(order).id}})
        self.start_tour('/odoo/action-%s' % action.id, 'al_planner_creval20_schedule',
                        login=self.head.login)
