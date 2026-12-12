# -*- coding: utf-8 -*-
"""Documento de obra que se aprueba en la aplicación Aprobaciones (M19-07).

El envío, los tramos, los botones y el regreso del resultado son del mixin
genérico (``al_approval_route``, M132-02); aquí, la obra y la liberación con
``_write_approved`` de la validación por niveles."""
from odoo import models

# La marca es un solo objeto: se compara por identidad.
from odoo.addons.al_approval_route.models.approval_route_mixin import (
    APPROVAL_GRANTED)  # noqa: F401 (la importan otros módulos desde aquí)


class ConstructionApprovalMixin(models.AbstractModel):
    _name = 'construction.approval.mixin'
    _inherit = ['approval.route.mixin']
    _description = 'Documento de obra aprobado en Aprobaciones'

    def _construction_project(self):
        self.ensure_one()
        return self.project_id

    def _construction_approval_summary(self, ladder):
        self.ensure_one()
        return self.env._(
            '%(doc)s · obra %(project)s · %(steps)s tramo(s): %(names)s.',
            doc=self.display_name, project=self._construction_project().display_name,
            steps=len(ladder), names=', '.join(ladder.mapped('name')))

    def _construction_request_vals(self, info):
        return {
            'construction_project_id': self._construction_project().id,
            'construction_origin_pct': info.get(
                'percent', info['values'].get('all', {}).get('percent', 0.0)),
            'construction_origin_pct_set': True,
            **super()._construction_request_vals(info),
        }

    def _construction_approval_release(self):
        self._write_approved()

    def _construction_approval_back(self):
        super(ConstructionApprovalMixin,
              self.with_context(skip_validation_check=True))._construction_approval_back()
