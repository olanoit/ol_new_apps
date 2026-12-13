# -*- coding: utf-8 -*-
"""El periodo de nómina nuevo (Odoo 20) propone la primera estructura del
país por secuencia: BASE pasa a 1 (el registro es noupdate). Si alguien ya
le cambió la secuencia, se respeta."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    base = env.ref('al_hr_pe.base_structure', raise_if_not_found=False)
    if base and base.sequence == 10:
        base.sequence = 1
