# -*- coding: utf-8 -*-
"""Residente de la obra y del portal, un solo dato (paquete 23, CR-182, punto
3): elegirlo en la obra lo deja como aprobador por defecto del portal, y al
revés. El anterior queda en el portal sin esa marca."""
from odoo import api, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_responsible_replaced(self, field_name, previous, user):
        res = super()._construction_responsible_replaced(field_name, previous, user)
        if field_name == 'construction_resident_id' \
                and not self.env.context.get('construction_resident_from_portal'):
            self._construction_portal_set_resident(user)
        return res

    def _construction_portal_set_resident(self, user):
        self.ensure_one()
        # sudo: el permiso de asignar al residente ya se comprobó en la obra.
        members_sudo = self.sudo().with_context(
            active_test=False, construction_resident_from_site=True).construction_portal_member_ids
        members_sudo.filtered(
            lambda m: m.is_default_approver and m.user_id != user).is_default_approver = False
        # Una obra tiene un solo aprobador por defecto (índice único): el
        # anterior se desmarca en la base antes de marcar al nuevo.
        self.env.flush_all()
        if not user:
            return
        member_sudo = members_sudo.filtered(lambda m: m.user_id == user)
        vals = {'role': 'resident', 'is_default_approver': True, 'active': True}
        if member_sudo:
            member_sudo.write(vals)
        else:
            members_sudo.create(dict(vals, project_id=self.id, user_id=user.id))


class ConstructionPortalMember(models.Model):
    _inherit = 'construction.portal.member'

    @api.model_create_multi
    def create(self, vals_list):
        members = super().create(vals_list)
        members.filtered('is_default_approver').project_id._construction_resident_from_portal()
        return members

    def write(self, vals):
        watched = {'is_default_approver', 'active', 'user_id', 'role', 'project_id'} & set(vals)
        sites = self.filtered('is_default_approver').project_id if watched else None
        res = super().write(vals)
        if watched:
            (sites | self.filtered('is_default_approver').project_id) \
                ._construction_resident_from_portal()
        return res

    def unlink(self):
        sites = self.filtered('is_default_approver').project_id
        res = super().unlink()
        sites._construction_resident_from_portal()
        return res


class ProjectProjectPortalSync(models.Model):
    _inherit = 'project.project'

    def _construction_resident_from_portal(self):
        """El residente marcado en el portal pasa a la obra."""
        if self.env.context.get('construction_resident_from_site'):
            return
        for site in self.exists():
            resident = site.construction_portal_resident_id
            # En una obra que ejecuta su coordinador, él es el del portal.
            if site.construction_executor_id == resident:
                continue
            vals = {'construction_resident_id': resident.id}
            site._construction_check_responsible_change(vals)
            # sudo: el permiso se comprobó; quien edita el portal puede no
            # editar el proyecto.
            site.sudo().with_context(construction_resident_from_portal=True).write(vals)
