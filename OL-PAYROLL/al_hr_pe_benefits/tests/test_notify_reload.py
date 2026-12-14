# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged

from ..models.hr_benefits_engine import notify_success


@tagged('post_install', '-at_install')
class TestNotifyReload(TransactionCase):

    def test_success_notification_reloads_the_view(self):
        """Tras «Generar», «Calcular» o «Exportar», la vista se relee: si no,
        el formulario seguía en «Borrador» y sin las líneas creadas."""
        action = notify_success('Listo')
        self.assertEqual(action['tag'], 'display_notification')
        self.assertEqual(action['params']['next'],
                         {'type': 'ir.actions.client', 'tag': 'soft_reload'})

    def test_warning_and_vacation_notifications_reload_too(self):
        """El aviso naranja sigue a un proceso terminado: se queda fijo,
        pero la vista también se relee. Vacaciones usa el mismo aviso."""
        reload_action = {'type': 'ir.actions.client', 'tag': 'soft_reload'}
        warning = notify_success('Revise', 'warning')
        self.assertEqual(warning['params']['type'], 'warning')
        self.assertTrue(warning['params']['sticky'])
        self.assertEqual(warning['params']['next'], reload_action)
        vacation = self.env['hr.vacation']._notify('Listo')
        self.assertFalse(vacation['params']['sticky'])
        self.assertEqual(vacation['params']['next'], reload_action)
