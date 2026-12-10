# -*- coding: utf-8 -*-
"""Vuelve a aplicar los feriados del año en curso y del siguiente: retira el
25/10 de construcción civil de los horarios que no son del régimen y lleva
los feriados a los horarios creados después del último cron."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["pe.public.holiday"]._apply_yearly_holidays_safely()
