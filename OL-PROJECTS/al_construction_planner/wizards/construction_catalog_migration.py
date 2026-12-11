# -*- coding: utf-8 -*-
"""«Pasar la analítica de los niveles al catálogo» (paquete 10 de CREVAL,
CR-73).

Lleva al catálogo de partidas las obras ya cargadas con una plantilla de
niveles: agrupa las cuentas por obra de cada nivel con «Nivel del catálogo»
por nombre normalizado y unidad (el ítem y la especialidad de la obra no
agrupan), propone el nombre y la especialidad principal de cada grupo y, al
confirmar, en una sola transacción:

1. crea (o reutiliza) la partida o la sub-especialidad del catálogo;
2. pasa cada tarea a su cuenta, con su ítem y su nombre;
3. guarda como alias los nombres de los grupos «Parecido» confirmados;
4. reescribe la distribución analítica y los campos que apuntan a las
   cuentas por obra en todos los modelos, sin tocar importes, números ni
   estados (las claves combinadas solo cambian la cuenta del nivel);
5. recalcula la distribución de las líneas de los planes y el presupuesto
   analítico de los aprobados o en ejecución;
6. archiva las cuentas por obra que quedan sin referencias.

La vista previa en Excel no escribe nada."""
import io
from collections import Counter, defaultdict

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes

from ..models.common import PLAN_FORCE
from ..models.construction_level_analytic import ANALYTIC_MODES, TASK_CODE
from ..models.construction_partida import ITEM_PREFIX, normalize_name, same_unit, similarity

MATCHES = [('catalog', 'Del catálogo'), ('exact', 'Exacto'), ('similar', 'Parecido')]
#: Campos que el paso no reescribe por el recorrido general: la cuenta de la
#: tarea la cambia el paso solo en las tareas que lleva (una tarea fuera del
#: paso conserva su cuenta).
SKIP_FIELDS = {('project.task', 'construction_analytic_account_id')}


def unit_key(uom):
    """Clave de la unidad: «pto» y «und» con el mismo factor son una."""
    if not uom:
        return False
    root = uom
    while root.relative_uom_id:
        root = root.relative_uom_id
    return (root.id, round(uom.factor, 9))


def item_of(name):
    """Ítem al inicio del nombre de la tarea («1.01.01 Andamios»); un número
    suelto que es parte del nombre no es ítem."""
    if not ITEM_PREFIX.match(name or ''):
        return ''
    match = TASK_CODE.match(name or '')
    return match.group(1).rstrip('.') if match else ''


class ConstructionCatalogMigration(models.TransientModel):
    _name = 'construction.catalog.migration'
    _description = 'Pasar la analítica de los niveles al catálogo'
    _check_company_auto = True

    template_id = fields.Many2one('construction.level.template', string='Plantilla',
                                  required=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    step = fields.Selection([('levels', 'Niveles'), ('groups', 'Grupos propuestos'),
                             ('summary', 'Qué se actualiza')], default='levels', required=True)
    threshold = fields.Integer(string='Similitud para «Parecido» (%)',
                               default=lambda self: self.env.company.construction_catalog_similarity
                               or 85)
    level_ids = fields.One2many('construction.catalog.migration.level', 'wizard_id',
                                string='Niveles')
    group_ids = fields.One2many('construction.catalog.migration.group', 'wizard_id',
                                string='Grupos propuestos')
    group_review_ids = fields.One2many('construction.catalog.migration.group', 'wizard_id',
                                       string='Por revisar', domain=[('state', '=', 'review')])
    only_review = fields.Boolean(string='Solo por revisar', default=True)
    review_count = fields.Integer(compute='_compute_review_count')
    summary_html = fields.Html(string='Qué se actualiza', readonly=True, sanitize=False)
    preview_file = fields.Binary(readonly=True)
    preview_name = fields.Char(default='vista_previa_paso_al_catalogo.xlsx')

    @api.depends('group_ids.state')
    def _compute_review_count(self):
        for wizard in self:
            wizard.review_count = len(wizard.group_ids.filtered(lambda g: g.state == 'review'))

    # ------------------------------------------------------------------
    # Apertura y propuesta
    # ------------------------------------------------------------------
    @api.model
    def _check_access_rights_catalog(self):
        if not self.env.user.has_group('al_construction_planner.group_planner_manager'):
            raise UserError(self.env._('El paso al catálogo lo hace el administrador del '
                                       'planificador.'))
        if not self.env['construction.partida']._construction_catalog_active():
            raise UserError(self.env._('Encienda la función «Catálogo de partidas» del perfil.'))

    @api.model
    def _construction_open(self, template):
        self._check_access_rights_catalog()
        wizard = self.create({'template_id': template.id})
        wizard._build_levels()
        wizard._build_groups()
        return wizard._action_reopen()

    def _action_reopen(self):
        return {'type': 'ir.actions.act_window',
                'name': self.env._('Pasar la analítica de los niveles al catálogo · %s',
                                   self.template_id.name),
                'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new',
                'context': {'dialog_size': 'extra-large'}}

    def _projects(self):
        return self.env['project.project'].with_context(active_test=False).search(
            [('construction_level_template_id', '=', self.template_id.id),
             ('company_id', 'in', (self.company_id.id, False))])

    def _level_tasks(self, level):
        """Tareas del nivel con su cuenta por obra (las que el paso lleva)."""
        return self.env['project.task'].with_context(active_test=False).search([
            ('project_id', 'in', self._projects().ids),
            ('construction_level_line_id', '=', level.id),
            ('construction_analytic_account_id', '!=', False),
            ('construction_analytic_own', '=', True)])

    def _build_levels(self):
        self.level_ids.unlink()
        lines = []
        for level in self.template_id.line_ids.filtered('analytic_plan_id').sorted('sequence'):
            lines.append({'level_line_id': level.id, 'current_mode': level.analytic_mode,
                          'new_mode': 'mixed' if level.construction_catalog_role in
                          ('group', 'partida') else level.analytic_mode})
        self.level_ids = [(0, 0, values) for values in lines]

    @api.model
    def _task_specialty(self, task):
        node = task.parent_id
        while node:
            if node.construction_level_line_id.construction_catalog_role == 'specialty':
                return node.construction_analytic_account_id
            node = node.parent_id
        return self.env['account.analytic.account']

    def _build_groups(self):
        """Propone los grupos de cada nivel del catálogo."""
        self.group_ids.unlink()
        Partida = self.env['construction.partida']
        Group = self.env['construction.partida.group']
        threshold = (self.threshold or 85) / 100.0
        for level_row in self.level_ids:
            level = level_row.level_line_id
            role = level.construction_catalog_role
            tasks = self._level_tasks(level)
            members = defaultdict(lambda: self.env['project.task'])
            for task in tasks:
                members[task.construction_analytic_account_id] |= task
            level_row.account_count = len(members)
            level_row.name_count = len({normalize_name(t.name) for t in tasks})
            if role not in ('group', 'partida'):
                continue
            buckets = {}
            for account, account_tasks in members.items():
                task = account_tasks[0]
                name = ITEM_PREFIX.sub('', task.name or '').strip() or task.name
                uom = task.construction_driver_uom_id if role == 'partida' else False
                specialty = self._task_specialty(task)
                partner = task.project_id.partner_id.commercial_partner_id
                member = {
                    'account_id': account.id, 'name': name,
                    'items': ', '.join(sorted({item_of(t.name) for t in account_tasks} - {''})),
                    'project_names': ', '.join(sorted(set(account_tasks.project_id.mapped(
                        'name')))),
                    'partner_id': partner.id or False,
                    'uom_id': uom.id if uom else False,
                    'specialty_account_id': specialty.id or False,
                }
                target, match = (Partida.browse(), 'none')
                if role == 'partida':
                    target, match = Partida._construction_match(name, uom, partner)
                    if match == 'similar':
                        target, match = Partida.browse(), 'none'
                else:
                    target = Group.search([('company_id', '=', self.company_id.id)]).filtered(
                        lambda g: normalize_name(g.name) == normalize_name(name)
                        and (not specialty or g.specialty_account_id == specialty))[:1]
                    match = 'exact' if target else 'none'
                base = Partida.browse()
                if role == 'partida' and target and uom and \
                        not same_unit(target.uom_id, uom):
                    # La partida existe en otra unidad: su variante de esta
                    # unidad o, si falta, una variante nueva de esa base.
                    base = target.base_id or target
                    target = base._construction_variant(uom, create=False)
                if target:
                    key = ('catalog', target.id)
                elif base:
                    key = ('variant', base.id, unit_key(uom))
                else:
                    key = ('name', normalize_name(name), unit_key(uom) if uom else False)
                bucket = buckets.setdefault(key, {
                    'match': 'catalog' if target or base else 'exact', 'members': [],
                    'base_id': base.id if not target else False,
                    'target_id': target.id if role == 'partida' and target else False,
                    'target_group_id': target.id if role == 'group' and target else False})
                bucket['members'].append(member)
            # «Parecido»: une grupos exactos de la misma unidad con nombres
            # cuya similitud llega al umbral; quedan por revisar.
            exact_keys = [k for k in buckets if k[0] == 'name']
            merged = set()
            for index, key in enumerate(exact_keys):
                if key in merged:
                    continue
                for other in exact_keys[index + 1:]:
                    if other in merged or other[2] != key[2]:
                        continue
                    if similarity(key[1], other[1]) >= threshold:
                        buckets[key]['members'] += buckets[other]['members']
                        buckets[key]['match'] = 'similar'
                        merged.add(other)
            for key, bucket in buckets.items():
                if key in merged:
                    continue
                self._create_group(level, role, bucket)
            level_row._compute_counts()

    def _create_group(self, level, role, bucket):
        members = bucket['members']
        names = Counter(m['name'] for m in members)
        specialties = Counter(m['specialty_account_id'] for m in members
                              if m['specialty_account_id'])
        units = Counter(m['uom_id'] for m in members if m['uom_id'])
        target = self.env['construction.partida'].browse(bucket['target_id'])
        base = self.env['construction.partida'].browse(bucket.get('base_id') or [])
        target_group = self.env['construction.partida.group'].browse(bucket['target_group_id'])
        self.env['construction.catalog.migration.group'].create({
            'wizard_id': self.id, 'level_line_id': level.id, 'role': role,
            'name': target.name or base.name or target_group.name
            or names.most_common(1)[0][0],
            'base_target_id': base.id or False,
            'specialty_account_id': target.specialty_account_id.id
            or base.specialty_account_id.id or target_group.specialty_account_id.id
            or (specialties.most_common(1)[0][0] if specialties else False),
            'uom_id': target.uom_id.id or (units.most_common(1)[0][0] if units else False),
            'match': bucket['match'],
            'state': 'review' if bucket['match'] == 'similar' else 'confirmed',
            'target_id': target.id or False, 'target_group_id': target_group.id or False,
            'member_ids': [(0, 0, m) for m in members],
        })

    # ------------------------------------------------------------------
    # Pasos
    # ------------------------------------------------------------------
    def action_next(self):
        self.ensure_one()
        if self.step == 'levels':
            self._build_groups()
            self.step = 'groups'
        elif self.step == 'groups':
            self.summary_html = self._summary_html()
            self.step = 'summary'
        return self._action_reopen()

    def action_back(self):
        self.ensure_one()
        self.step = 'groups' if self.step == 'summary' else 'levels'
        return self._action_reopen()

    def action_toggle_review(self):
        self.only_review = not self.only_review
        return self._action_reopen()

    # ------------------------------------------------------------------
    # Referencias
    # ------------------------------------------------------------------
    def _old_accounts(self):
        return self.group_ids.member_ids.account_id

    @api.model
    def _reference_fields(self):
        """[(modelo, campo, tipo)] de lo que apunta a una cuenta analítica:
        la distribución de ``analytic.mixin`` y los many2one guardados."""
        result = []
        for model_name in self.env.registry:
            Model = self.env[model_name]
            if Model._abstract or Model._transient or not Model._auto:
                continue
            for name, field in Model._fields.items():
                if not field.store or field.related or field.compute and not field.store:
                    continue
                if name == 'analytic_distribution' and field.type == 'json':
                    result.append((model_name, name, 'distribution'))
                elif field.type == 'many2one' and \
                        field.comodel_name == 'account.analytic.account' and \
                        (model_name, name) not in SKIP_FIELDS and \
                        model_name != 'account.analytic.account':
                    result.append((model_name, name, 'many2one'))
        return result

    def _reference_counts(self, accounts):
        counts = {}
        if not accounts:
            return counts
        for model_name, name, kind in self._reference_fields():
            Model = self.env[model_name].sudo().with_context(active_test=False)
            try:
                count = Model.search_count([(name, 'in', accounts.ids)])
            except (ValueError, NotImplementedError):
                continue
            if count:
                label = '%s (%s)' % (Model._description, model_name)
                counts[label] = counts.get(label, 0) + count
        return counts

    def _summary_html(self):
        groups = self.group_ids
        tasks = groups.member_ids.account_id and self.env['project.task'].with_context(
            active_test=False).search_count(
            [('construction_analytic_account_id', 'in', self._old_accounts().ids),
             ('project_id', 'in', self._projects().ids)])
        new_partidas = len(groups.filtered(
            lambda g: g.role == 'partida' and not g.target_id and not g.base_target_id))
        new_groups = len(groups.filtered(lambda g: g.role == 'group' and not g.target_group_id))
        aliases = sum(len(g._alias_names()) for g in groups)
        rows = [(self.env._('Partidas nuevas del catálogo'), new_partidas),
                (self.env._('Sub-especialidades nuevas del catálogo'), new_groups),
                (self.env._('Tareas que pasan a la cuenta del catálogo'), tasks),
                (self.env._('Alias nuevos («Del paso al catálogo»)'), aliases),
                (self.env._('Cuentas por obra que se reemplazan'), len(self._old_accounts()))]
        rows += sorted(self._reference_counts(self._old_accounts()).items())
        body = Markup('').join(Markup('<tr><td>%s</td><td class="text-end">%s</td></tr>') % row
                               for row in rows)
        return Markup('<table class="table table-sm"><thead><tr><th>%s</th>'
                      '<th class="text-end">%s</th></tr></thead><tbody>%s</tbody></table>') % (
            self.env._('Qué cambia'), self.env._('Registros'), body)

    # ------------------------------------------------------------------
    # Vista previa en Excel
    # ------------------------------------------------------------------
    def action_preview_excel(self):
        """Tres hojas y nada escrito: grupos, cuentas por obra y referencias."""
        self.ensure_one()
        from openpyxl import Workbook
        from openpyxl.styles import Font
        workbook = Workbook()
        groups_sheet = workbook.active
        groups_sheet.title = 'Grupos'
        groups_sheet.append(['Nivel', 'Partida del catálogo', 'Especialidad principal', 'Und',
                             'Coincidencia', 'Estado', 'Cuentas', 'Nombres e ítems por obra'])
        for group in self.group_ids:
            groups_sheet.append([
                group.level_line_id.name, group.name, group.specialty_account_id.name or '',
                group.uom_id.name or '', dict(MATCHES).get(group.match),
                dict(group._fields['state'].selection).get(group.state),
                len(group.member_ids),
                ' | '.join('%s [%s] (%s)' % (m.name, m.items, m.project_names)
                           for m in group.member_ids)])
        accounts_sheet = workbook.create_sheet('Cuentas por obra')
        accounts_sheet.append(['Cuenta', 'Nombre', 'Obras', 'Ítems', 'Partida del catálogo'])
        for group in self.group_ids:
            for member in group.member_ids:
                accounts_sheet.append([member.account_id.code or '', member.account_id.name,
                                       member.project_names, member.items,
                                       group.target_id.display_name or group.name])
        refs_sheet = workbook.create_sheet('Referencias')
        refs_sheet.append(['Modelo', 'Registros'])
        for label, count in sorted(self._reference_counts(self._old_accounts()).items()):
            refs_sheet.append([label, count])
        for sheet in workbook.worksheets:
            for cell in sheet[1]:
                cell.font = Font(bold=True)
        stream = io.BytesIO()
        workbook.save(stream)
        self.preview_file = BinaryBytes(stream.getvalue())
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': '/web/content/%s/%s/preview_file/%s?download=true' % (
                    self._name, self.id, self.preview_name)}

    # ------------------------------------------------------------------
    # Pasar al catálogo
    # ------------------------------------------------------------------
    def action_apply(self):
        self.ensure_one()
        self._check_access_rights_catalog()
        review = self.group_ids.filtered(lambda g: g.state == 'review')
        if review:
            raise UserError(self.env._(
                'Quedan grupos por revisar: %s.', ', '.join(review.mapped('name')[:10])))
        missing = self.group_ids.filtered(
            lambda g: not g.target_id and not g.target_group_id and not g.base_target_id
            and not g.specialty_account_id.construction_prefix)
        if missing:
            raise UserError(self.env._(
                'Estas especialidades no tienen prefijo del catálogo: %s.',
                ', '.join(sorted(set(missing.mapped('specialty_account_id.display_name')
                                     or [self.env._('(sin especialidad)')])))))
        # Modo nuevo de cada nivel.
        for row in self.level_ids:
            if row.new_mode != row.level_line_id.analytic_mode:
                row.level_line_id.analytic_mode = row.new_mode
        mapping, counts = {}, Counter()
        # Primero las sub-especialidades: las partidas toman la suya.
        for group in self.group_ids.sorted(lambda g: 0 if g.role == 'group' else 1):
            record = group._get_or_create_record()
            new_account = record.analytic_account_id
            for member in group.member_ids:
                mapping[member.account_id.id] = new_account.id
            tasks = self.env['project.task'].with_context(active_test=False).search([
                ('construction_analytic_account_id', 'in', group.member_ids.account_id.ids),
                ('construction_level_line_id', '=', group.level_line_id.id),
                ('project_id', 'in', self._projects().ids)])
            for task in tasks:
                values = {'construction_item': task.construction_item or item_of(task.name)}
                if group.role == 'partida':
                    values['construction_partida_id'] = record.id
                    parent_group = task.parent_id.construction_partida_group_id
                    if parent_group and not record.group_id:
                        record.sudo().group_id = parent_group
                else:
                    values['construction_partida_group_id'] = record.id
                task.sudo().with_context(construction_plan_force=PLAN_FORCE).write(values)
                if task.construction_analytic_account_id.id != new_account.id:
                    # Nivel en «Por obra»: la cuenta igual pasa al catálogo.
                    task.sudo().write({'construction_analytic_account_id': new_account.id,
                                       'construction_analytic_own': False})
            counts['tasks'] += len(tasks)
            counts['aliases'] += group._create_aliases(record)
        counts.update(self._rewrite_references(mapping))
        plans = self._refresh_plans()
        archived = self._archive_unreferenced(self.env['account.analytic.account'].browse(
            list(mapping)))
        self._post_log(counts, archived, plans)
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'type': 'success', 'sticky': False, 'message': self.env._(
                    'Paso al catálogo hecho: %(tasks)s tareas, %(accounts)s cuentas archivadas.',
                    tasks=counts['tasks'], accounts=len(archived)),
                    'next': {'type': 'ir.actions.act_window_close'}}}

    def _rewrite_references(self, mapping):
        """Reemplaza las cuentas por obra en toda la base, sin tocar
        importes: en las claves combinadas solo cambia la cuenta del nivel."""
        counts = Counter()
        if not mapping:
            return counts
        old_ids = list(mapping)
        str_map = {str(old): str(new) for old, new in mapping.items()}

        def new_key(key):
            ids, seen = [], set()
            for part in key.split(','):
                part = str_map.get(part, part)
                if part not in seen:
                    seen.add(part)
                    ids.append(part)
            return ','.join(ids)

        fields_list = self._reference_fields()
        for model_name, name, kind in [f for f in fields_list if f[2] == 'distribution']:
            # sudo: el paso reescribe la analítica de documentos de todas las
            # áreas (contabilidad, compras, inventario) sin cambiar importes.
            Model = self.env[model_name].sudo().with_context(
                active_test=False, construction_plan_force=PLAN_FORCE,
                skip_analytic_sync=False, check_move_validity=False, tracking_disable=True)
            try:
                records = Model.search([(name, 'in', old_ids)])
            except (ValueError, NotImplementedError):
                continue
            for record in records:
                distribution = record[name] or {}
                rewritten = {}
                for key, value in distribution.items():
                    target = new_key(key)
                    rewritten[target] = rewritten.get(target, 0.0) + value
                if rewritten != distribution:
                    record.write({name: rewritten})
                    counts[model_name] += 1
        for model_name, name, kind in [f for f in fields_list if f[2] == 'many2one']:
            Model = self.env[model_name].sudo().with_context(
                active_test=False, construction_plan_force=PLAN_FORCE, tracking_disable=True)
            try:
                records = Model.search([(name, 'in', old_ids)])
            except (ValueError, NotImplementedError):
                continue
            by_old = defaultdict(lambda: Model.browse())
            for record in records:
                by_old[record[name].id] |= record
            for old, recs in by_old.items():
                recs.write({name: mapping[old]})
                counts[model_name] += len(recs)
        return counts

    def _refresh_plans(self):
        from ..models.construction_resource_plan import OPEN_STATES
        plans = self.env['construction.resource.plan'].sudo().search([
            ('project_id', 'in', self._projects().ids), ('state', '!=', 'cancel')])
        plans.line_ids.with_context(construction_plan_force=PLAN_FORCE)._apply_analytic_rules()
        plans.filtered(lambda p: p.state in OPEN_STATES)._construction_refresh_budget()
        return plans

    def _archive_unreferenced(self, accounts):
        """Archiva las cuentas por obra que ya no usa nada (revisa todos los
        modelos, incluida la cuenta de las tareas)."""
        archived = self.env['account.analytic.account']
        Task = self.env['project.task'].sudo().with_context(active_test=False)
        for account in accounts:
            if Task.search_count([('construction_analytic_account_id', '=', account.id)],
                                 limit=1):
                continue
            if self._reference_counts(account):
                continue
            archived |= account
        archived.sudo().active = False
        return archived

    def _post_log(self, counts, archived, plans):
        lines = [self.env._('Paso al catálogo de la plantilla %s:', self.template_id.name),
                 self.env._('%s tareas pasaron a la cuenta del catálogo.', counts.get('tasks', 0)),
                 self.env._('%s alias nuevos.', counts.get('aliases', 0)),
                 self.env._('%s cuentas por obra archivadas.', len(archived))]
        for model_name, count in sorted(counts.items()):
            if model_name in ('tasks', 'aliases'):
                continue
            lines.append(self.env._('%(model)s: %(count)s registros reescritos.',
                                    model=self.env[model_name]._description, count=count))
        body = Markup('<br/>').join(lines)
        if hasattr(self.template_id, 'message_post'):
            self.template_id.sudo().message_post(body=body)
        for plan in plans:
            plan.message_post(body=body)


class ConstructionCatalogMigrationLevel(models.TransientModel):
    _name = 'construction.catalog.migration.level'
    _description = 'Nivel del paso al catálogo'
    _order = 'id'

    wizard_id = fields.Many2one('construction.catalog.migration', required=True,
                                ondelete='cascade')
    level_line_id = fields.Many2one('construction.level.template.line', string='Nivel',
                                    required=True)
    catalog_role = fields.Selection(related='level_line_id.construction_catalog_role')
    current_mode = fields.Selection(ANALYTIC_MODES, string='Modo actual', readonly=True)
    new_mode = fields.Selection(ANALYTIC_MODES, string='Modo nuevo')
    account_count = fields.Integer(string='Cuentas por obra')
    name_count = fields.Integer(string='Nombres distintos')
    group_count = fields.Integer(string='Grupos propuestos', compute='_compute_counts')
    review_count = fields.Integer(string='Por revisar', compute='_compute_counts')

    def _compute_counts(self):
        for row in self:
            groups = row.wizard_id.group_ids.filtered(
                lambda g: g.level_line_id == row.level_line_id)
            row.group_count = len(groups)
            row.review_count = len(groups.filtered(lambda g: g.state == 'review'))


class ConstructionCatalogMigrationGroup(models.TransientModel):
    _name = 'construction.catalog.migration.group'
    _description = 'Grupo propuesto del paso al catálogo'
    _order = 'state desc, level_line_id, name'

    wizard_id = fields.Many2one('construction.catalog.migration', required=True,
                                ondelete='cascade')
    level_line_id = fields.Many2one('construction.level.template.line', string='Nivel')
    role = fields.Selection([('group', 'Sub-especialidad'), ('partida', 'Partida')],
                            string='Catálogo')
    name = fields.Char(string='Partida del catálogo', required=True)
    specialty_account_id = fields.Many2one(
        'account.analytic.account', string='Especialidad principal',
        domain="[('construction_prefix', '!=', False)]")
    uom_id = fields.Many2one('uom.uom', string='Und')
    match = fields.Selection(MATCHES, string='Coincidencia', readonly=True)
    state = fields.Selection([('review', 'Por revisar'), ('confirmed', 'Confirmado')],
                             string='Estado', default='confirmed')
    target_id = fields.Many2one('construction.partida', string='Partida existente')
    base_target_id = fields.Many2one(
        'construction.partida', string='Variante de',
        help='La partida ya está en el catálogo en otra unidad: el grupo crea su variante.')
    target_group_id = fields.Many2one('construction.partida.group',
                                      string='Sub-especialidad existente')
    member_ids = fields.One2many('construction.catalog.migration.member', 'group_id',
                                 string='Nombres e ítems encontrados')
    account_count = fields.Integer(string='Cuentas', compute='_compute_member_info')
    names_text = fields.Text(string='Nombres e ítems', compute='_compute_member_info')
    merge_into_id = fields.Many2one(
        'construction.catalog.migration.group', string='Unir con',
        domain="[('wizard_id', '=', wizard_id), ('id', '!=', id), "
               "('level_line_id', '=', level_line_id)]")

    @api.depends('member_ids')
    def _compute_member_info(self):
        for group in self:
            group.account_count = len(group.member_ids)
            group.names_text = '\n'.join(
                '%s · %s · %s' % (m.name, m.items or '—', m.project_names)
                for m in group.member_ids)

    def action_confirm(self):
        self.write({'state': 'confirmed'})
        return self.wizard_id[:1]._action_reopen()

    def action_merge_into(self):
        """«Unir con…»: los nombres pasan al grupo elegido."""
        for group in self:
            if not group.merge_into_id:
                raise UserError(self.env._('Elija el grupo con el que se une.'))
            group.member_ids.write({'group_id': group.merge_into_id.id})
            wizard = group.wizard_id
            group.unlink()
        return wizard._action_reopen()

    def _alias_names(self):
        """Nombres de un grupo «Parecido» distintos del de la partida."""
        self.ensure_one()
        if self.match != 'similar' or self.role != 'partida':
            return []
        key = normalize_name(self.name)
        seen, result = set(), []
        for member in self.member_ids:
            norm = normalize_name(member.name)
            if norm != key and (norm, member.partner_id.id) not in seen:
                seen.add((norm, member.partner_id.id))
                result.append(member)
        return result

    def _get_or_create_record(self):
        """La partida o la sub-especialidad del catálogo del grupo, con su
        cuenta en el plan del nivel."""
        self.ensure_one()
        Partida = self.env['construction.partida'].sudo()
        plan = self.level_line_id.analytic_plan_id
        if self.role == 'group':
            record = self.target_group_id.sudo() or \
                self.env['construction.partida.group'].sudo().create({
                    'name': self.name, 'specialty_account_id': self.specialty_account_id.id,
                    'company_id': self.wizard_id.company_id.id})
        else:
            record = self.target_id.sudo()
            if not record and self.base_target_id and self.uom_id:
                record = self.base_target_id._construction_variant(self.uom_id).sudo()
            if not record:
                same_name = Partida.search([
                    ('company_id', '=', self.wizard_id.company_id.id),
                    ('normalized_name', '=', normalize_name(self.name)),
                    ('base_id', '=', False), ('state', '!=', 'archived')], limit=1)
                if same_name and self.uom_id:
                    # Mismo nombre en otra unidad: la variante de esa unidad.
                    record = same_name._construction_variant(self.uom_id).sudo()
                elif same_name:
                    record = same_name
                else:
                    record = Partida.create({
                        'name': self.name, 'uom_id': (self.uom_id or self.env.ref(
                            'uom.product_uom_unit')).id,
                        'specialty_account_id': self.specialty_account_id.id,
                        'company_id': self.wizard_id.company_id.id, 'state': 'approved'})
        if record.analytic_account_id.plan_id != plan:
            record.analytic_account_id = False
            Partida._construction_sync_one_account(record, plan)
        return record

    def _create_aliases(self, record):
        """Los nombres de un grupo «Parecido» confirmado quedan como alias del
        cliente de cada obra («Del paso al catálogo»)."""
        Alias = self.env['construction.partida.alias'].sudo()
        created = 0
        if self.role != 'partida':
            return created
        for member in self._alias_names():
            if Alias.search_count([('partida_id', '=', record.id), ('name', '=ilike', member.name),
                                   ('partner_id', '=', member.partner_id.id or False)], limit=1):
                continue
            Alias.create({'partida_id': record.id, 'name': member.name,
                          'partner_id': member.partner_id.id or False, 'origin': 'migration'})
            created += 1
        return created


class ConstructionCatalogMigrationMember(models.TransientModel):
    _name = 'construction.catalog.migration.member'
    _description = 'Cuenta por obra de un grupo del paso al catálogo'

    group_id = fields.Many2one('construction.catalog.migration.group', required=True,
                               ondelete='cascade')
    account_id = fields.Many2one('account.analytic.account', string='Cuenta por obra')
    name = fields.Char(string='Nombre')
    items = fields.Char(string='Ítems')
    project_names = fields.Char(string='Obras')
    partner_id = fields.Many2one('res.partner', string='Cliente')
    uom_id = fields.Many2one('uom.uom', string='Und')
    specialty_account_id = fields.Many2one('account.analytic.account', string='Especialidad')

    def action_split(self):
        """«Separar»: el nombre sale como grupo (partida) aparte."""
        for member in self:
            group = member.group_id
            new_group = group.copy({'name': member.name, 'match': 'exact',
                                    'state': 'confirmed', 'member_ids': False,
                                    'target_id': False, 'target_group_id': False,
                                    'uom_id': member.uom_id.id or group.uom_id.id,
                                    'specialty_account_id': member.specialty_account_id.id
                                    or group.specialty_account_id.id})
            member.group_id = new_group
        return self.group_id.wizard_id[:1]._action_reopen()


class ConstructionLevelTemplate(models.Model):
    _inherit = 'construction.level.template'

    def action_construction_catalog_migration(self):
        """Botón «Pasar al catálogo» de la plantilla de niveles."""
        self.ensure_one()
        return self.env['construction.catalog.migration']._construction_open(self)
