# -*- coding: utf-8 -*-
"""Los contactos de trabajo existentes reciben el documento del trabajador."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['hr.employee'].with_context(active_test=False).search(
        [('identification_id', '!=', False)])._l10n_pe_sync_work_contact_document()
