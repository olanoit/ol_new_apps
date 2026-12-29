# -*- coding: utf-8 -*-
"""M135-05: la fecha del plan de los requerimientos que ya se pidieron."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['construction.manufacturing.request'].search([
        ('is_global', '=', True), ('date_cut', '!=', False)])._recover_cut_plan_date()
