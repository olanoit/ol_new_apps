# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-93: días de venta con el ritmo programado del
Cronograma valorizado, con un coordinador sin derechos de administrador.
Datos [E] del requerimiento (el corte de la compañía de prueba es el 28)."""
from datetime import date, timedelta
from unittest.mock import patch

from odoo.tests import tagged

from .test_delivery3 import INCOME, IncomeCommon

PROJECT = 'odoo.addons.project.models.project_project.ProjectProject'


def revenue(cutoff, total, days=30):
    """Ingreso previsto repartido por igual en los ``days`` días que siguen
    al corte, y un monto fuera de la ventana que no cuenta."""
    result = {cutoff + timedelta(days=i): total / days for i in range(1, days + 1)}
    result[cutoff + timedelta(days=45)] = 99999.0
    return result


@tagged('post_install', '-at_install')
class TestPackage10SaleDays(IncomeCommon):

    def _income(self):
        period, income = self._ready()
        return income

    def test_cr93_scheduled_pace(self):
        income = self._income()
        cutoff = income.cutoff_date
        # Criterio 1: S/ 60,000 previstos en 30 días; S/ 24,000 sin facturar.
        with patch(INCOME + '._accrual_revenue_by_day', lambda self: revenue(cutoff, 60000.0)):
            pace = income.with_user(self.coordinator)._accrual_sale_pace(
                500000.0, 476000.0, 1250000.0)
        self.assertAlmostEqual(pace['sale_daily'], 2000.0, places=2)
        self.assertAlmostEqual(pace['sale_days'], 12.0, places=2)
        self.assertFalse(pace['sale_days_late'])
        # Criterio 2: plan terminado, precio S/ 500,000, devengado 480,000,
        # fin a 20 días del corte: 24,000 ÷ (20,000 ÷ 20) = 24.
        end = cutoff + timedelta(days=20)
        with patch(INCOME + '._accrual_revenue_by_day', lambda self: {}), \
                patch.object(type(self.site), '_construction_income_period',
                             lambda self: (date(2026, 1, 1), end)):
            pace = income._accrual_sale_pace(480000.0, 456000.0, 500000.0)
        self.assertAlmostEqual(pace['sale_days'], 24.0, places=2)
        # Criterio 3: con la fecha fin vencida, «Fuera de plazo».
        with patch(INCOME + '._accrual_revenue_by_day', lambda self: {}), \
                patch.object(type(self.site), '_construction_income_period',
                             lambda self: (date(2026, 1, 1), cutoff - timedelta(days=10))):
            pace = income._accrual_sale_pace(480000.0, 456000.0, 500000.0)
        self.assertTrue(pace['sale_days_late'])
        self.assertFalse(pace['sale_days'])

    def test_cr93_home_weighted(self):
        """Criterio 4: S/ 24,000 a S/ 2,000 por día y S/ 6,000 a S/ 1,000 por
        día dan 10 días (no el promedio de 12 y 6)."""
        other, _p = self._make_site('ZZ-02 (test)', [('Partida única', 100000.0, 10.0)],
                                    user=self.coordinator)
        period, income = self._ready()
        second = self.env['construction.accrual.income']._accrual_get_or_create(period, other)
        income.sudo().write({'income_cumulative': 30000.0, 'invoiced': 6000.0,
                             'sale_daily': 2000.0, 'sale_days': 12.0})
        second.sudo().write({'income_cumulative': 9000.0, 'invoiced': 3000.0,
                             'sale_daily': 1000.0, 'sale_days': 6.0})
        kpis = self.env['construction.accrual.home'].with_user(self.accountant)._accrual_kpis(
            period, self.site | other, {'see_cost': True, 'see_sale': True})
        self.assertAlmostEqual(kpis['unbilled_days'], 10.0, places=2)
