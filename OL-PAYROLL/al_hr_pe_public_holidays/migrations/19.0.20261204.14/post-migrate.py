# -*- coding: utf-8 -*-
"""Completa el tipo de entrada de los feriados que quedaron vacíos y
aplica los del año en curso y el siguiente (el cron solo corre en
enero, así que el año de la instalación quedaba sin feriados)."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["pe.public.holiday"]._apply_yearly_holidays_safely()
