# -*- coding: utf-8 -*-
"""Pantalla del Cronograma (paquete 23 de CREVAL): las pruebas de
``static/tests/schedule``, que la montan con datos de prueba."""
from odoo.tests import HttpCase, no_retry, tagged


@tagged('post_install', '-at_install')
class TestScheduleScreen(HttpCase):

    @no_retry
    def test_schedule_screen(self):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=20000'
            '&filter=@al_construction_planner/schedule',
            '', '', login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded')
