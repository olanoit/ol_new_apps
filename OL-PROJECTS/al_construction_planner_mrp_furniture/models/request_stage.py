# -*- coding: utf-8 -*-
"""Etapas del requerimiento de fabricación (paquete 1.34, M134-06): por
compañía, con su nombre, su subtítulo y si abre plegada en Manufactura. Las de
planta tienen su regla aquí; las de obra salen del catálogo de etapas del
planificador."""
from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import UserError

STAGE_KEYS = [
    ('analysis', 'Por aprobar'), ('cut', 'Corte'), ('cut_packing', 'Packing de piezas'),
    ('transfer', 'Traslado'), ('assembly', 'Armado'), ('assembly_packing', 'Packing de muebles'),
    ('site_dispatch', 'Despacho a obra'), ('site', 'Obra'), ('closed', 'Cerrado'),
]
KINDS = {'analysis': 'control', 'cut': 'production', 'cut_packing': 'logistics',
         'transfer': 'logistics', 'assembly': 'production', 'assembly_packing': 'logistics',
         'site_dispatch': 'logistics', 'closed': 'control'}
PACKINGS = ('cut_packing', 'assembly_packing')
#: Lo que se guarda en la fila de una etapa apagada pasa a la anterior.
PREVIOUS = {'cut_packing': 'cut', 'assembly_packing': 'assembly'}
#: Etapas de obra: después de las de planta y antes de «Cerrado».
SITE_SEQUENCE, CLOSED_SEQUENCE = 1000, 99999


class ConstructionRequestStage(models.Model):
    _name = 'construction.request.stage'
    _description = 'Etapa del requerimiento de fabricación'
    _order = 'sequence, id'
    _fold_name = 'board_folded'

    name = fields.Char(string='Etapa', compute='_compute_name', inverse='_inverse_name')
    custom_name = fields.Char(string='Nombre propio')
    subtitle = fields.Char(string='Subtítulo', compute='_compute_name', inverse='_inverse_subtitle')
    custom_subtitle = fields.Char(string='Subtítulo propio')
    key = fields.Selection(STAGE_KEYS, string='Regla', required=True, readonly=True)
    stage_id = fields.Many2one(
        'construction.stage', string='Etapa del planificador', readonly=True, ondelete='cascade')
    kind = fields.Selection(
        [('production', 'Producción'), ('logistics', 'Logística'), ('control', 'Control')],
        string='Tipo', compute='_compute_kind')
    sequence = fields.Integer(string='Orden', readonly=True)
    enabled = fields.Boolean(
        string='Activa', default=True,
        help='Solo se apagan los packing: su contenido pasa a la etapa anterior.')
    can_disable = fields.Boolean(compute='_compute_kind')
    folded = fields.Boolean(
        string='Plegada', help='Abre plegada en Manufactura; cada usuario puede cambiarlo.')
    board_folded = fields.Boolean(compute='_compute_board_folded')
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, readonly=True, index=True,
        ondelete='cascade')

    _unique_stage = models.Constraint(
        'UNIQUE NULLS NOT DISTINCT (company_id, key, stage_id)',
        'Esa etapa ya está en la lista de la compañía.')

    @api.depends('custom_name', 'custom_subtitle', 'key', 'stage_id.name', 'company_id')
    @api.depends_context('lang')
    def _compute_name(self):
        plants = {}
        for stage in self:
            company = stage.company_id
            if company not in plants:
                Request = self.env['construction.manufacturing.request'].with_company(company)
                plants[company] = {part: Request._board_plant(part) for part in ('cut', 'assembly')}
            name, subtitle = stage._default_texts(**plants[company])
            stage.name = stage.custom_name or name
            stage.subtitle = stage.custom_subtitle or subtitle

    def _default_texts(self, cut, assembly):
        """El nombre de la planta sale del tipo de operación de la etapa."""
        self.ensure_one()
        env = self.env
        if self.key == 'site':
            return self.stage_id.name, env._('Obra')
        assembly = assembly or cut
        labels = env._('Logística · bultos rotulados')
        return {
            'analysis': (env._('Por aprobar'), env._('Análisis del material')),
            'cut': (env._('Corte'), ' · '.join(filter(None, [env._('Producción'), cut]))),
            'cut_packing': (env._('Packing %s', cut) if cut else env._('Packing de piezas'), labels),
            'transfer': (
                env._('Traslado a %s', assembly) if assembly else env._('Traslado a armado'),
                env._('Logística · hasta que %s recibe', assembly or env._('armado'))),
            'assembly': (
                env._('Armado'), ' · '.join(filter(None, [env._('Producción'), assembly]))),
            'assembly_packing': (
                env._('Packing %s', assembly) if assembly else env._('Packing de muebles'), labels),
            'site_dispatch': (
                env._('Despacho a obra'), env._('Logística · hasta que la obra recibe')),
        }.get(self.key, (env._('Cerrado'), False))

    def _inverse_name(self):
        for stage in self:
            stage.custom_name = (stage.name or '').strip() or False

    def _inverse_subtitle(self):
        for stage in self:
            stage.custom_subtitle = (stage.subtitle or '').strip() or False

    @api.depends('key', 'stage_id.kind')
    def _compute_kind(self):
        for stage in self:
            stage.kind = KINDS.get(stage.key) or (
                'control' if stage.stage_id.kind == 'control' else 'production')
            stage.can_disable = stage.key in PACKINGS

    @api.depends('folded', 'key')
    @api.depends_context('construction_board_site')
    def _compute_board_folded(self):
        """En Planificación de obra, las de obra abren desplegadas."""
        for stage in self:
            stage.board_folded = stage.folded and not (
                stage.key == 'site' and self.env.context.get('construction_board_site'))

    @api.constrains('enabled')
    def _check_enabled(self):
        if self.filtered(lambda s: not s.enabled and s.key not in PACKINGS):
            raise UserError(self.env._('Solo se pueden apagar las etapas de packing.'))

    def write(self, vals):
        res = super().write(vals)
        if 'enabled' in vals:
            self._recompute_open(self.company_id)
        return res

    @api.model
    def _recompute_open(self, companies):
        """La etapa de los requerimientos abiertos, otra vez."""
        # sudo: la configuración cambia el tablero de todos.
        Request = self.env['construction.manufacturing.request'].sudo()
        requests = Request.search([('company_id', 'in', companies.ids), '|',
                                   ('board_stage', '=', False), ('board_stage', '!=', 'closed')])
        names = ['board_stage', 'board_stage_id', 'date_needed']
        for name in names:
            self.env.add_to_compute(Request._fields[name], requests)
        requests._recompute_recordset(names)

    # ------------------------------------------------------------------
    # Filas de la compañía
    # ------------------------------------------------------------------
    @api.model
    def _site_stages(self, project):
        """Las del catálogo que van después de la producción, de ejecución en
        campo o de control, en su orden."""
        # sudo: el catálogo lo lee el planificador; la planta puede no serlo.
        Stage = self.env['construction.stage'].sudo()
        offered = Stage._offered_stages(project)
        made = Stage.with_context(active_test=False).search([
            ('is_group', '=', False), '|', ('kind', '=', 'production'),
            ('production_consumption', '=', True)])
        last = max((stage._tree_key() for stage in made & offered), default=[])
        return offered.filtered(
            lambda s: s.kind in ('field', 'control') and s not in made and s._tree_key() > last)

    @api.model
    def _sync(self, companies):
        """Crea las filas que faltan y pone las de obra en el orden del
        catálogo."""
        # sudo: las filas las crea el sistema; aquí se leen de cada compañía.
        Own = self.sudo()
        for company in companies:
            rows = {(row.key, row.stage_id.id): row for row in Own.search(
                [('company_id', '=', company.id)])}
            wanted = [(key, False, 10 * number, False)
                      for number, (key, _label) in enumerate(STAGE_KEYS[:-2], start=1)]
            projects = self.env['construction.manufacturing.request'].sudo().search(
                [('company_id', '=', company.id), ('is_global', '=', True)]).project_id
            site = self._site_stages(self.env['project.project'])
            for profile_projects in projects.grouped('construction_profile_id').values():
                site |= self._site_stages(profile_projects[:1])
            for number, stage in enumerate(site._tree_sorted(site)):
                wanted.append(('site', stage.id, SITE_SEQUENCE + number, True))
            wanted.append(('closed', False, CLOSED_SEQUENCE, True))
            for key, stage_id, sequence, folded in wanted:
                row = rows.get((key, stage_id))
                if not row:
                    Own.create({'company_id': company.id, 'key': key, 'stage_id': stage_id,
                                'sequence': sequence, 'folded': folded})
                elif row.sequence != sequence:
                    row.sequence = sequence

    @api.model
    def _row(self, company, key, stage=None):
        domain = [('company_id', '=', company.id), ('key', '=', key),
                  ('stage_id', '=', stage.id if stage else False)]
        row = self.sudo().search(domain, limit=1)
        if not row:
            self.with_user(SUPERUSER_ID)._sync(company)
            row = self.sudo().search(domain, limit=1)
        if not row.enabled and key in PREVIOUS:
            return self._row(company, PREVIOUS[key])
        return row

    @api.model
    def _single_plant(self, company):
        """Corte y armado en la misma planta: sin traslado y un solo packing."""
        chain = self.env['construction.stage'].sudo()._production_chain(company)[:2]
        warehouses = chain.with_company(company).production_picking_type_id.warehouse_id
        return bool(chain) and len(warehouses) == 1

    @api.model
    def _board_rows(self, company):
        """Las columnas del tablero de la compañía, en orden."""
        rows = self.sudo().search([('company_id', '=', company.id), ('enabled', '=', True),
                                   ('key', '!=', 'closed')])
        if self._single_plant(company):
            rows = rows.filtered(lambda r: r.key not in ('cut_packing', 'transfer'))
        # Las de obra del perfil de la compañía o de sus requerimientos.
        return rows.filtered(lambda r: r.key != 'site' or r.stage_id.active)


class ConstructionStage(models.Model):
    _inherit = 'construction.stage'

    @api.model_create_multi
    def create(self, vals_list):
        stages = super().create(vals_list)
        stages._sync_request_stages()
        return stages

    def write(self, vals):
        res = super().write(vals)
        if {'sequence', 'active', 'parent_id', 'kind'} & set(vals):
            self._sync_request_stages()
        return res

    def _sync_request_stages(self):
        Stage = self.env['construction.request.stage']
        # sudo: el catálogo es común; las filas son de cada compañía.
        Stage._sync(Stage.sudo().search([]).company_id)


class ConstructionVerticalProfile(models.Model):
    _inherit = 'construction.vertical.profile'

    def write(self, vals):
        res = super().write(vals)
        if 'stage_ids' in vals:
            # Una etapa agregada al perfil tiene su columna desde ese momento.
            self.env['construction.stage']._sync_request_stages()
        return res


class ResCompany(models.Model):
    _inherit = 'res.company'

    def write(self, vals):
        res = super().write(vals)
        if 'construction_profile_id' in vals or vals.get('construction_global_order'):
            self.env['construction.request.stage']._sync(self)
        return res
