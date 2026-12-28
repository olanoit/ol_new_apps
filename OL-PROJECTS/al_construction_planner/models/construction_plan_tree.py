# -*- coding: utf-8 -*-
"""Árbol de recursos (P-02): nodos con lo acumulado de cada nivel y resumen
de la selección. La acumulación se resuelve con _read_group sobre los
ancestros almacenados de las líneas (floor/apartment/space/module_task_id),
sin recorrer el árbol en Python."""
from odoo import api, models
from odoo.exceptions import UserError

from .common import (
    DRIVER_TYPES, LEVELS, RESOURCE_TYPES, UNIT_STATES, can_see_amounts, mask_amounts, plural_label,
)

# Campo de la línea del plan que agrupa por cada nivel (el nodo incluido).
LINE_FIELD = {
    'floor': 'floor_task_id', 'apartment': 'apartment_task_id',
    'space': 'space_task_id', 'furniture': 'furniture_task_id', 'module': 'module_task_id',
}
# Campo de project.task con el ancestro de cada nivel (también incluye al
# propio nodo: el piso es su propio construction_floor_task_id).
TASK_FIELD = {
    'floor': 'construction_floor_task_id', 'apartment': 'construction_apartment_task_id',
    'space': 'construction_space_task_id', 'furniture': 'construction_furniture_task_id',
}
# Los agrupadores (torre, etapa) suman lo de los pisos que tienen debajo:
# no llevan un ancestro propio en las líneas.
GROUP_LEVEL = 'group'
ROOT_KEY = 'p'
TREE_ACTION_FEATURES = {
    'al_construction_planner.action_plan_progress_wizard':
        'al_construction_planner.group_planner_feature_progress',
}

# Acciones de la barra de selección (W-02 a W-08). Las de un puente que no
# está instalado no se muestran; las de una función apagada en Ajustes,
# tampoco (TREE_ACTION_FEATURES). El nombre del botón es el de la acción
# (paquete 1.15, M115-01): se cambia en la base, con su traducción, sin
# tocar código. Cada botón va en la fila de su grupo (M115-02).
TREE_ACTIONS = [
    ('al_construction_planner_purchase.action_plan_purchase_wizard', 'fa-shopping-cart', 'program'),
    ('al_construction_planner_purchase.action_plan_request_wizard', 'fa-truck', 'program'),
    ('al_construction_planner_mrp.action_plan_production_wizard', 'fa-industry', 'program'),
    ('al_construction_planner_subcontract.action_plan_contract_wizard', 'fa-handshake-o', 'execute'),
    ('al_construction_planner_subcontract.action_contract_intervention_wizard', 'fa-exchange', 'execute'),
    ('al_construction_planner_crew.action_plan_crew_wizard', 'fa-users', 'execute'),
    ('al_construction_planner.action_plan_progress_wizard', 'fa-check-square-o', 'execute'),
    ('al_construction_planner.action_plan_reschedule_wizard', 'fa-calendar', 'execute'),
]
# Paquete 1.30, M130-02: operación que controla cada acción de la barra con
# las partes exigidas (``project.project._construction_operation_check``).
# Las demás acciones siguen con sus propios controles.
TREE_ACTION_OPERATIONS = {
    'al_construction_planner_mrp.action_plan_production_wizard': 'manufacture',
}
# Grupos de la barra, en su orden: Consultar (Insumo-producto, que pinta la
# interfaz), Programar y Ejecutar. Etiquetas en ``get_tree_action_groups``.
TREE_ACTION_GROUPS = ['consult', 'program', 'execute']


class ConstructionResourcePlan(models.Model):
    _inherit = 'construction.resource.plan'

    @api.model
    def _tree_without_plan(self):
        """Paquete 1.30, M130-03: el árbol de una obra que fabrica sin plan
        trabaja sobre un plan sin guardar de la obra del contexto; no tiene
        líneas y los importes quedan en cero."""
        project = self.env['project.project'].browse(
            self.env.context.get('construction_tree_project_id')).exists()
        if not project:
            raise UserError(self.env._('Elija un plan de recursos.'))
        project.check_access('read')
        if not project._construction_operates_without_plan():
            raise UserError(self.env._(
                'La obra %s necesita un plan de recursos vigente para abrir su árbol.',
                project.display_name))
        return self.new({'project_id': project.id, 'company_id': project.company_id.id})

    @api.model
    def get_tree_site(self):
        """Cabecera del árbol sin plan: la obra y su veredicto."""
        plan = self._tree_without_plan()
        project = plan.project_id
        return {
            'project_id': project.id, 'project_name': project.display_name,
            'verdict': self.env._('Opera con autorización'),
            'verdict_title': project._construction_waiver_label(),
            # «muebles instalados»: el plural de cada palabra del nivel.
            'spaces_label': project._construction_level_plural(
                self.env['project.task'].search([('project_id', '=', project.id),
                                                 ('construction_level', '=', 'space')], limit=1),
                self.env._('ambientes')),
            # Sin plan, la barra solo ofrece las operaciones del control (fabricar).
            'actions': list(TREE_ACTION_OPERATIONS),
        }

    def get_tree_site_option(self):
        """Paquete 1.30, M130-03: con plan, la obra que no exige Costo ofrece
        también «Sin plan de recursos» para lo que el plan no tiene."""
        self.ensure_one()
        self.check_access('read')
        project = self.project_id
        if not project._construction_operates_without_plan():
            return False
        return self.with_context(construction_tree_project_id=project.id).get_tree_site()

    def action_open_tree(self):
        """Abre el árbol de recursos de este plan."""
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'al_construction_planner.plan_tree',
            'name': self.env._('Árbol de recursos · %s', self.display_name),
            'context': {'active_id': self.id, 'active_model': self._name},
        }

    # ------------------------------------------------------------------
    # Filtros
    # ------------------------------------------------------------------
    def _tree_line_domain(self, filters=None):
        """Dominio de las líneas del plan con los filtros del árbol.

        El filtro por estado del módulo solo puede aplicarse a las líneas que
        cuelgan de un módulo: las de ambiente o superiores quedan fuera
        mientras está activo."""
        self.ensure_one()
        filters = filters or {}
        # Paquete 1.30, M130-03: el árbol sin plan no tiene líneas.
        domain = [('plan_id', '=', self._origin.id)]
        if filters.get('stages'):
            # Una etapa padre del filtro son todas sus sub etapas (M18-02).
            domain.append(('stage', 'in', self.env['construction.stage']._leaf_codes(
                filters['stages'])))
        if filters.get('resource_types'):
            domain.append(('resource_type', 'in', filters['resource_types']))
        if filters.get('unit_states'):
            domain.append(('module_task_id.construction_unit_state', 'in', filters['unit_states']))
        if filters.get('space_types'):
            # Paquete 1.27, M127-07: lo de los ambientes de los tipos elegidos.
            domain.append(('task_id', 'in', self._tree_typed_tasks(filters['space_types']).ids))
        partners = filters.get('partner_ids') or []
        if partners:
            ids = [p for p in partners if p]
            if 0 in partners or False in partners:
                domain += ['|', ('partner_id', 'in', ids), ('partner_id', '=', False)]
            else:
                domain.append(('partner_id', 'in', ids))
        return domain

    def _tree_module_domain(self, filters=None):
        domain = [('project_id', '=', self.project_id.id), ('construction_level', '=', 'module')]
        if (filters or {}).get('unit_states'):
            domain.append(('construction_unit_state', 'in', filters['unit_states']))
        if (filters or {}).get('space_types'):
            domain.append(('id', 'in', self._tree_typed_tasks(filters['space_types']).ids))
        return domain

    # ------------------------------------------------------------------
    # Tipo de ambiente (paquete 1.27, M127-07)
    # ------------------------------------------------------------------
    def _tree_typed_levels(self):
        """Los niveles de la obra que tienen tipo: {tarea: (clave, nombre)}.
        El tipo lo responde la vertical (``_construction_space_types``); en
        una vertical sin tipos queda vacío y el filtro no aparece."""
        self.ensure_one()
        spaces = self.env['project.task'].search([
            ('project_id', '=', self.project_id.id), ('construction_level', '=', 'space')])
        types = spaces._construction_space_types()
        return {task: types[task.id] for task in spaces if task.id in types}

    def _tree_typed_spaces(self, space_types):
        self.ensure_one()
        keys = set(space_types or [])
        return self.env['project.task'].browse(
            [task.id for task, (key, _label) in self._tree_typed_levels().items()
             if key in keys])

    def _tree_typed_tasks(self, space_types):
        """Los ambientes de los tipos elegidos y lo que cuelga de ellos."""
        spaces = self._tree_typed_spaces(space_types)
        if not spaces:
            return self.env['project.task']
        return self.env['project.task'].search([('id', 'child_of', spaces.ids)])

    def get_selection_spaces(self, keys, filters=None):
        """Con el filtro de tipo, lo que reciben las acciones del árbol: los
        ambientes de esos tipos dentro de lo marcado (M127-07, punto 3). Sin
        el filtro, la selección no cambia (los demás filtros no la tocan)."""
        if not self:
            return self._tree_without_plan().get_selection_spaces(keys, filters)
        self.ensure_one()
        self.check_access('read')
        space_types = (filters or {}).get('space_types')
        if not space_types:
            return False
        spaces = self._tree_typed_spaces(space_types)
        tasks = self._tree_selection_tasks(keys)
        if tasks is not None:
            spaces &= tasks
        return spaces.ids

    def _tree_type_label(self, keys, space_types):
        """«Piso 2 · Cocinas» para el resumen de la selección."""
        self.ensure_one()
        labels = []
        for _task, (key, label) in self._tree_typed_levels().items():
            if key in space_types and label not in labels:
                labels.append(label)
        names = [task.name for task in self.env['project.task'].browse(
            [int(k) for k in keys if str(k).isdigit()]).exists()]
        return ' · '.join(filter(None, [', '.join(names),
                                        ', '.join(plural_label(label) for label in labels)]))

    # ------------------------------------------------------------------
    # Avance valorizado
    # ------------------------------------------------------------------
    @api.model
    def _progress_amounts(self, line_domain, group_field=None):
        """Avance de nodos por valor (especificación, «Avance de un nodo»):
        {clave: (Σ ejecutado × costo unitario, Σ monto planificado)} sobre
        las líneas de contrata y personal propio de ``line_domain``. La
        clave es el id del ancestro ``group_field`` o ``False`` sin agrupar.

        Lo ejecutado son los avances validados (valor guardado en el avance);
        el personal propio por horas suma sus horas al costo del plan."""
        Line = self.env['construction.resource.plan.line']
        Progress = self.env['construction.task.progress']
        domain = list(line_domain) + [('resource_type', 'in', DRIVER_TYPES)]
        groupby = [group_field] if group_field else []

        def key(record):
            return record.id if group_field else False

        planned = {}
        for row in Line._read_group(domain, groupby, ['amount_planned:sum']):
            planned[key(row[0]) if group_field else False] = row[-1] or 0.0
        executed = dict.fromkeys(planned, 0.0)
        for row in Progress._read_group(
                [('state', '=', 'validated'), ('is_rework', '=', False),
                 ('plan_line_id', 'any', domain)],
                groupby, ['amount:sum']):
            group = key(row[0]) if group_field else False
            executed[group] = executed.get(group, 0.0) + (row[-1] or 0.0)
        # Paquete 1.28, M128-13: la unidad se mira una vez por unidad y no
        # por línea (con 56 obras, miles de líneas de personal propio).
        labor = Line.search(domain + [('resource_type', '=', 'labor')])
        sample = {line.product_uom_id: line for line in labor}
        hourly = {uom: line._is_hour_based() for uom, line in sample.items()}
        for line in labor.filtered(lambda l: hourly.get(l.product_uom_id)):
            group = line[group_field].id if group_field else False
            executed[group] = executed.get(group, 0.0) + \
                line.qty_executed * line.price_unit_planned
        return {group: (executed.get(group, 0.0), planned.get(group, 0.0))
                for group in set(planned) | set(executed)}

    @staticmethod
    def _progress_ratio(amounts, group):
        executed, planned = amounts.get(group, (0.0, 0.0))
        return round(executed / planned, 4) if planned else 0.0

    # ------------------------------------------------------------------
    # Nodos
    # ------------------------------------------------------------------
    @api.model
    def get_tree_filters(self):
        """Opciones de los filtros del árbol (etiquetas en el idioma del usuario)."""
        Line = self.env['construction.resource.plan.line']
        selection = lambda field: [
            [value, label] for value, label in Line._fields[field]._description_selection(self.env)]
        Task = self.env['project.task']
        return {
            'stages': selection('stage'),
            # Árbol de etapas con casillas (M18-02): las de la obra van en
            # orden, con su etapa padre y las hojas que cubre cada una.
            'stage_tree': self.env['construction.stage']._get_tree(project=self.project_id),
            'resource_types': selection('resource_type'),
            'unit_states': [[v, l] for v, l in Task._fields[
                'construction_unit_state']._description_selection(self.env)],
            'levels': dict(LEVELS),
        }

    def get_tree_nodes(self, parent_key='root', filters=None):
        """Nodos del árbol con su tira de planificación (paquete 1.30,
        M130-01, columna «Planificación»)."""
        if not self:
            return self._tree_without_plan().get_tree_nodes(parent_key, filters)
        nodes = self._get_tree_nodes(parent_key, filters)
        self._tree_planning_strips(nodes)
        return nodes

    def check_tree_action(self, xmlid, keys=None):
        """Antes de abrir una acción de la barra: el diálogo que la detiene
        si a los elementos elegidos les falta una parte exigida, o False."""
        if not self:
            return self._tree_without_plan().check_tree_action(xmlid, keys)
        self.ensure_one()
        operation = TREE_ACTION_OPERATIONS.get(xmlid)
        project = self.project_id
        if not operation or not project:
            return False
        elements = project._construction_selection_elements(keys)
        check = project._construction_operation_check(operation, elements)
        if not check['stop']:
            return False
        return project._construction_operation_blocked_action(
            check, project._construction_operation_title(operation, keys))

    def _tree_planning_strips(self, nodes):
        """Pone en cada nodo la tira de las cinco partes de los elementos que
        tiene debajo (o del que cuelga); la raíz, la de toda la obra."""
        self.ensure_one()
        project = self.project_id
        if not nodes or not project:
            return
        data = project._construction_planning_compute()
        elements = data['elements']
        index = project._construction_planning_index(elements)
        element_ids = set(elements.ids)
        tasks = self.env['project.task'].browse(
            [node['task_id'] for node in nodes if node.get('task_id')])
        paths = {task.id: task.construction_path for task in tasks}
        for node in nodes:
            task_id = node.get('task_id')
            if not task_id:
                node['planning'] = project._construction_planning_strip(data)
                continue
            covered = project._construction_cover(paths.get(task_id), task_id, index, element_ids)
            node['planning'] = project._construction_planning_strip(data, covered) \
                if covered else False

    def _get_tree_nodes(self, parent_key='root', filters=None):
        """Hijos de un nodo del árbol con lo acumulado de cada uno.

        :param parent_key: ``'root'`` (devuelve la obra), ``'p'`` (los pisos de
            la obra) o el id de una tarea de piso, departamento o ambiente.
        :returns: lista de nodos (dicts) en el orden de las tareas.
        """
        self.ensure_one()
        self.check_access('read')
        Task = self.env['project.task']
        if parent_key == 'root':
            return mask_amounts(self.env, [self._tree_root_node(filters)])
        if parent_key == ROOT_KEY:
            children = Task.search([
                ('project_id', '=', self.project_id.id), ('construction_level', '!=', False),
                ('parent_id', '=', False)], order='sequence, name, id')
        else:
            parent = Task.browse(int(parent_key)).exists()
            if not parent or parent.project_id != self.project_id \
                    or parent.construction_level == 'module':
                return []
            children = Task.search([('parent_id', '=', parent.id),
                                    ('construction_level', '!=', False)],
                                   order='sequence, name, id')
            if (filters or {}).get('unit_states'):
                children = children.filtered(
                    lambda t: t.construction_level != 'module'
                    or t.construction_unit_state in filters['unit_states'])
        # Con «APU en cualquier nivel» (paquete 1.16, M116-11) la profundidad
        # es libre: cada nodo suma lo de su ruta.
        if self.project_id.construction_level_template_id.apu_any_level:
            return mask_amounts(self.env, self._tree_path_nodes(children, filters))
        # Hermanos de distinto nivel (p. ej. módulos sueltos junto a muebles):
        # cada nivel se resuelve con sus propias consultas, en el orden de las tareas.
        nodes = {}
        for level in dict.fromkeys(children.mapped('construction_level')):
            level_children = children.filtered(lambda t, level=level: t.construction_level == level)
            for node in self._tree_nodes(level_children, level, filters):
                nodes[node['task_id']] = node
        return mask_amounts(self.env, [nodes[task.id] for task in children if task.id in nodes])

    def _tree_root_node(self, filters):
        Line = self.env['construction.resource.plan.line']
        Task = self.env['project.task']
        domain = self._tree_line_domain(filters)
        amounts = self._tree_amounts(Line._read_group(
            domain, ['resource_type'], ['amount_planned:sum', 'qty_planned:sum']))
        modules = Task.search_count(self._tree_module_domain(filters))
        spaces = Task.search([('project_id', '=', self.project_id.id),
                              ('construction_has_apu', '=', True)])
        has_children = bool(Task.search_count([
            ('project_id', '=', self.project_id.id), ('construction_level', '!=', False),
            ('parent_id', '=', False)]))
        return dict(amounts, **{
            'key': ROOT_KEY, 'task_id': False, 'name': self.project_id.display_name,
            'level': 'project', 'typology': '', 'modules': modules,
            'ml': round(sum(self._tree_space_ml(spaces).values()), 2),
            'progress': self._progress_ratio(self._progress_amounts(domain), False),
            'unit_state': False, 'has_children': has_children,
        })

    @staticmethod
    def _tree_amounts(groups, base=None):
        """Suma por tipo de recurso de un _read_group (resource_type, monto,
        cantidad)."""
        data = dict(base or {}, material=0.0, contract=0.0, other=0.0, total=0.0,
                    qty_material=0.0, qty_contract=0.0, qty_total=0.0)
        for rtype, amount, qty in groups:
            amount, qty = amount or 0.0, qty or 0.0
            if rtype == 'material':
                data['material'] += amount
                data['qty_material'] += qty
            elif rtype in ('contract', 'labor'):
                data['contract'] += amount
                data['qty_contract'] += qty
            else:
                data['other'] += amount
            data['total'] += amount
            data['qty_total'] += qty
        return {k: round(v, 2) if isinstance(v, float) else v for k, v in data.items()}

    @api.model
    def _tree_space_ml(self, spaces):
        """Metros lineales de cada ambiente: los calcula el rubro mobiliario."""
        return dict.fromkeys(spaces.ids, 0.0)

    @api.model
    def _tree_module_info(self, task):
        """(metros lineales, etiqueta) de un nodo de nivel de detalle: el ancho
        y el código del módulo en mobiliario."""
        return 0.0, ''

    @api.model
    def _tree_furniture_ml(self, children, task_field):
        """{subnivel: metros lineales} (los muebles en mobiliario)."""
        return {}

    @api.model
    def _tree_loose_ml(self, module_domain, spaces):
        """Metros lineales de los módulos sueltos de la selección (su ambiente
        no está entero en ella)."""
        return 0.0

    def _tree_path_nodes(self, children, filters):
        """Nodos de un árbol de profundidad libre: lo acumulado de cada nodo
        son las líneas cuya ruta empieza por la suya (``task_path``)."""
        Line = self.env['construction.resource.plan.line']
        Task = self.env['project.task']
        has_children = {task.id: count for task, count in Task._read_group(
            [('parent_id', 'in', children.ids), ('construction_level', '!=', False)],
            ['parent_id'], ['__count'])}
        nodes = []
        for task in children:
            domain = self._tree_line_domain(filters) + [
                ('task_path', '=like', '%s%%' % (task.construction_path or '%s/' % task.id))]
            node = self._tree_amounts(Line._read_group(
                domain, ['resource_type'], ['amount_planned:sum', 'qty_planned:sum']))
            node.update({
                'key': str(task.id), 'task_id': task.id, 'name': task.name,
                'level': task.construction_level, 'level_name': task.construction_level_name,
                'has_apu': task.construction_has_apu, 'typology': '', 'modules': 0, 'ml': 0.0,
                'progress': self._progress_ratio(self._progress_amounts(domain), False),
                'unit_state': False, 'unit_state_label': '',
                'has_children': bool(has_children.get(task.id)),
            })
            nodes.append(node)
        return nodes

    def _tree_nodes(self, children, level, filters):
        if not children:
            return []
        if level == GROUP_LEVEL:
            return self._tree_group_nodes(children, filters)
        Line = self.env['construction.resource.plan.line']
        Task = self.env['project.task']
        ids = children.ids
        line_field = LINE_FIELD[level]
        groups = {}
        for task, rtype, amount, qty in Line._read_group(
                self._tree_line_domain(filters) + [(line_field, 'in', ids)],
                [line_field, 'resource_type'], ['amount_planned:sum', 'qty_planned:sum']):
            groups.setdefault(task.id, []).append((rtype, amount, qty))

        modules, ml, typology, has_children = {}, {}, {}, {}
        if level == 'module':
            for task in children:
                modules[task.id] = 1
                ml[task.id], typology[task.id] = self._tree_module_info(task)
        else:
            task_field = TASK_FIELD[level]
            modules = {task.id: count for task, count in Task._read_group(
                self._tree_module_domain(filters) + [(task_field, 'in', ids)],
                [task_field], ['__count'])}
            if level == 'furniture':
                ml.update(self._tree_furniture_ml(children, task_field))
            spaces = Task.search([('construction_has_apu', '=', True), (task_field, 'in', ids)])
            space_ml = self._tree_space_ml(spaces)
            codes = {}
            for space in spaces:
                key = space[task_field].id
                ml[key] = ml.get(key, 0.0) + space_ml[space.id]
                if space.construction_typology_id:
                    codes.setdefault(key, set()).add(space.construction_typology_id.code)
            for key, values in codes.items():
                typology[key] = ', '.join(sorted(values)) if len(values) <= 2 else \
                    self.env._('%s tipologías', len(values))
            has_children = {task.id: count for task, count in Task._read_group(
                [('parent_id', 'in', ids), ('construction_level', '!=', False)],
                ['parent_id'], ['__count'])}

        progress = self._progress_amounts(
            self._tree_line_domain(filters) + [(line_field, 'in', ids)], line_field)
        # El nivel con etapas que tiene driver (la partida en m²) avanza por él
        # (v1.8, M18-12); sin filtros de etapa ni de recurso.
        driver_progress = {}
        if level == 'space' and not (filters or {}).get('stages') \
                and not (filters or {}).get('resource_types'):
            driver_progress = {task.id: ratio for task, (ratio, _qty) in
                               children._construction_driver_progress().items()
                               if ratio is not None}
        unit_labels = dict(UNIT_STATES)
        marks = self._tree_node_marks(children)
        nodes = []
        for task in children:
            node = self._tree_amounts(groups.get(task.id, []))
            node.update({
                'key': str(task.id), 'task_id': task.id, 'name': task.name, 'level': level,
                'level_name': task.construction_level_name,
                'typology': typology.get(task.id, ''), 'modules': modules.get(task.id, 0),
                'ml': round(ml.get(task.id, 0.0), 2),
                'progress': round(driver_progress[task.id], 4) if task.id in driver_progress
                else self._progress_ratio(progress, task.id),
                'unit_state': task.construction_unit_state or False,
                'unit_state_label': unit_labels.get(task.construction_unit_state, ''),
                'has_children': bool(has_children.get(task.id)),
                'marks': marks.get(task.id, []),
            })
            nodes.append(node)
        return nodes

    def _tree_node_marks(self, tasks):
        """Gancho (paquete 1.28, M128-11): ``{task_id: [rótulo, …]}`` con
        las marcas que un puente o una vertical agregan al nodo (p. ej. «En
        OF»). Aquí, ninguna."""
        return {}

    def _selection_marks_text(self, spaces):
        """Gancho (M128-11): lo que se agrega al resumen de la selección
        (p. ej. «3 ya en OF»). Aquí, nada."""
        return ''

    def _tree_group_nodes(self, groups, filters):
        """Agrupadores (torre, etapa): suman los nodos de los pisos que tienen
        debajo, con las mismas consultas por piso."""
        Task = self.env['project.task']
        floors = Task.search([('id', 'child_of', groups.ids), ('construction_level', '=', 'floor')])
        floor_nodes = {node['task_id']: node for node in self._tree_nodes(floors, 'floor', filters)}
        owner = {}
        for floor in floors:
            node = floor
            while node and node not in groups:
                node = node.parent_id
            if node:
                owner.setdefault(node.id, []).append(floor_nodes.get(floor.id))
        numeric = ('material', 'contract', 'other', 'total', 'qty_material', 'qty_contract',
                   'qty_total', 'modules', 'ml')
        has_children = {task.id for task, _count in Task._read_group(
            [('parent_id', 'in', groups.ids), ('construction_level', '!=', False)],
            ['parent_id'], ['__count'])}
        nodes = []
        for task in groups:
            parts = [node for node in owner.get(task.id, []) if node]
            node = {key: round(sum(part[key] for part in parts), 2) for key in numeric}
            total = sum(part['total'] for part in parts)
            node.update({
                'key': str(task.id), 'task_id': task.id, 'name': task.name, 'level': GROUP_LEVEL,
                'level_name': task.construction_level_name,
                'typology': '', 'unit_state': False, 'unit_state_label': '',
                'progress': sum(part['progress'] * part['total'] for part in parts) / total
                if total else 0.0,
                'has_children': task.id in has_children,
            })
            nodes.append(node)
        return nodes

    # ------------------------------------------------------------------
    # Selección
    # ------------------------------------------------------------------
    def _tree_selection_tasks(self, keys):
        """Tareas de la selección efectiva expandidas a sus descendientes con
        child_of; ``None`` si la obra entera está marcada."""
        self.ensure_one()
        keys = [str(k) for k in (keys or [])]
        if ROOT_KEY in keys:
            return None
        ids = [int(k) for k in keys if k.isdigit()]
        if not ids:
            return self.env['project.task']
        return self.env['project.task'].search([
            ('id', 'child_of', ids), ('project_id', '=', self.project_id.id)])

    def _tree_selection_line_domain(self, keys, filters=None):
        tasks = self._tree_selection_tasks(keys)
        domain = self._tree_line_domain(filters)
        if tasks is None:
            return domain
        return domain + [('task_id', 'in', tasks.ids)]

    def get_selection_summary(self, keys, filters=None):
        """Resumen de la selección efectiva (barra de selección) y recursos
        acumulados agrupados por actividad, producto o rol (panel lateral)."""
        if not self:
            return self._tree_without_plan().get_selection_summary(keys, filters)
        self.ensure_one()
        self.check_access('read')
        Line = self.env['construction.resource.plan.line']
        Task = self.env['project.task']
        tasks = self._tree_selection_tasks(keys)
        if tasks is not None and not tasks:
            return {'empty': True}
        line_domain = self._tree_selection_line_domain(keys, filters)
        totals = self._tree_amounts(Line._read_group(
            line_domain, ['resource_type'], ['amount_planned:sum', 'qty_planned:sum']))
        module_domain = self._tree_module_domain(filters)
        space_domain = [('project_id', '=', self.project_id.id), ('construction_has_apu', '=', True)]
        if (filters or {}).get('space_types'):
            space_domain.append(('id', 'in', self._tree_typed_tasks(filters['space_types']).ids))
        if tasks is not None:
            module_domain.append(('id', 'in', tasks.ids))
            space_domain.append(('id', 'in', tasks.ids))
        spaces = Task.search(space_domain)
        ml = sum(self._tree_space_ml(spaces).values())
        if tasks is not None:
            ml += self._tree_loose_ml(module_domain, spaces)
        terms = self.env['construction.level.labels.mixin']._construction_level_terms(
            self.project_id.construction_level_template_id)
        no_modules = self.project_id.construction_level_template_id and not terms.get('module')
        totals.update({
            'empty': False,
            # CR-37: sin nivel de módulo, se cuentan las partidas (niveles con
            # APU) de la selección.
            'modules': len(spaces) if no_modules else Task.search_count(module_domain),
            'spaces': len(spaces),
            'ml': round(ml, 2),
            'marks_text': self._selection_marks_text(spaces),
        })

        if (filters or {}).get('space_types'):
            totals['type_label'] = self._tree_type_label(keys, filters['space_types'])
        totals['progress'] = self._progress_ratio(self._progress_amounts(line_domain), False)
        totals.update(self._selection_resources(line_domain))
        return mask_amounts(self.env, totals)

    def _selection_resources(self, line_domain):
        """Recursos acumulados de la selección (panel lateral).

        ``resources``: una fila por actividad, producto o rol y unidad, como
        siempre. ``groups`` (v1.8, M18-03): las mismas filas agrupadas por
        tipo de recurso, en el orden del catálogo (materiales, contratas,
        mano de obra propia, equipo, servicios, producción), con subtotal en
        cantidad y en soles, y dentro de cada tipo por etapa y sub etapa."""
        Line = self.env['construction.resource.plan.line']
        type_labels = dict(RESOURCE_TYPES)
        resources, groups = {}, {}
        stage_labels = dict(self.env['construction.stage']._get_selection())
        stage_order = {code: index for index, code in enumerate(stage_labels)}
        # Las líneas de contrata y personal propio siempre tienen actividad.
        for rtype, rtype_rec, stage, activity, product, uom, partner, amount, qty in \
                Line._read_group(
                    line_domain,
                    ['resource_type', 'resource_type_id', 'stage', 'activity_id', 'product_id',
                     'product_uom_id', 'partner_id'],
                    ['amount_planned:sum', 'qty_planned:sum']):
            record = activity or product
            key = (rtype, record._name if record else '', record.id if record else 0, uom.id)
            item = resources.setdefault(key, {
                'resource_type': rtype, 'type_label': type_labels.get(rtype, ''),
                'name': record.display_name if record else self.env._('Sin recurso'),
                'uom': uom.display_name, 'qty': 0.0, 'executed': 0.0, 'amount': 0.0,
                'partners': set(), 'unassigned': False,
            })
            item['qty'] += qty or 0.0
            item['amount'] += amount or 0.0
            if partner:
                item['partners'].add(partner.display_name)
            elif rtype in ('contract', 'labor'):
                item['unassigned'] = True
            group = groups.setdefault(rtype_rec.id or 0, {
                'type_id': rtype_rec.id or False,
                'name': rtype_rec.name or type_labels.get(rtype, self.env._('Sin tipo')),
                'resource_type': rtype, 'sequence': (rtype_rec.sequence, rtype_rec.id or 0),
                'qty': 0.0, 'amount': 0.0, 'keys': {}, 'stages': {},
            })
            group['qty'] += qty or 0.0
            group['amount'] += amount or 0.0
            group['keys'][key] = True
            stage_group = group['stages'].setdefault(stage or False, {
                'stage': stage or False,
                'label': stage_labels.get(stage, self.env._('Sin etapa')),
                'qty': 0.0, 'amount': 0.0, 'items': {},
            })
            stage_group['qty'] += qty or 0.0
            stage_group['amount'] += amount or 0.0
            part = stage_group['items'].setdefault(key, {'qty': 0.0, 'amount': 0.0})
            part['qty'] += qty or 0.0
            part['amount'] += amount or 0.0
        # Acumulado de contratas y personal propio: avances validados por
        # actividad y unidad (las horas del personal propio, por línea).
        executed = {}
        for line in Line.search(line_domain + [('resource_type', 'in', DRIVER_TYPES)]):
            key = (line.resource_type, 'construction.labor.activity', line.activity_id.id,
                   line.product_uom_id.id)
            executed[key] = executed.get(key, 0.0) + line.qty_executed
        for key, qty in executed.items():
            if key in resources:
                resources[key]['executed'] = round(qty, 2)
        # Ejecutado y saldo en soles (paquete 1.15, M115-03): avances validados
        # por recurso y por etapa, con el valor guardado en el avance.
        executed_amounts = self._selection_executed_amounts(line_domain)
        for key, item in resources.items():
            if item['resource_type'] in DRIVER_TYPES:
                item['amount_executed'] = sum(
                    value for (rkey, _stage), value in executed_amounts.items() if rkey == key)
            else:
                item['amount_executed'] = False
        rows = []
        for item in sorted(resources.values(), key=lambda r: (-r['amount'], r['name'])):
            partners = sorted(item.pop('partners'))
            if item.pop('unassigned'):
                partners.append(self.env._('sin asignar'))
            item.update(qty=round(item['qty'], 2), amount=round(item['amount'], 2),
                        partners=', '.join(partners))
            self._selection_balance(item)
            rows.append(item)

        def row_of(key, values=None, stage=None):
            row = dict(resources[key])
            if values:
                row.update(qty=round(values['qty'], 2), amount=round(values['amount'], 2))
                if row['amount_executed'] is not False:
                    row['amount_executed'] = executed_amounts.get((key, stage), 0.0)
                self._selection_balance(row)
            return row

        result_groups = []
        for group in sorted(groups.values(), key=lambda g: g['sequence']):
            stages = []
            for stage_group in sorted(group['stages'].values(),
                                      key=lambda g: stage_order.get(g['stage'], 9999)):
                items = [row_of(key, values, stage_group['stage'])
                         for key, values in stage_group['items'].items()]
                stages.append({
                    'stage': stage_group['stage'], 'label': stage_group['label'],
                    'qty': round(stage_group['qty'], 2), 'amount': round(stage_group['amount'], 2),
                    'resources': sorted(items, key=lambda r: (-r['amount'], r['name'])),
                })
            items = [row_of(key) for key in group['keys']]
            result_groups.append({
                'type_id': group['type_id'], 'name': group['name'],
                'resource_type': group['resource_type'],
                'qty': round(group['qty'], 2), 'amount': round(group['amount'], 2),
                'resources': sorted(items, key=lambda r: (-r['amount'], r['name'])),
                'stages': stages,
            })
        return {'resources': rows, 'groups': result_groups}

    @api.model
    def _selection_executed_amounts(self, line_domain):
        """{(clave del recurso, etapa): monto ejecutado} de las líneas de
        contrata y personal propio: avances validados, sin retrabajos."""
        Progress = self.env['construction.task.progress']
        domain = list(line_domain) + [('resource_type', 'in', DRIVER_TYPES)]
        result = {}
        for line, amount in Progress._read_group(
                [('state', '=', 'validated'), ('is_rework', '=', False),
                 ('plan_line_id', 'any', domain)],
                ['plan_line_id'], ['amount:sum']):
            key = ((line.resource_type, 'construction.labor.activity', line.activity_id.id,
                    line.product_uom_id.id), line.stage or False)
            result[key] = result.get(key, 0.0) + (amount or 0.0)
        return {key: round(value, 2) for key, value in result.items()}

    @api.model
    def _selection_balance(self, row):
        """Saldo en soles de una fila del panel: plan menos ejecutado (solo
        contratas y personal propio)."""
        executed = row.get('amount_executed')
        row['amount_executed'] = round(executed, 2) if executed is not False else False
        row['amount_balance'] = round(row['amount'] - executed, 2) \
            if executed is not False else False
        return row

    @api.model
    def _plural(self, name):
        """Plural español sencillo de un nombre de nivel (Módulo → Módulos,
        Actividad → Actividades, Mueble → Muebles)."""
        name = (name or '').strip()
        # «Partida (N3)» → «Partidas (N3)» (nombres numerados del 1.16).
        base, sep, suffix = name.partition(' (')
        if sep and suffix.endswith(')'):
            return '%s (%s' % (self._plural(base), suffix)
        if not name or name[-1].lower() == 's':
            return name
        return name + ('s' if name[-1].lower() in 'aeiouáéíóú' else 'es')

    def _tree_show_ml(self):
        """Columna de metros lineales: solo la vertical mobiliario."""
        self.ensure_one()
        return False

    def get_tree_terms(self):
        """Términos de la vertical para el árbol, el cronograma y sus paneles
        (v1.8, M18-01): los nombres de los niveles de la plantilla de la obra
        y qué columnas propias de mobiliario se muestran."""
        if not self:
            return self._tree_without_plan().get_tree_terms()
        self.ensure_one()
        self.check_access('read')
        project = self.project_id
        terms = self.env['construction.level.labels.mixin']._construction_level_terms(
            project.construction_level_template_id)
        space = terms.get('space') or self.env._('Ambiente')
        # Paquete 4 de CREVAL, CR-37: sin nivel de módulo en la plantilla
        # (construcción por partidas), el detalle es el nivel con APU.
        has_modules = bool(terms.get('module')) or not project.construction_level_template_id
        detail = terms.get('module') or (self.env._('Módulo') if has_modules else space)
        levels = [terms[key] for key in sorted(
            (k for k in terms if k.startswith('level_')), key=lambda k: int(k[6:]))]
        return {
            'detail': detail, 'details': self._plural(detail),
            'has_modules': has_modules,
            'space': space, 'spaces': self._plural(space),
            'unit': terms.get('apartment') or (levels[1] if len(levels) > 1 else '')
            or self.env._('Departamento'),
            'empty_hint': self.env._(
                'Marque la obra o un nivel (%s) para ver sus recursos.',
                ', '.join(name.lower() for name in levels)) if levels and not has_modules
            else self.env._('Marque una obra, un piso, un departamento o módulos para ver sus '
                            'recursos.'),
            # Paquete 14, CR-118: el filtro ofrece las etapas de la obra del plan.
            'stage_tree': self.env['construction.stage']._get_tree(project=project),
            'show_ml': self._tree_show_ml(),
            'show_amounts': can_see_amounts(self.env),
            'show_typology': bool(self.env['construction.typology'].search_count(
                [('project_id', '=', project.id)], limit=1)),
            # Paquete 1.27, M127-07: el bloque «Tipo de ambiente» de Filtros,
            # solo si la vertical responde tipos.
            'space_types': self._tree_space_type_options(),
            'space_type_title': self._tree_space_type_title(),
        }

    def _tree_space_type_options(self):
        options = []
        for _task, (key, label) in sorted(self._tree_typed_levels().items(),
                                          key=lambda item: item[1][1]):
            if [key, label] not in options:
                options.append([key, label])
        return options

    def _tree_space_type_title(self):
        noun = self.env['project.task']._construction_space_type_noun()
        return self.env._('Tipo de %s', noun) if noun else self.env._('Tipo')

    def get_tree_partners(self):
        """Contratas y proveedores asignados en el plan (filtro del árbol)."""
        if not self:
            return self._tree_without_plan().get_tree_partners()
        self.ensure_one()
        self.check_access('read')
        partners = self.env['construction.resource.plan.line']._read_group(
            [('plan_id', '=', self._origin.id), ('partner_id', '!=', False)], ['partner_id'])
        return [[partner.id, partner.display_name] for (partner,) in partners]

    @api.model
    def get_schedule_plans(self, plan_id=False):
        """Planes del selector del Cronograma (CREVAL, CR-21), agrupados por
        obra: primero la del plan que se abre. Se abre ``plan_id`` (botón de
        la obra); si no, el último que usó el usuario; si no, el último
        aprobado o en ejecución que él tocó; si no, el primero.

        Las obras sin plan con un cronograma cargado de Project (paquete 23 de
        CREVAL, CR-178) o con un solo cronograma (paquete 30, CR-222) van con
        una opción sin plan: se abren en «Tareas»."""
        plans = self.search([('state', 'not in', ('cancel', 'replaced'))], order='id desc')
        # El plan pedido se abre aunque esté reemplazado o cancelado (su
        # historia); sin él, se abría el último plan del usuario, de otra obra.
        requested = self.browse(plan_id).exists() if plan_id else self.browse()
        if requested:
            requested.check_access('read')
            plans = requested | plans
        current = requested
        if not current:
            current = self.env.user.construction_schedule_plan_id & plans
        if not current:
            current = plans.filtered(lambda p: p.state in ('approved', 'in_progress')
                                     and p.write_uid == self.env.user)[:1]
        current = current or plans[:1]
        states = dict(self._fields['state']._description_selection(self.env))
        by_project = plans.grouped('project_id')
        # Las reglas de acceso dejan solo las obras que el usuario ve.
        loaded = self.env['construction.schedule.load'].search([]).project_id
        for site in self.env['project.project'].search([
                ('id', 'not in', plans.project_id.ids),
                '|', ('id', 'in', loaded.ids), ('construction_single_schedule', '=', True)]):
            by_project[site] = self.browse()
        projects = sorted(by_project, key=lambda p: (p != current.project_id, p.display_name))
        return {
            'plan_id': current.id,
            'groups': [{
                'project': project.display_name,
                'plans': [{
                    'id': plan.id,
                    # M125-05: el selector agrupa por obra; aquí va el nombre corto.
                    'display_name': plan._construction_short_name(),
                    'project_id': [project.id, project.display_name],
                    'state': plan.state,
                    'label': '%s · %s' % (plan._construction_short_name(), states[plan.state]),
                    # Paquete 1.29, M129-06: el selector cerrado dice la obra.
                    'title': '%s · %s · %s' % (
                        project.display_name, plan._construction_short_name(),
                        states[plan.state]),
                } for plan in by_project[project]] or [{
                    'id': False,
                    'display_name': self.env._('Sin plan de recursos'),
                    'project_id': [project.id, project.display_name],
                    'state': False,
                    'label': self.env._('Sin plan de recursos'),
                    'title': '%s · %s' % (
                        project.display_name, self.env._('Sin plan de recursos')),
                }],
            } for project in projects],
            'project_label': self._fields['project_id'].get_description(self.env)['string'],
        }

    @api.model
    def remember_schedule_plan(self, plan_id):
        """Guarda el plan que el usuario abrió en el Cronograma (CR-21)."""
        plan = self.browse(plan_id).exists()
        if not plan:
            return False
        plan.check_access('read')
        if self.env.user.construction_schedule_plan_id != plan:
            # Preferencia del propio usuario: cada uno la guarda aunque no
            # tenga permiso de escribir en su ficha de usuario.
            self.env.user.sudo().construction_schedule_plan_id = plan
        return True

    @api.model
    def get_tree_actions(self):
        """Botones de la barra de selección: los asistentes instalados que el
        usuario puede abrir, con el nombre de su acción y su grupo."""
        actions = []
        user_groups = self.env.user.all_group_ids
        group_labels = dict(self.get_tree_action_groups())
        for xmlid, icon, group in TREE_ACTIONS:
            # sudo: los grupos de la acción solo los lee el administrador; se
            # miran para mostrar el botón a quien puede abrirla.
            action_sudo = self.env.ref(xmlid, raise_if_not_found=False)
            action_sudo = action_sudo.sudo() if action_sudo else action_sudo
            feature = TREE_ACTION_FEATURES.get(xmlid)
            if feature and not self.env.user.has_group(feature):
                continue
            if not self._construction_tree_action_allowed(xmlid):
                continue
            if action_sudo and (not action_sudo.group_ids
                                or action_sudo.group_ids & user_groups):
                actions.append({
                    'xmlid': xmlid, 'name': action_sudo.with_context(lang=self.env.lang).name,
                    'icon': icon, 'group': group, 'group_label': group_labels[group],
                })
        return actions

    @api.model
    def _construction_tree_action_allowed(self, xmlid):
        """Gancho: un puente esconde su acción a quien no puede usarla."""
        return True

    @api.model
    def get_tree_action_groups(self):
        """Grupos de la barra en su orden: [(clave, etiqueta)]."""
        labels = {'consult': self.env._('Consultar'), 'program': self.env._('Programar'),
                  'execute': self.env._('Ejecutar')}
        return [(key, labels[key]) for key in TREE_ACTION_GROUPS]
