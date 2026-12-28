# -*- coding: utf-8 -*-
"""Las fechas de la hoja contra las de la obra (paquete 30 de CREVAL, CR-222).

* Con un solo cronograma, las fechas de lo que ya está en Odoo las da el
  Cronograma; la hoja solo pone las de una fila nueva (punto 7).
* En las demás obras de construcción, lo que tiene orden o ya empezó conserva su
  inicio (puntos 16 a 18)."""
from odoo import models

#: Contexto: las tareas que ya tenían fechas al empezar el envío.
DATED = 'construction_dated_tasks'


class BudgetBookWizard(models.TransientModel):
    _inherit = 'construction.budget.book.wizard'

    def _apply_plan(self, book, recipes, lines):
        if self.project_id.construction_single_schedule:
            start_field, end_field = self.env['project.task']._gantt_date_fields()
            dated = self.env['project.task'].search([
                ('project_id', '=', self.project_id.id), (start_field, '!=', False),
                (end_field, '!=', False)]) if start_field and end_field else False
            self = self.with_context(**{DATED: dated.ids if dated else []})
        return super()._apply_plan(book, recipes, lines)

    def _dated_tasks(self):
        return self.env['project.task'].browse(self.env.context.get(DATED) or [])

    def _committed_dates(self, book, task):
        """Las fechas de la hoja de una partida que no se regenera: con orden, su
        fin se puede ampliar; si ya empezó, se avisa que conserva su inicio."""
        row = (book.get('plan') or {}).get(
            task.construction_item or task.sale_line_id.construction_budget_item) or {}
        dates = (row.get('start') or False, row.get('end') or False)
        return {task: dates} if any(dates) and task._construction_date_holds() else {}

    def _apply_title_frames(self, book, by_line):
        if self.project_id.construction_single_schedule:
            # Las fechas de un título salen de sus filas.
            return self.env['project.task']
        return super()._apply_title_frames(book, by_line)

    def _construction_apply_plan_dates(self, plan, task_dates):
        if self.project_id.construction_single_schedule:
            dated = self._dated_tasks()
            task_dates = {task: dates for task, dates in task_dates.items() if task not in dated}
            return super()._construction_apply_plan_dates(plan, task_dates)
        tasks = self.env['project.task'].union(*task_dates) if task_dates \
            else self.env['project.task']
        before = tasks._construction_partida_days()
        task_dates, notes = tasks._construction_held_dates(task_dates)
        message = super()._construction_apply_plan_dates(plan, task_dates)
        if notes:
            text = ' '.join(notes)
            plan.message_post(body=text)
            message = '%s %s' % (message, text) if message else text
        # sudo: la orden es de Compras; solo se deja el aviso del fin nuevo.
        tasks.sudo()._construction_notify_orders(before, tasks._construction_partida_days())
        return message

    def _apply_predecessors(self, book, by_item):
        if not self.project_id.construction_single_schedule:
            return super()._apply_predecessors(book, by_item)
        # Los vínculos están entre las actividades: la hoja solo pone los de una
        # fila nueva.
        dated = self._dated_tasks()
        rows = {item: row for item, row in (book.get('plan') or {}).items()
                if by_item.get(item) and by_item[item] not in dated and row.get('pred')}
        return super()._apply_predecessors(dict(book, plan=rows), by_item) if rows else 0
