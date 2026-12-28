# -*- coding: utf-8 -*-
"""«Cambiar fechas» del plan con lo pedido y lo empezado (paquete 30 de CREVAL,
CR-222, punto 18): conservan su inicio y el asistente lo dice; con orden
emitida, el fin se amplía."""
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError


class ConstructionPlanRescheduleWizard(models.TransientModel):
    _inherit = 'construction.plan.reschedule.wizard'

    held_note = fields.Text(string='Conservan su inicio', compute='_compute_held_note')

    def _get_held(self):
        """{partida: por qué conserva su inicio} de la selección."""
        self.ensure_one()
        tasks = self._get_tasks_selected() | super()._get_affected_lines().space_task_id
        holds = tasks._construction_date_holds()
        return {task: holds[task.id] for task in tasks if task.id in holds}

    def _get_tasks_selected(self):
        return super()._get_tasks()

    def _get_tasks(self):
        held = self._get_held()
        return super()._get_tasks().filtered(lambda t: t not in held)

    def _get_affected_lines(self):
        held = self._get_held()
        return super()._get_affected_lines().filtered(lambda l: l.space_task_id not in held)

    @api.depends('plan_id', 'task_ids', 'whole_project', 'stage_ids')
    def _compute_held_note(self):
        for wizard in self:
            wizard.held_note = '\n'.join(
                task._construction_hold_text(hold)
                for task, hold in wizard._get_held().items()) if wizard.plan_id else False

    def action_apply(self):
        self.ensure_one()
        held, note = self._get_held(), self.held_note
        tasks, lines = self._get_tasks(), self._get_affected_lines()
        delta = self._get_delta(self._get_reference_date(
            self._get_tasks_selected(), super()._get_affected_lines()))
        if not held and not (self.move_tasks and self.plan_id.project_id
                             .construction_single_schedule):
            return super().action_apply()
        self.plan_id._check_supply_wizard_state()
        if not delta:
            raise UserError(self.env._('Las fechas no cambian: indique los días o la fecha nueva.'))
        extended = {}
        if delta > 0:
            current = self.env['project.task'].union(*held)._construction_partida_days() \
                if held else {}
            extended = {task: (current[task.id][0], current[task.id][1] + timedelta(days=delta))
                        for task, hold in held.items() if hold['orders'] and all(current[task.id])}
        # Lo demás se mueve los días que ya se calcularon con toda la selección.
        self.write({'mode': 'shift', 'days': delta})
        if self.plan_id.project_id.construction_single_schedule and self.move_tasks:
            self._apply_single_schedule(delta)
        elif lines or self.move_tasks and tasks:
            super().action_apply()
        elif not extended:
            raise UserError(note)
        if extended and not self.plan_id.project_id.construction_single_schedule:
            self._extend_ends(extended)
        if note:
            self.plan_id.message_post(body=note)
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'warning', 'sticky': True, 'message': note,
                       'next': {'type': 'ir.actions.act_window_close'}},
        } if note else {'type': 'ir.actions.act_window_close'}

    def _apply_single_schedule(self, delta):
        """Con un solo cronograma se mueven las actividades de la selección; las
        partidas, sus etapas y las fechas de necesidad las siguen."""
        rows = self.env['project.task'].search([('id', 'child_of', self._get_tasks_selected().ids)])
        result = {'ok': True, 'updated': [], 'rescheduled': [], 'warnings': []}
        self.env['al.gantt.data']._construction_shift(
            rows, lambda cal, day: cal.on_or_after(day + timedelta(days=delta)), result,
            title=self.env._('«Cambiar fechas» del plan: %s días.', delta))
        self.plan_id.message_post(body=' '.join(filter(None, [
            self.env._('Fechas cambiadas %(delta)s días (%(selection)s).', delta=delta,
                       selection=self._get_selection_label()),
            (result.get('chain') or {}).get('text')])))

    def _extend_ends(self, dates):
        """El fin de una partida con orden se amplía en su última etapa."""
        for task in dates:
            last = task.construction_stage_ids.sorted('date_end')[-1:]
            if last:
                last.write({'date_end': dates[task][1]})
