# -*- coding: utf-8 -*-
"""Tarjetas sobre las listas de «Costos de obra» (paquete 9), con el patrón
del tablero de la lista de Compras (``purchase_dashboard_list``): un
componente sobre la lista que pide sus cifras al servidor y activa un filtro
al pulsar una tarjeta. A diferencia del de Compras:

* las cifras se calculan sobre el dominio de la lista (la acción del menú y
  la búsqueda activa), no sobre todos los registros;
* pulsar una tarjeta agrega su filtro sin borrar los que la persona ya puso;
* sin datos, un indicador muestra «—» y no un valor inventado;
* los importes se dejan fuera si el puesto no los ve (alcance por puesto).

Cada modelo dice sus tarjetas en ``_accrual_dashboard_cards``."""
from odoo import api, models
from odoo.exceptions import AccessDenied


class ConstructionAccrualDashboardMixin(models.AbstractModel):
    _name = 'construction.accrual.dashboard.mixin'
    _description = 'Tarjetas sobre las listas de Costos de obra'

    @api.model
    def retrieve_accrual_dashboard(self, domain=None):
        """[{'key', 'label', 'value', 'kind', 'tone', 'filter'}] de la lista."""
        if not self.env.user._is_internal():
            raise AccessDenied()
        self.check_access('read')
        flags = self.env['construction.accrual.scope']._accrual_flags() or {}
        return self._accrual_dashboard_cards(list(domain or []), flags)

    @api.model
    def _accrual_dashboard_cards(self, domain, flags):
        return []

    @api.model
    def _accrual_card(self, key, label, value, kind='count', tone='neutral', filter_name=None):
        if kind == 'count' and not value:
            tone = 'neutral'
        return {'key': key, 'label': label, 'value': value, 'kind': kind, 'tone': tone,
                'filter': filter_name}

    @api.model
    def _accrual_sum(self, domain, field):
        return self._read_group(domain, [], ['%s:sum' % field])[0][0] or 0.0
