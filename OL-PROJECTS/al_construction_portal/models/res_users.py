# -*- coding: utf-8 -*-
from odoo import models


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _construction_own_site_criteria(self):
        # El equipo de la obra: el personal de su portal con usuario.
        return super()._construction_own_site_criteria() + [
            ('construction_portal_member_ids.user_id', '=', self.id)]
