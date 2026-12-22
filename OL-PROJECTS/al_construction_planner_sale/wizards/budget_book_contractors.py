# -*- coding: utf-8 -*-
"""Contratistas y fechas de la hoja al plan (paquete 24 de CREVAL, CR-189).

El contratista de cada fila va a las líneas de contrata de su partida; una
línea con orden emitida conserva el suyo. Las fechas viajan con su origen y con
la casilla «Confirmada»."""
from odoo import models

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE, norm

BUDGET_SOURCE = 'presupuesto'


class ConstructionBudgetBookWizard(models.TransientModel):
    _inherit = 'construction.budget.book.wizard'

    def _contractor_plan(self):
        """El plan en preparación o, si no hay, el vigente."""
        plan = self.env['construction.resource.plan'].search([
            ('project_id', '=', self.project_id.id), ('state', '=', 'draft')],
            order='id desc', limit=1)
        return plan or self.project_id._construction_current_plan()

    def _contract_lines(self, plan):
        """{ítem: líneas de contrata} del plan."""
        lines = plan.line_ids.filtered(lambda l: l.resource_type == 'contract')
        result = {}
        for line in lines:
            task = line.task_id
            item = task.construction_item or task.sale_line_id.construction_budget_item
            result[item] = result.get(item, lines.browse()) | line
        return result

    def _check_contractors(self, book):
        """Reconoce el contratista de cada fila (``partner_id``) y avisa del que
        no se encuentra, del que se repite y del que ya tiene orden."""
        rows = {item: row for item, row in (book.get('plan') or {}).items() if row.get('partner')}
        if not rows or not self.project_id or self.target != 'plan':
            return []
        Partner = self.env['res.partner']
        known, unknown, repeated, warnings = {}, {}, {}, []
        for item, row in rows.items():
            name = row['partner']
            if name not in known:
                known[name] = Partner._construction_from_sheet(name, self.project_id.company_id
                                                               or self.company_id)
            found = known[name]
            if len(found) == 1:
                row['partner_id'] = found.id
            else:
                (repeated if found else unknown).setdefault(name, []).append(item)
        for name, items in unknown.items():
            warnings.append(self.env._(
                'El contratista «%(name)s» no está entre los proveedores (%(items)s): no pasa al '
                'plan.', name=name, items=', '.join(items[:20])))
        for name, items in repeated.items():
            warnings.append(self.env._(
                'Hay varios proveedores con el nombre «%(name)s» (%(items)s): elija de la lista el '
                'que lleva su RUC.', name=name, items=', '.join(items[:20])))
        for item, lines in self._contract_lines(self._contractor_plan()).items():
            chosen = rows.get(item, {}).get('partner_id')
            held = {line._construction_held_partner() for line in lines} - {Partner.browse()}
            for partner in held:
                if chosen and partner.id != chosen:
                    warnings.append(self.env._(
                        '%(item)s ya tiene orden con %(partner)s; se conserva.', item=item,
                        partner=partner.name))
        return warnings

    def _contractors_before(self, plan):
        """{ítem: contratista} que el plan tiene antes de regenerar sus líneas."""
        return {item: lines.partner_id[:1] for item, lines in self._contract_lines(plan).items()
                if lines.partner_id}

    def _apply_contractors(self, book, plan, before):
        """El contratista de cada fila a sus líneas de contrata. Una fila que no
        lo dice conserva el que el plan ya tenía."""
        rows = book.get('plan') or {}
        for item, lines in self._contract_lines(plan).items():
            chosen = self.env['res.partner'].browse(
                rows.get(item, {}).get('partner_id') or []) or before.get(item)
            for line in lines:
                partner = line._construction_held_partner() or chosen
                if partner and line.partner_id != partner:
                    line.with_context(construction_plan_force=PLAN_FORCE).partner_id = partner

    # ------------------------------------------------------------------
    # Fechas
    # ------------------------------------------------------------------
    def _apply_sheet_dates(self, book, plan, task_dates):
        """Las fechas de la hoja con su origen y su confirmación. Las que se
        confirmaron en las tarjetas de la obra siguen confirmadas si no
        cambiaron."""
        Stage = self.env['construction.space.stage']
        company = plan.company_id or self.env.company
        fields_ = Stage._task_date_fields()

        def days(task):
            return tuple(company._construction_site_date(task[name]) if name else False
                         for name in fields_)
        confirmed_before = {task: days(task) for task in task_dates
                            if task.construction_dates_confirmed}
        message = self.with_context(
            construction_keep_date_source=True)._construction_apply_plan_dates(plan, task_dates)
        rows, groups = book.get('plan') or {}, {}
        for task in task_dates:
            row = rows.get(task.construction_item
                           or task.sale_line_id.construction_budget_item) or {}
            source = 'budget' if norm(row.get('date_source') or '') == BUDGET_SOURCE else 'planner'
            # Una hoja sin la casilla solo trae lo que escribió quien planifica.
            confirmed = bool(row.get('confirmed')) if book.get('has_confirmed') else True
            if not confirmed and source == 'budget' and task in confirmed_before:
                task.invalidate_recordset([name for name in fields_ if name])
                confirmed = confirmed_before[task] == days(task)
            key = (source, confirmed)
            groups[key] = groups.get(key, self.env['project.task']) | task
        for (source, confirmed), tasks in groups.items():
            tasks._construction_mark_dates(source, confirmed=confirmed)
        return message
