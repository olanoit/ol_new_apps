# -*- coding: utf-8 -*-
"""Paquete 1.27, M127-06: tablero de requerimientos de fabricación en bloque.

La etapa sale de los documentos (análisis, orden de corte, muebles y su
estado en obra); la tarjeta no se arrastra. Las cifras de la tarjeta (plan,
real, desvío, avance y siguiente paso) se calculan al leerla."""
from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools.misc import format_date

from odoo.addons.al_construction_planner.models.common import can_see_amounts

from .global_order_config import MODULE

BOARD_STAGES = [
    ('analysis', 'Análisis'),
    ('cut', 'Corte'),
    ('pieces', 'Despacho de piezas'),
    ('assembly', 'Armado'),
    ('stock', 'En almacén'),
    ('install', 'Instalación'),
    ('closed', 'Cerrado'),
]
#: Columnas del tablero; «Cerrado» solo aparece al quitar «Abiertos».
BOARD_COLUMNS = [key for key, _label in BOARD_STAGES[:-1]]
#: Nombre corto de la etapa en los chips del Inicio.
CHIP_LABELS = {
    'analysis': ('análisis', 'análisis'), 'cut': ('corte', 'corte'),
    'pieces': ('despacho', 'despacho'), 'assembly': ('armado', 'armado'),
    'stock': ('almacén', 'almacén'), 'install': ('instalación', 'instalación'),
}
BOARD_STATUS = [
    ('analysis', 'En análisis'),
    ('pending', 'Por aprobar desvío'),
    ('alert', 'Aviso a jefatura'),
    ('approved', 'Aprobado'),
]
#: Estados del mueble en el flujo de piezas, antes de llegar al armado o a obra.
PIECE_STATES = {'waiting', 'cut', 'received', 'dispatched', 'incomplete', 'damaged'}
INSTALLED = ('installed', 'delivered')
BOARD_ACTION = MODULE + '.action_construction_request_board'


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    board_stage = fields.Selection(
        BOARD_STAGES, string='Etapa', compute='_compute_board_stage', store=True,
        group_expand='_expand_board_stages', index=True,
        help='Sale de los documentos: análisis, orden de corte, despacho y recepción de las '
             'piezas, armado, almacén e instalación en obra.')
    board_title = fields.Char(string='Obra · piso', compute='_compute_board')
    board_status = fields.Selection(BOARD_STATUS, string='Estado del análisis',
                                    compute='_compute_board')
    board_detail = fields.Char(string='Datos', compute='_compute_board')
    board_pieces = fields.Integer(string='N.º de piezas', compute='_compute_board')
    board_see_amounts = fields.Boolean(compute='_compute_board')
    board_has_real = fields.Boolean(string='Tiene real', compute='_compute_board')
    board_plan = fields.Monetary(string='Plan', compute='_compute_board',
                                 currency_field='currency_id')
    board_real = fields.Monetary(string='Real', compute='_compute_board',
                                 currency_field='currency_id')
    board_pct = fields.Float(string='Desvío', compute='_compute_board')
    board_plan_qty = fields.Float(string='Plan (planchas)', compute='_compute_board')
    board_real_qty = fields.Float(string='Real (planchas)', compute='_compute_board')
    board_pct_qty = fields.Float(string='Desvío en planchas', compute='_compute_board')
    board_over_count = fields.Integer(string='Materiales sobre la tolerancia',
                                      compute='_compute_board')
    board_tolerance = fields.Float(compute='_compute_board')
    board_progress = fields.Float(string='Avance', compute='_compute_board')
    board_progress_text = fields.Char(string='Avance de la etapa', compute='_compute_board')
    board_next = fields.Char(string='Siguiente paso', compute='_compute_board')
    board_over = fields.Boolean(string='Excede el plan', compute='_compute_board',
                                search='_search_board_over')
    board_mine = fields.Boolean(string='Mis obras', compute='_compute_board',
                                search='_search_board_mine')

    # ------------------------------------------------------------------
    # Etapa
    # ------------------------------------------------------------------
    @api.model
    def _expand_board_stages(self, stages, domain):
        return BOARD_COLUMNS

    @api.depends('state', 'is_global', 'analysis_state', 'global_cut_id.state',
                 'unit_ids.state', 'unit_ids.needs_assembly', 'production_ids.state',
                 'space_task_ids.construction_unit_state')
    def _compute_board_stage(self):
        for request in self:
            request.board_stage = request._board_stage_value()

    def _board_stage_value(self):
        self.ensure_one()
        request = self.sudo()
        if request.state == 'cancel':
            return 'closed'
        if not request.is_global:
            return request._board_stage_by_orders()
        if request.analysis_state in ('analysis', 'pending'):
            return 'analysis'
        cut = request.global_cut_id
        if not cut or cut.state != 'done':
            return 'cut'
        units = request.unit_ids
        states = set(units.mapped('state'))
        if not states or states & PIECE_STATES:
            return 'pieces'
        if any(u.needs_assembly and u.state in ('arrived', 'assembling') for u in units):
            return 'assembly'
        if states - {'site'}:
            return 'stock'
        return 'install' if request._board_to_install() else 'closed'

    def _board_stage_by_orders(self):
        """Requerimiento por orden de fabricación: corte, armado o almacén
        según sus órdenes."""
        orders = self.production_ids.filtered(lambda o: o.state != 'cancel')
        if self.state == 'done' or (orders and all(o.state == 'done' for o in orders)):
            return 'closed' if self.state == 'done' else 'stock'
        cut = self.cut_production_ids.filtered(lambda o: o.state not in ('done', 'cancel'))
        return 'cut' if cut or not orders else 'assembly'

    def _board_to_install(self):
        """Muebles en obra sin instalar. Si la obra no registra instalación
        (ningún mueble del requerimiento lleva estado de avance), se cierra al
        despachar."""
        spaces = self.space_task_ids
        if not any(spaces.mapped('construction_unit_state')):
            return False
        return bool(spaces.filtered(lambda s: s.construction_unit_state not in INSTALLED))

    # ------------------------------------------------------------------
    # Tarjeta
    # ------------------------------------------------------------------
    @api.depends_context('uid')
    def _compute_board(self):
        see_amounts = can_see_amounts(self.env)
        mine = self._board_my_project_ids()
        for request in self:
            request.update(request._board_values(see_amounts, mine))

    def _board_values(self, see_amounts, mine):
        values = dict.fromkeys((
            'board_title', 'board_status', 'board_detail', 'board_next', 'board_progress_text'), False)
        values.update(dict.fromkeys((
            'board_plan', 'board_real', 'board_pct', 'board_plan_qty', 'board_real_qty',
            'board_pct_qty', 'board_progress', 'board_tolerance'), 0.0))
        values.update(board_pieces=0, board_over_count=0, board_has_real=False,
                      board_over=False, board_see_amounts=see_amounts,
                      board_mine=self.project_id.id in mine)
        if not self.is_global or not self.id:
            return values
        request = self.sudo()
        versus = request._versus_by_stage()
        # Paquete 1.31, M131-02: las cifras suman el corte y el armado.
        total = versus['all']
        boards = [r for r in versus['rows'] if r.get('kind') == 'board']
        plan_qty = sum(r['plan'] for r in boards)
        real_qty = sum(r['real'] for r in boards)
        has_real = versus['origin'] != 'none' or bool(
            versus['blocks'][1:] and versus['blocks'][1]['over'])
        over = total['over'] if has_real else 0
        status = request.analysis_state or 'approved'
        if request.assembly_deviation_state == 'pending':
            status = 'pending'
        if status == 'approved' and request.analysis_alert:
            status = 'alert'
        values.update({
            'board_title': request._title(), 'board_status': status, 'board_has_real': has_real,
            'board_pieces': int(sum(request.piece_ids.mapped('qty'))),
            'board_plan': total['plan_amount'] if see_amounts else 0.0,
            'board_real': total['real_amount'] if see_amounts else 0.0,
            'board_pct': total['pct'] if see_amounts else 0.0,
            'board_plan_qty': plan_qty, 'board_real_qty': real_qty,
            'board_pct_qty': (real_qty - plan_qty) / plan_qty * 100 if plan_qty
            else (100.0 if real_qty else 0.0),
            'board_over_count': over, 'board_over': bool(over),
            'board_tolerance': versus['tolerance'],
            'board_detail': request._board_detail(values_pieces=request.piece_ids),
        })
        values.update(request._board_progress())
        values['board_next'] = request._board_next()
        return values

    def _board_detail(self, values_pieces):
        count = len(self.space_task_ids)
        parts = [self.name, '%s %s' % (count, self._noun(count))]
        pieces = int(sum(values_pieces.mapped('qty')))
        if pieces:
            parts.append(self.env._('%s piezas', pieces))
        needed = self.date_cut or self._needed_date()
        if needed:
            parts.append(self.env._('para el %s', format_date(
                self.env, needed, date_format='dd/MM')))
        return ' · '.join(parts)

    def _board_progress(self):
        """{'board_progress': 0 a 100, 'board_progress_text': texto} de la
        etapa en que está."""
        stage = self.board_stage
        units = self.unit_ids
        noun = self._noun
        if stage == 'analysis':
            origin = self._real_origin()[0]
            return {'board_progress_text': {
                'breakdown': self.env._('Real del despiece'),
                'manual': self.env._('Real registrado a mano'),
            }.get(origin, self.env._('Material real por cargar')), 'board_progress': 0.0}
        if stage == 'cut':
            cut = self.global_cut_id
            if cut.construction_cut_started:
                return {'board_progress_text': self.env._(
                    'Cortando desde %s', self._moment_label(cut.construction_cut_started)),
                    'board_progress': 50.0}
            if cut and self._stage_state('cut') == 'delivered':
                return {'board_progress_text': self.env._('Material entregado a corte'),
                        'board_progress': 25.0}
            return {'board_progress_text': self.env._('Corte por iniciar'), 'board_progress': 0.0}
        if stage == 'pieces':
            done = units.filtered(lambda u: u.state not in PIECE_STATES)
            return self._board_ratio(self.env._('Recibidos'), len(done), len(units), noun)
        if stage == 'assembly':
            own = units.filtered('needs_assembly')
            done = own.filtered(lambda u: u.state in ('assembled', 'stock', 'site'))
            return self._board_ratio(self.env._('Armados'), len(done), len(own))
        if stage == 'stock':
            done = units.filtered(lambda u: u.state == 'site')
            return self._board_ratio(self.env._('En obra'), len(done), len(units), noun)
        if stage == 'install':
            spaces = self.space_task_ids
            done = spaces.filtered(lambda s: s.construction_unit_state in INSTALLED)
            return self._board_ratio(self.env._('Instalados'), len(done), len(spaces), noun)
        return {'board_progress_text': False, 'board_progress': 100.0}

    def _board_ratio(self, label, done, total, noun=None):
        text = self.env._('%(label)s %(done)s de %(total)s', label=label, done=done, total=total)
        if noun:
            text = '%s %s' % (text, noun(total))
        return {'board_progress_text': text,
                'board_progress': 100.0 * done / total if total else 0.0}

    def _board_next(self):
        """«Siguiente paso · quién»."""
        stage, units = self.board_stage, self.unit_ids
        states = set(units.mapped('state'))
        plant, store, head = (self.env._('planta'), self.env._('almacén'),
                              self.env._('jefatura'))
        if stage == 'analysis':
            if self.analysis_state == 'pending':
                return '%s · %s' % (self.env._('Aprobar desvío'), head)
            return '%s · %s' % (self.env._('Aprobar requerimiento'), plant)
        if stage == 'cut':
            cut = self.global_cut_id
            if not cut:
                return '%s · %s' % (self.env._('Pedir para corte'), plant)
            if self._stage_state('cut') != 'delivered' and not cut.construction_cut_started:
                return '%s · %s' % (self.env._('Entregar material'), store)
            if cut.construction_cut_started:
                return '%s · %s' % (self.env._('Terminar corte'), plant)
            return '%s · %s' % (self.env._('Iniciar corte'), plant)
        if stage == 'pieces':
            if states & {'cut', 'waiting'}:
                return '%s · %s' % (self.env._('Recibir piezas'), store)
            if 'received' in states:
                return '%s · %s' % (self.env._('Despachar piezas'), store)
            if states & {'incomplete', 'damaged'}:
                return '%s · %s' % (self.env._('Resolver piezas'), plant)
            return '%s · %s' % (self.env._('Recibir en armado'), store)
        if stage == 'assembly':
            return '%s · %s' % (self.env._('Armar'), self.env._('armado'))
        if stage == 'stock':
            if 'assembled' in states:
                return '%s · %s' % (self.env._('Recibir muebles terminados'), store)
            return '%s · %s' % (self.env._('Despachar a obra'), store)
        if stage == 'install':
            return '%s · %s' % (self.env._('Instalar'), self.env._('obra'))
        return False

    # ------------------------------------------------------------------
    # Filtros
    # ------------------------------------------------------------------
    def _board_my_project_ids(self):
        Project = self.env['project.project']
        return set(Project.search(Project._construction_supervised_domain(self.env.user)).ids)

    def _search_board_mine(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            return NotImplemented
        mine = list(self._board_my_project_ids())
        positive = (operator == '=') == value
        return [('project_id', 'in' if positive else 'not in', mine)]

    def _search_board_over(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            return NotImplemented
        candidates = self.search([('is_global', '=', True), ('board_stage', '!=', 'closed')])
        over = [r.id for r in candidates if r.sudo()._board_is_over()]
        positive = (operator == '=') == value
        return [('id', 'in' if positive else 'not in', over)]

    def _board_is_over(self):
        versus = self._versus_by_stage()
        if versus['origin'] == 'none':
            # Sin real del corte cuenta lo cargado para armado (M131-02).
            return any(block['over'] for block in versus['blocks'][1:])
        return bool(versus['all']['over'])

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def action_open_board_work(self):
        """Clic en la tarjeta o la fila: la vista de trabajo en solo lectura,
        en el versus. Fuera del bloque, el formulario."""
        self.ensure_one()
        if not self.is_global:
            return self.get_native_action()
        action = self.action_open_work()
        action['context'] = dict(action.get('context') or {}, construction_board_readonly=True)
        action['params'] = dict(action.get('params') or {}, readonly=True)
        return action

    @api.model
    def get_board_columns(self):
        """Títulos y subtítulos de las columnas; el nombre de la planta sale
        del tipo de operación de cada etapa."""
        labels = dict(BOARD_STAGES)
        cut_plant = self._board_plant('cut')
        assembly_plant = self._board_plant('assembly')
        subtitles = {
            'analysis': self.env._('material real y aprobación'),
            'cut': self.env._('planta de corte (%s)', cut_plant) if cut_plant
            else self.env._('planta de corte'),
            'pieces': self.env._('a armado u obra'),
            'assembly': self.env._('planta de armado (%s)', assembly_plant) if assembly_plant
            else self.env._('planta de armado'),
            'stock': self.env._('listo para obra'),
            'install': self.env._('en obra'),
            'closed': '',
        }
        return {'columns': {key: {'title': labels[key], 'subtitle': subtitles[key]}
                            for key in labels},
                'see_amounts': can_see_amounts(self.env)}

    @api.model
    def _board_plant(self, stage):
        """Nombre de la planta de una etapa, del almacén del tipo de operación
        de la cadena de producción: la primera planta corta, la siguiente arma."""
        company = self.env.company
        chain = self.env['construction.stage'].sudo()._production_chain(company)
        stages = chain[:1] if stage == 'cut' else chain[1:2]
        picking_type = stages.with_company(company).production_picking_type_id
        return self._warehouse_name(picking_type.warehouse_id) if picking_type else ''

    # ------------------------------------------------------------------
    # Inicio del planificador
    # ------------------------------------------------------------------
    @api.model
    def _board_project_band(self, project):
        """Franja «Producción» de una obra en el Inicio (M127-06, punto 7), o
        ``False`` si no tiene requerimientos en bloque abiertos."""
        requests = self.search([('project_id', '=', project.id), ('is_global', '=', True),
                                ('board_stage', 'not in', ('closed', False))])
        if not requests:
            return False
        counts = {}
        for request in requests:
            counts[request.board_stage] = counts.get(request.board_stage, 0) + 1
        chips = ['%s %s' % (counts[key], CHIP_LABELS[key][0]) for key in BOARD_COLUMNS
                 if counts.get(key)]
        see_amounts = can_see_amounts(self.env)
        pending = requests.filtered(lambda r: 'pending' in (
            r.analysis_state, r.assembly_deviation_state))
        informed = requests.filtered(lambda r: r.analysis_state == 'approved' and r.analysis_alert) - pending
        # Sobre la tolerancia sin aviso: aprobado antes del paso de análisis o
        # con el desvío aprobado en la orden.
        silent = (requests - pending - informed).filtered(lambda r: r.sudo()._board_is_over())
        tone, text = 'green', self.env._('Sin desvíos')
        for group, kind in ((pending, 'red'), (informed, 'amber'), (silent, 'over')):
            if not group:
                continue
            tone = 'amber' if kind == 'over' else kind
            if see_amounts:
                plan = sum(r._versus_by_stage()['all']['plan_amount'] for r in group.sudo())
                real = sum(r._versus_by_stage()['all']['real_amount'] for r in group.sudo())
                pct = '%+.1f %%' % ((real - plan) / plan * 100 if plan else 0.0)
                noun = self.env._('requerimiento') if len(group) == 1 \
                    else self.env._('requerimientos')
                if kind == 'red':
                    text = self.env._('%(count)s %(noun)s %(pct)s: por aprobar desvío',
                                      count=len(group), noun=noun, pct=pct)
                elif kind == 'amber':
                    text = self.env._('%(count)s %(noun)s %(pct)s sobre el plan (se informó)',
                                      count=len(group), noun=noun, pct=pct)
                else:
                    text = self.env._('%(count)s %(noun)s %(pct)s sobre el plan',
                                      count=len(group), noun=noun, pct=pct)
            else:
                over = sum(r._versus_by_stage()['all']['over'] for r in group.sudo())
                text = self.env._('1 material sobre la tolerancia') if over == 1 else \
                    self.env._('%s materiales sobre la tolerancia', over)
            break
        action = self.env['ir.actions.act_window']._for_xml_id(BOARD_ACTION)
        action['context'] = {'search_default_open': 1, 'search_default_project_id': project.id}
        return {'key': 'production', 'label': self.env._('Producción'), 'chips': chips,
                'text': text, 'tone': tone, 'action': action}


class ConstructionPlannerHome(models.AbstractModel):
    _inherit = 'construction.planner.home'

    @api.model
    def _work_bands(self, project, plan):
        bands = super()._work_bands(project, plan)
        Request = self.env['construction.manufacturing.request']
        if self.env.company.construction_global_order and Request.has_access('read'):
            band = Request._board_project_band(project)
            if band:
                bands.append(band)
        return bands
