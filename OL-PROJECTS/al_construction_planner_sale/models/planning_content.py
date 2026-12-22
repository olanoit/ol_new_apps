# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-184 y CR-185: lo que la venta aporta a la regla de
«completo» y las partidas fuera de la venta que ve quien aprueba."""
from odoo import models
from odoo.tools import formatLang

AMOUNTS_GROUP = 'al_construction_planner.group_planner_amounts'


class ProjectTask(models.Model):
    _inherit = 'project.task'

    def _construction_content_uom(self):
        # sudo: quien planifica puede no leer ventas; solo se toma la unidad.
        return super()._construction_content_uom() or self.sudo().sale_line_id.product_uom_id


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_content_rows(self, plan):
        rows = super()._construction_content_rows(plan)
        tasks = self.env['project.task'].browse([row['key'] for row in rows])
        for row, task in zip(rows, tasks):
            row['outside'] = task.construction_out_of_sale
            if plan or row['cost']:
                continue
            # sudo: sin plan todavía, el costo es el de la cotización; aquí
            # solo se comprueba que lo tenga.
            line_sudo = task.sudo().sale_line_id
            row['cost'] = line_sudo.construction_cost_apu * (task.construction_qty or 0.0)
        return rows

    def _construction_cost_sold(self):
        """Costo directo vendido: costo unitario por metrado de cada partida."""
        self.ensure_one()
        # sudo: lo muestra a quien ve montos aunque no lea la cotización.
        order_sudo = self.sudo().construction_sale_order_id
        return sum(line.construction_cost_apu * (
            line.construction_qty_real or line.product_uom_qty)
            for line in order_sudo.order_line if not line.display_type)


class ConstructionResourcePlan(models.Model):
    _inherit = 'construction.resource.plan'

    def _construction_content_outside(self):
        self.ensure_one()
        tasks = self.env['project.task'].search([
            ('project_id', '=', self.project_id.id), ('construction_out_of_sale', '=', True)],
            order='construction_item, id')
        if not tasks:
            return False
        amounts = self.env.user.has_group(AMOUNTS_GROUP)
        money = lambda value: formatLang(  # noqa: E731
            self.env, value, currency_obj=self.currency_id)
        number = lambda value: formatLang(self.env, value, digits=2)  # noqa: E731
        rows, total = [], 0.0
        for task in tasks:
            cost = sum(self.line_ids.filtered(
                lambda l, t=task: l.line_state != 'cancel' and l.task_path
                and l.task_path.startswith(t.construction_path or '-')).mapped('amount_planned'))
            total += cost
            qty = task.construction_qty or 0.0
            name = task.name or ''
            if task.construction_item and name.startswith(task.construction_item):
                name = name[len(task.construction_item):].strip()
            rows.append({
                'key': task.id, 'item': task.construction_item or '', 'name': name,
                'qty': ' '.join(filter(None, [
                    number(qty), task._construction_content_uom().name or ''])),
                'unit': number(cost / qty if qty else 0.0) if amounts else '',
                'cost': number(cost) if amounts else ''})
        title = self.env._('Partidas fuera de la venta')
        if amounts:
            title = '%s · %s' % (title, money(total))
            sold = self.project_id._construction_cost_sold()
            if sold:
                title = self.env._('%(title)s · %(pct)s %% del costo vendido', title=title,
                                   pct=formatLang(self.env, 100.0 * total / sold, digits=1))
        return {'title': title, 'rows': rows, 'amounts': amounts}
