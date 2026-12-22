# -*- coding: utf-8 -*-
"""Parámetros del consumo de obra (paquete 9, CR-76) en la obra, la compañía
y la línea del plan."""
from odoo import fields, models
from odoo.exceptions import UserError


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_consumption_tolerance = fields.Float(
        string='Tolerancia del consumo (%)', default=5.0,
        help='Diferencia entre lo reportado y lo calculado sobre la que el residente escribe el '
             'motivo.')
    construction_consumption_location_id = fields.Many2one(
        'stock.location', string='Ubicación de consumo por defecto',
        domain="[('l10n_pe_is_consumption', '=', True)]",
        help='Destino del consumo aprobado de una obra sin ubicación de consumo propia.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_consumption_tolerance = fields.Float(
        related='company_id.construction_consumption_tolerance', readonly=False)
    construction_consumption_location_id = fields.Many2one(
        related='company_id.construction_consumption_location_id', readonly=False)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    construction_consumption_location_id = fields.Many2one(
        'stock.location', string='Ubicación de consumo de la obra',
        domain="[('l10n_pe_is_consumption', '=', True)]",
        help='Destino del consumo aprobado: la localización lo costea en su cierre periódico.')
    construction_consumption_tolerance = fields.Float(
        string='Tolerancia del consumo (%)',
        help='Vacía (0): la de la compañía.')

    def _accrual_consumption_location(self):
        self.ensure_one()
        company = self.company_id or self.construction_sale_order_id.company_id or self.env.company
        return self.construction_consumption_location_id or \
            company.construction_consumption_location_id


class ConstructionResourcePlanLine(models.Model):
    _inherit = 'construction.resource.plan.line'

    construction_client_agreed = fields.Boolean(
        string='Pactado con el cliente', copy=True,
        help='Material pactado con el cliente: su reemplazo sin la conformidad del cliente avisa '
             'a quien aprueba y a la gerencia (no lo impide).')


class StockMove(models.Model):
    _inherit = 'stock.move'

    construction_consumption_line_id = fields.Many2one(
        'construction.accrual.consumption.line', string='Línea del consumo de obra',
        readonly=True, index='btree_not_null', copy=False)


class ConstructionChangeOrder(models.Model):
    _inherit = 'construction.change.order'

    construction_consumption_id = fields.Many2one(
        'construction.accrual.consumption', string='Reporte de consumo', readonly=True,
        index='btree_not_null', copy=False)
    construction_without_conformity = fields.Boolean(
        string='Aprobado sin conformidad del cliente', readonly=True, copy=False)
    construction_conformity_warning = fields.Boolean(
        compute='_compute_construction_conformity_warning')

    def _construction_unconformed_lines(self):
        self.ensure_one()
        return self.construction_consumption_id.line_ids.filtered(
            lambda l: l.change_id == self and l.treatment == 'replace'
            and l.replaced_plan_line_id.construction_client_agreed
            and not l.conformity_attachment_ids)

    def _compute_construction_conformity_warning(self):
        for change in self:
            change.construction_conformity_warning = bool(
                change.construction_consumption_id and change._construction_unconformed_lines())

    def action_approve(self):
        """Paquete 10, CR-92: el cambio que nace de un consumo no tiene
        aprobación propia: lo aprueba el último nivel del consumo. Tras la
        aprobación, un reemplazo de material pactado sin la conformidad del
        cliente queda marcado y la gerencia recibe una actividad."""
        # Solo el sistema (el consumo, con sudo, al terminar sus niveles)
        # aprueba estos cambios: un contexto enviado por el cliente no basta.
        if self.filtered('construction_consumption_id') and not self.env.su:
            raise UserError(self.env._(
                'El cambio de material de un consumo se aprueba con los niveles del consumo.'))
        result = super().action_approve()
        todo = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        group = self.env.ref('al_construction_planner.group_planner_project_head',
                             raise_if_not_found=False)
        for change in self.filtered('construction_consumption_id'):
            lines = change._construction_unconformed_lines()
            if not lines:
                continue
            # sudo: la marca y la actividad las deja el sistema.
            change.sudo().construction_without_conformity = True
            note = '; '.join('%s → %s (%s)' % (
                line.replaced_plan_line_id.product_id.display_name, line.product_id.display_name,
                line.task_id.display_name) for line in lines)
            change.sudo().message_post(body=self.env._(
                'Aprobado sin conformidad del cliente por %(user)s: %(lines)s',
                user=self.env.user.name, lines=note))
            # CR-182, punto 18: el gerente de la obra; sin él, la jefatura.
            users = change.sudo().project_id.construction_operations_manager_id
            if not users and group:
                users = group.sudo().all_user_ids.filtered(lambda u: not u.share)[:5]
            if todo:
                for user in users:
                    change.sudo().activity_schedule(
                        activity_type_id=todo.id, user_id=user.id,
                        summary=self.env._('Reemplazo sin conformidad del cliente'),
                        note=self.env._('Obra %(project)s: %(lines)s. Aprobó %(user)s.',
                                        project=change.project_id.display_name, lines=note,
                                        user=self.env.user.name))
        return result

    def action_cancel(self):
        """Si se rechaza el cambio, el material vuelve a «Material sin
        partida» para reclasificarlo o devolverlo."""
        result = super().action_cancel()
        for change in self.filtered('construction_consumption_id'):
            lines = change.construction_consumption_id.line_ids.filtered(
                lambda l: l.change_id == change)
            lines.sudo().write({'change_id': False, 'treatment': False})
        return result
