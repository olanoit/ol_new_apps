# -*- coding: utf-8 -*-
"""Los responsables de la obra como aprobadores de la ruta (paquete 23 de
CREVAL, CR-183) y los botones de la aprobación en el formulario."""
from lxml import etree

from odoo import api, fields, models

# Función en la ruta: campo de la obra.
ROLE_FIELDS = {
    # Según la forma de trabajo de la obra (versión 2, CR-182, punto 21).
    'resident': 'construction_executor_id',
    'coordinator': 'construction_coordination_id',
    'operations_manager': 'construction_operations_manager_id',
}


class ConstructionApprovalRouteApprover(models.Model):
    _inherit = 'construction.approval.route.approver'

    document_role = fields.Selection(selection_add=[
        ('resident', 'Residente de obra'),
        ('coordinator', 'Coordinador de obra'),
        ('operations_manager', 'Gerente de operaciones'),
        ('department_manager', 'Jefe del departamento'),
    ])


class ConstructionApprovalRolesMixin(models.AbstractModel):
    """Documento con ruta que puede ser de una obra."""
    _name = 'construction.approval.roles.mixin'
    _inherit = ['approval.route.mixin']
    _description = 'Documento con ruta aprobado por los responsables de su obra'

    # Con True, el formulario recibe los botones y el aviso de la aprobación.
    _construction_approval_buttons = False

    def _construction_project(self):
        """La obra del documento; vacía si no es de una obra."""
        self.ensure_one()
        return self.construction_site_id if 'construction_site_id' in self._fields \
            else self.project_id

    def _construction_role_user(self, role):
        self.ensure_one()
        if role in ROLE_FIELDS:
            # sudo: quien envía puede no leer la obra.
            return self._construction_project().sudo()[ROLE_FIELDS[role]].sudo(False)
        return super()._construction_role_user(role)

    def _construction_requester_roles(self, user):
        """Lo que pide el coordinador ya tiene su visto bueno; lo que pide el
        gerente de la obra, el de los dos. Si el coordinador ejecuta la obra,
        lo que sale de ella ya es suyo."""
        self.ensure_one()
        roles = super()._construction_requester_roles(user)
        # sudo: quien envía puede no leer la obra.
        site_sudo = self._construction_project().sudo()
        if site_sudo.construction_operations_manager_id == user:
            roles |= {'resident', 'coordinator', 'operations_manager'}
        elif site_sudo.user_id and (
                site_sudo.user_id == user
                or site_sudo.construction_work_form == 'coordinator_executes'):
            roles |= {'resident', 'coordinator'}
        elif site_sudo.construction_resident_id == user:
            roles |= {'resident'}
        return roles

    def _construction_role_skipped(self, role):
        self.ensure_one()
        # sudo: igual que arriba.
        if role == 'coordinator' \
                and self._construction_project().sudo().construction_work_form == 'no_coordinator':
            return self.env._('No aplica: obra sin coordinador')
        return super()._construction_role_skipped(role)

    def _construction_fulfilled_note(self, owner, roles):
        self.ensure_one()
        # sudo: igual que arriba.
        site_sudo = self._construction_project().sudo()
        if site_sudo.construction_work_form == 'coordinator_executes' and owner not in (
                site_sudo.user_id | site_sudo.construction_operations_manager_id):
            return self.env._('Cumplido: la obra la ejecuta el coordinador')
        return super()._construction_fulfilled_note(owner, roles)

    def _construction_escalation_role(self, user):
        self.ensure_one()
        site = self._construction_project()
        # sudo: igual que arriba.
        if site and site.sudo().construction_operations_manager_id != user:
            return 'operations_manager'
        return super()._construction_escalation_role(user)

    def _construction_request_vals(self, info):
        return {'construction_project_id': self._construction_project().id,
                **super()._construction_request_vals(info)}

    # ------------------------------------------------------------------
    # Formulario
    # ------------------------------------------------------------------
    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type == 'form' and self._construction_approval_buttons:
            self._construction_add_approval_buttons(arch)
        return arch, view

    @api.model
    def _construction_add_approval_buttons(self, arch):
        header, sheet = arch.find('.//header'), arch.find('.//sheet')
        if header is None or sheet is None \
                or arch.xpath("//button[@name='action_construction_approve']"):
            return
        nodes = etree.fromstring("""
            <data>
                <field name="construction_approval_can_review" invisible="1"/>
                <button name="action_construction_approve" type="object" class="btn-primary"
                        invisible="not construction_approval_can_review"/>
                <button name="action_construction_refuse" type="object"
                        invisible="not construction_approval_can_review"/>
            </data>""")
        nodes[1].set('string', self.env._('Aprobar'))
        nodes[2].set('string', self.env._('Rechazar'))
        for index, node in enumerate(list(nodes)):
            header.insert(index, node)
        boxes = sheet.xpath(".//div[@name='button_box']")
        if boxes:
            box = boxes[0]
        else:
            box = etree.Element('div', {'class': 'oe_button_box', 'name': 'button_box'})
            sheet.insert(0, box)
        button = etree.fromstring("""
            <data>
                <field name="construction_approval_count" invisible="1"/>
                <button name="action_view_construction_approvals" type="object"
                        class="oe_stat_button" icon="fa-check-square-o"
                        invisible="not construction_approval_count">
                    <div class="o_field_statinfo">
                        <span class="o_stat_text"/>
                        <span class="o_stat_value">
                            <field name="construction_approval_step_label"/>
                        </span>
                    </div>
                </button>
            </data>""")
        button.xpath("//span[@class='o_stat_text']")[0].text = self.env._('Aprobación')
        for node in list(button):
            box.append(node)
        notice = etree.fromstring("""
            <div class="alert alert-info mb-2" role="status"
                 invisible="not construction_approval_todo">
                <field name="construction_approval_todo" class="oe_inline" nolabel="1"/>
            </div>""")
        box.addnext(notice)
