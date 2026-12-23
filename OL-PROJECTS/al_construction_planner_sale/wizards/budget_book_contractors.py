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
        if not self.project_id or self.target != 'plan':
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
        removed = []
        for item, lines in self._contract_lines(self._contractor_plan()).items():
            if self._contractor_emptied(book, item):
                removed += ['%s (%s)' % (item, partner.name) for partner in lines.filtered(
                    lambda l: l._construction_partner_from_sheet()
                    and not l._construction_held_partner()).partner_id]
            chosen = rows.get(item, {}).get('partner_id')
            held = {line._construction_held_partner() for line in lines} - {Partner.browse()}
            for partner in held:
                if chosen and partner.id != chosen:
                    warnings.append(self.env._(
                        '%(item)s ya tiene orden con %(partner)s; se conserva.', item=item,
                        partner=partner.name))
        if removed:
            warnings.append(self.env._(
                'Se vació el contratista en la hoja: se quita también del plan en %s.',
                ', '.join(removed[:20])))
        return warnings

    def _contractor_emptied(self, book, item):
        """La hoja trae la fila y la columna «Contratista», y está vacía. Un
        nombre que no se reconoce no la vacía."""
        row = (book.get('plan') or {}).get(item)
        return bool(book.get('has_partner')) and row is not None and not row.get('partner')

    def _contractors_before(self, plan):
        """{ítem: (contratista, si lo puso la hoja)} que el plan tiene antes de
        regenerar sus líneas."""
        result = {}
        for item, lines in self._contract_lines(plan).items():
            lines = lines.filtered('partner_id')
            direct = lines.filtered(lambda l: not l._construction_partner_from_sheet())
            if lines:
                result[item] = ((direct or lines)[0].partner_id, not direct)
        return result

    def _apply_contractors(self, book, plan, before):
        """El contratista de cada fila a sus líneas de contrata. Vaciarlo en la
        hoja lo quita si lo había puesto la hoja; el que se asignó en el plan se
        conserva, igual que el de una fila que no viene en la hoja.

        :return: avisos para quien envía."""
        rows, kept = book.get('plan') or {}, []
        Partner = self.env['res.partner']
        for item, lines in self._contract_lines(plan).items():
            chosen = Partner.browse(rows.get(item, {}).get('partner_id') or [])
            previous, from_sheet = before.get(item, (Partner, False))
            emptied = self._contractor_emptied(book, item)
            for line in lines:
                held = line._construction_held_partner()
                partner, mark = held or chosen or line.partner_id, line.sheet_partner_id
                if not held and chosen and line.partner_id != chosen:
                    # El que ya estaba asignado en el plan sigue siendo del plan.
                    mark = Partner if previous == chosen and not from_sheet else chosen
                elif not held and not chosen:
                    if not partner:
                        partner, mark = previous, previous if from_sheet else Partner
                    if emptied and partner and partner == mark:
                        partner = mark = Partner
                    elif emptied and partner:
                        kept.append('%s (%s)' % (item, partner.name))
                if line.partner_id != partner or line.sheet_partner_id != mark:
                    line.with_context(construction_plan_force=PLAN_FORCE).write(
                        {'partner_id': partner.id, 'sheet_partner_id': mark.id})
        if not kept:
            return []
        return [self.env._(
            'Sin contratista en la hoja, conservan el que se asignó en el plan: %s.',
            ', '.join(dict.fromkeys(kept)))]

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
