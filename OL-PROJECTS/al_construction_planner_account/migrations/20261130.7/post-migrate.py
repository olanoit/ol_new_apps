# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-93: los cierres de ingresos calculados antes de
guardar los días de venta los reciben ahora, sin tocar sus asientos."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    incomes = env['construction.accrual.income'].search(
        [('state', '!=', 'excluded'), ('sale_daily', '=', 0), ('sale_days_late', '=', False),
         ('price', '!=', 0)])
    for income in incomes:
        try:
            income.write(income._accrual_sale_pace(
                income.income_cumulative, income.invoiced, income.price))
        except Exception:  # noqa: BLE001 - un cierre sin plan no detiene la actualización
            _logger.info('Días de venta sin calcular en %s', income.display_name)
