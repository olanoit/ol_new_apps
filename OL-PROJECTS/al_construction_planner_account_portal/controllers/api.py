# -*- coding: utf-8 -*-
"""Servicios JSON del tareo de obra y del consumo del mes en el portal de
obra (paquete 9), con el patrón del portal: token, errores en JSON y dato
mal formado como 422."""
from odoo import http
from odoo.http import request

from odoo.addons.al_construction_portal.controllers.api import PREFIX, _body, portal_api


class ConstructionPortalAccrualApi(http.Controller):

    def _service(self):
        return request.env['construction.portal.service']

    @http.route(PREFIX + '/accrual/timesheet', type='http', auth='public', methods=['POST'],
                csrf=False, save_session=False)
    @portal_api
    def timesheet(self, **kw):
        return self._service().accrual_timesheet(_body())

    @http.route(PREFIX + '/accrual/consumption', type='http', auth='public', methods=['POST'],
                csrf=False, save_session=False)
    @portal_api
    def consumption(self, **kw):
        return self._service().accrual_consumption(_body())
