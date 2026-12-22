# -*- coding: utf-8 -*-
"""Regla única de «completo» (paquete 24 de CREVAL, CR-184 y CR-185).

Cada partida se mide en cinco partes: Alcance, Tiempo, Costo, Materiales y
Mano de obra. ``_construction_content_evaluate`` recibe las partidas ya
leídas, de un plan o de la hoja, y es el único lugar que decide qué falta: lo
usan las tarjetas, «Validar», el envío y la solicitud de aprobación.

Este dato no decide si la obra opera: eso sigue en
``construction_planning_parts``. Rige en las obras cuya plantilla de niveles
tiene «Mide la planificación por su contenido»."""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_date

from .common import EXECUTION_MODES
from .construction_planning_parts import PART_CODES, PARTS
from .construction_resource_plan import DRAFT_STATES, OPEN_STATES

OK, PENDING, MISSING, NA = 'ok', 'pending', 'missing', 'na'
CONTRACT_MODES = ('labor_contract', 'full_contract')
QTY_TOLERANCE = 0.005
PLANNER_GROUP = 'al_construction_planner.group_planner_plan_planner'


class ConstructionLevelTemplate(models.Model):
    _inherit = 'construction.level.template'

    planning_by_content = fields.Boolean(
        string='Mide la planificación por su contenido',
        help='Las tarjetas de la obra dicen qué dato falta en cada partida y el plan no se envía '
             'incompleto. Apagado, las tarjetas dicen si cada parte está aprobada.')


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_send_parts = fields.Char(
        string='Partes que detienen el envío del plan', default='scope,time',
        help='Lo que debe estar completo en todas las partidas para enviar el plan. Lo demás '
             'sale como aviso.')

    def _construction_send_parts(self):
        self.ensure_one()
        return {c for c in (self.construction_send_parts or '').split(',') if c in PART_CODES}


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_send_parts = fields.Char(
        related='company_id.construction_send_parts', readonly=False)


class ProjectTask(models.Model):
    _inherit = 'project.task'

    def _construction_content_uom(self):
        """Gancho: la unidad de la partida."""
        self.ensure_one()
        return self.construction_uom_id or self.construction_driver_uom_id


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_by_content(self):
        self.ensure_one()
        return bool(self.is_construction_site
                    and self.construction_level_template_id.planning_by_content)

    # ------------------------------------------------------------------
    # La regla
    # ------------------------------------------------------------------
    @api.model
    def _construction_content_evaluate(self, rows):
        """:param rows: ``[{key, parent, item, name, group, group_name, uom,
            qty, start, end, source, confirmed, cost, mode, partner,
            materials: [(cantidad, precio)], labor, outside}]``. ``parent`` es
            la fila de la que cuelga una subpartida; ``partner``, si toda su
            contrata tiene contratista; ``labor``, si tiene mano de obra propia
            o cuadrilla.
        :return: ``{'partidas': [{..., 'parts': {parte: estado}}], 'issues':
            [{part, state, key, root, item, name, field, text}]}``"""
        by_key = {row['key']: row for row in rows}
        children = {}
        for row in rows:
            if row.get('parent') in by_key:
                children.setdefault(row['parent'], []).append(row)
        states, issues, partidas = {}, [], []

        def root_of(row):
            while row.get('parent') in by_key:
                row = by_key[row['parent']]
            return row

        def measure(row):
            """{parte: (estado, texto, campo)} de una fila."""
            mine = {code: (OK, '', '') for code in PART_CODES}
            kids = children.get(row['key'])
            if kids:
                total = sum(kid.get('qty') or 0.0 for kid in kids)
                if abs(total - (row.get('qty') or 0.0)) > QTY_TOLERANCE:
                    mine['scope'] = (MISSING, self.env._(
                        'Las subpartidas suman %(sum)s de %(qty)s %(uom)s',
                        sum=f'{total:,.2f}', qty=f'{row.get("qty") or 0.0:,.2f}',
                        uom=row.get('uom') or '').strip(), 'sum')
                return mine
            if not row.get('uom'):
                mine['scope'] = (MISSING, self.env._('Falta unidad'), 'uom')
            elif (row.get('qty') or 0.0) <= 0:
                mine['scope'] = (MISSING, self.env._('Falta metrado'), 'qty')
            if not row.get('start') or not row.get('end') \
                    or row.get('source') in (None, False, 'none', 'system'):
                mine['time'] = (MISSING, self.env._('Falta fecha'),
                                'end' if row.get('start') and not row.get('end') else 'start')
            elif not row.get('confirmed'):
                mine['time'] = (PENDING, self.env._('Fechas por confirmar'), 'confirmed')
            if (row.get('cost') or 0.0) <= 0:
                mine['cost'] = (MISSING, self.env._('Falta costo'), 'cost')
            mode, materials = row.get('mode'), row.get('materials') or []
            if mode == 'full_contract' or not materials:
                mine['materials'] = (NA, '', '')
            else:
                wrong = sum(1 for qty, price in materials if qty <= 0 or price <= 0)
                if wrong:
                    mine['materials'] = (MISSING, self.env._(
                        'Falta cantidad o precio en %s material(es)', wrong), 'materials')
            if not mode:
                mine['labor'] = (MISSING, self.env._('Falta modalidad'), 'mode')
            elif mode in CONTRACT_MODES:
                if not row.get('partner'):
                    mine['labor'] = (MISSING, self.env._('Falta contratista'), 'partner')
            elif not row.get('labor'):
                mine['labor'] = (MISSING, self.env._('Falta mano de obra o cuadrilla'), 'labor')
            return mine

        for row in rows:
            mine = measure(row)
            states[row['key']] = {code: value[0] for code, value in mine.items()}
            root = root_of(row)
            for code, (state, text, field) in mine.items():
                if state in (MISSING, PENDING):
                    issues.append({
                        'part': code, 'state': state, 'key': row['key'], 'root': root['key'],
                        'item': row.get('item') or '', 'name': row.get('name') or '',
                        'group': root.get('group'), 'text': text,
                        'field': 'qty' if field == 'sum' else field,
                        'kind': 'dates' if field in ('start', 'end') else field,
                        'mode': row.get('mode') or False,
                        'start': row.get('start') or False, 'end': row.get('end') or False})

        def resolve(row):
            """La partida con subpartidas vale lo que la peor de ellas."""
            own, kids = states[row['key']], children.get(row['key'])
            if not kids:
                return own
            result, inner = {}, [resolve(kid) for kid in kids]
            for code in PART_CODES:
                found = {state[code] for state in inner}
                if own[code] == MISSING or MISSING in found:
                    result[code] = MISSING
                elif PENDING in found:
                    result[code] = PENDING
                else:
                    result[code] = NA if found == {NA} else OK
            return result

        for row in rows:
            if row.get('parent') not in by_key:
                partidas.append({
                    'key': row['key'], 'item': row.get('item') or '',
                    'name': row.get('name') or '', 'group': row.get('group'),
                    'group_name': row.get('group_name') or '',
                    'outside': bool(row.get('outside')), 'parts': resolve(row)})
        order = {code: index for index, code in enumerate(PART_CODES)}
        issues.sort(key=lambda issue: (order[issue['part']], issue['state'] != MISSING))
        return {'partidas': partidas, 'issues': issues}

    def _construction_content_cards(self, content):
        """Las cinco tarjetas: estado, texto y cuentas por partida."""
        labels = self._construction_part_labels()
        cards = []
        for code, _name, icon in PARTS:
            found = [partida['parts'][code] for partida in content['partidas']]
            missing, pending, na = (found.count(state) for state in (MISSING, PENDING, NA))
            total = len(found) - na
            done = total - missing - pending
            if missing or not found:
                state = MISSING
                text = self.env._('Falta 1') if missing == 1 else self.env._('Faltan %s', missing)
                if not found:
                    text = self.env._('Sin partidas')
            elif pending:
                state, text = PENDING, self.env._('%s por confirmar', pending)
            else:
                state = OK if total else NA
                text = self.env._('Completo') if total else self.env._('No aplica')
            cards.append({
                'code': code, 'name': labels[code], 'icon': icon, 'state': state, 'text': text,
                'done': done, 'missing': missing, 'pending': pending, 'na': na, 'total': total})
        return cards

    def _construction_content_split(self, content):
        """(lo que detiene el envío, los avisos) según la compañía. Una fecha
        por confirmar nunca detiene."""
        self.ensure_one()
        stop = (self.company_id or self.env.company)._construction_send_parts()
        blocking = [issue for issue in content['issues']
                    if issue['state'] == MISSING and issue['part'] in stop]
        return blocking, [issue for issue in content['issues'] if issue not in blocking]

    def _construction_content_groups(self, issues):
        """Los avisos juntos: ``[{part, name, text, rows}]``, «3 partidas sin
        contratista». Cuenta partidas, como las tarjetas."""
        labels = self._construction_part_labels()
        texts = {
            'uom': self.env._('sin unidad'), 'qty': self.env._('sin metrado'),
            'sum': self.env._('con subpartidas que no suman su metrado'),
            'dates': self.env._('sin fechas'), 'confirmed': self.env._('con fechas por confirmar'),
            'cost': self.env._('sin costo'),
            'materials': self.env._('con materiales sin cantidad o precio'),
            'mode': self.env._('sin modalidad'), 'partner': self.env._('sin contratista'),
            'labor': self.env._('sin mano de obra ni cuadrilla')}
        groups = {}
        for issue in issues:
            groups.setdefault((issue['part'], issue['kind']), []).append(issue)
        result = []
        for (part, kind), rows in groups.items():
            count = len({row['root'] for row in rows})
            result.append({
                'part': part, 'name': labels[part], 'rows': rows,
                'text': self.env._('1 partida %s', texts[kind]) if count == 1
                else self.env._('%(count)s partidas %(what)s', count=count, what=texts[kind])})
        return result

    def _construction_content_crew(self, task_ids):
        """Gancho: las partidas que tienen cuadrilla asignada."""
        return set()

    # ------------------------------------------------------------------
    # Las filas, desde el plan
    # ------------------------------------------------------------------
    def _construction_content_plan(self):
        """El plan en preparación o por aprobar; si no hay, el vigente."""
        self.ensure_one()
        Plan = self.env['construction.resource.plan']
        for states in (DRAFT_STATES, OPEN_STATES):
            plan = Plan.search([('project_id', '=', self.id), ('state', 'in', states)],
                               order='id desc', limit=1)
            if plan:
                return plan
        return Plan

    def _construction_content_tasks(self):
        """Las partidas y todo lo que cuelga de ellas, en el orden del árbol."""
        self.ensure_one()
        tasks = self.env['project.task'].search([
            ('project_id', '=', self.id), ('construction_level', '!=', False)])
        spaces = set(tasks.filtered(lambda t: t.construction_level == 'space').ids)
        return tasks.filtered(lambda t: spaces & set(
            self._construction_path_ids(t.construction_path))).sorted(
                lambda t: (t.construction_item or '', t.construction_path or '', t.id))

    def _construction_content_resources(self, tasks, plan):
        """{tarea: [{type, qty, price, amount, partner, free}]} de las líneas
        del plan o, sin plan, de la receta de cada partida."""
        result = {}
        if plan:
            for line in self.env['construction.resource.plan.line'].search_fetch(
                    [('plan_id', '=', plan.id), ('task_id', 'in', tasks.ids),
                     ('line_state', '!=', 'cancel')],
                    ['task_id', 'resource_type', 'qty_planned', 'price_unit_planned',
                     'amount_planned', 'partner_id', 'is_client_supply']):
                result.setdefault(line.task_id.id, []).append({
                    'type': line.resource_type, 'qty': line.qty_planned,
                    'price': line.price_unit_planned, 'amount': line.amount_planned,
                    'partner': bool(line.partner_id), 'free': line.is_client_supply})
            return result
        for task in tasks:
            recipe = task.construction_execution_template_id
            result[task.id] = [{
                'type': line.resource_type, 'qty': line.qty, 'price': line.price_unit,
                'amount': line.amount_unit * (task.construction_qty or 0.0),
                'partner': False, 'free': False} for line in recipe.line_ids]
        return result

    def _construction_content_rows(self, plan):
        """Gancho: las filas que mide la regla. Los puentes completan lo que el
        núcleo no conoce (la venta, la cuadrilla)."""
        self.ensure_one()
        tasks = self._construction_content_tasks()
        resources = self._construction_content_resources(tasks, plan)
        start_field, end_field = self.env['construction.space.stage']._task_date_fields()
        company = self.company_id or self.env.company
        ids, rows = set(tasks.ids), []
        crewed = self._construction_content_crew(tasks.ids)
        day = lambda task, name: company._construction_site_date(task[name]) \
            if name and task[name] else False  # noqa: E731
        for task in tasks:
            path = self._construction_path_ids(task.construction_path)
            group = self.env['project.task'].browse(path[:1])
            lines = resources.get(task.id) or []
            contract = [line for line in lines if line['type'] == 'contract']
            mode = task.construction_execution_mode \
                or task.construction_execution_template_id.execution_mode \
                or ('labor_contract' if contract else 'own' if lines else False)
            item = task.construction_item or ''
            name = task.name or ''
            if item and name.startswith(item):
                name = name[len(item):].strip()
            rows.append({
                'key': task.id, 'item': item, 'name': name,
                'parent': task.parent_id.id if task.parent_id.id in ids else False,
                'group': group.id, 'group_name': group.name or '',
                'uom': task._construction_content_uom().name or '', 'qty': task.construction_qty,
                'start': day(task, start_field), 'end': day(task, end_field),
                'source': task.construction_date_source or 'none',
                'confirmed': task.construction_dates_confirmed,
                'cost': sum(line['amount'] for line in lines)
                or (task.construction_unit_cost or 0.0) * (task.construction_qty or 0.0),
                'mode': mode,
                'partner': bool(contract) and all(line['partner'] for line in contract),
                'materials': [(line['qty'], 1.0 if line['free'] else line['price'])
                              for line in lines if line['type'] == 'material'],
                'labor': task.id in crewed or any(line['type'] == 'labor' for line in lines),
                'outside': False})
        return rows

    def _construction_content(self, plan=None):
        self.ensure_one()
        plan = self._construction_content_plan() if plan is None else plan
        return self._construction_content_evaluate(self._construction_content_rows(plan))

    # ------------------------------------------------------------------
    # Pantalla
    # ------------------------------------------------------------------
    def _construction_content_sheet_changed(self):
        """Gancho: ¿tiene la hoja de planificación cambios sin enviar?"""
        self.ensure_one()
        return False

    def _construction_content_can_edit(self):
        self.ensure_one()
        return self.env.user.has_group(PLANNER_GROUP) and self.has_access('read')

    def _construction_content_data(self, plan=None):
        """Lo que pintan las tarjetas de la obra y del plan."""
        self.ensure_one()
        plan = self._construction_content_plan() if plan is None else plan
        content = self._construction_content(plan)
        state = {'draft': 'draft', 'to_approve': 'to_approve'}.get(plan.state) \
            or ('approved' if plan.state in OPEN_STATES else plan.state or 'none')
        labels = {
            'none': self.env._('Sin plan'), 'draft': self.env._('Plan en preparación'),
            'to_approve': self.env._('Plan por aprobar'), 'approved': self.env._('Plan aprobado')}
        modes = dict(EXECUTION_MODES)
        groups = {}
        for partida in content['partidas']:
            groups.setdefault(partida['group'], partida['group_name'])
        return {
            'plan_state': state,
            'plan_label': labels.get(state) or dict(
                plan._fields['state']._description_selection(self.env)).get(plan.state, ''),
            'cards': self._construction_content_cards(content),
            'partidas': content['partidas'],
            'issues': [dict(
                issue, mode_label=self.env._(modes[issue['mode']])
                if issue['mode'] in modes else '', start=format_date(self.env, issue['start'], date_format='dd/MM/yyyy')
                if issue['start'] else '',
                end=format_date(self.env, issue['end'], date_format='dd/MM/yyyy')
                if issue['end'] else '') for issue in content['issues']],
            'groups': [{'id': key, 'name': name} for key, name in groups.items()],
            'sheet_changed': self._construction_content_sheet_changed(),
            'can_edit': self._construction_content_can_edit(),
            'can_confirm': self._construction_content_can_edit()
            and state in ('none', 'draft'),
        }

    def get_construction_planning_matrix(self):
        data = super().get_construction_planning_matrix()
        data['content'] = self._construction_content_data() \
            if self._construction_by_content() else False
        return data

    def action_construction_content_open(self, task_id, part, field=False):
        """«Ir a la celda». Gancho: el puente de hojas abre la hoja en la
        celda; sin él, las líneas del plan de la partida."""
        self.ensure_one()
        self._construction_check_content_edit()
        task = self.env['project.task'].browse(task_id).exists()
        return {
            'type': 'ir.actions.act_window', 'name': task.display_name,
            'res_model': 'construction.resource.plan.line', 'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('plan_id', '=', self._construction_content_plan().id),
                       ('task_id', '=', task.id)]}

    def _construction_check_content_edit(self):
        for project in self:
            if not project._construction_content_can_edit():
                raise AccessError(self.env._('La hoja la cambia quien planifica la obra.'))

    def action_construction_confirm_dates(self, group_id=False):
        """«Confirmar las n fechas»: las de presupuestos quedan confirmadas."""
        self.ensure_one()
        self._construction_check_content_edit()
        plan = self._construction_content_plan()
        if plan and plan.state != 'draft':
            raise UserError(self.env._('El plan ya no está en preparación.'))
        content = self._construction_content(plan)
        keys = [issue['key'] for issue in content['issues']
                if issue['part'] == 'time' and issue['state'] == PENDING
                and (not group_id or issue['group'] == group_id)]
        tasks = self.env['project.task'].browse(keys)
        if not tasks:
            return 0
        # sudo: quien planifica puede no tener escritura en las tareas de la
        # obra; solo se marca lo que acaba de confirmar.
        self._construction_confirm_dates(tasks.sudo())
        self.sudo().message_post(
            body=self.env._('Fechas de presupuestos confirmadas en %(count)s partida(s): '
                            '%(items)s.', count=len(tasks),
                            items=', '.join(task.construction_item or task.name
                                            for task in tasks)),
            author_id=self.env.user.partner_id.id)
        return len(tasks)

    def _construction_confirm_dates(self, tasks):
        """Gancho: el puente de hojas marca además la casilla de la hoja."""
        tasks._construction_mark_dates('budget', confirmed=True)

    # ------------------------------------------------------------------
    # La tira del Inicio y del árbol, con los mismos tres estados
    # ------------------------------------------------------------------
    def _construction_planning_compute(self):
        data = super()._construction_planning_compute()
        if self._construction_by_content():
            data['content'] = self._construction_content()
        return data

    def _construction_planning_strip(self, data=None, element_ids=None):
        data = data or self._construction_planning_compute()
        strip = super()._construction_planning_strip(data, element_ids)
        content = data.get('content')
        if not content:
            return strip
        if element_ids is not None:
            wanted = set(element_ids)
            content = {'partidas': [p for p in content['partidas'] if p['key'] in wanted]}
        for part, card in zip(strip, self._construction_content_cards(content)):
            # Lo exigido para operar va en su propia etiqueta.
            part.update(content=card['state'], text=card['text'], missing=False)
        return strip


class ConstructionResourcePlan(models.Model):
    _inherit = 'construction.resource.plan'

    construction_by_content = fields.Boolean(compute='_compute_construction_by_content')

    @api.depends('project_id.construction_level_template_id.planning_by_content')
    def _compute_construction_by_content(self):
        for plan in self:
            plan.construction_by_content = bool(
                plan.project_id and plan.project_id._construction_by_content())

    def get_construction_plan_content(self):
        """Las tarjetas del plan, lo que está fuera de la venta y los tramos
        de su aprobación."""
        self.ensure_one()
        self.check_access('read')
        if not self.construction_by_content:
            return False
        data = self.project_id._construction_content_data(self)
        data.update(outside=self._construction_content_outside(),
                    steps=self._construction_content_steps())
        return data

    def _construction_content_outside(self):
        """Gancho: partidas fuera de la venta con su costo."""
        self.ensure_one()
        return False

    def _construction_content_steps(self):
        """Los tramos de la aprobación: ``[{name, user, state, label}]``. El
        puente de Aprobaciones da los de su solicitud."""
        self.ensure_one()
        # sudo: quien ve el plan puede no leer las revisiones de otros.
        reviews_sudo = self.sudo().review_ids.sorted(lambda r: (-r.sequence, r.id))
        labels = {'approved': self.env._('Aprobado'), 'rejected': self.env._('Rechazado'),
                  'pending': self.env._('Por revisar'), 'waiting': self.env._('En espera')}
        return [{
            'name': '%s, %s' % (index, review.name or ''),
            'user': (review.done_by or review.reviewer_ids[:1]).name or '',
            'state': review.status, 'label': labels.get(review.status, '')}
            for index, review in enumerate(reviews_sudo, start=1)]

    def _get_approval_issues(self):
        issues = super()._get_approval_issues()
        project = self.project_id
        if not self.line_ids or not project._construction_by_content():
            return issues
        blocking, _warnings = project._construction_content_split(
            project._construction_content(self))
        labels = project._construction_part_labels()
        for code in PART_CODES:
            rows = [issue for issue in blocking if issue['part'] == code]
            if rows:
                shown = ['- %s: %s' % (' '.join(filter(None, [row['item'], row['name']])),
                                       row['text']) for row in rows[:10]]
                if len(rows) > 10:
                    shown.append(self.env._('… y %s más', len(rows) - 10))
                issues.append('%s: %s\n%s' % (labels[code], len(rows), '\n'.join(shown)))
        return issues
