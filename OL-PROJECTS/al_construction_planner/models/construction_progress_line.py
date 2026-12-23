# -*- coding: utf-8 -*-
"""A quién se le carga el avance (paquete 26 de CREVAL, CR-196 y CR-202).

``_construction_executor_parts`` es el único lugar que arma el rótulo de una
línea del plan («‹contrata› · orden ‹número›», «Personal propio»). Lo usan el
portal de obra (tarjeta, registro, «Por enviar» y bandeja) y la lista «Línea
del plan» del avance. Un puente que agrega un dato extiende ese método con
``super()`` y suma su texto a ``details``."""
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang

from .common import DRIVER_TYPES, PROGRESS_FORCE
from .construction_resource_plan import OPEN_STATES


class ConstructionResourcePlanLine(models.Model):
    _inherit = 'construction.resource.plan.line'
    # Para buscar por la contrata al escribir en «Línea del plan».
    _rec_names_search = ['partner_id', 'activity_id', 'task_id']

    def _construction_executor_parts(self, partner=None):
        """Quién ejecuta la línea: {'name': contrata o «Personal propio»,
        'details': [textos que siguen]}. En una pantalla angosta el nombre se
        corta y los detalles quedan a la vista.

        ``partner``: la contrata del avance, si ya no es la de la línea (una
        partida intervenida)."""
        self.ensure_one()
        # sudo: quien registra puede no leer los contactos; solo el nombre.
        partner_sudo = (partner or self.partner_id).sudo()
        if partner_sudo:
            name = partner_sudo.commercial_partner_id.name or partner_sudo.display_name
        elif self.resource_type == 'contract':
            name = self.env._('Contrata por asignar')
        else:
            name = self.env._('Personal propio')
        return {'name': name, 'details': []}

    def _construction_executor_label(self, partner=None):
        """El rótulo en una sola línea de texto."""
        parts = self._construction_executor_parts(partner)
        return ' · '.join([parts['name'], *parts['details']])

    def _construction_progress_balance(self):
        """Lo planificado menos lo validado y lo reportado sin validar."""
        self.ensure_one()
        return self.qty_planned - self.qty_executed - self._get_reported_qty()

    @api.depends_context('construction_progress_executor')
    def _compute_display_name(self):
        """CR-202: en el avance, la línea por quien la ejecuta y su saldo; la
        partida y la actividad ya están en el formulario."""
        if not self.env.context.get('construction_progress_executor'):
            return super()._compute_display_name()
        for line in self:
            balance = line._construction_progress_balance()
            line.display_name = self.env._(
                '%(executor)s · saldo %(qty)s %(uom)s',
                executor=line._construction_executor_label(),
                qty=formatLang(self.env, balance, digits=2 if round(balance, 2) % 1 else 0),
                uom=(line.activity_id.uom_id or line.product_uom_id).name or '').strip()


class ConstructionTaskProgress(models.Model):
    _inherit = 'construction.task.progress'

    # CR-202: las líneas entre las que se elige y si hay que elegir.
    available_plan_line_ids = fields.Many2many(
        'construction.resource.plan.line', string='Líneas del plan disponibles',
        compute='_compute_available_plan_line_ids')
    needs_plan_line_choice = fields.Boolean(
        string='Con más de una línea del plan', compute='_compute_available_plan_line_ids')

    @api.model
    def _construction_open_lines(self, task, activity):
        """Líneas de contrata o de personal propio de la partida y la actividad
        en el plan vigente. Las canceladas solo cuentan si no hay otra."""
        Line = self.env['construction.resource.plan.line']
        if not task or not activity:
            return Line
        lines = Line.search([
            ('task_id', '=', task.id), ('activity_id', '=', activity.id),
            ('plan_id.state', 'in', OPEN_STATES)])
        # Sin líneas de contrata ni de personal propio, la que haya (como antes).
        lines = lines.filtered(lambda l: l.resource_type in DRIVER_TYPES) or lines
        return lines.filtered(lambda l: l.line_state != 'cancel') or lines

    @api.depends('task_id', 'activity_id')
    def _compute_available_plan_line_ids(self):
        for progress in self:
            lines = self._construction_open_lines(progress.task_id._origin, progress.activity_id._origin)
            progress.available_plan_line_ids = lines
            progress.needs_plan_line_choice = len(lines) > 1

    def _construction_check_line_choice(self, task, activity):
        if len(self._construction_open_lines(task, activity)) > 1:
            raise UserError(self.env._(
                'La partida tiene más de una línea del plan: indique cuál.'))

    @api.model_create_multi
    def create(self, vals_list):
        Task, Activity = self.env['project.task'], self.env['construction.labor.activity']
        for task_id, activity_id in {
                (vals['task_id'], vals['activity_id']) for vals in vals_list
                if not vals.get('plan_line_id') and vals.get('task_id')
                and vals.get('activity_id')}:
            self._construction_check_line_choice(Task.browse(task_id), Activity.browse(activity_id))
        return super().create(vals_list)

    def write(self, vals):
        if {'task_id', 'activity_id'} & set(vals) and not vals.get('plan_line_id'):
            for progress in self:
                task = self.env['project.task'].browse(vals['task_id']) \
                    if vals.get('task_id') else progress.task_id
                activity = self.env['construction.labor.activity'].browse(vals['activity_id']) \
                    if vals.get('activity_id') else progress.activity_id
                if (task, activity) != (progress.task_id, progress.activity_id):
                    self._construction_check_line_choice(task, activity)
        if vals.get('plan_line_id') and 'partner_id' not in vals \
                and self.env.context.get('construction_progress_force') is not PROGRESS_FORCE:
            # Se corrige a quién se carga: la contrata es la de la línea nueva.
            # El paso a otra versión del plan (forzado) conserva la suya.
            line = self.env['construction.resource.plan.line'].browse(vals['plan_line_id'])
            if self.filtered(lambda p: p.plan_line_id != line):
                vals = dict(vals, partner_id=line.partner_id.id)
        return super().write(vals)
