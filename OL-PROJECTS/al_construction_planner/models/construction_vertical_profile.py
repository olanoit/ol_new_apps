# -*- coding: utf-8 -*-
"""Perfiles de vertical (v1.7, M17-05).

Un perfil reúne lo que deja el planificador listo para un rubro: la plantilla
de niveles, las etapas, los tipos de recurso, las funciones y los puentes que
se activan, los parámetros de la compañía y los planes analíticos. Es un
registro de datos, no código: se elige en Ajustes, se aplica (crea lo que
falta sin borrar nada y se puede volver a aplicar), muestra en qué se aparta
la compañía de su definición y se exporta e importa entre bases como JSON.
"""
import base64
import json

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

# Funciones del perfil, en su orden en pantalla. Paquete 1.20, M120-07: las
# seis últimas ocultan los menús de una vertical que la compañía no usa.
FEATURES = ('control', 'progress', 'measurement', 'milestones', 'valuation', 'deductions',
            'daily_report', 'recipes', 'installation_board', 'partida_catalog')
FEATURE_FIELDS = {feature: 'group_construction_%s' % feature for feature in FEATURES}
FEATURE_GROUPS = {feature: 'al_construction_planner.group_planner_feature_%s' % feature
                  for feature in FEATURES}
# Modelos cuyos registros quedan detrás de una función apagada: {función:
# [(modelo, opción del menú)]}. Los de un puente no instalado no cuentan.
FEATURE_MODELS = {
    'milestones': [('construction.unit.milestone', 'Ingresos › Hitos por unidad'),
                   ('construction.weekly.delivery', 'Ingresos › Entregas semanales')],
    'valuation': [('construction.valuation', 'Ingresos › Valorizaciones'),
                  ('construction.valuation.target', 'Ingresos › Metas de valorización')],
    'deductions': [('construction.contract.deduction', 'Contratas › Deductivos de contrata'),
                   ('construction.contract.intervention', 'Contratas › Intervenciones'),
                   ('construction.guarantee.fund', 'Informes › Fondos de garantía de contratas')],
    'daily_report': [('construction.daily.report', 'Ejecución › Partes diarios'),
                     ('construction.portal.tareo', 'Ejecución › Tareo de cuadrillas')],
    'recipes': [('construction.execution.template', 'Configuración › Recetas')],
}


def profile_resource_type_codes(env, profile):
    """Códigos de los tipos de recurso del perfil, separados por espacios
    (paquete 1.20, M120-05). Sin perfil o sin tipos en el perfil, todos los del
    catálogo: se ve todo como hoy."""
    types = profile.with_context(active_test=False).resource_type_ids if profile else None
    if not types:
        types = env['construction.resource.type'].with_context(active_test=False).search([])
    # Con un espacio a cada lado: las vistas preguntan por « código ».
    return ' %s ' % ' '.join(types.mapped('code'))


class ConstructionVerticalProfile(models.Model):
    _name = 'construction.vertical.profile'
    _description = 'Perfil de vertical del planificador'
    _order = 'sequence, name'

    name = fields.Char(string='Perfil', required=True, translate=True)
    code = fields.Char(string='Código', required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Text(string='Para quién es', translate=True)
    level_template_id = fields.Many2one(
        'construction.level.template', string='Plantilla de niveles', required=True,
        help='La que reciben las obras nuevas.')
    stage_ids = fields.Many2many(
        'construction.stage', 'construction_profile_stage_rel', 'profile_id', 'stage_id',
        string='Etapas', help='Las del catálogo que usa el rubro.')
    default_stage_id = fields.Many2one(
        'construction.stage', string='Etapa por defecto',
        domain="[('id', 'in', stage_ids), ('is_group', '=', False)]",
        help='La que toma una fila importada sin etapa (hoja de trabajo, libro de recetas, '
             'maestro). Vacía: la primera etapa de campo del perfil.')
    resource_type_ids = fields.Many2many(
        'construction.resource.type', 'construction_profile_resource_type_rel', 'profile_id',
        'type_id', string='Tipos de recurso')
    module_ids = fields.Many2many(
        'ir.module.module', 'construction_profile_module_rel', 'profile_id', 'module_id',
        string='Puentes', domain=[('name', '=like', 'al_construction_planner\\_%')],
        help='Se instalan al aplicar el perfil.')
    feature_control = fields.Boolean(string='Control', default=True)
    feature_progress = fields.Boolean(string='Avance', default=True)
    feature_measurement = fields.Boolean(
        string='Metrado', default=True,
        help='Metrados y «Generar metrados» (vertical Mobiliario). Apagado, no aparecen menús, '
             'botones ni etiquetas de metrado.')
    # Paquete 1.20, M120-07: activas por defecto (sin perfil se ve todo, P4).
    feature_milestones = fields.Boolean(
        string='Valorización por entregas e hitos', default=True,
        help='Ingresos ▸ Hitos por unidad y Entregas semanales; Configuración ▸ Plantillas de '
             'hitos de cobro.')
    feature_valuation = fields.Boolean(
        string='Valorización por avance', default=True,
        help='Ingresos ▸ Preparar valorización, Valorizaciones y Metas de valorización.')
    feature_deductions = fields.Boolean(
        string='Deductivos, intervenciones y fondo de garantía', default=True,
        help='Contratas ▸ Deductivos de contrata e Intervenciones; Informes ▸ Fondos de garantía '
             'de contratas; Configuración ▸ Tipos de deductivo y Requisitos de devolución del '
             'fondo.')
    feature_daily_report = fields.Boolean(
        string='Parte diario y tareo del residente', default=True,
        help='Ejecución ▸ Partes diarios y Tareo de cuadrillas.')
    feature_recipes = fields.Boolean(
        string='Recetas por partida', default=True, help='Configuración ▸ Recetas.')
    feature_installation_board = fields.Boolean(
        string='Control semanal de instalación', default=True,
        help='Ejecución ▸ Control semanal de instalación y su botón en la obra.')
    # Paquete 10 de CREVAL, CR-84, punto 14: nace apagada; vale para toda la
    # base (es un grupo implícito de «Usuario interno»).
    feature_partida_catalog = fields.Boolean(
        string='Catálogo de partidas', default=False,
        help='Configuración › Catálogo de partidas: partidas comunes a todas las obras, con '
             'alias por cliente, en la hoja de presupuesto, la importación y la venta.')
    parameter_ids = fields.One2many(
        'construction.vertical.profile.parameter', 'profile_id', string='Parámetros', copy=True,
        help='Valores de la compañía que fija el perfil (semana de contratas, '
             'valorización…).')
    analytic_plan_names = fields.Char(
        string='Planes analíticos',
        help='Separados por comas (p. ej. «Disciplina, Subpartida, Partida»): se crean los '
             'que no existen.')
    # Paquete 1.22, M122-03: datos del perfil; la compañía los recibe al
    # aplicarlo si no tiene motivos propios.
    rework_reason_names = fields.Text(
        string='Motivos de re-trabajo',
        help='Uno por línea. Al aplicar el perfil, la compañía que no tiene motivos de '
             're-trabajo recibe estos; después los cambia en su catálogo.')
    note = fields.Text(string='Por decidir', translate=True,
                       help='Lo que aún se valida con los clientes del rubro.')
    deviation_html = fields.Html(
        string='Desvíos de la compañía', compute='_compute_deviation_html', sanitize=False)

    _code_unique = models.Constraint('UNIQUE(code)', 'Ya hay un perfil con ese código.')

    # ------------------------------------------------------------------
    # Lo que fija el perfil
    # ------------------------------------------------------------------
    def _parameter_values(self):
        self.ensure_one()
        return {param.name: param._value() for param in self.parameter_ids}

    def _modules_to_install(self):
        self.ensure_one()
        return self.module_ids.filtered(lambda m: m.state not in ('installed', 'to upgrade'))

    def _get_deviations(self, company=None):
        """[(qué, en el perfil, en la compañía)] de lo que la compañía tiene
        distinto de la definición del perfil."""
        self.ensure_one()
        company = company or self.env.company
        rows = []
        for module in self._modules_to_install():
            rows.append((self.env._('Puente %s', module.shortdesc or module.name),
                         self.env._('Instalado'), self.env._('No instalado')))
        internal = self.env.ref('base.group_user')
        labels = self._feature_labels()
        for feature, xmlid in FEATURE_GROUPS.items():
            active = self.env.ref(xmlid) in internal.implied_ids
            if self['feature_%s' % feature] != active:
                yes, no = self.env._('Activo'), self.env._('Apagado')
                rows.append((labels[feature], yes if self['feature_%s' % feature] else no,
                             yes if active else no))
        for name, value in self._parameter_values().items():
            if name not in company._fields:
                continue
            current = company[name]
            current = current.id if isinstance(current, models.BaseModel) else current
            if current != value:
                rows.append((company._fields[name].string, str(value), str(current)))
        if company.construction_level_template_id != self.level_template_id:
            rows.append((self.env._('Plantilla de niveles'), self.level_template_id.name,
                         company.construction_level_template_id.name or '—'))
        for stage in self.stage_ids.filtered(lambda s: not s.active):
            rows.append((self.env._('Etapa %s', stage.name), self.env._('Activa'),
                         self.env._('Archivada')))
        return rows

    def _feature_labels(self):
        return {feature: self._fields['feature_%s' % feature]._description_string(self.env)
                for feature in FEATURES}

    @api.depends_context('company')
    def _compute_deviation_html(self):
        for profile in self:
            rows = profile._get_deviations() if profile.id else []
            if not rows:
                profile.deviation_html = Markup('<p class="text-success">%s</p>') % self.env._(
                    'La compañía tiene la configuración del perfil.')
                continue
            body = Markup('').join(
                Markup('<tr><td>%s</td><td>%s</td><td>%s</td></tr>') % row for row in rows)
            profile.deviation_html = Markup(
                '<table class="table table-sm"><thead><tr><th>%s</th><th>%s</th><th>%s</th>'
                '</tr></thead><tbody>%s</tbody></table>') % (
                self.env._('Qué'), self.env._('Perfil'), self.env._('Compañía'), body)

    # ------------------------------------------------------------------
    # Aplicar
    # ------------------------------------------------------------------
    def _apply_configuration(self, company):
        """Lo que no instala módulos: etapas y tipos activos, parámetros de la
        compañía, planes analíticos y plantilla por defecto. No borra nada."""
        self.ensure_one()
        self.stage_ids.filtered(lambda r: not r.active).active = True
        self.resource_type_ids.filtered(lambda r: not r.active).active = True
        values = {}
        for name, value in self._parameter_values().items():
            if name in company._fields:
                values[name] = value
        values.update(construction_profile_id=self.id,
                      construction_level_template_id=self.level_template_id.id)
        company.write(values)
        Plan = self.env['account.analytic.plan']
        for plan_name in filter(None, (n.strip() for n in (self.analytic_plan_names or '').split(','))):
            if not Plan.search_count([('name', '=ilike', plan_name)]):
                Plan.create({'name': plan_name})
        self.env['construction.portal.reason']._seed_rework(
            company, (self.rework_reason_names or '').splitlines())

    def _feature_menus(self):
        """Lo que muestra u oculta cada función (M18-01)."""
        return {
            'control': self.env._('Informes ▸ Control de saldo, pestaña «Control» del plan y '
                                  'análisis de control'),
            'progress': self.env._('Ejecución ▸ Avance (registrar, validar y avances) y el botón '
                                   '«Registrar avance» del árbol y del cronograma'),
            'measurement': self.env._('Ejecución ▸ Avance ▸ Metrados, Cargar medidas y Generar '
                                      'metrados'),
            # Paquete 1.20, M120-07: con la ruta completa de cada menú.
            'milestones': self.env._('Ingresos › Hitos por unidad, Ingresos › Entregas semanales '
                                     'y Configuración › Plantillas de hitos de cobro'),
            'valuation': self.env._('Ingresos › Preparar valorización, Ingresos › Valorizaciones '
                                    'e Ingresos › Metas de valorización'),
            'deductions': self.env._('Contratas › Deductivos de contrata, Contratas › '
                                     'Intervenciones, Informes › Fondos de garantía de contratas, '
                                     'Configuración › Tipos de deductivo y Configuración › '
                                     'Requisitos de devolución del fondo'),
            'daily_report': self.env._('Ejecución › Partes diarios y Ejecución › Tareo de '
                                       'cuadrillas'),
            'recipes': self.env._('Configuración › Recetas'),
            'installation_board': self.env._('Ejecución › Control semanal de instalación y su '
                                             'botón en la obra'),
            'partida_catalog': self.env._('Configuración › Catálogo de partidas y «Pasar al '
                                          'catálogo» en la plantilla de niveles'),
        }

    def _feature_records_note(self, feature, company):
        """M120-07, punto 4: los registros que quedan detrás de una función que
        se apaga («Hay 3 registros en Ingresos › Entregas semanales; siguen en
        la base»)."""
        parts = []
        for model, path in FEATURE_MODELS.get(feature, []):
            if model not in self.env:
                continue
            Model = self.env[model].sudo().with_context(active_test=False)
            domain = [('company_id', 'in', (company.id, False))] \
                if 'company_id' in Model._fields else []
            count = Model.search_count(domain)
            if count:
                parts.append(self.env._('%(count)s en %(path)s', count=count, path=path))
        if not parts:
            return ''
        return self.env._('Hay registros: %s; siguen en la base y se abren desde sus enlaces.',
                          ', '.join(parts))

    def _get_apply_changes(self, company=None):
        """[(qué, ahora, después, lo que se ve)] de lo que cambia en la
        compañía al aplicar el perfil (M18-01): funciones que se encienden o
        apagan con sus menús, puentes por instalar, plantilla y parámetros."""
        self.ensure_one()
        company = company or self.env.company
        internal = self.env.ref('base.group_user')
        labels, menus = self._feature_labels(), self._feature_menus()
        yes, no = self.env._('Activo'), self.env._('Apagado')
        rows = []
        for feature, xmlid in FEATURE_GROUPS.items():
            active = self.env.ref(xmlid) in internal.implied_ids
            wanted = self['feature_%s' % feature]
            if wanted != active:
                seen = (self.env._('Aparecen: %s') if wanted else self.env._('Se ocultan: %s')) \
                    % menus[feature]
                note = '' if wanted else self._feature_records_note(feature, company)
                rows.append((labels[feature], yes if active else no, yes if wanted else no,
                             '%s. %s' % (seen, note) if note else seen))
        for module in self._modules_to_install():
            rows.append((self.env._('Puente %s', module.shortdesc or module.name),
                         self.env._('No instalado'), self.env._('Instalado'),
                         module.summary or ''))
        if company.construction_level_template_id != self.level_template_id:
            rows.append((self.env._('Plantilla de niveles de las obras nuevas'),
                         company.construction_level_template_id.name or '—',
                         self.level_template_id.name,
                         self.env._('Las obras que ya existen conservan su plantilla.')))
        for name, value in self._parameter_values().items():
            if name not in company._fields:
                continue
            current = company[name]
            current = current.id if isinstance(current, models.BaseModel) else current
            if current != value:
                field = company._fields[name]
                selection = dict(field._description_selection(self.env)) \
                    if field.type == 'selection' else {}
                rows.append((field.string, selection.get(current, str(current or '—')),
                             selection.get(value, str(value)), ''))
        return rows

    def action_open_apply_wizard(self):
        """«Aplicar a la compañía» desde la interfaz: primero muestra qué
        cambia (con aviso si la compañía ya tiene obras) y pide confirmar."""
        self.ensure_one()
        if not self.env.user.has_group('al_construction_planner.group_planner_manager'):
            raise UserError(self.env._('Solo el administrador del planificador aplica perfiles.'))
        wizard = self.env['construction.profile.apply.wizard'].create({'profile_id': self.id})
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Aplicar el perfil %s', self.name),
            'res_model': wizard._name, 'res_id': wizard.id,
            'view_mode': 'form', 'target': 'new',
        }

    def action_apply(self):
        """Aplica el perfil a la compañía activa: la configuración y, por los
        Ajustes de Odoo, las funciones y los puentes (instalar un puente
        recarga la aplicación)."""
        self.ensure_one()
        if not self.env.user.has_group('al_construction_planner.group_planner_manager'):
            raise UserError(self.env._('Solo el administrador del planificador aplica perfiles.'))
        self._apply_configuration(self.env.company)
        settings_vals = {field: self['feature_%s' % feature]
                         for feature, field in FEATURE_FIELDS.items()}
        for module in self.module_ids:
            field = 'module_%s' % module.name
            if field in self.env['res.config.settings']._fields:
                settings_vals[field] = True
        if self.env.context.get('construction_profile_no_install'):
            settings_vals = {k: v for k, v in settings_vals.items() if not k.startswith('module_')}
        settings = self.env['res.config.settings'].create(settings_vals)
        return settings.execute()

    @api.model
    def _construction_ensure_depth_profiles(self):
        """Perfiles «Construcción PROF 4» a «PROF 6» (paquete 1.16, M116-11):
        la plantilla de PROF 3 más una subpartida por nivel, con «Subnivel de
        obra» y el APU en cualquier nivel. Idempotente: si ya hay un perfil o
        una plantilla con ese nombre o ese código (por ejemplo, creados a mano
        en una base), se enlazan sin cambiarlos."""
        base = self.env.ref('al_construction_planner.profile_construction',
                            raise_if_not_found=False)
        stages = base.with_context(active_test=False).stage_ids if base else \
            self.env['construction.stage']
        Data = self.env['ir.model.data'].sudo()
        Template = self.env['construction.level.template'].with_context(active_test=False)
        Profile = self.with_context(active_test=False)

        def bind(record, name):
            if not Data.search_count([('module', '=', 'al_construction_planner'),
                                      ('name', '=', name)]):
                Data.create({'module': 'al_construction_planner', 'name': name,
                             'model': record._name, 'res_id': record.id, 'noupdate': True})

        head = [('Especialidad (N1)', 'group'), ('Sub-especialidad (N2)', 'group'),
                ('Partida (N3)', 'space')]
        for depth in (4, 5, 6):
            name = 'Construcción PROF %s' % depth
            code = 'construction_prof%s' % depth
            levels = head + [('Subpartida %s (N%s)' % (n - 3, n), 'work_sublevel')
                             for n in range(4, depth + 1)]
            template = Template.search([('name', '=', name)], limit=1)
            if not template:
                template = Template.create({
                    'name': name, 'sequence': 30 + depth, 'purchase_destination': 'project',
                    'apu_any_level': True, 'planning_by_content': True,
                    'line_ids': [Command.create({
                        'sequence': 10 * index, 'name': level_name, 'role': role,
                        'is_billable': role == 'space',
                        'stage_ids': [Command.set(stages.ids)] if role == 'space' else False,
                    }) for index, (level_name, role) in enumerate(levels, start=1)],
                })
            bind(template, 'level_template_works_prof%s' % depth)
            profile = Profile.search(['|', ('code', '=', code), ('name', '=', name)], limit=1)
            if not profile:
                profile = Profile.create({
                    'name': name, 'code': code, 'sequence': 10 + depth,
                    'description': self.env._(
                        'Constructoras con %s niveles: especialidad, sub-especialidad, partida '
                        'y subpartidas, con el APU en el nivel que defina el proyecto.', depth),
                    'level_template_id': template.id,
                    'stage_ids': [Command.set(stages.ids)],
                    'default_stage_id': base.default_stage_id.id if base else False,
                    'resource_type_ids': [Command.set(base.resource_type_ids.ids)] if base else [],
                    'module_ids': [Command.set(base.module_ids.ids)] if base else [],
                    'analytic_plan_names': ', '.join(level for level, _role in levels),
                    'rework_reason_names': base.rework_reason_names if base else False,
                    # Las funciones de construcción (M120-07): las del perfil base.
                    **{'feature_%s' % feature: base['feature_%s' % feature]
                       for feature in FEATURES if base},
                    'feature_measurement': False,
                    # Paquete 26, CR-201: quien registra no valida, como el perfil base.
                    'feature_progress_other_validator':
                        base.feature_progress_other_validator if base else True,
                    'parameter_ids': [Command.create({'name': param.name, 'value': param.value})
                                      for param in base.parameter_ids] if base else [],
                })
            bind(profile, 'profile_construction_prof%s' % depth)
        return True

    @api.model
    def _assign_legacy_companies(self):
        """Actualización a la v1.7 (migración de Allcenter): antes del paquete
        el planificador solo servía para mobiliario, así que una compañía sin
        perfil que ya tiene obras o tipologías pasa al perfil Mobiliario, y sus
        obras con ella. No toca su plantilla, sus parámetros ni los módulos (los
        puentes ya se instalaron en la v30): lo que usaba sigue igual, y una
        obra sin plantilla conserva el árbol clásico. Devuelve las compañías."""
        profile = self.env.ref('al_construction_planner.profile_furniture',
                               raise_if_not_found=False)
        if not profile:
            return self.env['res.company']
        Project = self.env['project.project'].with_context(active_test=False)
        Typology = self.env['construction.typology'].with_context(active_test=False)
        companies = self.env['res.company'].with_context(active_test=False).search(
            [('construction_profile_id', '=', False)]).filtered(
            lambda company: Project.search_count(
                [('company_id', '=', company.id), ('is_construction_site', '=', True)], limit=1)
            or Typology.search_count([('company_id', '=', company.id)], limit=1))
        if not companies:
            return companies
        profile.stage_ids.filtered(lambda r: not r.active).active = True
        profile.resource_type_ids.filtered(lambda r: not r.active).active = True
        companies.construction_profile_id = profile
        # Por SQL: con el ORM, el perfil recalcularía la plantilla de las obras
        # que no tienen una y les cambiaría el árbol.
        self.env.cr.execute(SQL("""
            UPDATE project_project SET construction_profile_id = %s
             WHERE construction_profile_id IS NULL AND is_construction_site
               AND company_id = ANY(%s)
        """, profile.id, companies.ids))
        # Las obras sin compañía, si todas las compañías quedan con este perfil
        # (Allcenter es una sola compañía); con perfiles distintos no hay a
        # cuál atribuirlas.
        all_companies = self.env['res.company'].with_context(active_test=False).search([])
        if all(company.construction_profile_id == profile for company in all_companies):
            self.env.cr.execute(SQL("""
                UPDATE project_project SET construction_profile_id = %s
                 WHERE construction_profile_id IS NULL AND is_construction_site
                   AND company_id IS NULL
            """, profile.id))
        Project.invalidate_model(['construction_profile_id'])
        return companies

    # ------------------------------------------------------------------
    # Exportar e importar
    # ------------------------------------------------------------------
    def _export_data(self):
        self.ensure_one()
        template = self.level_template_id
        return {
            'format': 'al_construction_planner.profile/1',
            'code': self.code, 'name': self.name, 'description': self.description or '',
            'note': self.note or '',
            'level_template': {
                'name': template.name,
                'purchase_destination': template.purchase_destination,
                'lines': [{
                    'sequence': line.sequence, 'name': line.name, 'role': line.role,
                    'has_recipe': line.has_recipe, 'is_measured': line.is_measured,
                    'is_billable': line.is_billable, 'receives_progress': line.receives_progress,
                    'measure_uom': line.measure_uom_id.get_external_id().get(
                        line.measure_uom_id.id) if line.measure_uom_id else False,
                    'stages': line.stage_ids.mapped('code'),
                } for line in template.line_ids.sorted('sequence')],
            },
            'stages': [{
                'code': stage.code, 'name': stage.name, 'sequence': stage.sequence,
                'number': stage.number or False, 'parent': stage.parent_id.code or False,
                'aliases': stage.alias_names or False,
                'kind': stage.kind, 'production_consumption': stage.production_consumption,
                'previous': stage.previous_stage_id.code or False,
                'duration_days': stage.duration_days, 'color': stage.color or False,
            } for stage in self.env['construction.stage']._tree_sorted(self.stage_ids)],
            'resource_types': [{
                'code': rtype.code, 'name': rtype.name, 'sequence': rtype.sequence,
                'behavior': rtype.behavior, 'supply_method': rtype.supply_method,
            } for rtype in self.resource_type_ids],
            'modules': self.module_ids.mapped('name'),
            'features': {'control': self.feature_control, 'progress': self.feature_progress,
                         'measurement': self.feature_measurement,
                         'progress_other_validator': self.feature_progress_other_validator},
            'parameters': {param.name: param.value for param in self.parameter_ids},
            'analytic_plans': self.analytic_plan_names or '',
            'rework_reasons': [name.strip() for name in
                               (self.rework_reason_names or '').splitlines() if name.strip()],
        }

    def action_export(self):
        self.ensure_one()
        content = json.dumps(self._export_data(), ensure_ascii=False, indent=2)
        attachment = self.env['ir.attachment'].create({
            'name': 'perfil_%s.json' % self.code,
            'datas': base64.b64encode(content.encode()),
            'mimetype': 'application/json',
            'res_model': self._name, 'res_id': self.id,
        })
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': '/web/content/%s?download=true' % attachment.id}

    @api.model
    def _import_data(self, data):
        """Crea o actualiza el perfil (por su código) con su plantilla, sus
        etapas y sus tipos de recurso (por su código)."""
        if data.get('format') != 'al_construction_planner.profile/1':
            raise UserError(self.env._('El archivo no es un perfil del planificador.'))
        Stage = self.env['construction.stage'].with_context(active_test=False)
        Type = self.env['construction.resource.type'].with_context(active_test=False)
        stages = Stage
        for vals in data.get('stages', []):
            stage = Stage.search([('code', '=', vals['code'])], limit=1)
            values = {key: vals[key] for key in ('name', 'sequence', 'kind',
                                                 'production_consumption', 'duration_days')
                      if key in vals}
            for key, field in (('color', 'color'), ('number', 'number'), ('aliases', 'alias_names')):
                if vals.get(key):
                    values[field] = vals[key]
            stage = stage.write(values) and stage if stage else Stage.create(
                dict(values, code=vals['code']))
            stages |= stage
        for vals in data.get('stages', []):
            stage = Stage.search([('code', '=', vals['code'])])
            if vals.get('previous'):
                stage.previous_stage_id = Stage.search([('code', '=', vals['previous'])], limit=1)
            if vals.get('parent') and stage.parent_id.code != vals['parent']:
                stage.parent_id = Stage.search([('code', '=', vals['parent'])], limit=1)
        types = Type
        for vals in data.get('resource_types', []):
            rtype = Type.search([('code', '=', vals['code'])], limit=1)
            values = {key: vals[key] for key in ('name', 'sequence', 'behavior', 'supply_method')}
            rtype = rtype.write(values) and rtype if rtype else Type.create(
                dict(values, code=vals['code']))
            types |= rtype
        template_data = data['level_template']
        Template = self.env['construction.level.template'].with_context(active_test=False)
        template = Template.search([('name', '=', template_data['name'])], limit=1)
        lines = [Command.create({
            'sequence': line['sequence'], 'name': line['name'], 'role': line['role'],
            'has_recipe': line['has_recipe'], 'is_measured': line['is_measured'],
            'is_billable': line['is_billable'], 'receives_progress': line['receives_progress'],
            'measure_uom_id': self.env.ref(line['measure_uom']).id if line.get('measure_uom')
            else False,
            'stage_ids': [Command.set(Stage.search([('code', 'in', line.get('stages', []))]).ids)],
        }) for line in template_data['lines']]
        if not template:
            template = Template.create({
                'name': template_data['name'], 'line_ids': lines,
                'purchase_destination': template_data.get('purchase_destination', 'general')})
        elif not template.line_ids:
            template.write({'line_ids': lines})
        modules = self.env['ir.module.module'].search([('name', 'in', data.get('modules', []))])
        values = {
            'name': data['name'], 'description': data.get('description') or False,
            'note': data.get('note') or False,
            'level_template_id': template.id,
            'stage_ids': [Command.set(stages.ids)],
            'resource_type_ids': [Command.set(types.ids)],
            'module_ids': [Command.set(modules.ids)],
            'feature_control': data.get('features', {}).get('control', True),
            'feature_progress': data.get('features', {}).get('progress', True),
            'feature_measurement': data.get('features', {}).get(
                'measurement', data.get('features', {}).get('progress', True)),
            'analytic_plan_names': data.get('analytic_plans') or False,
            'rework_reason_names': '\n'.join(data.get('rework_reasons') or []) or False,
            'parameter_ids': [Command.clear()] + [
                Command.create({'name': name, 'value': value})
                for name, value in data.get('parameters', {}).items()],
        }
        # Paquete 26, CR-201: un archivo anterior no la trae y no la cambia.
        if 'progress_other_validator' in data.get('features', {}):
            values['feature_progress_other_validator'] = \
                data['features']['progress_other_validator']
        profile = self.with_context(active_test=False).search([('code', '=', data['code'])])
        if profile:
            profile.write(values)
        else:
            profile = self.create(dict(values, code=data['code']))
        return profile


class ConstructionVerticalProfileParameter(models.Model):
    _name = 'construction.vertical.profile.parameter'
    _description = 'Parámetro del perfil de vertical'
    _order = 'profile_id, name'

    profile_id = fields.Many2one(
        'construction.vertical.profile', string='Perfil', required=True, ondelete='cascade',
        index=True)
    name = fields.Char(string='Campo de la compañía', required=True,
                       help='Nombre técnico (p. ej. construction_week_start_day).')
    value = fields.Char(string='Valor', required=True,
                        help='Tal como se guarda: «3», «week», «5.0». Un registro, por su '
                             'xmlid.')
    label = fields.Char(string='Parámetro', compute='_compute_label')

    @api.depends('name')
    def _compute_label(self):
        company_fields = self.env['res.company']._fields
        for param in self:
            field = company_fields.get(param.name)
            param.label = field.string if field else self.env._('(no instalado)')

    def _value(self):
        """El valor con el tipo del campo de la compañía."""
        self.ensure_one()
        field = self.env['res.company']._fields.get(self.name)
        if not field:
            return self.value
        if field.type in ('integer',):
            return int(self.value)
        if field.type in ('float', 'monetary'):
            return float(self.value)
        if field.type == 'boolean':
            return self.value.lower() in ('1', 'true', 'sí', 'si')
        if field.type == 'many2one':
            return self.env.ref(self.value).id if '.' in self.value else int(self.value)
        return self.value


class ConstructionProfileApplyWizard(models.TransientModel):
    """Confirmación de «Aplicar el perfil» (v1.8, M18-01): qué menús,
    funciones y parámetros cambian, con aviso si la compañía ya tiene obras."""
    _name = 'construction.profile.apply.wizard'
    _description = 'Aplicar perfil de vertical'

    profile_id = fields.Many2one(
        'construction.vertical.profile', string='Perfil', required=True, ondelete='cascade')
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, default=lambda self: self.env.company)
    site_count = fields.Integer(string='Obras de la compañía', compute='_compute_changes')
    changes_html = fields.Html(string='Qué cambia', compute='_compute_changes', sanitize=False)

    @api.depends('profile_id', 'company_id')
    def _compute_changes(self):
        Project = self.env['project.project'].with_context(active_test=False)
        for wizard in self:
            wizard.site_count = Project.search_count([
                ('is_construction_site', '=', True),
                ('company_id', 'in', [wizard.company_id.id, False])])
            rows = wizard.profile_id._get_apply_changes(wizard.company_id) \
                if wizard.profile_id else []
            if not rows:
                wizard.changes_html = Markup('<p class="text-success">%s</p>') % self.env._(
                    'La compañía ya tiene la configuración del perfil: no cambia nada.')
                continue
            body = Markup('').join(
                Markup('<tr><td>%s</td><td>%s</td><td>%s</td><td class="text-muted">%s</td></tr>')
                % row for row in rows)
            wizard.changes_html = Markup(
                '<table class="table table-sm o_construction_profile_changes"><thead><tr>'
                '<th>%s</th><th>%s</th><th>%s</th><th>%s</th></tr></thead><tbody>%s</tbody>'
                '</table>') % (self.env._('Qué'), self.env._('Ahora'), self.env._('Después'),
                               self.env._('Menús y efecto'), body)

    def action_confirm(self):
        self.ensure_one()
        return self.profile_id.with_company(self.company_id).action_apply()


class ConstructionProfileImportWizard(models.TransientModel):
    _name = 'construction.profile.import.wizard'
    _description = 'Importar perfil de vertical'

    file = fields.Binary(string='Perfil (JSON)', required=True)
    filename = fields.Char(string='Nombre del archivo')

    def action_import(self):
        self.ensure_one()
        try:
            data = json.loads(base64.b64decode(self.with_context(bin_size=False).file))
        except ValueError as exc:
            raise UserError(self.env._('El archivo no es un JSON válido.')) from exc
        profile = self.env['construction.vertical.profile']._import_data(data)
        return {'type': 'ir.actions.act_window', 'res_model': profile._name,
                'res_id': profile.id, 'view_mode': 'form'}
