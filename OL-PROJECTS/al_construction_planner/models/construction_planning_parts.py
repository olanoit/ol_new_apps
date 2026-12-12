# -*- coding: utf-8 -*-
"""Estado de la planificación de la obra y partes exigidas para operar
(paquete 1.30, M130-01 y M130-02).

Cinco partes fijas (Alcance, Tiempo, Costo, Materiales y Mano de obra) con
tres estados por elemento: sin cargar (0), cargado (1) y aprobado (2). El
elemento es el nivel con función «ambiente» de la plantilla de la obra (el
mueble en mobiliario, la partida en construcción por partidas) y el
agrupador, el primer nivel del árbol (el piso, la especialidad).

El núcleo calcula lo que sabe del plan de recursos y del cronograma; cada
puente y cada vertical completa su parte con
``_construction_planning_element_states`` (la venta confirmada aprueba el
alcance, la lista de materiales de la tipología carga los materiales). El
núcleo no pregunta por la vertical."""
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

from .construction_resource_plan import DRAFT_STATES, OPEN_STATES

# (código, nombre, ícono de Odoo). Orden fijo en la ficha, el Inicio, el
# árbol y los diálogos.
PARTS = [
    ('scope', 'Alcance', 'fa-sitemap'),
    ('time', 'Tiempo', 'fa-calendar'),
    ('cost', 'Costo', 'fa-money'),
    ('materials', 'Materiales', 'fa-cubes'),
    ('labor', 'Mano de obra', 'fa-users'),
]
PART_CODES = [code for code, _name, _icon in PARTS]
#: Lo que el código exigía antes del paquete: plan vigente con costo y
#: producto con lista de materiales. Con este valor nada cambia al instalar.
DEFAULT_REQUIRED_PARTS = 'scope,cost,materials'
NONE, LOADED, APPROVED = 0, 1, 2
STATE_CODES = {NONE: 'none', LOADED: 'loaded', APPROVED: 'approved'}


def parse_parts(value):
    """«scope,cost» → {'scope', 'cost'}; el Alcance siempre se exige."""
    parts = {code for code in (value or '').split(',') if code in PART_CODES}
    return parts | {'scope'}


def format_parts(parts):
    return ','.join(code for code in PART_CODES if code in parts)


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_required_parts = fields.Char(
        string='Partes exigidas para operar', default=DEFAULT_REQUIRED_PARTS,
        help='Lo que una obra debe tener aprobado para comprar, pedir material y fabricar. El '
             'Alcance siempre se exige.')



class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_required_parts = fields.Char(
        related='company_id.construction_required_parts', readonly=False)
    construction_operation_approvers = fields.Char(
        string='Quién autoriza operar con menos', compute='_compute_construction_operation_approvers')

    @api.depends('company_id')
    def _compute_construction_operation_approvers(self):
        Request = self.env['construction.operation.request']
        for settings in self:
            settings.construction_operation_approvers = Request.with_company(
                settings.company_id)._construction_approvers_label() or self.env._('Sin ruta')

    def action_construction_operation_route(self):
        return self.env['construction.operation.request']._construction_route_action()


class ProjectProject(models.Model):
    _inherit = 'project.project'

    construction_waived_parts = fields.Char(
        string='Opera sin', copy=False, readonly=True,
        help='Partes que la empresa exige y con las que esta obra opera sin tenerlas aprobadas, '
             'por una autorización aprobada.')
    construction_waiver_reason = fields.Text(string='Motivo de la autorización', copy=False,
                                             readonly=True)
    construction_waiver_user_id = fields.Many2one(
        'res.users', string='Autorizó', copy=False, readonly=True)
    construction_waiver_date = fields.Datetime(string='Autorizada el', copy=False, readonly=True)
    construction_operation_request_id = fields.Many2one(
        'construction.operation.request', string='Autorización', copy=False, readonly=True)
    construction_operation_request_ids = fields.One2many(
        'construction.operation.request', 'project_id', string='Solicitudes para operar')
    # Paquete 1.30, M130-03.
    construction_without_plan = fields.Boolean(
        string='Fabrica sin plan', compute='_compute_construction_without_plan',
        help='Sin plan vigente y sin exigencia de Costo: el árbol de recursos abre sin plan y '
             'el requerimiento de fabricación se emite desde el alcance.')
    construction_missing_required = fields.Boolean(
        string='Falta una parte exigida', compute='_compute_construction_missing_required',
        search='_search_construction_missing_required')

    # ------------------------------------------------------------------
    # Partes exigidas
    # ------------------------------------------------------------------
    def _construction_company_parts(self):
        self.ensure_one()
        return parse_parts((self.company_id or self.env.company).construction_required_parts)

    def _construction_effective_parts(self):
        """Lo que exige la obra: lo de la empresa menos lo autorizado."""
        self.ensure_one()
        waived = parse_parts(self.construction_waived_parts) - {'scope'} \
            if self.construction_waived_parts else set()
        return self._construction_company_parts() - waived

    def _construction_operates_without_plan(self):
        """Paquete 1.30, M130-03: a la obra no se le exige el Costo
        (autorización aprobada o partes de la empresa): puede fabricar desde
        el alcance lo que no tiene plan."""
        self.ensure_one()
        return bool(self.is_construction_site
                    and 'cost' not in self._construction_effective_parts())

    def _construction_without_plan(self):
        """Paquete 1.30, M130-03: la obra fabrica sin plan de recursos: no
        tiene plan vigente y no se le exige el Costo."""
        self.ensure_one()
        if not self._construction_operates_without_plan():
            return False
        # El plan lo lee el sistema: quien emite puede no ver todos los planes.
        return not self.env['construction.resource.plan'].sudo().search_count(
            [('project_id', '=', self.id), ('state', 'in', OPEN_STATES)], limit=1)

    def _compute_construction_without_plan(self):
        for project in self:
            project.construction_without_plan = bool(
                project.id and project._construction_without_plan())

    def _construction_waiver_label(self):
        """«Opera con autorización»: con qué partes, quién y cuándo."""
        self.ensure_one()
        labels = self._construction_part_labels()
        parts = [labels[code] for code in PART_CODES
                 if code in self._construction_effective_parts()]
        text = self.env._('Con %s', self._construction_join(parts))
        if self.construction_waiver_user_id:
            text = '%s · %s, %s' % (text, self.construction_waiver_user_id.name, format_date(
                self.env, self.construction_waiver_date))
        return text

    def _construction_operation_pending(self):
        self.ensure_one()
        return self.construction_operation_request_ids.filtered(
            lambda r: r.state == 'to_approve')[:1]

    # ------------------------------------------------------------------
    # Estado por elemento
    # ------------------------------------------------------------------
    def _construction_planning_elements(self):
        self.ensure_one()
        return self.env['project.task'].search([
            ('project_id', '=', self.id), ('construction_level', '=', 'space')],
            order='construction_path, id')

    def _construction_planning_plans(self):
        self.ensure_one()
        return self.env['construction.resource.plan'].search([
            ('project_id', '=', self.id), ('state', 'in', OPEN_STATES + DRAFT_STATES)])

    @api.model
    def _construction_path_ids(self, path):
        return [int(part) for part in (path or '').split('/') if part]

    def _construction_planning_index(self, elements):
        """{id de tarea: ids de elementos}: el elemento y cada ancestro
        apuntan a los elementos que tienen debajo."""
        index = {}
        for element in elements:
            for task_id in self._construction_path_ids(element.construction_path):
                index.setdefault(task_id, []).append(element.id)
        return index

    def _construction_cover(self, task_path, task_id, index, element_ids):
        """Elementos que cubre algo colgado de ``task_id``: los de debajo (o
        él mismo) y el elemento del que cuelga."""
        covered = set(index.get(task_id, ()))
        covered.update(i for i in self._construction_path_ids(task_path) if i in element_ids)
        return covered

    def _construction_planning_element_states(self, elements, plans):
        """Gancho (M130-01): ``{parte: {id de elemento: 0, 1 o 2}}``. El
        núcleo aporta el plan de recursos y el cronograma; los puentes y las
        verticales suben estados con ``_construction_raise_state``."""
        self.ensure_one()
        states = {code: dict.fromkeys(elements.ids, NONE) for code in PART_CODES}
        element_ids = set(elements.ids)
        index = self._construction_planning_index(elements)
        has_open = bool(plans.filtered(lambda p: p.state in OPEN_STATES))
        # Alcance: el elemento existe; aprobado con plan vigente o con una
        # autorización para operar aprobada.
        scope = APPROVED if has_open or self.construction_waiver_date else LOADED
        states['scope'] = dict.fromkeys(elements.ids, scope)
        if plans:
            rank = {plan.id: APPROVED if plan.state in OPEN_STATES else LOADED for plan in plans}
            lines = self.env['construction.resource.plan.line'].search_read(
                [('plan_id', 'in', plans.ids), ('task_id', '!=', False)],
                ['plan_id', 'task_id', 'resource_type', 'amount_planned', 'price_unit_planned'])
            paths = {task.id: task.construction_path for task in self.env['project.task'].browse(
                {line['task_id'][0] for line in lines})}
            for line in lines:
                level = rank[line['plan_id'][0]]
                task_id = line['task_id'][0]
                covered = self._construction_cover(paths.get(task_id), task_id, index, element_ids)
                if not covered:
                    continue
                parts = []
                if line['amount_planned'] or line['price_unit_planned']:
                    parts.append('cost')
                # El plan aprobado decidió los materiales del elemento que
                # cubre (también ninguno: una partida solo de mano de obra).
                if line['resource_type'] == 'material' or level == APPROVED:
                    parts.append('materials')
                if line['resource_type'] in ('contract', 'labor'):
                    parts.append('labor')
                for part in parts:
                    self._construction_raise_state(states, part, covered, level)
        if has_open:
            # El plan vigente pasó «Aplicar costo» y la aprobación: es lo que
            # el código exigía antes del paquete para comprar y fabricar.
            states['cost'] = dict.fromkeys(elements.ids, APPROVED)
        stages = self.env['construction.space.stage'].search_read(
            [('project_id', '=', self.id), ('date_start', '!=', False), ('date_end', '!=', False)],
            ['space_task_id'])
        timed = {stage['space_task_id'][0] for stage in stages if stage['space_task_id']}
        covered = set()
        for task_id in timed:
            covered.update(index.get(task_id, ()))
        self._construction_raise_state(states, 'time', covered, APPROVED if has_open else LOADED)
        return states

    @api.model
    def _construction_raise_state(self, states, part, element_ids, level):
        target = states[part]
        for element_id in element_ids:
            if element_id in target and target[element_id] < level:
                target[element_id] = level

    def _construction_planning_compute(self):
        """Todo lo que leen la matriz, la tira y el control."""
        self.ensure_one()
        elements = self._construction_planning_elements()
        states = self._construction_planning_element_states(
            elements, self._construction_planning_plans())
        return {'elements': elements, 'states': states}

    # ------------------------------------------------------------------
    # Resúmenes
    # ------------------------------------------------------------------
    @api.model
    def _construction_part_summary(self, ranks):
        """Estado de un conjunto de elementos con su cuenta."""
        count = sum(1 for rank in ranks if rank >= LOADED)
        if ranks and all(rank == APPROVED for rank in ranks):
            state = APPROVED
        elif count:
            state = LOADED
        else:
            state = NONE
        return {'state': STATE_CODES[state], 'count': count, 'total': len(ranks)}

    def _construction_element_ok(self, states, element_id, required):
        """El elemento opera: cada parte exigida aprobada (el Alcance basta con
        que el elemento exista)."""
        return all(states[part][element_id] == APPROVED for part in required if part != 'scope')

    def _construction_part_labels(self):
        return {code: self.env._(name) for code, name, _icon in PARTS}

    @api.model
    def _construction_join(self, names):
        names = list(names)
        if len(names) <= 1:
            return ''.join(names)
        return self.env._('%(first)s y %(last)s', first=', '.join(names[:-1]), last=names[-1])

    def _construction_level_plural(self, tasks, fallback):
        """Plural del nombre de nivel de la plantilla («Mueble instalado» →
        «muebles instalados»). Si la tarea no tiene su línea de plantilla, la
        de la obra con la misma función."""
        task = tasks[:1]
        name = task.construction_level_line_id.name and task.construction_level_label
        if not name and task and len(self) == 1:
            line = self.construction_level_template_id.line_ids.filtered(
                lambda l: l.role == ('space' if task.construction_level == 'space' else
                                     task.construction_level_line_id.role or 'group'))[:1]
            name = line.name
        name = (name or task.construction_level_label or fallback or '').strip()
        plural = self.env['construction.resource.plan']._plural
        return ' '.join(plural(word) if word.isalpha() else word
                        for word in name.split(' ')).lower()

    def _construction_planning_summary(self, data=None):
        """Partes de toda la obra, veredicto y causa. ``data``: el cálculo ya
        hecho."""
        self.ensure_one()
        data = data or self._construction_planning_compute()
        elements, states = data['elements'], data['states']
        required = self._construction_effective_parts()
        company = self._construction_company_parts()
        labels = self._construction_part_labels()
        ok = {element_id for element_id in elements.ids
              if self._construction_element_ok(states, element_id, required)}
        missing = [code for code in PART_CODES if code in required and code != 'scope'
                   and any(states[code][i] != APPROVED for i in elements.ids)]
        if not elements:
            missing = ['scope'] + missing
        parts = []
        for code, _name, icon in PARTS:
            summary = self._construction_part_summary([states[code][i] for i in elements.ids])
            parts.append(dict(summary, code=code, name=labels[code], icon=icon,
                              required=code in required, company_required=code in company,
                              missing=code in missing))
        return {'parts': parts, 'ok': ok, 'missing': missing, 'required': required}

    def _construction_verdict(self, summary, groups_ok=None, groups_total=None):
        """{code, label, cause, tone}: opera, opera en n de N, opera con
        autorización, autorización en curso o no opera."""
        self.ensure_one()
        labels = self._construction_part_labels()
        missing = summary['missing']
        cause = self.env._('Faltan %s', self._construction_join(labels[c] for c in missing)) \
            if len(missing) > 1 else self.env._('Falta %s', labels[missing[0]]) if missing else ''
        if not missing:
            if self.construction_waiver_date:
                kept = [labels[c] for c in PART_CODES if c in summary['required']]
                with_parts = self.env._('Solo con %s', kept[0]) if len(kept) == 1 \
                    else self.env._('Con %s', self._construction_join(kept))
                who = self.construction_waiver_user_id.name or ''
                when = format_date(self.env, self.construction_waiver_date, date_format='dd/MM/yyyy')
                return {'code': 'authorized', 'label': self.env._('Opera con autorización'),
                        'short': self.env._('Autorizada'), 'tone': 'teal',
                        'cause': ' · '.join(filter(None, [with_parts, ', '.join(
                            filter(None, [who, when]))]))}
            return {'code': 'ok', 'label': self.env._('Opera'), 'short': self.env._('Opera'),
                    'tone': 'green', 'cause': ''}
        if self._construction_operation_pending():
            return {'code': 'pending', 'label': self.env._('Autorización en curso'),
                    'short': self.env._('En curso'), 'tone': 'amber', 'cause': cause}
        if groups_ok:
            return {'code': 'partial', 'label': self.env._(
                'Opera en %(count)s de %(total)s %(groups)s', count=groups_ok,
                total=groups_total, groups=summary.get('groups_label', '')),
                'short': self.env._('Parcial'), 'tone': 'amber', 'cause': cause}
        return {'code': 'no', 'label': self.env._('No opera'), 'short': self.env._('No opera'),
                'tone': 'red', 'cause': cause}

    # ------------------------------------------------------------------
    # Matriz (ficha de la obra)
    # ------------------------------------------------------------------
    def get_construction_planning_matrix(self):
        """Datos de la matriz de planificación (M130-01)."""
        self.ensure_one()
        self.check_access('read')
        data = self._construction_planning_compute()
        elements, states = data['elements'], data['states']
        summary = self._construction_planning_summary(data)
        Task = self.env['project.task']
        by_group = {}
        for element in elements:
            path = self._construction_path_ids(element.construction_path)
            by_group.setdefault(path[0] if path else element.id, []).append(element.id)
        groups = Task.browse(list(by_group)).exists()
        rows = []
        groups_ok = 0
        authorized = bool(self.construction_waiver_date)
        for group in groups.sorted(lambda t: (t.construction_path or '', t.id)):
            ids = by_group[group.id]
            operates = all(i in summary['ok'] for i in ids)
            groups_ok += operates
            rows.append({
                'task_id': group.id, 'name': group.name,
                'parts': [dict(self._construction_part_summary([states[code][i] for i in ids]),
                               code=code) for code in PART_CODES],
                'operates': ('authorized' if authorized else 'yes') if operates else 'no',
            })
        summary['groups_label'] = self._construction_level_plural(groups, self.env._('Grupo'))
        verdict = self._construction_verdict(
            summary, groups_ok if 0 < groups_ok < len(rows) else 0, len(rows))
        can_manage = self.env.user.has_group('al_construction_planner.group_planner_plan_planner')
        pending = self._construction_operation_pending()
        waivable = [p['code'] for p in summary['parts']
                    if p['company_required'] and p['code'] != 'scope' and p['state'] != 'approved']
        return {
            'parts': [{k: v for k, v in part.items()} for part in summary['parts']],
            'rows': rows,
            'verdict': verdict,
            'element_label': self._construction_level_plural(elements, self.env._('Elemento')),
            'rows_label': summary['groups_label'],
            'can_request': bool(can_manage and elements and not pending and waivable
                                and verdict['code'] in ('no', 'partial')),
            'can_restore': bool(can_manage and self.construction_waiver_date),
            'pending': pending.display_name if pending else False,
        }

    def action_construction_planning_open(self, part, group_id=False):
        """Documento de la parte, de toda la obra o de un agrupador."""
        self.ensure_one()
        self.check_access('read')
        group = self.env['project.task'].browse(group_id).exists() if group_id else False
        elements = self._construction_planning_elements()
        if group:
            elements = elements.filtered(lambda t: str(group.id) in (
                t.construction_path or '').split('/'))
        suffix = ' · %s' % group.name if group else ''
        if part == 'scope':
            return {
                'type': 'ir.actions.act_window', 'name': self.env._('Tipologías') + suffix,
                'res_model': 'construction.typology', 'view_mode': 'list,form',
                'views': [(False, 'list'), (False, 'form')],
                'domain': [('project_id', '=', self.id)] + (
                    [('id', 'in', elements.construction_typology_id.ids)] if group else []),
                'context': {'default_project_id': self.id},
            }
        if part == 'time':
            plan = self._construction_current_plan()
            if plan and not group:
                return plan.action_open_schedule()
            return {
                'type': 'ir.actions.act_window', 'name': self.env._('Cronograma') + suffix,
                'res_model': 'construction.space.stage', 'view_mode': 'list',
                'views': [(False, 'list')],
                'domain': [('space_task_id', 'in', elements.ids)],
            }
        if part == 'materials':
            data = self._construction_planning_compute()
            missing = [i for i in elements.ids if data['states']['materials'].get(i) != APPROVED]
            return {
                'type': 'ir.actions.act_window',
                'name': self.env._('Sin materiales aprobados') + suffix,
                'res_model': 'project.task', 'view_mode': 'list,form',
                'views': [(False, 'list'), (False, 'form')],
                'domain': [('id', 'in', missing)],
            }
        # Costo y Mano de obra: los planes de recursos, o sus líneas del
        # agrupador.
        if not group:
            return self.action_view_construction_plans()
        domain = [('project_id', '=', self.id), ('task_id.construction_path', '=like',
                                                 '%s%%' % group.construction_path)]
        if part == 'labor':
            domain.append(('resource_type', 'in', ('contract', 'labor')))
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Líneas del plan') + suffix,
            'res_model': 'construction.resource.plan.line', 'view_mode': 'list',
            'views': [(False, 'list')],
            'domain': domain,
        }

    # ------------------------------------------------------------------
    # Tira (Inicio y árbol)
    # ------------------------------------------------------------------
    def _construction_planning_strip(self, data=None, element_ids=None):
        """Cinco cuadros: [{code, name, icon, state, count, total, missing}]
        de toda la obra o de ``element_ids``."""
        self.ensure_one()
        data = data or self._construction_planning_compute()
        states = data['states']
        ids = data['elements'].ids if element_ids is None else list(element_ids)
        required = self._construction_effective_parts()
        labels = self._construction_part_labels()
        strip = []
        for code, _name, icon in PARTS:
            summary = self._construction_part_summary([states[code][i] for i in ids])
            strip.append(dict(
                summary, code=code, name=labels[code], icon=icon, required=code in required,
                missing=bool(ids) and code in required and code != 'scope'
                and any(states[code][i] != APPROVED for i in ids)))
        return strip

    def _construction_home_planning(self):
        """{obra: {strip, verdict}} para el Inicio."""
        result = {}
        for project in self:
            data = project._construction_planning_compute()
            summary = project._construction_planning_summary(data)
            result[project.id] = {
                'strip': project._construction_planning_strip(data),
                'verdict': project._construction_verdict(summary),
            }
        return result

    # ------------------------------------------------------------------
    # Lista de obras: «Falta una parte exigida»
    # ------------------------------------------------------------------
    def _compute_construction_missing_required(self):
        for project in self:
            project.construction_missing_required = bool(
                project.is_construction_site and project.id
                and project._construction_planning_summary()['missing'])

    def _search_construction_missing_required(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            return NotImplemented
        # sudo: el estado de una obra se calcula con todas sus tareas y planes
        # aunque el usuario no lea algunas; el dominio resultante se combina
        # con sus reglas, así que solo ve las obras que ya podía ver.
        sites_sudo = self.sudo().search([('is_construction_site', '=', True)])
        missing = sites_sudo.filtered(lambda p: p._construction_planning_summary()['missing'])
        wanted = (operator == '=') == value
        return [('id', 'in' if wanted else 'not in', missing.ids)]

    # ------------------------------------------------------------------
    # Control de las operaciones (M130-02)
    # ------------------------------------------------------------------
    def _construction_part_cause(self, part, count, states, element_ids, element_label):
        """Gancho: la causa de una parte que falta, en una línea."""
        self.ensure_one()
        has_open = bool(self._construction_planning_plans().filtered(
            lambda p: p.state in OPEN_STATES))
        if part == 'cost' and not has_open:
            return self.env._('No hay plan de recursos aprobado')
        if part == 'time':
            return self.env._('%(count)s %(elements)s sin etapas con fecha en un plan aprobado',
                              count=count, elements=element_label)
        names = {'cost': self.env._('sin costo en el plan aprobado'),
                 'materials': self.env._('sin materiales en el plan aprobado'),
                 'labor': self.env._('sin contrata ni personal propio en el plan aprobado')}
        return '%s %s %s' % (count, element_label, names[part])

    def _construction_operation_check(self, operation, elements):
        """Función de control (M130-02, punto 9): recibe la operación y los
        elementos pedidos y responde parte por parte.

        ``{'stop': bool, 'missing_count': n, 'parts': [{code, name, icon,
        result ('planned', 'stop' o 'without'), count, cause}]}``: «planned»,
        se opera con lo planificado; «stop», falta y se exige; «without»,
        falta y no se exige (se opera sin ella)."""
        self.ensure_one()
        data = self._construction_planning_compute()
        states = data['states']
        known = set(data['elements'].ids)
        ids = [i for i in elements.ids if i in known]
        required = self._construction_effective_parts()
        labels = self._construction_part_labels()
        label = self._construction_level_plural(elements or data['elements'],
                                                self.env._('Elemento'))
        parts, stop_ids = [], set()
        if len(ids) < len(elements):
            stop_ids.update(set(elements.ids) - known)
            parts.append({'code': 'scope', 'name': labels['scope'], 'icon': PARTS[0][2],
                          'result': 'stop', 'count': len(elements) - len(ids),
                          'cause': self.env._('No están en el alcance de la obra')})
        for code, _name, icon in PARTS[1:]:
            lacking = [i for i in ids if states[code][i] != APPROVED]
            if not lacking:
                result = 'planned'
            elif code in required:
                result = 'stop'
                stop_ids.update(lacking)
            else:
                result = 'without'
            parts.append({
                'code': code, 'name': labels[code], 'icon': icon, 'result': result,
                'count': len(lacking),
                'cause': self._construction_part_cause(code, len(lacking), states, lacking, label)
                if result == 'stop' else '',
            })
        return {'stop': bool(stop_ids), 'missing_count': len(stop_ids), 'parts': parts,
                'element_label': label, 'total': len(elements)}

    def _construction_selection_elements(self, keys=None):
        """Elementos de una selección del árbol: los que hay debajo de cada
        tarea marcada y el elemento del que cuelga una tarea más baja.
        Sin selección o con la obra marcada, todos."""
        self.ensure_one()
        elements = self._construction_planning_elements()
        ids = {int(key) for key in keys or [] if str(key).isdigit()}
        if not ids or any(not str(key).isdigit() for key in keys or []):
            return elements
        selected = self.env['project.task'].browse(list(ids))
        above = set()
        for task in selected:
            above.update(self._construction_path_ids(task.construction_path))
        return elements.filtered(lambda e: e.id in above or ids & set(
            self._construction_path_ids(e.construction_path)))

    def _construction_operation_verbs(self):
        """Gancho: el verbo de cada operación en el título del diálogo."""
        return {'manufacture': self.env._('fabricar'), 'purchase': self.env._('comprar'),
                'request': self.env._('pedir material')}

    def _construction_operation_title(self, operation, keys=None):
        """«Aún no se puede fabricar el Piso 3» (o «en esta obra»)."""
        self.ensure_one()
        verb = self._construction_operation_verbs().get(operation, operation)
        ids = [int(key) for key in keys or [] if str(key).isdigit()]
        tasks = self.env['project.task'].browse(ids).exists()
        if len(tasks) == 1 and len(ids) == len(keys or []):
            return self.env._('Aún no se puede %(verb)s el %(name)s', verb=verb, name=tasks.name)
        return self.env._('Aún no se puede %(verb)s en esta obra', verb=verb)

    def _construction_operation_raise(self, operation, elements):
        """El mismo control en el servidor, al confirmar la operación."""
        self.ensure_one()
        check = self._construction_operation_check(operation, elements)
        if check['stop']:
            causes = [part['name'] + ': ' + part['cause'] for part in check['parts']
                      if part['result'] == 'stop']
            raise UserError('%s\n%s' % (self._construction_operation_title(operation), '\n'.join(causes)))
        return check

    def _construction_operation_blocked_action(self, check, title):
        """Diálogo que detiene la operación (M130-02, punto 11)."""
        self.ensure_one()
        stops = [part for part in check['parts'] if part['result'] == 'stop']
        count_words = {1: self.env._('una parte'), 2: self.env._('dos partes'),
                       3: self.env._('tres partes'), 4: self.env._('cuatro partes')}
        if len(stops) == 1:
            subtitle = self.env._(
                'A los %(count)s %(elements)s elegidos les falta una parte que la empresa exige.',
                count=check['missing_count'], elements=check['element_label'])
        else:
            subtitle = self.env._(
                'A los %(count)s %(elements)s elegidos les faltan %(parts)s que la empresa exige.',
                count=check['missing_count'], elements=check['element_label'],
                parts=count_words.get(len(stops), str(len(stops))))
        can_request = self.env.user.has_group(
            'al_construction_planner.group_planner_plan_planner') \
            and not self._construction_operation_pending() \
            and not any(part['code'] == 'scope' for part in stops)
        return {
            'type': 'ir.actions.client',
            'tag': 'al_construction_planner.operation_blocked',
            'name': title,
            'target': 'new',
            'params': {
                'title': title, 'subtitle': subtitle, 'project_id': self.id,
                'parts': [{'code': p['code'], 'name': p['name'], 'icon': p['icon'],
                           'cause': p['cause']} for p in stops],
                'can_request': can_request,
            },
        }

    # ------------------------------------------------------------------
    # Solicitar y volver
    # ------------------------------------------------------------------
    def action_construction_request_operation(self):
        """«Solicitar operar con lo cargado»: abre el diálogo."""
        self.ensure_one()
        if not self.env.user.has_group('al_construction_planner.group_planner_plan_planner'):
            raise UserError(self.env._('Solo la jefatura de proyectos solicita operar con lo '
                                       'cargado.'))
        if self._construction_operation_pending():
            raise UserError(self.env._('La obra ya tiene una autorización en curso.'))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Operar con lo cargado'),
            'res_model': 'construction.operation.request.wizard',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_project_id': self.id, 'dialog_size': 'medium'},
        }

    def action_construction_restore_parts(self):
        """«Volver a lo que exige la empresa»."""
        self.ensure_one()
        if not self.env.user.has_group('al_construction_planner.group_planner_plan_planner'):
            raise UserError(self.env._('Solo la jefatura de proyectos devuelve la obra a lo que '
                                       'exige la empresa.'))
        if not self.construction_waiver_date:
            return True
        # sudo: la jefatura de proyectos (comprobada arriba) devuelve la obra
        # a lo que exige la empresa aunque no edite la ficha de la obra.
        project_sudo = self.sudo()
        project_sudo.write({'construction_waived_parts': False, 'construction_waiver_reason': False,
                    'construction_waiver_user_id': False, 'construction_waiver_date': False,
                    'construction_operation_request_id': False})
        project_sudo.message_post(body=Markup('<p>%s</p>') % self.env._(
            'Volvió a lo que exige la empresa: la autorización para operar con lo cargado ya no '
            'rige.'))
        return True
