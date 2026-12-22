# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_request_covers_order = fields.Boolean(
        string='La orden toma la aprobación de su requerimiento',
        help='La orden de materiales cuyas líneas nacen todas de requerimientos aprobados se '
             'confirma sin otra solicitud.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_request_covers_order = fields.Boolean(
        related='company_id.construction_request_covers_order', readonly=False)
