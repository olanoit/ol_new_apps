# -*- coding: utf-8 -*-
"""Catálogos de etapas y de tipos de recurso (v1.7, M17-02 y M17-03).

Las etapas y los tipos de recurso se configuran por rubro; el código solo
conoce su comportamiento: el tipo de la etapa (fabricación, campo o
control) y el comportamiento del tipo de recurso (material, contrata…).

Los campos ``stage`` del planificador siguen guardando el código de la etapa
y toman su lista de este catálogo: las etapas de mobiliario son registros con
los códigos de siempre (production, assembly, installation, finishing).
Son catálogos de configuración comunes a todas las compañías, como la
plantilla de niveles.

Sub etapas (v1.8, M18-02): una etapa puede tener etapa padre («1 Producción ›
1.1 Producción de piezas»). Las líneas, las recetas, los avances y las
etapas del cronograma se asignan siempre a una etapa sin sub etapas (hoja);
la etapa padre suma lo de sus hijas en cada vista y no está en la lista de
los campos ``stage``.
"""
from odoo import api, fields, models, tools
from odoo.exceptions import UserError, ValidationError

from .common import RESOURCE_TYPES, norm

STAGE_KINDS = [
    ('production', 'Fabricación'),
    ('field', 'Ejecución en campo'),
    ('control', 'Control'),
]

SUPPLY_METHODS = [
    ('purchase', 'Compra'),
    ('stock', 'Almacén'),
    ('production', 'Fabricación'),
    ('contract', 'Contrata'),
    ('crew', 'Cuadrilla propia'),
]


class ConstructionStage(models.Model):
    _name = 'construction.stage'
    _description = 'Etapa de ejecución'
    _order = 'sequence, id'

    name = fields.Char(string='Etapa', required=True, translate=True)
    number = fields.Char(
        string='Número', help='Numeración visible del árbol de etapas («1», «1.1»): va delante '
                              'del nombre en todas las vistas y reportes.')
    parent_id = fields.Many2one(
        'construction.stage', string='Etapa padre', index=True, ondelete='restrict',
        help='La etapa que la agrupa. Una etapa con sub etapas solo suma: los recursos se '
             'asignan a sus sub etapas.')
    child_ids = fields.One2many('construction.stage', 'parent_id', string='Sub etapas')
    is_group = fields.Boolean(
        string='Con sub etapas', compute='_compute_is_group', store=True,
        help='Agrupa sub etapas: no lleva recursos propios.')
    alias_names = fields.Char(
        string='Otros nombres',
        help='Separados por comas: los nombres con que la etapa llega en hojas de cálculo e '
             'importaciones («Producción», «Acabado y entrega»).')
    code = fields.Char(
        string='Código', required=True,
        help='Lo que guardan el plan, el cronograma y los avances. No se cambia una vez usado.')
    sequence = fields.Integer(string='Orden', default=10)
    active = fields.Boolean(default=True)
    kind = fields.Selection(
        STAGE_KINDS, string='Tipo', required=True, default='field',
        help='Fabricación: la etapa se hace en taller (producción en taller). '
             'Ejecución en campo: se asigna a una contrata o a una cuadrilla. Control: '
             'pruebas, protocolos o entregas sin recurso propio.')
    production_consumption = fields.Boolean(
        string='Consume en la producción en taller',
        help='Los materiales de esta etapa salen con la producción en taller aunque la etapa '
             'se ejecute en campo (armado de mobiliario).')
    previous_stage_id = fields.Many2one(
        'construction.stage', string='Etapa anterior',
        help='La que va antes por defecto en el cronograma: esta empieza cuando termina aquella.')
    duration_days = fields.Integer(
        string='Duración (días hábiles)', default=5,
        help='Duración por defecto al programar la etapa.')
    color = fields.Char(string='Color en el cronograma', default='#3d85c6')
    level_line_ids = fields.Many2many(
        'construction.level.template.line', 'construction_level_line_stage_rel',
        'stage_id', 'level_line_id', string='Niveles',
        help='Niveles de las plantillas de los que cuelga la etapa. Vacío: cualquier nivel '
             'que lleve etapas.')
    note = fields.Text(string='Descripción')

    _code_unique = models.Constraint('UNIQUE(code)', 'Ya hay una etapa con ese código.')

    @api.depends('child_ids')
    def _compute_is_group(self):
        for stage in self:
            stage.is_group = bool(stage.child_ids)

    @api.depends('number', 'name')
    def _compute_display_name(self):
        for stage in self:
            stage.display_name = stage._label()

    def _label(self):
        self.ensure_one()
        return ' '.join(filter(None, [self.number, self.name]))

    def _tree_key(self):
        """Clave de orden en el árbol: el orden de cada ancestro, de arriba abajo."""
        self.ensure_one()
        key, node, seen = [], self, set()
        while node and node.id not in seen:
            seen.add(node.id)
            key.insert(0, (node.sequence, node.id))
            node = node.parent_id
        return key

    @api.model
    def _tree_sorted(self, stages=None):
        """Etapas (todas, con las archivadas, si no se pasan) en el orden del
        árbol: cada etapa padre seguida de sus sub etapas."""
        if stages is None:
            stages = self.with_context(active_test=False).search([])
        return stages.sorted(lambda stage: stage._tree_key())

    @api.model
    @tools.ormcache('self.env.lang')
    def _get_selection(self):
        # Con las archivadas: lo ya registrado con ellas se sigue leyendo. Las
        # etapas padre no llevan recursos: no están en la lista.
        stages = self._tree_sorted().filtered(lambda stage: not stage.is_group)
        return [(stage.code, stage._label()) for stage in stages]

    @api.model
    @tools.ormcache('self.env.lang')
    def _get_group_selection(self):
        stages = self._tree_sorted().filtered(lambda stage: not stage.parent_id)
        return [(stage.code, stage._label()) for stage in stages]

    def _root(self):
        """Etapa de primer nivel de la que cuelga (ella misma si no tiene padre)."""
        self.ensure_one()
        node, seen = self, set()
        while node.parent_id and node.id not in seen:
            seen.add(node.id)
            node = node.parent_id
        return node

    @api.model
    def _get_tree(self, active_only=True, project=None):
        """Árbol de etapas para filtros y reportes, en su orden: lista de
        ``{code, label, number, name, parent, depth, leaf, leaves}`` donde
        ``leaves`` son los códigos de las hojas que cubre la etapa. Con
        ``project`` (paquete 14, CR-118), solo las que ofrece esa obra."""
        if project is not None and active_only:
            stages = self._offered_with_parents(project)
        else:
            stages = self._tree_sorted(self.search([]) if active_only else None)
        result = []
        for stage in stages:
            depth = len(stage._tree_key()) - 1
            result.append({
                'code': stage.code, 'label': stage._label(), 'number': stage.number or '',
                'name': stage.name, 'parent': stage.parent_id.code or False, 'depth': depth,
                'leaf': not stage.is_group,
                'leaves': stage._leaf_stages().mapped('code'),
            })
        return result

    def _leaf_stages(self):
        """Hojas que cubren estas etapas (ellas mismas si no tienen sub etapas)."""
        leaves = self.browse()
        for stage in self:
            leaves |= stage._leaf_stages_of(stage)
        return leaves

    @api.model
    def _leaf_stages_of(self, stage):
        children = stage.with_context(active_test=False).child_ids
        if not children:
            return stage
        leaves = self.browse()
        for child in children:
            leaves |= self._leaf_stages_of(child)
        return leaves

    @api.model
    def _leaf_codes(self, codes):
        """Códigos hoja de una lista de códigos que puede traer etapas padre
        (filtros del árbol y del cronograma)."""
        codes = [code for code in (codes or []) if code]
        if not codes:
            return []
        stages = self._by_code(codes)
        groups = stages.filtered('is_group')
        leaves = set(codes) - set(groups.mapped('code'))
        leaves |= set(groups._leaf_stages().mapped('code'))
        order = self._codes()
        return sorted(leaves, key=lambda code: order.index(code) if code in order else len(order))

    @api.model
    def _find_by_text(self, text):
        """Código de la etapa hoja que nombra ``text`` en una importación: su
        código, su nombre, su número y nombre, su número o uno de sus otros
        nombres. Los otros nombres pesan más que el nombre de una etapa padre
        («Producción» es la producción de piezas en las hojas de mobiliario).
        Devuelve ``None`` si no hay ninguna."""
        key = norm(text)
        if not key:
            return None
        stages = self._tree_sorted()
        leaves = stages.filtered(lambda stage: not stage.is_group)
        for stage in leaves:
            if key in (norm(stage.code), norm(stage.name), norm(stage._label()),
                       norm(stage.number) if stage.number else None):
                return stage.code
        for stage in leaves:
            if key in {norm(alias) for alias in (stage.alias_names or '').split(',') if alias.strip()}:
                return stage.code
        for stage in stages.filtered('is_group'):
            if key in (norm(stage.code), norm(stage.name), norm(stage._label())):
                leaves = stage._leaf_stages()
                return leaves[:1].code if len(leaves) == 1 else None
        return None

    @api.model
    def _codes(self):
        return [code for code, _label in self._get_selection()]

    @api.model
    def _by_code(self, codes=None):
        domain = [('code', 'in', list(codes))] if codes is not None else []
        return self.with_context(active_test=False).search(domain)

    # ------------------------------------------------------------------
    # Etapas del perfil de la obra (paquete 1.16, M116-01)
    # ------------------------------------------------------------------
    @api.model
    def _profile_leaves(self, project=None):
        """Etapas hoja del perfil de ``project``, con las archivadas: lo que la
        obra puede tener registrado. ``None`` si no hay obra o su perfil no
        dice sus etapas: entonces vale todo el catálogo, como antes."""
        project = project or self.env['project.project']
        profile = project[:1].construction_profile_id
        stages = profile.with_context(active_test=False).stage_ids if profile else self.browse()
        if not stages:
            return None
        return stages._leaf_stages()

    @api.model
    def _restrict_to_project(self, stages, project=None):
        """``stages`` sin las que no son del perfil de ``project``."""
        leaves = self._profile_leaves(project)
        return stages if leaves is None else stages & leaves

    @api.model
    def _company_leaves(self):
        """Etapas hoja del perfil de vertical de la compañía, que vale donde no
        hay una obra: cotización sin obra, lista de varias obras (paquete 14,
        CR-118). ``None`` si la compañía no tiene perfil o no dice etapas."""
        profile = self.env.company.construction_profile_id
        stages = profile.with_context(active_test=False).stage_ids if profile else self.browse()
        return stages._leaf_stages() if stages else None

    @api.model
    def _offered_stages(self, project=None):
        """Etapas que se ofrecen para elegir en ``project``: las hojas activas
        de su perfil, en el orden del árbol. Sin obra, las del perfil de la
        compañía; sin perfil, las activas del catálogo. Lo ya registrado con
        otra etapa se sigue leyendo."""
        stages = self._tree_sorted(self.search([('is_group', '=', False)]))
        if project:
            return self._restrict_to_project(stages, project)
        leaves = self._company_leaves()
        return stages if leaves is None else stages & leaves

    @api.model
    def _offered_with_parents(self, project=None):
        """Las etapas que se ofrecen con sus etapas padre, para los árboles y
        las casillas de los asistentes (paquete 14, CR-118)."""
        offered = self._offered_stages(project)
        return self._tree_sorted(self.search([])).filtered(
            lambda stage: stage in offered or (stage.is_group and stage._leaf_stages() & offered))

    @api.model
    def _selected_codes(self, selected, project=None):
        """Códigos que filtra un asistente con las casillas ``selected``. Con
        todas las ofrecidas marcadas no se filtra: entran también las líneas
        registradas con una etapa archivada o de otro perfil."""
        codes = selected.mapped('code')
        offered = self._offered_stages(project)
        if not offered - selected:
            codes += [code for code in self._codes()
                      if code not in codes and code not in offered.mapped('code')]
        return codes

    @api.model
    def _offered_codes(self, project=None):
        return self._offered_stages(project).mapped('code')

    @api.model
    def _in_profile(self, code, project=None):
        """Si ``code`` es una etapa del perfil de la obra (sin perfil: sí)."""
        leaves = self._profile_leaves(project)
        return leaves is None or code in leaves.mapped('code')

    @api.model
    def _default_code(self, project=None):
        """Etapa que toma una fila importada sin etapa: la por defecto del
        perfil de la obra; si no la dice, la primera de campo del perfil."""
        project = project or self.env['project.project']
        # Sin obra, el perfil de la compañía (paquete 14, CR-118).
        profile = project[:1].construction_profile_id if project \
            else self.env.company.construction_profile_id
        default = profile.default_stage_id if profile else self.browse()
        if default and not default.is_group:
            return default.code
        codes = self._field_codes(project)
        offered = self._offered_codes(project)
        return next((code for code in codes if code in offered), next(iter(codes), False))

    @api.model
    def _check_project_code(self, code, project, what=None):
        """Error de importación: la etapa ``code`` no es del perfil de la obra."""
        if code and not self._in_profile(code, project):
            stage = self._by_code([code])[:1]
            raise UserError(self.env._(
                '%(what)sLa etapa «%(stage)s» no es del perfil «%(profile)s» de la obra '
                '%(project)s. Use una de: %(stages)s.',
                what='%s: ' % what if what else '', stage=stage._label() if stage else code,
                profile=project.construction_profile_id.display_name,
                project=project.display_name,
                stages=', '.join(self._offered_stages(project).mapped(lambda s: s._label()))))

    @api.model
    def _production_codes(self, project=None):
        """Etapas cuyos materiales consume la orden de fabricación (con
        ``project``, las de su perfil)."""
        stages = self.with_context(active_test=False).search([
            ('is_group', '=', False),
            '|', ('kind', '=', 'production'), ('production_consumption', '=', True),
        ])
        return tuple(self._restrict_to_project(stages, project).mapped('code'))

    @api.model
    def _consumption_code(self, where, project=None):
        """Etapa del consumo sin etapa propia: ``production`` la de la OF (la
        primera de fabricación), ``site`` la del consumo en obra (la primera
        de campo cuyos materiales no salen con la OF). Con ``project``, entre
        las etapas de su perfil (C-02)."""
        if where == 'production':
            domain = [('kind', '=', 'production')]
        else:
            domain = [('kind', '=', 'field'), ('production_consumption', '=', False)]
        stages = self._tree_sorted(self.search(domain + [('is_group', '=', False)]))
        return self._restrict_to_project(stages, project)[:1].code or False

    @api.model
    def _field_codes(self, project=None):
        """Etapas que se asignan a una contrata o a una cuadrilla (con
        ``project``, las de su perfil)."""
        stages = self._tree_sorted(self.search(
            [('kind', '=', 'field'), ('is_group', '=', False)]))
        return tuple(self._restrict_to_project(stages, project).mapped('code'))

    @api.model
    def _install_stages(self, project=None):
        """Sub etapas de instalación, en el orden del catálogo: las de campo del
        perfil cuyos materiales no salen con la orden de fabricación."""
        produced = set(self._production_codes(project))
        codes = [code for code in self._field_codes(project) if code not in produced]
        return self._tree_sorted(self._by_code(codes)) if codes else self.browse()

    @api.model
    def _check_codes(self, records, fname='stage'):
        """La lista de los campos de etapa es dinámica y Odoo no la valida:
        lo hace esta restricción en los modelos que la escriben."""
        codes = set(self._codes())
        wrong = {code for code in records.mapped(fname) if code and code not in codes}
        groups = self._by_code(wrong).filtered('is_group')
        if groups:
            raise ValidationError(self.env._(
                'La etapa %s tiene sub etapas: los recursos se asignan a una de ellas.',
                ', '.join(groups.mapped(lambda stage: stage._label()))))
        if wrong:
            raise ValidationError(self.env._(
                'Etapa desconocida: %s. Las etapas salen del catálogo de etapas.',
                ', '.join(sorted(wrong))))

    @api.constrains('parent_id')
    def _check_parent(self):
        if self._has_cycle():
            raise ValidationError(self.env._('Una etapa no puede ser sub etapa de sí misma.'))
        parents = self.parent_id
        used = parents.filtered(lambda stage: stage._is_used())
        if used:
            raise ValidationError(self.env._(
                'La etapa %s ya tiene recursos, actividades o etapas del cronograma: no puede '
                'tener sub etapas. Cree una etapa padre nueva y ponga esta debajo.',
                ', '.join(used.mapped(lambda stage: stage._label()))))

    @api.model_create_multi
    def create(self, vals_list):
        self.env.registry.clear_cache()
        return super().create(vals_list)

    def write(self, vals):
        if 'code' in vals and any(stage.code != vals['code'] for stage in self) \
                and self._is_used():
            raise UserError(self.env._(
                'El código de la etapa ya está en uso: cree otra etapa y archive esta.'))
        if {'code', 'name', 'active', 'sequence', 'number', 'parent_id'} & set(vals):
            self.env.registry.clear_cache()
        res = super().write(vals)
        if 'parent_id' in vals:
            self._recompute_stage_parent()
        return res

    def _recompute_stage_parent(self):
        """La etapa padre guardada en las líneas del plan sigue al catálogo."""
        Line = self.env['construction.resource.plan.line'].sudo()
        lines = Line.search([('stage', 'in', self._leaf_stages().mapped('code'))])
        if lines:
            self.env.add_to_compute(Line._fields['stage_parent'], lines)
            lines.flush_recordset(['stage_parent'])

    @api.ondelete(at_uninstall=False)
    def _unlink_if_unused(self):
        if self._is_used():
            raise UserError(self.env._(
                'La etapa ya se usa en planes o actividades: archívela en lugar de borrarla.'))

    def unlink(self):
        self.env.registry.clear_cache()
        return super().unlink()

    def _is_used(self):
        codes = self.mapped('code')
        for model in ('construction.resource.plan.line', 'construction.labor.activity',
                      'construction.space.stage', 'construction.execution.template.line'):
            # Solo cuenta: el código se usa en obras de cualquier compañía, aunque
            # quien configura no las vea.
            records_sudo = self.env[model].sudo().with_context(active_test=False)
            if records_sudo.search_count([('stage', 'in', codes)], limit=1):
                return True
        return False


class ConstructionStageOfferMixin(models.AbstractModel):
    """Etapas que se ofrecen en un registro (paquete 1.16, M116-01).

    El campo ``stage`` sigue guardando el código. La vista lo muestra con el
    widget nativo ``filterable_selection`` y ``whitelist_fname`` apuntando a
    ``construction_stage_codes``: solo se eligen las etapas activas del perfil
    de la obra; la que ya tiene el registro se sigue mostrando aunque esté
    archivada o sea de otro perfil."""
    _name = 'construction.stage.offer.mixin'
    _description = 'Etapas que se ofrecen según la obra'

    # Ruta de la obra en el modelo («plan_id.project_id»); vacía: sin obra.
    _construction_stage_project_path = None

    construction_stage_codes = fields.Json(
        string='Etapas que se ofrecen', compute='_compute_construction_stage_codes')

    def _construction_stage_project(self):
        """Obra del registro; vacía: se ofrecen las activas de todo el catálogo."""
        self.ensure_one()
        path = self._construction_stage_project_path
        project = self.mapped(path) if path else self.env['project.project']
        return project[:1]

    @api.depends(lambda self: [self._construction_stage_project_path]
                 if self._construction_stage_project_path else [])
    def _compute_construction_stage_codes(self):
        Stage = self.env['construction.stage']
        cache = {}
        for record in self:
            project = record._construction_stage_project()
            if project.id not in cache:
                cache[project.id] = Stage._offered_codes(project)
            record.construction_stage_codes = cache[project.id]


class ConstructionResourceType(models.Model):
    _name = 'construction.resource.type'
    _description = 'Tipo de recurso'
    _order = 'sequence, id'

    name = fields.Char(string='Tipo de recurso', required=True, translate=True)
    code = fields.Char(string='Código', required=True)
    sequence = fields.Integer(string='Orden', default=10)
    active = fields.Boolean(default=True)
    behavior = fields.Selection(
        RESOURCE_TYPES, string='Comportamiento', required=True, default='material',
        help='Lo que hace el planificador con la línea: material y equipo se compran o salen '
             'del almacén, la contrata se asigna y se liquida por avance, el personal propio '
             'se asigna en cuadrillas y la producción se hace en taller.')
    supply_method = fields.Selection(
        SUPPLY_METHODS, string='Abastecimiento', required=True, default='purchase')
    is_default = fields.Boolean(
        string='Por defecto del comportamiento',
        help='El que reciben las líneas creadas solo con el comportamiento (asistentes, '
             'importación). Uno por comportamiento.')
    note = fields.Text(string='Descripción')

    _code_unique = models.Constraint('UNIQUE(code)', 'Ya hay un tipo de recurso con ese código.')

    @api.model
    def _default_for(self, behavior):
        types = self.with_context(active_test=False).search([('behavior', '=', behavior)])
        return types.filtered('is_default')[:1] or types[:1]

    @api.constrains('is_default', 'behavior')
    def _check_default(self):
        for behavior in set(self.filtered('is_default').mapped('behavior')):
            if self.search_count([('behavior', '=', behavior), ('is_default', '=', True)]) > 1:
                raise UserError(self.env._(
                    'Solo un tipo de recurso por defecto por comportamiento.'))


class ConstructionResourceTypeMixin(models.AbstractModel):
    """Tipo de recurso del catálogo junto al comportamiento ``resource_type``.

    Elegir el tipo fija el comportamiento; las líneas que se crean solo con
    el comportamiento (asistentes, importación, adicionales) reciben el tipo
    por defecto de ese comportamiento."""
    _name = 'construction.resource.type.mixin'
    _description = 'Tipo de recurso del catálogo'

    resource_type_id = fields.Many2one(
        'construction.resource.type', string='Tipo de recurso', index=True,
        compute='_compute_resource_type_id', store=True, readonly=False,
        help='Del catálogo de tipos de recurso: fija el comportamiento de la línea.')

    @api.depends('resource_type')
    def _compute_resource_type_id(self):
        Type = self.env['construction.resource.type']
        defaults = {}
        for record in self:
            behavior = record.resource_type
            if not behavior or record.resource_type_id.behavior == behavior:
                continue
            if behavior not in defaults:
                defaults[behavior] = Type._default_for(behavior)
            record.resource_type_id = defaults[behavior]

    @api.onchange('resource_type_id')
    def _onchange_resource_type_id(self):
        if self.resource_type_id:
            self.resource_type = self.resource_type_id.behavior

    @api.model
    def _resource_type_behavior_vals(self, vals):
        if vals.get('resource_type_id') and 'resource_type' not in vals:
            vals['resource_type'] = self.env['construction.resource.type'].browse(
                vals['resource_type_id']).behavior
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._resource_type_behavior_vals(vals)
        return super().create(vals_list)

    def write(self, vals):
        return super().write(self._resource_type_behavior_vals(dict(vals)))
