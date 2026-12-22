# -*- coding: utf-8 -*-
from odoo.tests import HttpCase, no_retry, tagged


@tagged('post_install', '-at_install')
class TestPlanningScreen(HttpCase):
    """Paquete 24 de CREVAL: tarjetas de planificación en pantalla."""

    @no_retry
    def test_planning_screen(self):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=20000'
            '&filter=@al_construction_planner/planning',
            '', '', login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded')
