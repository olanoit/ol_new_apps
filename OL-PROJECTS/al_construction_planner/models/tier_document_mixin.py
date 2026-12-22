# -*- coding: utf-8 -*-
"""Documento de obra con un solo paso de aprobación y reglas por niveles
(paquete 14 de CREVAL, CR-121): cambio de obra, deductivo, intervención y
devolución del fondo de garantía. Sin reglas, cada documento sigue como
siempre; con reglas, «Solicitar aprobación» y su efecto llega con el último
nivel."""
from lxml import etree
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError


class ConstructionTierDocumentMixin(models.AbstractModel):
    _name = 'construction.tier.document.mixin'
    _inherit = ['tier.validation', 'mail.thread', 'mail.activity.mixin']
    _description = 'Documento de obra aprobado por niveles'

    _tier_validation_manual_config = False

    construction_can_request = fields.Boolean(compute='_compute_construction_can_request')
    construction_tier_waiting = fields.Boolean(
        string='Espera aprobación', compute='_compute_construction_can_request')

    @api.depends('review_ids.status')
    @api.depends_context('uid')
    def _compute_construction_can_request(self):
        for record in self:
            waiting = record._construction_tier_waiting()
            record.construction_tier_waiting = bool(waiting)
            record.construction_can_request = bool(waiting) and (
                not record.review_ids or record.validation_status == 'rejected') \
                and record._construction_tier_requestable()

    def _construction_tier_requestable(self):
        """Gancho: el documento está en condiciones de pedir su aprobación."""
        self.ensure_one()
        return True

    def _construction_tier_waiting(self):
        """Los que tienen reglas por cumplir: todavía no surten efecto."""
        waiting = self.browse()
        for record in self:
            if record[record._state_field] not in record._state_from:
                continue
            if record.review_ids:
                if record.validation_status != 'validated':
                    waiting |= record
            elif record.need_validation:
                waiting |= record
        return waiting

    def _construction_check_tier(self):
        """La acción del documento exige sus reglas aprobadas."""
        if self.env.su:
            # El sistema sigue una aprobación ya dada.
            return
        for record in self._construction_tier_waiting():
            if record.review_ids and record.validation_status != 'rejected':
                raise UserError(self.env._(
                    '%(name)s espera la aprobación de %(who)s.', name=record.display_name,
                    who=record.review_ids.filtered('construction_todo')[:1].todo_by or '—'))
            raise UserError(self.env._(
                '%s tiene reglas de aprobación: use «Solicitar aprobación».',
                record.display_name))

    def _construction_start_approval(self):
        """Envía a aprobar un documento que nace esperándola."""
        self.request_validation()

    def action_construction_request_approval(self):
        if 'project_id' in self._fields:
            self.project_id._construction_check_manager()
        for record in self:
            record.check_access('write')
            if not record.construction_can_request:
                raise UserError(self.env._(
                    '%s no tiene una aprobación por solicitar.', record.display_name))
            if record.validation_status == 'rejected':
                record.restart_validation()
                record.invalidate_recordset(['need_validation', 'review_ids'])
            record.request_validation()
        return True

    def _construction_tier_approved(self):
        """Gancho: se cumplió el último nivel; el documento surte su efecto."""

    def _construction_tier_rejected(self):
        """Gancho: un nivel lo rechazó."""

    def _validate_tier(self, tiers=False):
        res = super()._validate_tier(tiers)
        if self.validation_status == 'validated' \
                and self[self._state_field] in self._state_from:
            # need_validation no tiene depends: su caché es de antes.
            self.invalidate_recordset(['need_validation', 'validation_status'])
            # sudo: lo hace el sistema; quien da el último nivel no tiene por
            # qué poder editar el plan, la orden ni la contabilidad.
            self.sudo()._construction_tier_approved()
        return res

    def _rejected_tier(self, tiers=False):
        res = super()._rejected_tier(tiers)
        if self.validation_status == 'rejected':
            # sudo: como el anterior.
            self.sudo()._construction_tier_rejected()
        return res

    def _tier_validation_check_state_on_write(self, vals):
        # El sistema mueve el documento después de la aprobación que
        # corresponde (la propia o la de otro documento).
        if self.env.su:
            return None
        return super()._tier_validation_check_state_on_write(vals)

    def _tier_validation_check_write_allowed(self, vals):
        # Ni la aprobación ni la revisión cambian el documento; el sistema
        # (env.su) sí escribe su resultado.
        if self.env.su:
            return None
        return super()._tier_validation_check_write_allowed(vals)

    def _get_to_validate_message(self):
        icon = Markup('<i class="fa fa-lg fa-info-circle"></i>')
        pending = self.review_ids.filtered('construction_todo')[:1]
        text = self.env._('Pendiente de aprobación por %s', pending.todo_by) if pending \
            else self.env._('Espera aprobación')
        return Markup('%s %s') % (icon, text)

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        """«Solicitar aprobación» reemplaza a los botones de OCA."""
        res = super().get_view(view_id=view_id, view_type=view_type, **options)
        if view_type == 'form':
            doc = etree.XML(res['arch'])
            for node in doc.xpath(
                    "//button[@name='request_validation' or @name='restart_validation']"):
                node.getparent().remove(node)
            res['arch'] = etree.tostring(doc, encoding='unicode')
        return res
