# -*- coding: utf-8 -*-
"""El kardex lleva el promedio corrido también sin el costo por almacén y pone
los costos en destino en su fecha: se recalcula toda la historia."""
from datetime import datetime

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    env['res.company'].search([]).write({'l10n_pe_wh_cost_dirty_date': datetime(1900, 1, 1)})
