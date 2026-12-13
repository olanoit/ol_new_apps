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
