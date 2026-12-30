# -*- coding: utf-8 -*-
"""Datos de las pantallas 7 a 14, 18 y 19 del paquete 1.26."""
from collections import defaultdict

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools.misc import formatLang

from .request_flow import ASSEMBLED_STATES, COMPLEMENT_REASONS

# Estados del mueble en el árbol del seguimiento (M126-11).
TREE_STATES = {
    'assembling': ('doing', 'Armando'), 'assembled': ('done', 'Armado'),
    'packed': ('doing', 'Por dar conformidad'), 'stock': ('done', 'Listo para despacho'),
    'to_site': ('doing', 'En camino a obra'), 'site': ('passive', 'En obra'),
    'incomplete': ('error', 'Piezas incompletas'), 'damaged': ('error', 'Piezas dañadas'),
    'arrived': ('todo', 'Por armar'), 'dispatched': ('doing', 'En camino'),
    'received': ('todo', 'En piezas cortadas'), 'cut': ('todo', 'Cortado'),
    'waiting': ('passive', 'Por cortar'),
}
SCREENS = {
    'cut': ('al_construction_request_cut', 'Cortar'),
    'pieces': ('al_construction_request_pieces', 'Packing de piezas'),
    'arrival': ('al_construction_request_arrival', 'Llegada de piezas'),
    'assembly': ('al_construction_request_assembly', 'Armar por contrata'),
    'finished': ('al_construction_request_finished', 'Packing y despacho'),
}


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    # ------------------------------------------------------------------
    # Lista de cada pantalla
    # ------------------------------------------------------------------
    @api.model
    def get_screen_list(self, screen):
        self.check_access('read')
        states = {'cut': [], 'pieces': ['cut', 'received'], 'arrival': ['dispatched'],
                  'assembly': ['arrived', 'assembling', 'assembled', 'incomplete', 'damaged'],
                  'finished': ['assembled', 'packed', 'stock']}[screen]
        domain = Domain('is_global', '=', True) & Domain('state', '!=', 'cancel') \
            & Domain('cut_requested_date', '!=', False)
        if states:
            domain &= Domain('unit_ids.state', 'in', states)
        result = []
        for request in self.search(domain, order='date_cut, id', limit=100):
            orders = (request.global_cut_id | request.complement_ids).sudo().filtered(
                lambda p: p.state not in ('draft', 'done', 'cancel'))
            if screen == 'cut':
                for order in orders:
                    result.append({
                        'id': request.id, 'production_id': order.id, 'title': request._title(),
                        'detail': self.env._('Complementario')
                        if order.construction_is_complement else self.env._('Corte'),
                        'day': request._day_label(order.construction_date_confirmed)})
                continue
            count = len(request.unit_ids.filtered(lambda u: u.state in states))
            result.append({'id': request.id, 'title': request._title(),
                           'detail': '%s %s' % (count, request._noun(count)),
                           'day': request._day_label(request.date_cut)})
        return result

    def _unit_data(self, unit):
        task_sudo = unit.task_id.sudo()
        typology = task_sudo.construction_typology_id
        types = task_sudo._construction_space_types()
        tone, label = unit._tree_state()
        return {
            'id': unit.id, 'task_id': task_sudo.id, 'name': task_sudo.name,
            'group': task_sudo.construction_apartment_task_id.name
            or task_sudo.construction_floor_task_id.name or task_sudo.parent_id.name or '',
            'typology': typology.code or typology.name or '',
            'kind': types.get(task_sudo.id, (False,))[0] or 'space',
            'state': unit.state, 'state_label': label, 'tone': tone,
            'assembly': unit.needs_assembly, 'packages': unit.package_count,
            'counted': unit.counted_count, 'destination': unit.destination or 'assembly',
            'note': unit.incident_note or '',
        }

    def _screen(self, context, meta, **extra):
        return dict({
            'id': self.id, 'title': self._title(), 'context': context, 'meta': meta,
            'step': self._step(), 'stages': self._work_stages()}, **extra)

    # ------------------------------------------------------------------
    # 2 y 14 · despiece y avance en la vista de trabajo
    # ------------------------------------------------------------------
    def _measured_label(self, space):
        if 'construction_measured' not in space._fields:
            return ''
        return self.env._('medido %s', space.construction_measured_date.strftime('%d/%m')
                          if space.construction_measured_date else '') \
            if space.construction_measured else self.env._('sin medir')

    def _breakdown_data(self):
        company = self.company_id
        return {
            'use': company.construction_use_breakdown,
            'required': company.construction_breakdown_required,
            'loaded': self._moment_label(self.breakdown_date) if self.breakdown_date else '',
            'pieces': int(sum(self.sudo().piece_ids.mapped('qty'))) if self.breakdown_date else 0,
            'manual': self.real_source == 'manual',
            'origin': self._cut_origin(),
        }

    def _cut_origin(self):
        """Paquete 1.31, M131-04: de dónde sale el material para corte. «Por
        cargar» solo si la compañía exige el despiece o no hay material."""
        self.ensure_one()
        company = self.company_id
        if self.real_source == 'manual':
            return self.env._('registrado a mano')
        if self.breakdown_date:
            return self.env._('despiece cargado')
        empty = not self._stage_totals('cut')
        if company.construction_use_breakdown and (
                empty or company.construction_breakdown_required):
            return self.env._('despiece por cargar')
        if empty:
            return ''
        return self.env._('material del plan') if self._stage_has_plan('cut') \
            else self.env._('registrado a mano')

    def _progress_data(self):
        if not self.cut_requested_date:
            return False
        units = self.sudo().unit_ids
        to_assemble = units.filtered('needs_assembly')
        assembled = to_assemble.filtered(lambda u: u.state in ASSEMBLED_STATES)
        final = units.filtered(lambda u: u.state in ('stock', 'to_site', 'site'))
        labels = {'todo': self.env._('Por pedir'), 'ordered': self.env._('Pedido'),
                  'partial': self.env._('Parcial'), 'delivered': self.env._('Entregado')}
        counts = defaultdict(int)
        for unit in units:
            counts[unit._tree_state()[1]] += 1
        return {
            'figures': [
                [self.env._('Material para corte'), labels[self._stage_state('cut')]],
                [self.env._('Material para armado'), labels[self._stage_state('assembly')]
                 if to_assemble else '—'],
                [self.env._('Armado'), '%s / %s' % (len(assembled), len(to_assemble))],
                [self.env._('En almacén u obra'), '%s / %s' % (len(final), len(units))]],
            'summary': ' · '.join('%s %s' % (n, label.lower()) for label, n in counts.items()),
            'states': {unit.task_id.id: dict(zip(('tone', 'label'), unit._tree_state()))
                       for unit in units},
            'events': self._progress_events(),
        }

    def _progress_events(self):
        """Los hechos (paquete 1.28, M128-08): día, hora y puesto; los
        materiales, en «ver detalle»."""
        return [{
            'id': e.id, 'name': e.name, 'rows': e.rows or [],
            'detail': ' · '.join(filter(None, [
                self._event_moment(e.date), e.detail, e.role]))}
            for e in self.sudo().event_ids]

    def get_pieces(self, space_ids):
        """Pantalla 18: las piezas de un mueble o de un departamento."""
        self._check_screen()
        pieces = self.sudo().piece_ids.filtered(lambda p: p.task_id.id in (space_ids or []))
        groups = {}
        for piece in pieces:
            edges = tuple(e.id for e in (
                piece.edge_l1_id, piece.edge_l2_id, piece.edge_a1_id, piece.edge_a2_id))
            key = (piece.piece_type, piece.length_mm, piece.width_mm, piece.thickness_mm,
                   piece.product_id.id, edges)
            row = groups.setdefault(key, {'piece': piece, 'qty': 0.0, 'area': 0.0})
            row['qty'] += piece.qty
            row['area'] += piece.area_m2
        rows = [{
            'key': index, 'type': row['piece'].piece_type or '',
            'size': '%g × %g · %g mm' % (row['piece'].length_mm, row['piece'].width_mm,
                                         row['piece'].thickness_mm),
            'material': row['piece'].product_id.construction_plant_name
            or row['piece'].product_id.name,
            'color': row['piece'].product_id.construction_swatch_color or '#eceef1',
            'edges': [self._edge_letter(e) for e in (
                row['piece'].edge_l1_id, row['piece'].edge_l2_id,
                row['piece'].edge_a1_id, row['piece'].edge_a2_id)],
            'qty': int(row['qty']), 'area': row['area'],
        } for index, row in enumerate(groups.values())]
        rows.sort(key=lambda r: -r['area'])
        area, edge = sum(pieces.mapped('area_m2')), sum(pieces.mapped('edge_m'))
        total = sum(self.sudo().piece_ids.mapped('area_m2'))
        total_edge = sum(self.sudo().piece_ids.mapped('edge_m'))
        rule = self._current_rule()
        units = self.sudo().unit_ids.filtered(lambda u: u.task_id.id in space_ids and u.cost)
        share = sum(units.mapped('cost_share')) if units else (
            area / total * 100 if total else 0.0)
        rule_labels = dict(self._fields['cut_rule']._description_selection(self.env))
        return {
            'rows': rows, 'count': int(sum(pieces.mapped('qty'))),
            'area': formatLang(self.env, area, digits=1),
            'share': formatLang(self.env, share, digits=1),
            'detail': self.env._(
                '%(area)s m² de %(total)s m² de piezas · %(edge)s m de %(total_edge)s m de canto',
                area=formatLang(self.env, area, digits=1),
                total=formatLang(self.env, total, digits=1),
                edge=formatLang(self.env, edge, digits=0),
                total_edge=formatLang(self.env, total_edge, digits=0)),
            'rule': rule_labels[rule], 'rule_text': self._rule_text(rule),
            # M127-04: lo de las piezas sin mueble va en proporción al plan.
            'rule_extra': self.env._('En proporción al plan')
            if rule == 'area' and self._has_unassigned_pieces() else '',
            'rule_extra_text': self.env._(
                'Las piezas de los muebles del despiece que no calzan se reparten entre los '
                'muebles según lo que el plan les asignaba de cada material.')
            if rule == 'area' and self._has_unassigned_pieces() else '',
        }

    def _edge_letter(self, product):
        """D: canto delgado; G: grueso (2 mm o más); –: sin canto."""
        if not product:
            return '–'
        text = ' '.join(filter(None, [product.name, product.construction_plant_name,
                                      product.construction_plant_detail])).lower()
        return 'G' if 'grues' in text or ' 2mm' in text or 'x3mm' in text or '3 mm' in text \
            else 'D'

    # ------------------------------------------------------------------
    # 7 y 8 · cortar
    # ------------------------------------------------------------------
    def get_cut_data(self, production_id=False):
        self._check_screen()
        order = self._cut_order(production_id)
        workorders = order.workorder_ids
        running = workorders.time_ids.filtered(lambda t: not t.date_end)
        seconds = sum(((t.date_end or fields.Datetime.now()) - t.date_start).total_seconds()
                      for t in workorders.time_ids)
        families = self.env['construction.material.family'].sudo()._by_product(
            order.move_raw_ids.product_id)
        sheets = edges = 0.0
        for move in order.move_raw_ids.filtered(lambda m: m.state != 'cancel'):
            qty = move.product_uom._compute_quantity(
                move.product_uom_qty, move.product_id.uom_id)
            kind = families[move.product_id].kind
            sheets += qty if kind == 'board' else 0.0
            edges += qty if kind == 'edge' else 0.0
        units = order.construction_complement_unit_ids.sudo() \
            if order.construction_is_complement else self.sudo().unit_ids
        groups = defaultdict(list)
        for unit in units:
            data = self._unit_data(unit)
            groups[data['group']].append(data['name'])
        need = sum(m.construction_need_qty or m.product_uom_qty
                   for m in order.move_raw_ids if m.state != 'cancel'
                   and families[m.product_id].kind == 'board'
                   and not m._construction_is_remnant())
        plan = sum(q for by in self._plan_qty('cut').values() for p, q in by.items()
                   if self.env['construction.material.family'].sudo()._by_product(p)[p].kind
                   == 'board')
        pending = order._construction_global_excess_pending()
        delivered = [e for e in self.sudo().event_ids if 'material para corte' in e.name.lower()]
        minutes = sum(workorders.mapped('duration_expected'))
        expected = self.breakdown_remnants
        boards = order._construction_cut_boards()
        return self._screen(
            self.env._('Planta de corte · %s', self._warehouse_name(
                order.sudo().picking_type_id.warehouse_id)), [
                [self._moment_label(order.construction_cut_started) or '—',
                 self.env._('Corte iniciado')],
                [self._day_label(order.construction_date_confirmed), self.env._('Necesario')]],
            production_id=order.id, state=order.state, step=self._step(),
            can_edit=self._can('_check_stage_manager', 'cut') and order.state not in ('done', 'cancel'),
            started=bool(order.construction_cut_started), running=bool(running),
            workcenter=workorders[:1].workcenter_id.name or '', has_workorder=bool(workorders),
            seconds=int(seconds), pending=pending,
            why=self.env._('Exceso por aprobar') if pending else
            self.env._('Exceso aprobado') if order.construction_exceed_state == 'approved' else '',
            complement=order.construction_is_complement,
            figures=[
                [self.env._('Planchas'), formatLang(self.env, sheets, digits=0)],
                [self.env._('Canto'), '%s m' % formatLang(self.env, edges, digits=0)],
                [self._noun(2).capitalize(), str(len(units))],
                [self.env._('Previsto'), '%g h' % round(minutes / 60, 1)]],
            groups=[{'name': name, 'units': sorted(names)}
                    for name, names in sorted(groups.items())],
            events=[{'id': e.id, 'name': e.name, 'detail': ' · '.join(filter(None, [
                self._moment_label(e.date), e.detail, e.role]))} for e in self.sudo().event_ids],
            pauses=self._pauses(workorders),
            boards=[{'id': b.id, 'name': b.construction_plant_name or b.name,
                     'detail': b.construction_plant_detail or '',
                     'color': b.construction_swatch_color or '#eceef1'} for b in boards],
            finish={
                'units': '%s %s' % (len(units), self._noun(len(units))),
                'consumption': self.env._(
                    '%(need)s planchas contra %(plan)s del plan', plan=formatLang(
                        self.env, plan, digits=2), need=formatLang(self.env, need, digits=2)),
                'rule': self._rule_text(self._current_rule()) if not
                order.construction_is_complement else self.env._(
                    'El costo va a los muebles del pedido complementario.'),
                'costing': self.env._('Costeo por medida: encendido.') if self.cut_by_piece
                else self.env._('Costeo por medida: apagado.'),
                'expected': expected if self.breakdown_date and not
                order.construction_is_complement else None},
            delivered=bool(delivered))

    def _pauses(self, workorders):
        times = workorders.time_ids.filtered('date_end').sorted('date_start')
        texts = []
        for before, after in zip(times, workorders.time_ids.sorted('date_start')[1:]):
            if (after.date_start - before.date_end).total_seconds() > 60:
                texts.append(self.env._(
                    'pausa de %(start)s a %(end)s',
                    start=fields.Datetime.context_timestamp(self, before.date_end).strftime(
                        '%H:%M'),
                    end=fields.Datetime.context_timestamp(self, after.date_start).strftime(
                        '%H:%M')))
        return texts

    # ------------------------------------------------------------------
    # 9 y 10 · piezas cortadas
    # ------------------------------------------------------------------
    def get_pieces_screen(self):
        self._check_screen()
        units = self.sudo().unit_ids
        received = units.filtered(lambda u: u.state not in ('waiting', 'cut'))
        warehouse = self._warehouse_label('cut')
        pending = len(units) - len(received)
        rows = []
        for unit in units:
            data = self._unit_data(unit)
            if unit.state == 'received' and not unit.needs_assembly:
                data['destination'] = unit.destination or self._default_destination(unit)
            rows.append(data)
        return self._screen(
            self.env._('Almacén de productos intermedios · %s', warehouse), [
                ['%s de %s' % (len(received), len(units)), self.env._('Recibido')],
                [self._warehouse_label('assembly') or self.env._('Obra'), self.env._('Destino')]],
            units=rows, can_edit=self._can('_check_warehouse_role'),
            why=self.env._('Faltan %(count)s %(noun)s por recibir', count=pending,
                           noun=self._noun(pending)) if pending else '',
            assembly_warehouse=self._warehouse_label('assembly') or self.env._('Armado'),
            site=self._site_label())

    # ------------------------------------------------------------------
    # 11 · recibir piezas en el armado
    # ------------------------------------------------------------------
    def get_arrival_screen(self):
        self._check_screen()
        units = self.sudo().unit_ids.filtered(
            lambda u: u.state in ('dispatched', 'incomplete', 'damaged'))
        guides = []
        for picking in units.filtered(lambda u: u.state == 'dispatched').out_picking_id \
                or self.env['stock.picking'].sudo():
            guides.append({'id': picking.id, 'name': self._guide_name(picking)})
        if units.filtered(lambda u: u.state == 'dispatched' and not u.out_picking_id):
            guides.append({'id': False, 'name': self.env._('sin guía')})
        rows = [dict(self._unit_data(unit), guide=unit.out_picking_id.id or False,
                     guide_name=self._guide_name(unit.out_picking_id)) for unit in units]
        return self._screen(
            self.env._('Almacén %s · llegada de piezas', self._warehouse_label('assembly')), [],
            units=rows, guides=guides, can_edit=self._can('_check_warehouse_role', 'assembly'),
            labels={'%s|%s' % (self.name, unit.id): unit.id for unit in self.sudo().unit_ids})

    def _guide_name(self, picking):
        for name in ('l10n_latam_document_number', 'l10n_pe_edi_guide_number'):
            if name in picking._fields and picking[name]:
                return picking[name]
        return picking.name or ''

    # ------------------------------------------------------------------
    # 12 · armar por contrata
    # ------------------------------------------------------------------
    def get_assembly_screen(self):
        self._check_screen()
        units = self.sudo().unit_ids.filtered('needs_assembly')
        contracts = self.sudo().contract_ids
        # Paquete 1.31, M131-04: un grupo por contrata, también en los
        # requerimientos que guardaron dos filas de la misma.
        groups = {partner: own[0] for partner, own in contracts.grouped('partner_id').items()}
        contract_of = {space: groups[contract.partner_id] for contract in contracts
                       for space in contract.space_task_ids}
        rows = []
        for unit in units:
            contract = contract_of.get(unit.task_id, contracts.browse())
            order = unit.production_id
            minutes = unit.assembly_minutes
            rows.append(dict(
                self._unit_data(unit), contract=contract.id or False,
                workcenter=order.workorder_ids[:1].workcenter_id.name or '',
                started=self._moment_label(unit.assembly_start) if unit.assembly_start else '',
                time=self.env._('%(h)s h %(m)s min', h=int(minutes // 60), m=int(minutes % 60))
                if minutes else ''))
        # M131-03: la parte de cada contrata, según el reparto por mueble.
        totals = {contract.id: defaultdict(float) for contract in groups.values()}
        for product, split in self._assembly_split().items():
            for _order, space, qty in split:
                contract = contract_of.get(space)
                if contract:
                    totals[contract.id][product] += qty
        accessories = {key: [{
            'id': product.id, 'name': product.construction_plant_name or product.name,
            'detail': product.construction_plant_detail or '', 'qty': self._qty_text(qty)}
            for product, qty in sorted(products.items(), key=lambda i: -i[1])
            if not product.uom_id.is_zero(qty)] for key, products in totals.items()}
        ready = units.filtered(lambda u: u.state in (
            'arrived', 'assembling', 'assembled', 'stock'))
        labels = {'todo': self.env._('por pedir'), 'ordered': self.env._('pedidos'),
                  'partial': self.env._('parciales'), 'delivered': self.env._('entregados')}
        done = units.filtered(lambda u: u.state in ASSEMBLED_STATES)
        return self._screen(
            self.env._('Armado en %s', self._warehouse_label('assembly')), [
                [str(len(units)), self._noun(len(units)).capitalize()],
                ['%s de %s' % (len(ready), len(units)), self.env._('Piezas')],
                [labels[self._stage_state('assembly')], self.env._('Accesorios')]],
            units=rows, can_edit=self._can('_check_assembly_role'), accessories=accessories,
            contracts=[{'id': c.id, 'name': c.partner_id.name} for c in groups.values()],
            why=self.env._('%(done)s de %(total)s armados', done=len(done), total=len(units)))

    # ------------------------------------------------------------------
    # 13 · muebles terminados
    # ------------------------------------------------------------------
    def get_finished_screen(self):
        self._check_screen()
        units = self.sudo().unit_ids
        rows = []
        for unit in units.filtered(lambda u: u.state not in (
                'site', 'waiting', 'cut', 'received', 'dispatched')):
            data = self._unit_data(unit)
            data['ready'] = unit.state == ('assembled' if unit.needs_assembly else 'arrived')
            data['where'] = self.env._('en almacén') if unit.state == 'stock' else (
                self.env._('armado') if data['ready'] else self.env._('en armado')) \
                if unit.needs_assembly else self.env._('solo corte')
            rows.append(data)
        ready = [r for r in rows if r['ready']]
        assembly = units.filtered('needs_assembly')
        site = len(units.filtered(lambda u: u.state == 'site'))
        meta = [['%s de %s' % (len(ready), len(rows)), self.env._('Listos para recibir')],
                ['%s de %s' % (len(assembly.filtered(
                    lambda u: u.state in ASSEMBLED_STATES)), len(assembly)),
                 self.env._('Armados')]]
        if site:
            meta.append([str(site), self.env._('Directo a obra')])
        return self._screen(
            self.env._('Almacén %s · muebles terminados',
                       self._warehouse_label('assembly') or self._warehouse_label('cut')), meta,
            units=rows, can_edit=self._can('_check_warehouse_role', 'assembly'),
            why=self.env._('Quedan listos para despacho a obra'))

    # ------------------------------------------------------------------
    # 19 · complementario
    # ------------------------------------------------------------------
    def get_complement_data(self):
        self._check_screen()
        self._check_plant_manager()
        units = self.sudo().unit_ids.filtered(
            lambda u: u.state not in ('assembled', 'stock', 'site'))
        return {
            'title': self._title(), 'warehouse': self._warehouse_label('cut'),
            'reasons': [{'key': key, 'label': label} for key, label in COMPLEMENT_REASONS],
            'date': fields.Date.to_string(fields.Date.context_today(self)),
            'units': [{'id': u.id, 'name': u.name, 'bad': u.state in ('incomplete', 'damaged')}
                      for u in units]}

    # ------------------------------------------------------------------
    # Abrir
    # ------------------------------------------------------------------
    def _open_screen(self, screen):
        tag, name = SCREENS[screen]
        return {'type': 'ir.actions.client', 'tag': tag, 'name': name,
                'context': {'active_id': self.id}, 'params': {'request_id': self.id}}

    def action_open_cut(self):
        return self._open_screen('cut')

    has_incident = fields.Boolean(compute='_compute_has_incident')

    @api.depends('unit_ids.state')
    def _compute_has_incident(self):
        for request in self:
            request.has_incident = any(
                state in ('incomplete', 'damaged') for state in request.unit_ids.mapped('state'))

    def action_open_complement(self):
        """«Pedir reposición», con los muebles y el motivo cargados."""
        action = self.action_open_work()
        action['params']['complement'] = True
        return action

    def action_open_pieces(self):
        return self._open_screen('pieces')

    def action_open_arrival(self):
        return self._open_screen('arrival')

    def action_open_assembly(self):
        return self._open_screen('assembly')

    def action_open_finished(self):
        return self._open_screen('finished')

    def action_print_labels(self, unit_ids):
        self._check_screen()
        units = self.unit_ids.filtered(lambda u: u.id in unit_ids and u.package_count)
        return self.env.ref(
            'al_construction_planner_mrp_furniture.action_report_package_label').report_action(units, config=False)

    def action_print_contract(self, contract_id):
        self._check_screen()
        return self.env.ref(
            'al_construction_planner_mrp_furniture.action_report_contract_sheet').report_action(
                self.contract_ids.filtered(lambda c: c.id == contract_id))

    def action_print_prepare(self, picking_id):
        self._check_screen()
        return self.env.ref(
            'al_construction_planner_mrp_furniture.action_report_prepare_list').report_action(
                self.env['stock.picking'].browse(picking_id))


class ConstructionManufacturingRequestUnit(models.Model):
    _inherit = 'construction.manufacturing.request.unit'

    def _tree_state(self):
        """(tono, rótulo) del mueble en el árbol y las pantallas. El de solo
        corte que llegó a la planta no se arma: falta recibirlo en almacén
        (paquete 1.31, M131-04)."""
        self.ensure_one()
        if self.state == 'arrived' and not self.needs_assembly:
            return 'todo', self.env._('Por recibir en almacén')
        return TREE_STATES[self.state]

    def _label_values(self):
        """Una etiqueta por bulto (M126-07, punto 2)."""
        labels = []
        for unit in self:
            task_sudo = unit.task_id.sudo()
            for number in range(1, unit.package_count + 1):
                labels.append({
                    'title': unit.request_id._title(),
                    'apartment': task_sudo.construction_apartment_task_id.name or '',
                    'name': task_sudo.name,
                    'package': self.env._('bulto %(n)s de %(total)s', n=number,
                                          total=unit.package_count),
                    'destination': self.env._('Obra') if unit.destination == 'site'
                    else unit.request_id._warehouse_label('assembly'),
                    'code': '%s|%s|%s' % (unit.request_id.name, unit.id, number)})
        return labels


class ConstructionManufacturingRequestContract(models.Model):
    _inherit = 'construction.manufacturing.request.contract'

    def _sheet_values(self):
        self.ensure_one()
        data = self.request_id.get_assembly_screen()
        # La hoja es de la contrata, aunque tenga dos filas (M131-04).
        own = next((c['id'] for c in data['contracts']
                    if c['id'] in self.request_id.sudo().contract_ids.filtered(
                        lambda c: c.partner_id == self.partner_id).ids), self.id)
        return {'title': data['title'],
                'units': [u for u in data['units'] if u['contract'] == own],
                'accessories': data['accessories'].get(own, [])}


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def action_construction_open_production(self):
        """M126-00: la jefatura consulta la producción de la obra."""
        self.ensure_one()
        requests = self.env['construction.manufacturing.request'].search([
            ('project_id', '=', self.id), ('is_global', '=', True), ('state', '!=', 'cancel')])
        if len(requests) == 1:
            return requests.action_open_work()
        return self.action_view_construction_mrp_requests()
