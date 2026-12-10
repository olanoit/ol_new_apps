# -*- coding: utf-8 -*-
"""Vuelve a aplicar los feriados del año en curso y del siguiente: retira el
25/10 de construcción civil de los horarios que no son del régimen y lleva
los feriados a los horarios creados después del último cron."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["pe.public.holiday"]._apply_yearly_holidays_safely()
    # Semanal en vez de anual: recoge los horarios creados después (el
    # registro es noupdate, por eso se cambia aquí).
    cron = env.ref("al_hr_pe_public_holidays.ir_cron_apply_yearly_holidays",
                   raise_if_not_found=False)
    if cron:
        cron.write({"name": "Feriados de Perú: aplicación a los horarios",
                    "interval_number": 1, "interval_type": "weeks"})
