# -*- coding: utf-8 -*-
"""Paquete 20 de CREVAL, CR-163: la obra nace con el cronograma de su venta."""
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.al_construction_planner.tests.project_file import build_file

from .test_creval_package_15 import TestCrevalPackage15Manager


@tagged('post_install', '-at_install')
class TestCrevalPackage20Sale(TestCrevalPackage15Manager):

    def _order_with_schedule(self, code='P20-01', **vals):
        order = self._quotation(code, construction_work_week='mon_fri', **vals)
        reader = self.env['construction.schedule.file']
        order.with_user(self.head).sudo()._construction_store_schedule(
            reader._read_book(build_file()), 'taller.xlsx')
        return order

    def _links(self, load):
        return self.env['al.gantt.link'].search_count([('successor_id', 'in', load.task_ids.ids)])

    def test_the_site_is_born_with_its_schedule(self):
        """Criterios 6 y 8, con un vendedor que no escribe en la obra."""
        order = self._order_with_schedule()
        order.action_confirm()
        site = self._site_of(order)
        load = site._construction_schedule_load()
        self.assertEqual((len(load.task_ids), self._links(load)), (98, 79))
        self.assertEqual(str(site.date_start), '2026-07-13')
        self.assertFalse(site._construction_current_plan())
        payload = self.env['al.gantt.data'].get_data(
            [site.id], {'construction_schedule': True, 'construction_rows': 'tasks'})
        self.assertGreaterEqual(len(payload['tasks']), 98)
        self.assertNotIn('El cronograma empieza', payload['construction']['contract_notice'])
        order.sudo()._action_cancel()
        order.sudo().action_draft()
        order.action_confirm()
        self.assertEqual(self.env['project.task'].with_context(active_test=False).search_count(
            [('project_id', '=', site.id), ('gantt_number', '>', 0)]), 98)
        self.assertTrue(any('ya tiene un cronograma' in (body or '')
                            for body in order.message_ids.mapped('body')))

    def test_other_start(self):
        order = self._order_with_schedule(
            'P20-02', construction_date_start='2026-08-03', construction_date_end='2026-09-30')
        order.action_confirm()
        site = self._site_of(order)
        payload = self.env['al.gantt.data'].get_data(
            [site.id], {'construction_schedule': True, 'construction_rows': 'tasks'})
        self.assertIn('El cronograma empieza el 13/07/2026 y la obra el 03/08/2026.',
                      payload['construction']['contract_notice'])

    def test_a_failure_does_not_stop_the_sale(self):
        """Criterio 9 y «Usar el de la cotización»."""
        order = self._order_with_schedule('P20-03')
        with patch.object(type(self.env['construction.schedule.load']), '_create_links',
                          side_effect=UserError('falla de prueba')):
            order.action_confirm()
        self.assertEqual(order.state, 'sale')
        site = self._site_of(order)
        self.assertFalse(site._construction_schedule_load())
        self.assertFalse(self.env['project.task'].search_count(
            [('project_id', '=', site.id), ('gantt_number', '>', 0)]))
        for record in (order, site):
            self.assertTrue(any('falla de prueba' in (body or '')
                                for body in record.message_ids.mapped('body')))
        action = site.with_user(self.head).action_construction_load_schedule()
        wizard = site.with_user(self.head).env[action['res_model']].browse(action['res_id'])
        self.assertTrue(wizard.has_quotation)
        wizard.action_use_quotation()
        self.assertTrue(wizard.can_load)
        self.assertIn('Coinciden', wizard.report_html)
        wizard.action_load()
        self.assertEqual(len(site._construction_schedule_load().task_ids), 98)

    def test_copy_and_sale_without_schedule(self):
        order = self._order_with_schedule('P20-04')
        self.assertEqual(order.sudo().copy().construction_schedule_data,
                         order.construction_schedule_data)
        plain = self._quotation('P20-05')
        plain.action_confirm()
        self.assertFalse(self._site_of(plain)._construction_schedule_load())


# Las pruebas heredadas ya corren en su clase.
for _name in [name for name in dir(TestCrevalPackage15Manager) if name.startswith('test_')]:
    if _name not in vars(TestCrevalPackage20Sale):
        setattr(TestCrevalPackage20Sale, _name, None)
