# -*- coding: utf-8 -*-
"""Calendario y plazo de la obra en una sola pantalla (paquete 20, CR-162): lo
abren la ficha de la obra y el asistente del cronograma de Project."""
from odoo import api, fields, models
from odoo.exceptions import AccessError

PLANNER_GROUP = 'al_construction_planner.group_planner_plan_planner'


class ConstructionSiteCalendarWizard(models.TransientModel):
    _name = 'construction.site.calendar.wizard'
    _description = 'Calendario y plazo de la obra'

    project_id = fields.Many2one('project.project', string='Obra', readonly=True)
    contract_days = fields.Integer(string='Plazo contractual (días calendario)')
    work_week = fields.Selection(
        selection=lambda self: self.env['project.project']._fields[
            'construction_work_week'].selection,
        string='Días laborables de la obra')
    holiday_mode = fields.Selection(
        selection=lambda self: self.env['project.project']._fields[
            'construction_holiday_mode'].selection, string='Feriados')
    line_ids = fields.One2many(
        'construction.site.calendar.wizard.line', 'wizard_id',
        string='Otros días no laborables de la obra')

    def _construction_target(self):
        """La obra (o, con el puente de Ventas, la cotización)."""
        self.ensure_one()
        return self.project_id

    @api.model
    def _construction_calendar_groups(self):
        return PLANNER_GROUP

    @api.model
    def _construction_open(self, target_vals, record, **context):
        values = record._construction_calendar_vals()
        wizard = self.create(dict(target_vals, **{
            'contract_days': values['construction_contract_days'],
            'work_week': values['construction_work_week'],
            'holiday_mode': values['construction_holiday_mode'],
            'line_ids': [(0, 0, {'date': day, 'reason': reason})
                         for day, reason in values['days_off']]}))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Calendario y plazo de la obra'),
            'res_model': self._name, 'res_id': wizard.id, 'view_mode': 'form', 'target': 'new',
            'context': context,
        }

    def action_save(self):
        self.ensure_one()
        target = self._construction_target()
        if not self.env.user.has_groups(self._construction_calendar_groups()):
            raise AccessError(self.env._(
                'El calendario de la obra lo cambia el planificador.'))
        target.check_access('read')
        # sudo: el planificador puede no administrar proyectos ni ventas; solo
        # se escriben el plazo y el calendario, y el historial dice quién.
        target_sudo = target.sudo()
        changes = target_sudo._construction_set_calendar({
            'construction_contract_days': self.contract_days,
            'construction_work_week': self.work_week,
            'construction_holiday_mode': self.holiday_mode,
            'days_off': [(line.date, line.reason or '') for line in self.line_ids]})
        return self._construction_after_save(changes)

    def _construction_after_save(self, changes):
        """Al terminar: el aviso si quedaron fechas en días no laborables."""
        project = self.project_id
        if changes and project:
            tasks, stages = project._construction_off_calendar()
            if tasks or stages:
                return project.action_construction_off_calendar()
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}


class ConstructionSiteCalendarWizardLine(models.TransientModel):
    _name = 'construction.site.calendar.wizard.line'
    _description = 'Día no laborable en el asistente'
    _order = 'date, id'

    wizard_id = fields.Many2one(
        'construction.site.calendar.wizard', required=True, ondelete='cascade')
    date = fields.Date(string='Fecha', required=True)
    reason = fields.Char(string='Motivo')

    _wizard_date_unique = models.Constraint(
        'UNIQUE(wizard_id, date)', 'Ese día no laborable ya está en la lista.')
