# -*- coding: utf-8 -*-
"""Partidas que la obra agrega fuera de la venta (paquete 10 de CREVAL, CR-84,
punto 11.5; paquete 24, CR-188): entran al plan con su unidad, su costo y su
marca, y no tienen línea de venta, así que ni se cotizan ni se valorizan."""
from odoo import models

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE, budget_code_levels

COST_SOURCE = 'COSTO UNITARIO'


class ConstructionBudgetBookWizard(models.TransientModel):
    _inherit = 'construction.budget.book.wizard'

    def _plan_out_of_sale(self, book):
        """[(ítem, fila de PLAN)] de las partidas fuera de la venta: no están en
        PRESUPUESTO, no son el código de un título y no cuelgan de una partida,
        vendida o fuera de la venta."""
        sold = {p['item'] for p in book['partidas'] if p['item']}
        titles = set(book.get('titles') or {})
        for item in sold:
            titles.update(budget_code_levels(item)[:-1])
            parts = item.split('.')
            titles.update('.'.join(parts[:depth]) for depth in range(1, len(parts)))
        plan = book.get('plan') or {}
        loose = {item for item in plan
                 if item not in sold and item not in titles and '.' in item}

        def hangs(item):
            parts = item.split('.')
            return any('.'.join(parts[:depth]) in sold or '.'.join(parts[:depth]) in loose
                       for depth in range(1, len(parts)))
        return sorted((item, plan[item]) for item in loose if not hangs(item))

    def _title_task(self, book, code, nodes, levels):
        """El nivel de la obra de un título. El que no tiene partidas vendidas
        aún no existe: se crea, con los de arriba (CR-188, punto 6). Vacío, si
        la hoja no tiene ese título."""
        if code in nodes:
            return nodes[code]
        Task = self.env['project.task'].with_context(construction_plan_force=PLAN_FORCE)
        if code not in (book.get('titles') or {}):
            return Task
        codes = budget_code_levels(code)
        if len(codes) > len(levels):
            return Task
        parent = self._title_task(book, codes[-2], nodes, levels) if len(codes) > 1 else Task
        if len(codes) > 1 and not parent:
            return Task
        level = levels[len(codes) - 1]
        name = (book.get('titles') or {}).get(code) or code
        label = name if name.startswith(code) else '%s %s' % (code, name)
        nodes[code] = Task.search([
            ('project_id', '=', self.project_id.id), ('parent_id', '=', parent.id),
            ('construction_level_line_id', '=', level.id),
            '|', ('name', '=', code), ('name', '=like', code + ' %')], limit=1) or Task.create({
                'name': label, 'project_id': self.project_id.id, 'parent_id': parent.id,
                'construction_level_line_id': level.id, 'user_ids': False})
        return nodes[code]

    def _apply_out_of_sale(self, book, plan, by_line, recipes):
        """Crea o actualiza la tarea de cada partida fuera de la venta debajo de
        su título, con su metrado, su unidad y su costo: el del APU o el
        «Costo unitario» escrito.

        :return: (partidas, tareas que generan de su APU, ``{tarea: fechas}``,
            avisos)"""
        project = self.project_id
        Task = self.env['project.task'].with_context(construction_plan_force=PLAN_FORCE)
        Partida = self.env['construction.partida']
        catalog = Partida._construction_catalog_active()
        template = project.construction_level_template_id
        levels = list(template.line_ids.sorted(lambda l: (l.sequence, l.id)))
        nodes = self._plan_title_nodes(by_line)
        siblings = {task.construction_item or line.construction_budget_item: task
                    for line, task in by_line.items()}
        subpartidas = self._plan_subpartidas(book)
        found, generate, dates, warnings = Task.browse(), Task.browse(), {}, []
        for item, row in self._plan_out_of_sale(book):
            codes = budget_code_levels(item)
            sibling = next((task for code, task in sorted(siblings.items())
                            if code and budget_code_levels(code)[:-1] == codes[:-1]), None)
            parent = sibling.parent_id if sibling else self._title_task(
                book, codes[-2], nodes, levels)
            level = sibling.construction_level_line_id if sibling else (
                levels[len(codes) - 1] if parent and len(codes) <= len(levels) else None)
            if not sibling and not parent:
                warnings.append(self.env._(
                    'Fuera de la venta: %s no cuelga de ningún título de la hoja; no se agregó.',
                    item))
                continue
            if not level:
                warnings.append(self.env._(
                    'Fuera de la venta: %s está más abajo que el último nivel de la plantilla de '
                    'la obra; no se agregó.', item))
                continue
            name = row.get('name') or item
            recipe = recipes.get(row.get('apu'))
            children = subpartidas.get(item)
            uom = self._uom(row['uom']) if row.get('uom') else False
            values = {'name': ' '.join([item, name]) if not name.startswith(item) else name,
                      'construction_qty': row.get('qty_site') or 0.0,
                      'construction_out_of_sale': True, 'sale_line_id': False,
                      'construction_uom_id': uom.id if uom else False,
                      'construction_unit_cost': 0.0 if recipe else row.get('unit_cost') or 0.0}
            if template.apu_any_level and not children:
                values['construction_has_apu'] = True
            if 'catalog_partida' in row:
                # Homologada (paquete 30, CR-226); con otra unidad, su variante.
                partida = Partida.browse(row['catalog_partida'] or [])
                values['construction_partida_id'] = (
                    partida._construction_variant(uom) if partida and uom else partida).id
            elif catalog:
                partida, match = Partida._construction_match(
                    name, partner=project.partner_id, company=project.company_id)
                if match in ('exact', 'alias') and partida.state == 'approved':
                    values['construction_partida_id'] = partida.id
                else:
                    warnings.append(self.env._(
                        'Fuera de la venta: %(item)s «%(name)s» no se reconoce en el catálogo; '
                        'elíjala con la lista de partidas.', item=item, name=name))
            task = Task.search([('project_id', '=', project.id),
                                ('construction_item', '=', item)], limit=1)
            if task and self._committed_lines(plan, task):
                # Con pedidos o avance no se regenera, como una vendida.
                warnings.append(self.env._(
                    'Con compromisos o avance, no se regeneró: %s.', task.display_name))
                found |= task
                continue
            if not children:
                values['construction_execution_template_id'] = recipe.id if recipe else False
            if task:
                task.write(values)
            else:
                task = Task.create(dict(
                    values, project_id=project.id, parent_id=parent.id,
                    construction_level_line_id=level.id, construction_item=item, user_ids=False))
            mode = row.get('mode') or (recipe.execution_mode if recipe else False)
            if mode:
                task.construction_execution_mode = mode
            found |= task
            leaves = task
            if children:
                leaves, child_dates = self._apply_subpartidas(book, plan, task, recipe, children)
                leaves = leaves.filtered(lambda t: not self._committed_lines(plan, t))
                dates.update({t: value for t, value in child_dates.items() if t in leaves})
            elif row.get('start') or row.get('end'):
                dates[task] = (row.get('start'), row.get('end'))
            if recipe:
                generate |= leaves
                continue
            for leaf in leaves:
                if not self._apply_unit_cost_line(plan, leaf, task, row.get('unit_cost') or 0.0, uom):
                    warnings.append(self.env._(
                        'Fuera de la venta: %(name)s entró como servicio, sin contratista. Quien lleva '
                        'el maestro crea la actividad «FV%(project)s-%(item)s» y se envía otra vez.',
                        name=leaf.display_name, project=project.id, item=item))
        return found, generate, dates, warnings

    def _apply_sold_unit_cost(self, plan, task, partida_task, partida):
        """Una partida vendida con costo unitario, sin APU ni contrata elegida: la
        regla de «completo» da su costo por puesto, así que el plan lo lleva.
        No toca la que ya tiene recursos puestos a mano.

        :return: falso si va por contrata y quedó como servicio."""
        cost = partida.get('cost_no_apu') or 0.0
        if not cost or not self._content_applies():
            return True
        lines = plan.line_ids.filtered(lambda l: l.task_id == task)
        if lines - lines._construction_recipe_generated():
            return True
        # La contrata se elige en CONTRATAS: aquí no nace una actividad.
        self._apply_unit_cost_line(plan, task, partida_task, cost, partida['uom'], contract=False)
        return task.construction_execution_mode not in ('labor_contract', 'full_contract')

    def _apply_unit_cost_line(self, plan, task, partida, cost, uom, contract=None):
        """Sin APU, el costo de la partida es una sola línea del plan: una
        contrata si la ejecuta un contratista, o un servicio.

        :return: falso si iba por contrata y quien envía no puede crear la
            actividad en el maestro: entra como servicio, con su costo."""
        plan.line_ids.filtered(lambda l: l.task_id == task)._construction_recipe_generated() \
            .with_context(construction_plan_force=PLAN_FORCE).unlink()
        if not cost:
            return True
        product = self._partida_product()
        if contract is None:
            contract = task.construction_execution_mode in ('labor_contract', 'full_contract')
        activity = Activity = self.env['construction.labor.activity']
        if contract:
            code = 'FV%s-%s' % (self.project_id.id, partida.construction_item)
            activity = Activity._construction_get_by_code(code, self.company_id, self.project_id)
            if not activity and Activity.has_access('create'):
                activity = Activity.create({
                    'code': code, 'name': partida.name, 'uom_id': (uom or product.uom_id).id,
                    'stage': self._stage_code(False), 'default_price': cost,
                    'company_id': self.company_id.id, 'product_id': product.id})
        kind = 'contract' if activity else 'service'
        self.env['construction.resource.plan.line'].with_context(
            construction_plan_force=PLAN_FORCE).create({
                'plan_id': plan.id, 'task_id': task.id, 'resource_type': kind,
                'resource_type_id': self.env['construction.resource.type']._default_for(kind).id,
                'stage': activity._construction_stage_for(plan.project_id) if activity
                else self._stage_code(False), 'product_id': product.id,
                'activity_id': activity.id, 'product_uom_id': (uom or product.uom_id).id,
                'qty_planned': task.construction_qty, 'price_unit_planned': cost,
                'source': 'recipe', 'source_ref': COST_SOURCE})
        return bool(activity) or not contract
