# -*- coding: utf-8 -*-
"""Función «Cierre del devengado» del perfil de vertical (paquete 9, CR-83).

Mismo mecanismo de las funciones del paquete 1.20 (campo del perfil, grupo
implicado en «Usuario interno», interruptor en Ajustes y fila en «Aplicar a
la compañía»), agregado desde el puente: la lista de funciones del núcleo no
cambia y cada método llama a ``super()``."""
from odoo import fields, models

from .res_company import FEATURE_GROUP


class ConstructionVerticalProfile(models.Model):
    _inherit = 'construction.vertical.profile'

    feature_accrual = fields.Boolean(
        string='Cierre del devengado', default=False,
        help='Aplicación «Costos de obra» y carpeta «Costos» de Planificación de obra: cierre '
             'mensual del costo y el ingreso devengado de las obras.')

    def _construction_accrual_active(self):
        """¿Está encendida la función en la base?"""
        group = self.env.ref(FEATURE_GROUP, raise_if_not_found=False)
        return bool(group) and group in self.env.ref('base.group_user').implied_ids

    def _construction_accrual_label(self):
        return self._fields['feature_accrual']._description_string(self.env)

    def _get_deviations(self, company=None):
        rows = super()._get_deviations(company)
        active = self._construction_accrual_active()
        if self.feature_accrual != active:
            yes, no = self.env._('Activo'), self.env._('Apagado')
            rows.append((self._construction_accrual_label(), yes if self.feature_accrual else no,
                         yes if active else no))
        return rows

    def _feature_menus(self):
        return dict(super()._feature_menus(), accrual=self.env._(
            'La aplicación «Costos de obra» y Planificación de obra › Costos'))

    def _get_apply_changes(self, company=None):
        rows = super()._get_apply_changes(company)
        active = self._construction_accrual_active()
        if self.feature_accrual != active:
            yes, no = self.env._('Activo'), self.env._('Apagado')
            menus = self._feature_menus()['accrual']
            seen = (self.env._('Aparecen: %s') if self.feature_accrual
                    else self.env._('Se ocultan: %s')) % menus
            if not self.feature_accrual:
                seen += '. ' + self.env._('Los periodos y cálculos ya creados se conservan.')
            rows.append((self._construction_accrual_label(), yes if active else no,
                         yes if self.feature_accrual else no, seen))
        return rows

    def action_apply(self):
        result = super().action_apply()
        # super() ya comprobó que es el administrador del planificador.
        group = self.env.ref(FEATURE_GROUP)
        internal = self.env.ref('base.group_user').sudo()
        if self.feature_accrual:
            internal._apply_group(group)
        elif group in internal.implied_ids:
            internal._remove_group(group)
        return result
