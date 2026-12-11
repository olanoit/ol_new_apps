# -*- coding: utf-8 -*-
"""La tarea pasó de anual a semanal: su próxima ejecución quedaba en enero."""
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    cron = env.ref("al_hr_pe_public_holidays.ir_cron_apply_yearly_holidays",
                   raise_if_not_found=False)
    week = fields.Datetime.now() + timedelta(days=7)
    if cron and cron.nextcall > week:
        cron.nextcall = (fields.Datetime.now() + timedelta(days=1)).replace(
            hour=7, minute=0, second=0, microsecond=0)
