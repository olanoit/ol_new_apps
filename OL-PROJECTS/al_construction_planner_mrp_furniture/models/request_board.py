# -*- coding: utf-8 -*-
"""Paquete 1.27, M127-06: tablero de requerimientos de fabricación en bloque.

La etapa sale de los documentos (análisis, orden de corte, muebles y su
estado en obra); la tarjeta no se arrastra. Las cifras de la tarjeta (plan,
real, desvío, avance y siguiente paso) se calculan al leerla.

Paquete 1.33, M133-01 y M133-07: la tarjeta dice qué requerimiento es, dónde
está y quién lo tiene, y se opera desde aquí. Sus datos se calculan aparte de
las cifras de la lista, para que el tablero no las espere."""
import re
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import html2plaintext
from odoo.tools.misc import format_date

from odoo.addons.al_construction_planner.models.common import can_see_amounts

from .global_order_config import MODULE
from .request_site import ON_SITE
from .request_stage import STAGE_KEYS

#: Las reglas de la etapa; el nombre y el orden, en «Etapas del requerimiento».
BOARD_STAGES = STAGE_KEYS
BOARD_STATUS = [
    ('analysis', 'En análisis'),
    ('pending', 'Por aprobar desvío'),
    ('alert', 'Aviso a jefatura'),
    ('approved', 'Aprobado'),
]
BOARD_PLAN_STATUS = [
    ('in', 'En plan'), ('over', 'Excede el plan'), ('none', 'Sin plan'),
    ('replacement', 'Reposición'),
]
BOARD_APPROVAL = [('pending', 'Por aprobar'), ('approved', 'Aprobado'), ('cancel', 'Cancelado')]
#: Etapas que se trabajan en la planta de corte; las demás, en la de armado.
CUT_BOARD_STAGES = ('analysis', 'cut', 'cut_packing')
#: Etapa de planta de cada estado del mueble, de la más atrasada a la última.
#: El de solo corte no se arma: al llegar sigue al packing de muebles.
UNIT_STAGES = {
    'waiting': 'cut_packing', 'cut': 'cut_packing', 'received': 'cut_packing',
    'dispatched': 'transfer', 'incomplete': 'assembly', 'damaged': 'assembly',
    'arrived': 'assembly', 'assembling': 'assembly', 'assembled': 'assembly_packing',
    'packed': 'assembly_packing', 'stock': 'assembly_packing', 'to_site': 'site_dispatch',
    'site': 'site'}
STAGE_ORDER = [key for key, _label in STAGE_KEYS]
INSTALLED = ('installed', 'delivered')
BOARD_ACTION = MODULE + '.action_construction_request_board'


class BoardMemo:
    """Lo leído una vez durante un cálculo del tablero."""
    __slots__ = ('values',)

    def __init__(self):
        self.values = {}


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    board_stage = fields.Selection(
        BOARD_STAGES, string='Regla de la etapa', compute='_compute_board_stage', store=True,
        index=True,
        help='Sale de los documentos: análisis, orden de corte, despacho y recepción de las '
             'piezas, armado, almacén e instalación en obra.')
    board_stage_id = fields.Many2one(
        'construction.request.stage', string='Etapa', compute='_compute_board_stage', store=True,
        group_expand='_expand_board_stages', index=True, ondelete='set null')
    # Paquete 1.35, M135-05: guardada, para que la base ordene el tablero.
    date_needed = fields.Date(
        string='Fecha de necesidad (orden)', compute='_compute_date_needed', store=True,
        index=True, help='La fecha confirmada de corte o, sin ella, la del plan de la obra.')
    board_passed = fields.Char(string='Muebles que ya pasaron', compute='_compute_board_card')
    board_title = fields.Char(string='Obra · piso', compute='_compute_board')
    board_status = fields.Selection(BOARD_STATUS, string='Estado del análisis',
                                    compute='_compute_board')
    board_detail = fields.Char(string='Datos', compute='_compute_board')
    board_pieces = fields.Integer(string='N.º de piezas', compute='_compute_board')
    board_see_amounts = fields.Boolean(compute='_compute_board')
    board_plan = fields.Monetary(string='Plan', compute='_compute_board',
                                 currency_field='currency_id')
    board_real = fields.Monetary(string='Real', compute='_compute_board',
                                 currency_field='currency_id')
    board_pct = fields.Float(string='Desvío', compute='_compute_board')
    board_plan_qty = fields.Float(string='Plan (planchas)', compute='_compute_board')
    board_real_qty = fields.Float(string='Real (planchas)', compute='_compute_board')
    board_over_count = fields.Integer(string='Materiales sobre la tolerancia',
                                      compute='_compute_board')
    board_progress = fields.Float(string='Avance', compute='_compute_board')
    board_progress_text = fields.Char(string='Avance de la etapa', compute='_compute_board')
    board_next = fields.Char(string='Siguiente paso', compute='_compute_board')
    # Paquete 1.33, M133-01: la tarjeta.
    board_site = fields.Char(string='Obra', compute='_compute_board_card')
    board_content = fields.Char(string='Contenido', compute='_compute_board_card')
    board_furniture = fields.Integer(string='Muebles', compute='_compute_board_card')
    board_date = fields.Date(string='Para el', compute='_compute_board_card')
    board_date_text = fields.Char(string='Fecha de necesidad', compute='_compute_board_card')
    board_late = fields.Boolean(string='Vencido', compute='_compute_board_card')
    # Paquete 1.35, M135-05: la del plan, si la confirmada es otra.
    board_plan_date_text = fields.Char(string='Fecha del plan', compute='_compute_board_card')
    board_plan_late = fields.Boolean(string='Vencida en el plan', compute='_compute_board_card')
    board_plant = fields.Char(string='Planta', compute='_compute_board_card')
    board_head_id = fields.Many2one('res.users', string='Encargado', compute='_compute_board_card')
    board_plan_status = fields.Selection(BOARD_PLAN_STATUS, string='Plan de material',
                                         compute='_compute_board_card')
    board_approval = fields.Selection(BOARD_APPROVAL, string='Aprobación',
                                      compute='_compute_board_card')
    board_over_names = fields.Char(string='Materiales que exceden', compute='_compute_board_card')
    board_target_id = fields.Many2one(
        'construction.manufacturing.request', string='Se fusionó con',
        compute='_compute_board_card')
    board_step = fields.Char(string='Paso', compute='_compute_board_card')
    board_can_priority = fields.Boolean(compute='_compute_board_card')
    board_over = fields.Boolean(string='Excede el plan', compute='_compute_board_card',
                                search='_search_board_over')
    board_mine = fields.Boolean(string='Mis obras', compute='_compute_board_card',
                                search='_search_board_mine')

    # ------------------------------------------------------------------
    # Etapa
    # ------------------------------------------------------------------
    @api.model
    def _expand_board_stages(self, stages, domain):
        # En el orden de las etapas, también las que no tienen tarjetas.
        return (stages | self.env['construction.request.stage']._board_rows(
            self.env.company)).sorted(lambda stage: (stage.sequence, stage.id))

    @api.depends('state', 'is_global', 'analysis_state', 'global_cut_id.state',
                 'unit_ids.state', 'unit_ids.needs_assembly', 'production_ids.state',
                 'space_task_ids.construction_unit_state',
                 'space_task_ids.construction_stage_ids.stage',
                 'space_task_ids.construction_current_stage',
                 'space_task_ids.construction_current_stage_progress')
    def _compute_board_stage(self):
        Stage = self.env['construction.request.stage']
        for request in self:
            key, site_stage = request._board_stage_value()
            request.board_stage = key
            if key in ('cut_packing', 'transfer') and Stage._single_plant(request.company_id):
                key = 'cut' if key == 'cut_packing' else 'assembly'
            request.board_stage_id = Stage._row(request.company_id, key, site_stage)

    @api.depends('date_cut', 'space_task_ids.construction_stage_ids.stage',
                 'space_task_ids.construction_stage_ids.date_end')
    def _compute_date_needed(self):
        for request in self:
            request.date_needed = request.date_cut or request._needed_date()

    def _unit_stage(self, unit):
        """La etapa de planta en que está un mueble."""
        key = UNIT_STAGES[unit.state]
        return 'assembly_packing' if key == 'assembly' and not unit.needs_assembly else key

    def _board_stage_value(self):
        """(etapa, etapa del planificador si está en la obra): la del mueble
        más atrasado."""
        self.ensure_one()
        request, empty = self.sudo(), self.env['construction.stage']
        if request.state == 'cancel':
            return 'closed', empty
        if not request.is_global:
            return request._board_stage_by_orders(), empty
        if request.analysis_state in ('analysis', 'pending'):
            return 'analysis', empty
        cut = request.global_cut_id
        if not cut or cut.state != 'done':
            return 'cut', empty
        if not request.unit_ids:
            return 'cut_packing', empty
        key = min((self._unit_stage(unit) for unit in request.unit_ids), key=STAGE_ORDER.index)
        if key != 'site':
            return key, empty
        site_stage = request._board_site_stage()
        return ('site', site_stage) if site_stage else ('closed', empty)

    def _board_stage_by_orders(self):
        """Requerimiento por orden de fabricación: corte, armado o almacén
        según sus órdenes."""
        orders = self.production_ids.filtered(lambda o: o.state != 'cancel')
        if self.state == 'done' or (orders and all(o.state == 'done' for o in orders)):
            return 'closed' if self.state == 'done' else 'assembly_packing'
        cut = self.cut_production_ids.filtered(lambda o: o.state not in ('done', 'cancel'))
        return 'cut' if cut or not orders else 'assembly'

    def _board_site_stages(self):
        return self.env['construction.request.stage']._site_stages(self.project_id)

    def _board_space_stages(self, stages):
        """{mueble: cuántas etapas de obra ya pasó}, según el avance validado
        en el planificador. Solo los muebles cuya obra registra ese avance:
        con etapas de obra programadas o con el estado de sus módulos."""
        self.ensure_one()
        # sudo: la planta no lee las tareas ni las etapas de la obra.
        spaces_sudo = self.sudo().space_task_ids
        module_states = defaultdict(set)
        for space, state in self.env['project.task'].sudo()._read_group([
                ('construction_space_task_id', 'in', spaces_sudo.ids),
                ('construction_level', '=', 'module')],
                ['construction_space_task_id', 'construction_unit_state']):
            module_states[space.id].add(state)
        codes, result = stages.mapped('code'), {}
        for space in spaces_sudo:
            current = space.construction_current_stage
            planned = set(space.construction_stage_ids.mapped('stage')) & set(codes)
            own, states = space.construction_unit_state, module_states[space.id]
            if not (planned or own or current in codes or current == 'delivered'
                    or states & set(ON_SITE)):
                continue
            if 'delivered' in (own, current) or states == {'delivered'}:
                result[space.id] = len(stages)
                continue
            passed = codes.index(current) if current in codes else 0
            if current in codes and space.construction_current_stage_progress >= 100:
                passed += 1
            # Instalados todos sus módulos se cierra la primera etapa de obra.
            if own in INSTALLED or states and states <= set(INSTALLED):
                passed = max(passed, 1)
            # La ejecución que la obra no programó no detiene al mueble; la
            # etapa de control (la entrega) no se programa y sí se espera.
            while planned and passed < len(stages) and stages[passed].kind == 'field' \
                    and codes[passed] not in planned:
                passed += 1
            result[space.id] = passed
        return result

    def _board_site_stage(self):
        """La etapa de obra más atrasada; vacía si terminó o si la obra no
        registra su avance: el requerimiento se cierra al recibir."""
        stages = self._board_site_stages()
        passed = self._board_space_stages(stages) if stages else {}
        if not passed:
            return stages.browse()
        first = min(passed.values())
        return stages[first:first + 1]

    def _board_passed(self):
        """«11 de 14 muebles recibidos»: lo que ya pasó la etapa."""
        stage, units = self.board_stage, self.unit_ids
        verbs = {
            'cut_packing': self.env._('despachados'), 'transfer': self.env._('recibidos'),
            'assembly': self.env._('armados'), 'assembly_packing': self.env._('despachados'),
            'site_dispatch': self.env._('en obra')}
        if stage == 'site':
            stages = self._board_site_stages()
            current = self.board_stage_id.stage_id
            index = stages.ids.index(current.id) if current in stages else 0
            passed = self._board_space_stages(stages).values()
            total, verb = len(passed), self.env._('con %s', (
                self.board_stage_id.name or '').lower())
            done = sum(count > index for count in passed)
        elif stage in verbs:
            own = units.filtered('needs_assembly') if stage == 'assembly' else units
            total, verb = len(own), verbs[stage]
            done = len(own.filtered(lambda u: STAGE_ORDER.index(self._unit_stage(u))
                                    > STAGE_ORDER.index(stage)
                                    # Con una incidencia abierta no está recibido.
                                    and not (stage == 'transfer'
                                             and u.state in ('incomplete', 'damaged'))))
        else:
            return False, 0, 0
        text = self.env._('%(done)s de %(total)s %(noun)s %(verb)s', done=done, total=total,
                          noun=self._noun(total), verb=verb)
        return text, done, total

    # ------------------------------------------------------------------
    # Tarjeta
    # ------------------------------------------------------------------
    def _board_reader(self):
        """El mismo conjunto, leyendo una sola vez los planes (M133-07)."""
        memo = BoardMemo()
        reader = self.with_context(construction_request_memo=memo)
        requests_sudo = reader.sudo().filtered(lambda r: r.is_global and r.id)
        spaces = {request.id: set(request.space_task_ids.ids) for request in requests_sudo}
        # sudo: la planta no ve el plan; se lee con las reglas del requerimiento.
        lines_sudo = reader.env['construction.resource.plan.line'].sudo().search([
            ('plan_id', 'in', requests_sudo.plan_id.ids), ('resource_type', '=', 'material'),
            ('product_id', '!=', False),
            ('space_task_id', 'in', list(set().union(*spaces.values())))])
        by_place = defaultdict(list)
        for line in lines_sudo:
            by_place[line.plan_id.id, line.stage, line.space_task_id.id].append(line.id)
        for request in requests_sudo:
            for stage in ('cut', 'assembly'):
                memo.values['plan', request.id, stage] = lines_sudo.browse([
                    line_id for code in set(request._stage_codes(stage))
                    for space_id in spaces[request.id]
                    for line_id in by_place.get((request.plan_id.id, code, space_id), ())
                ]).with_prefetch(lines_sudo._prefetch_ids)
        return reader

    def _recover_cut_plan_date(self):
        """La fecha del plan de lo pedido antes de guardarla: el plan anota
        cuántos días se movió cada etapa. Si no se movieron todas igual al
        pedir el corte, no se puede saber y queda vacía."""
        for request in self.filtered(lambda r: r.date_cut and not r.date_cut_plan and r.plan_id):
            stages = request.space_task_ids.construction_stage_ids.filtered(
                lambda s: s.stage in request._stage_codes('cut') and s.date_end)
            moments = set(stages.mapped('write_date'))
            if len(moments) != 1 or set(stages.mapped('date_end')) != {request.date_cut}:
                continue
            moment = moments.pop()
            asked = request.cut_requested_date
            if not asked or not timedelta(0) <= asked - moment.replace(microsecond=0) \
                    <= timedelta(minutes=5):
                continue
            # El cambio y su nota se guardan juntos, con la misma hora.
            notes = self.env['mail.message'].search([
                ('model', '=', request.plan_id._name), ('res_id', '=', request.plan_id.id),
                ('create_date', '=', moment)]).mapped('body')
            found = [re.search(r'Etapa (.+) movida (-?\d+) días', html2plaintext(note))
                     for note in notes]
            names = set(stages.mapped('display_name'))
            moved = [(match[1], int(match[2])) for match in found if match and match[1] in names]
            days = {delta for _name, delta in moved}
            if len(moved) == len(stages) and len(days) == 1:
                request.date_cut_plan = request.date_cut - timedelta(days=days.pop())

    def _board_day(self, date):
        """«14/08»; «03/02/27» si no es del año actual (M135-05)."""
        same_year = date.year == fields.Date.context_today(self).year
        return format_date(self.env, date, date_format='dd/MM' if same_year else 'dd/MM/yy')

    def _board_dates(self):
        """M135-05: la fecha que rige y, si la confirmada es otra, la del plan."""
        self.ensure_one()
        request = self.sudo()
        plan, today = request._needed_date(), fields.Date.context_today(self)
        needed = request.date_cut or plan
        if plan == needed:
            # Pedir el corte movió la etapa: vale la fecha que tenía antes.
            plan = request.date_cut and request.date_cut_plan
            if plan == needed:
                plan = False
        is_open = request.board_stage != 'closed'
        return {'needed': needed, 'late': bool(is_open and needed and needed < today),
                'plan': plan, 'plan_late': bool(is_open and plan and plan < today)}

    @api.depends_context('uid')
    def _compute_board_card(self):
        mine = self._board_my_project_ids()
        for request, reader in zip(self, self._board_reader()):
            request.update(reader._board_card_values(mine))

    def _board_card_values(self, mine):
        self.ensure_one()
        values = {
            'board_site': False, 'board_content': False, 'board_furniture': 0,
            'board_date': False, 'board_date_text': False, 'board_late': False,
            'board_plant': False, 'board_head_id': False, 'board_plan_status': False,
            'board_approval': False, 'board_step': False, 'board_over': False,
            'board_can_priority': False, 'board_passed': False, 'board_mine': self.project_id.id in mine,
            'board_plan_date_text': False, 'board_plan_late': False, 'board_over_names': False,
            'board_target_id': False,
        }
        if not self.is_global or not self.id:
            return values
        request = self.sudo()
        count = len(request.space_task_ids)
        values.update({
            'board_site': request._site_label(),
            'board_content': ' · '.join(filter(None, [
                request._floors_label(request.space_task_ids.construction_floor_task_id),
                request._construction_title_suffix(),
                '%s %s' % (count, request._noun(count))])),
            'board_furniture': count,
        })
        if request.state == 'cancel':
            # Paquete 1.35, M135-02: una sola etiqueta y a dónde pasó.
            values.update(board_approval='cancel', board_target_id=request._merge_target().id)
            return values
        dates = request._board_dates()
        needed, late = dates['needed'], dates['late']
        day = self._board_day(needed) if needed else ''
        part = 'cut' if request.board_stage in CUT_BOARD_STAGES \
            or not request._assembly_spaces() else 'assembly'
        plan_status = request._plan_status()
        passed, passed_count, _total = request._board_passed()
        values.update({
            'board_passed': passed if passed_count else False,
            'board_date': needed, 'board_late': late,
            'board_date_text': (self.env._('venció el %s', day) if late
                                else self.env._('para el %s', day)) if needed else False,
            'board_plan_date_text': self.env._('plan %s', self._board_day(dates['plan']))
            if dates['plan'] else False,
            'board_plan_late': dates['plan_late'],
            'board_plant': request._warehouse_label(part),
            'board_head_id': request._stage_heads(part)[:1].id,
            'board_plan_status': plan_status, 'board_over': plan_status == 'over',
            'board_over_names': self.env._('Exceden: %s', ', '.join(request._excess_names()))
            if plan_status == 'over' else False,
            'board_approval': 'pending' if request.analysis_state == 'analysis'
            or request._is_waiting_head() else 'approved',
            'board_step': request._board_next_step()[0],
            'board_can_priority': self._can_set_priority(),
        })
        return values

    @api.depends_context('uid')
    def _compute_board(self):
        see_amounts = can_see_amounts(self.env)
        for request, reader in zip(self, self._board_reader()):
            request.update(reader._board_values(see_amounts))

    def _board_values(self, see_amounts):
        values = dict.fromkeys((
            'board_title', 'board_status', 'board_detail', 'board_next', 'board_progress_text'), False)
        values.update(dict.fromkeys((
            'board_plan', 'board_real', 'board_pct', 'board_plan_qty', 'board_real_qty',
            'board_progress'), 0.0))
        values.update(board_pieces=0, board_over_count=0, board_see_amounts=see_amounts)
        if not self.is_global or not self.id:
            return values
        request = self.sudo()
        if request.state == 'cancel':
            values.update(board_title=request._title(),
                          board_detail=request._board_detail(values_pieces=request.piece_ids))
            return values
        status = request.analysis_state or 'approved'
        if request.assembly_deviation_state == 'pending':
            status = 'pending'
        if status == 'approved' and request.analysis_alert:
            status = 'alert'
        values.update({
            'board_title': request._title(), 'board_status': status,
            'board_pieces': int(sum(request.piece_ids.mapped('qty'))),
            # Paquete 1.33, M133-01: cuenta venga de donde venga la cantidad.
            'board_over_count': sum(
                len(request._excess_rows(stage)) for stage in ('cut', 'assembly')),
            'board_detail': request._board_detail(values_pieces=request.piece_ids),
        })
        values.update(request._board_figures(see_amounts))
        values.update(request._board_progress())
        values['board_next'] = request._board_next()
        return values

    def _board_figures(self, see_amounts):
        """Paquete 1.35, M135-04: las cifras de la vista de trabajo. En
        cantidad, los tableros; en soles, lo que suma «Ver en soles»."""
        figures = dict.fromkeys(('board_plan', 'board_real', 'board_pct', 'board_plan_qty',
                                 'board_real_qty'), 0.0)
        for stage in ('cut', 'assembly'):
            if stage == 'assembly' and not self._assembly_orders():
                continue
            rows = self._work_quantities(stage)
            families = self.env['construction.material.family'].sudo()._by_product(list(rows))
            prices = self._plan_prices(stage) if see_amounts else {}
            for product, (qty, plan, _exact) in rows.items():
                if families[product].kind == 'board':
                    figures['board_plan_qty'] += plan
                    figures['board_real_qty'] += qty
                if see_amounts:
                    price = self._work_price(product, prices)
                    figures['board_plan'] += plan * price
                    figures['board_real'] += qty * price
        if figures['board_plan']:
            figures['board_pct'] = (figures['board_real'] / figures['board_plan'] - 1) * 100
        return figures

    def _board_detail(self, values_pieces):
        count = len(self.space_task_ids)
        parts = [self.name, '%s %s' % (count, self._noun(count))]
        pieces = int(sum(values_pieces.mapped('qty')))
        if pieces:
            parts.append(self.env._('%s piezas', pieces))
        needed = self.date_cut or self._needed_date()
        if needed:
            parts.append(self.env._('para el %s', self._board_day(needed)))
        return ' · '.join(parts)

    def _board_progress(self):
        """{'board_progress': 0 a 100, 'board_progress_text': texto} de la
        etapa en que está."""
        stage = self.board_stage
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
        text, done, total = self._board_passed()
        if text:
            return {'board_progress_text': text,
                    'board_progress': 100.0 * done / total if total else 0.0}
        return {'board_progress_text': False, 'board_progress': 100.0}

    def _board_next(self):
        """«Siguiente paso · quién»."""
        return ' · '.join(filter(None, self._board_next_step())) or False

    def _board_next_step(self):
        """(siguiente paso, quién)."""
        stage, units = self.board_stage, self.unit_ids
        states = set(units.mapped('state'))
        plant, store, head = (self.env._('planta'), self.env._('almacén'),
                              self.env._('jefatura'))
        if stage == 'analysis':
            if self.analysis_state == 'pending':
                return self.env._('Aprobar desvío'), head
            return self.env._('Aprobar requerimiento'), plant
        if stage == 'cut':
            cut = self.global_cut_id
            if not cut:
                return self.env._('Pedir para corte'), plant
            if self._stage_state('cut') != 'delivered' and not cut.construction_cut_started:
                return self.env._('Entregar material'), store
            if cut.construction_cut_started:
                return self.env._('Terminar corte'), plant
            return self.env._('Iniciar corte'), plant
        if stage == 'cut_packing':
            if self._packing_by() != 'unit' and not self.packing_closed_date \
                    or states & {'cut', 'waiting'}:
                return self.env._('Contar y embalar piezas'), store
            return self.env._('Despachar piezas'), store
        if stage == 'transfer':
            return self.env._('Recibir en armado'), store
        if stage == 'assembly':
            return self.env._('Armar'), self.env._('armado')
        if stage == 'assembly_packing':
            if 'packed' in states:
                return self.env._('Dar conformidad'), store
            if 'assembled' in states:
                return self.env._('Embalar'), self.env._('armado')
            if states & {'incomplete', 'damaged'}:
                return self.env._('Recibir la pieza pendiente'), store
            return self.env._('Despachar a obra'), self.env._('armado')
        if stage == 'site_dispatch':
            return self.env._('Recibir en obra'), self.env._('obra')
        if stage == 'site':
            return self.board_stage_id.name, self.env._('obra')
        return False, False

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
        memo = self.env.context.get('construction_over_memo')
        over = memo.values.get('over') if memo else None
        if over is None:
            candidates = self.search([('is_global', '=', True), ('board_stage', '!=', 'closed')])
            over = [r.id for r in candidates._board_reader() if r.sudo()._board_is_over()]
            if memo:
                memo.values['over'] = over
        positive = (operator == '=') == value
        return [('id', 'in' if positive else 'not in', over)]

    # Una carga del tablero evalúa el filtro varias veces (grupos y registros):
    # se calcula una sola vez por llamada.
    @api.model
    @api.readonly
    def web_read_group(self, *args, **kwargs):
        return super(ConstructionManufacturingRequest, self.with_context(
            construction_over_memo=BoardMemo())).web_read_group(*args, **kwargs)

    @api.model
    @api.readonly
    def web_search_read(self, *args, **kwargs):
        return super(ConstructionManufacturingRequest, self.with_context(
            construction_over_memo=BoardMemo())).web_search_read(*args, **kwargs)

    def _board_is_over(self):
        """La misma regla de la etiqueta «Excede el plan» (M133-01)."""
        return self._plan_status() == 'over'

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def action_open_board_work(self):
        """Clic en la tarjeta o la fila: la vista de trabajo, con los permisos
        de cada parte (M133-01). Fuera del bloque, el formulario."""
        self.ensure_one()
        return self.action_open_work() if self.is_global else self.get_native_action()

    def action_open_target(self):
        """M135-02: el requerimiento vigente al que pasó un fusionado."""
        self.ensure_one()
        self.check_access('read')
        target = self.sudo()._merge_target()
        return self.browse(target.id).action_open_board_work() if target else False

    def action_board_step(self):
        """Primera opción del menú de la tarjeta: el requerimiento en su
        siguiente paso."""
        self.ensure_one()
        action = self.action_open_board_work()
        if self.is_global:
            stage = self.board_stage
            tab = 'cut' if stage == 'analysis' or not self.cut_requested_date else 'progress'
            action['params'] = dict(action.get('params') or {}, tab=tab)
        return action

    def action_board_form(self):
        """«Ver en Odoo»: el formulario."""
        self.ensure_one()
        return self.get_native_action()

    @api.model
    def get_board_columns(self):
        """Subtítulo y tipo de cada columna, por su etapa."""
        rows = self.env['construction.request.stage'].sudo().search(
            [('company_id', 'in', self.env.companies.ids)])
        return {'columns': {row.id: {'title': row.name, 'subtitle': row.subtitle or '',
                                     'kind': row.kind, 'closed': row.key == 'closed'}
                            for row in rows},
                'see_amounts': can_see_amounts(self.env)}

    @api.model
    def get_board_closed(self, domain):
        """Paquete 1.35, M135-03: qué decir cuando la búsqueda no encuentra
        nada. ``domain``: la misma búsqueda, sin «Abiertos»."""
        closed = Domain(domain) & Domain('board_stage', '=', 'closed')
        count = self.search_count(closed)
        result = {'exists': bool(count or self.search_count([('is_global', '=', True)], limit=1)),
                  'count': count, 'text': ''}
        if count == 1:
            request = self.search(closed, limit=1)
            result['text'] = ' · '.join(filter(None, [
                request.name, request._site_label(), self.env._('Cancelado')
                if request.state == 'cancel' else request.sudo().board_stage_id.name]))
        return result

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
                                ('board_stage', 'not in', ('closed', False))])._board_reader()
        if not requests:
            return False
        counts = {}
        for request in requests:
            counts[request.board_stage_id] = counts.get(request.board_stage_id, 0) + 1
        chips = ['%s %s' % (counts[stage], stage.name)
                 for stage in self.env['construction.request.stage'].union(*counts).sorted()]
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
