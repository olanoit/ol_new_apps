# -*- coding: utf-8 -*-
"""Paquete 1.33, M133-08: la vista de trabajo del requerimiento.

Una tabla por parte con el plan, lo que se pide, la diferencia y con qué se
cubre. Lo escrito es lo real desde que se guarda. Aprobar y pedir es un paso;
si excede el plan, el pedido sale solo cuando la jefatura lo aprueba."""
from collections import defaultdict
from types import SimpleNamespace

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

from odoo.addons.al_construction_planner.models.common import can_see_amounts, plural_label

from .global_order_config import PLANT_MANAGER_GROUP
from .request_global import ACTIVITY, PROJECT_HEAD

#: Estado de cada tramo de la barra de etapas.
DONE, CURRENT, NEXT = 'done', 'current', 'todo'
STAGES = ('cut', 'assembly')


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    priority = fields.Selection([
        ('0', 'Prioridad baja'), ('1', 'Prioridad media'), ('2', 'Prioridad alta'),
        ('3', 'Urgente')], string='Prioridad', default='0', index=True, tracking=True, copy=False)
    cut_pending_request = fields.Json(
        string='Pedido de corte por crear', readonly=True, copy=False,
        help='Fecha y quién pidió: el pedido para corte se crea al aprobarse el exceso.')

    @api.model
    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {'cut_pending_request', 'priority'}

    # ------------------------------------------------------------------
    # Estados que se leen de un vistazo
    # ------------------------------------------------------------------
    def _plan_status(self):
        """'none', 'over' o 'in': el plan de material del corte y el armado."""
        self.ensure_one()
        request = self.sudo()
        if not request.plan_id or not any(request._stage_has_plan(stage) for stage in STAGES):
            return 'none'
        return 'over' if any(request._excess_rows(stage) for stage in STAGES) else 'in'

    def _excess_names(self):
        """M135-04: los materiales que exceden el plan, con su nombre de planta."""
        products = dict.fromkeys(
            product for stage in STAGES for product, _qty, _plan in self._excess_rows(stage))
        return [product.construction_plant_name or product.name for product in products]

    def _is_waiting_head(self):
        self.ensure_one()
        return 'pending' in (self.analysis_state, self.assembly_deviation_state)

    def _work_labels(self):
        plan = {'none': (self.env._('Sin plan'), 'gray'),
                'replacement': (self.env._('Reposición'), 'plum'),
                'over': (self.env._('Excede el plan'), 'red'),
                'in': (self.env._('En plan'), 'teal')}[self._plan_status()]
        if self._is_waiting_head():
            approval = (self.env._('Esperando a jefatura'), 'amber')
        elif self.analysis_state == 'analysis':
            approval = (self.env._('Por aprobar'), 'amber')
        else:
            approval = (self.env._('Aprobado'), 'green')
        return [{'text': text, 'tone': tone} for text, tone in (plan, approval)]

    def _work_stages(self):
        """[(nombre, estado)] de los pasos: las etapas del tablero (M134-06)."""
        Stage = self.env['construction.request.stage']
        # sudo: solo se leen los nombres de las etapas.
        request_sudo, current = self.sudo(), self.sudo().board_stage_id
        rows = Stage._board_rows(self.company_id) | current
        site = request_sudo._board_site_stages()
        solo = bool(request_sudo.unit_ids) and not any(
            request_sudo.unit_ids.mapped('needs_assembly'))
        rows = rows.filtered(lambda r: (
            r == current or (r.key != 'site' or r.stage_id in site)
            and r.key != 'closed' and not (solo and r.key == 'assembly'))).sorted()
        rows = self._work_stage_rows(rows)
        ids = rows.ids
        now = ids.index(current.id) if current else 0
        return [{'name': self._work_stage_name(row), 'kind': row.kind, 'state': DONE if index < now else
                 CURRENT if index == now else NEXT} for index, row in enumerate(rows)]

    def _work_stage_rows(self, rows):
        """Las etapas por las que pasa este requerimiento."""
        return rows

    def _work_stage_name(self, row):
        return row.name

    def _work_stage_text(self, stages):
        index = next((i for i, stage in enumerate(stages) if stage['state'] == CURRENT), None)
        if index is None:
            return ''
        # sudo: el siguiente paso sale de documentos de las dos plantas.
        step = self.sudo()._board_next_step()[0]
        now = stages[index]['name']
        if step and step != now:
            now = self.env._('%(stage)s: %(step)s', stage=now, step=step[:1].lower() + step[1:])
        following = stages[index + 1]['name'] if index + 1 < len(stages) else ''
        return self.env._('%(now)s · sigue %(next)s', now=now, next=following) \
            if following else now

    def _can_set_priority(self):
        """La jefatura de proyectos y los encargados de planta."""
        self.ensure_one()
        user = self.env.user
        return bool(user.has_group(PROJECT_HEAD) or user.has_group(PLANT_MANAGER_GROUP))

    def action_set_priority(self, priority):
        self.ensure_one()
        self.check_access('read')
        if self.state == 'cancel':
            raise UserError(self.env._('%s está cancelado.', self.name))
        if not self._can_set_priority():
            raise AccessError(self.env._(
                'La prioridad la cambian la jefatura de proyectos y los encargados de planta.'))
        if priority not in dict(self._fields['priority'].selection):
            raise UserError(self.env._('Elige una prioridad de la lista.'))
        # sudo: el requerimiento solo se lee; el cambio queda en el historial.
        self.sudo().priority = priority
        return priority

    def _work_header(self):
        request = self.sudo()
        count = len(request.space_task_ids)
        data = [{'text': '%s %s' % (count, self._noun(count))}]
        dates = self._board_dates()
        needed = dates['needed']
        if needed:
            late = needed < fields.Date.context_today(self) and self._step() <= 2
            data.append({
                'text': self.env._('Vencido: se necesitaba el %s', self._long_day(needed))
                if late else self.env._('Se necesita el %s', self._long_day(needed)),
                'late': late,
                # Paquete 1.35, M135-05: la del plan, si la confirmada es otra.
                'plan': self.env._('plan %s', self._long_day(dates['plan']))
                if dates['plan'] else '',
                'plan_late': dates['plan_late']})
        data += self._work_plants()
        stages = self._work_stages()
        return {
            'number': self.name, 'title': self._title(), 'priority': self.priority or '0',
            'can_priority': self._can_set_priority(), 'labels': self._work_labels(),
            'data': data, 'stages': stages, 'stage_text': self._work_stage_text(stages),
        }

    def _work_plants(self, other=None):
        """«Corte: …» y «Armado: …». ``other``: de quién tomar la planta si
        este ya no tiene órdenes."""
        data = []
        for label, stage in ((self.env._('Corte: '), 'cut'), (self.env._('Armado: '), 'assembly')):
            source = self if self._warehouse_label(stage) or not other else other
            name = source._warehouse_label(stage)
            if name:
                data.append({'text': label, 'strong': name,
                             'title': source._stage_head_text(stage)})
        return data

    def _work_groups(self):
        """Los muebles por departamento y por tipo de ambiente."""
        request = self.sudo()
        spaces = request.space_task_ids
        assembly = request._assembly_spaces()
        manual = request._manual_spaces()
        types = spaces._construction_space_types()
        many_floors = len(spaces.construction_floor_task_id) > 1

        def number(space):
            # «Dpto 401» se nombra «401» junto al mueble.
            name = (space.construction_apartment_task_id or space.parent_id).name or ''
            last = name.split()[-1:] or ['']
            return last[0] if any(c.isdigit() for c in last[0]) and len(name.split()) == 2 \
                else name

        def item(space, by_type):
            full = ' · '.join(filter(None, [space.name, number(space)]))
            return {
                'key': str(space.id), 'task_id': space.id, 'spaces': [space.id],
                'name': full if by_type else space.name, 'full': full,
                'manual': space in manual,
                'work': self.env._('corte y armado') if space in assembly
                else self.env._('solo corte')}

        groups, by_type = {}, {}
        for space in spaces.sorted(lambda s: (
                s.construction_floor_task_id.sequence, s.construction_floor_task_id.name or '',
                (s.construction_apartment_task_id or s.parent_id).sequence,
                (s.construction_apartment_task_id or s.parent_id).name or '',
                s.sequence, s.name or '')):
            parent = space.construction_apartment_task_id or space.parent_id
            floor = space.construction_floor_task_id.name or ''
            name = parent.name or self.env._('Sin departamento')
            if many_floors and floor and floor.lower() not in name.lower():
                name = '%s · %s' % (floor, name)
            group = groups.setdefault(parent.id, {
                'key': 'g%s' % parent.id, 'task_id': parent.id, 'name': name, 'full': name,
                'spaces': [], 'items': []})
            group['items'].append(item(space, False))
            group['spaces'].append(space.id)
            key, label = types.get(space.id, ('space', self.env._('Otros')))
            group = by_type.setdefault(key, {
                'key': 't%s' % key, 'task_id': False, 'name': label, 'spaces': [], 'items': []})
            group['items'].append(item(space, True))
            group['spaces'].append(space.id)
        for key, group in by_type.items():
            if key != 'space':
                group['name'] = plural_label(group['name'])
            group['full'] = group['name']
        return {'apartment': list(groups.values()),
                'type': list(by_type.values()) if types else []}

    # ------------------------------------------------------------------
    # La tabla
    # ------------------------------------------------------------------
    def _work_quantities(self, stage):
        """{producto: (a pedir, plan con que se mide, plan exacto)}: lo que
        muestran la vista de trabajo y la lista del tablero (M135-04)."""
        request = self.sudo()
        totals = defaultdict(float)
        for line in request._stage_lines(stage):
            totals[line.product_id] += line.qty
        plan = defaultdict(float)
        for by_product in request._plan_qty(stage).values():
            for product, qty in by_product.items():
                plan[product] += qty
        return {product: (qty, request._compare_plan(product, plan.get(product, 0.0)),
                          plan.get(product, 0.0)) for product, qty in totals.items()}

    def _work_price(self, product, prices):
        """El precio del plan; sin él, el costo del producto."""
        return prices.get(product, product.with_company(self.company_id).standard_price)

    def _work_rows(self, stage, see_amounts):
        """Una fila por material: el total de lo cargado en cualquier nivel."""
        request = self.sudo()
        quantities = request._work_quantities(stage)
        requested = request._stage_requested(stage)
        excess = {product for product, _qty, _plan in request._excess_rows(stage)}
        coverage = request._requested_coverage(stage) if requested \
            else request._stage_coverage(stage)
        prices = request._plan_prices(stage) if see_amounts else {}
        families = self.env['construction.material.family'].sudo()._by_product(list(quantities))
        rows = []
        for product, (qty, compare, exact) in quantities.items():
            family = families[product]
            row = self._product_data(product, family)
            cover = coverage.get(product)
            whole = product._construction_is_whole(self.company_id, 'production')
            row.update({
                'qty': qty, 'plan': compare, 'diff': qty - compare, 'whole': whole,
                'over': product in excess,
                # Sin material en el plan de la parte no hay contra qué medir.
                'out': not exact and bool(request.plan_id),
                'unit': self._unit_label(product, row['kind'], qty),
                'cover': {key: cover[key] for key in (
                    'plant', 'transfer', 'buy', 'missing', 'mode')} if cover else False,
                'remnant': False,
            })
            if see_amounts:
                row['price'] = request._work_price(product, prices)
            rows.append(row)
        order = {f.id: (f.sequence, f.id) for f in set(families.values())}
        # Por el plan y el nombre: una fila no se mueve mientras se corrige.
        rows.sort(key=lambda r: (order.get(r['family'], (99, 0)), -r['plan'], r['name']))
        groups = []
        for row in rows:
            if not groups or groups[-1]['id'] != row['family']:
                family = self.env['construction.material.family'].sudo().browse(row['family'])
                groups.append({'id': family.id, 'name': family.name or self.env._('Otros'),
                               'kind': row['kind'], 'rows': []})
            groups[-1]['rows'].append(row)
        return groups

    def _requested_coverage(self, stage):
        """La cobertura con que salió el pedido, de sus documentos."""
        request = self.sudo()
        orders = request.global_cut_id if stage == 'cut' else request._assembly_orders()
        result = {}
        for raw in orders.move_raw_ids.filtered(
                lambda m: m.construction_supply_stage == stage and m.state != 'cancel'):
            levels = request._levels(raw)
            for move in (levels[-1] if levels else raw).filtered(lambda m: m.state != 'cancel'):
                product = move.product_id
                cover = result.setdefault(product, {
                    'plant': 0.0, 'transfer': 0.0, 'buy': 0.0, 'missing': 0.0, 'none': 0.0,
                    'mode': 'auto'})
                qty = move.product_uom._compute_quantity(
                    move.product_uom_qty, product.uom_id, round=False)
                if move._construction_open_purchase():
                    key = 'buy'
                elif move.move_orig_ids.filtered(
                        lambda m: m.construction_shortage_stage and m.state != 'cancel'):
                    key = 'transfer'
                else:
                    key = 'plant'
                cover[key] += qty
        return result

    def _cut_split(self):
        """{producto: {mueble: cantidad}} de lo que se pide para corte: por
        las piezas del despiece, por el plan o en partes iguales."""
        request = self.sudo()
        spaces = request.space_task_ids
        plan = request._plan_qty('cut')
        root, result = {}, defaultdict(lambda: defaultdict(float))
        for line in request._stage_lines('cut'):
            if not line.task_id:
                root[line.product_id] = root.get(line.product_id, 0.0) + line.qty
                continue
            path = line.task_id.construction_path or ''
            own = spaces.filtered(lambda s, t=line.task_id, p=path: s == t or (
                p and (s.construction_path or '').startswith(p))) or spaces
            for space in own:
                result[line.product_id][space] += line.qty / len(own)
        pieces = request._real_by_space(root) if request.breakdown_date else {}
        for product, qty in root.items():
            weights = {space: by_product[product] for space, by_product in pieces.items()
                       if by_product.get(product)} or {
                space: plan[space][product] for space in spaces
                if space in plan and plan[space].get(product)}
            total = sum(weights.values())
            if not total:
                weights, total = dict.fromkeys(spaces, 1.0), float(len(spaces))
            for space, weight in weights.items():
                result[product][space] += qty * weight / total
        return result

    def _work_shares(self, stage):
        """{mueble: {producto: [plan, su parte]}}: lo que se ve al elegir un
        nivel."""
        request = self.sudo()
        shares = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
        plan = defaultdict(float)
        for space, by_product in request._plan_qty(stage).items():
            for product, qty in by_product.items():
                shares[space.id][product.id][0] += qty
                plan[product] += qty
        if stage == 'cut':
            for product, by_space in request._cut_split().items():
                # El redondeo a planchas enteras del total no es de ningún mueble.
                total = sum(by_space.values())
                scale = request._exact_qty(product, total, plan[product]) / total if total else 1.0
                for space, qty in by_space.items():
                    shares[space.id][product.id][1] += qty * scale
        else:
            for product, rows in request._assembly_split().items():
                for _order, space, qty in rows:
                    shares[space.id][product.id][1] += qty
        return {space: dict(by_product) for space, by_product in shares.items()}

    def _work_editable(self, stage):
        """Quien opera la parte, mientras no se pidió ni espera aprobación."""
        try:
            self._check_stage_editable(stage)
        except (AccessError, UserError):
            return False
        return True

    def _work_split(self):
        """Paquete 1.33, M133-06: el reparto de cada accesorio entre los
        muebles por armar, por material."""
        request = self.sudo()
        orders = request._assembly_orders()
        by_product = defaultdict(list)
        for line in request._stage_lines('assembly'):
            by_product[line.product_id].append(line)
        result = {}
        for product, rows in request._assembly_split(orders).items():
            lines = by_product.get(product)
            if not lines:
                continue
            source = lines[0] if len(lines) == 1 else SimpleNamespace(
                task_id=False, product_id=product)
            text = request._split_text(source, rows)
            if not text:
                continue
            totals = defaultdict(float)
            for order, space, qty in rows:
                totals[order, space] += qty
            unit = self._unit_label(product, 'accessory', 2)
            result[product.id] = {
                'text': text, 'total': request._qty_text(sum(totals.values())),
                'unit': plural_label(unit) if len(unit) > 2 and unit.isalpha() else unit,
                'rows': [{
                    'key': index, 'order_id': order.id, 'order': order.name,
                    'space': ' · '.join(filter(None, [
                        space.name, space.construction_apartment_task_id.name,
                        space.construction_typology_id.name])),
                    'qty': request._qty_text(qty)}
                    for index, ((order, space), qty) in enumerate(totals.items())]}
        return result

    def _work_stage(self, stage, see_amounts):
        requested = self._stage_requested(stage)
        operates = self._can_edit() and self._can_operate_stage(stage)
        return {
            'families': self._work_rows(stage, see_amounts), 'shares': self._work_shares(stage),
            'editable': self._work_editable(stage), 'operates': operates,
            'readonly_text': '' if operates else (
                self._stage_foreign_text(stage) if self._can_edit() else self.env._(
                    'Solo lectura: analiza y pide el jefe de planta de producción')),
            'warehouse': self._warehouse_label(stage),
            'other': self._warehouse_name(self._other_warehouse(stage)),
            'can_transfer': bool(self.company_id.construction_shortage_transfer
                                 and self._shortage_route(stage)),
            'can_buy': self.company_id.construction_shortage_purchase,
            'split': self._work_split() if stage == 'assembly' else {},
            'requested': requested, 'main': self._work_main(stage, operates),
        }

    # ------------------------------------------------------------------
    # El botón principal
    # ------------------------------------------------------------------
    def _work_main(self, stage, operates):
        """El único botón principal, según el estado y la parte."""
        def button(label, action, **extra):
            return dict({'label': label, 'action': action, 'disabled': False, 'why': ''}, **extra)

        head = self.env.user.has_group(PROJECT_HEAD)
        pending = self.assembly_deviation_state == 'pending' if stage == 'assembly' \
            and self.assembly_deviation_state else self.analysis_state == 'pending'
        if pending and not self._stage_requested(stage):
            open_approval = self._analysis_open_approval()
            if stage == 'cut' or self.assembly_deviation_state == 'pending':
                info = self._analysis_pending_info()
                if head and not open_approval:
                    return button(self.env._('Aprobar exceso'), 'approve_excess',
                                  why=info.get('text', ''))
                return button(self.env._('Ver solicitud'), 'approval', why=info.get('text', ''),
                              approval_id=info.get('approval_id')) if operates or head else False
        if stage == 'cut' and head and self.global_cut_id \
                and self.global_cut_id.sudo()._construction_global_excess_pending():
            return button(self.env._('Aprobar exceso'), 'cut_excess')
        if not operates:
            return False
        if stage == 'assembly':
            if not self._stage_requested('assembly'):
                label = self.env._('Pedir para armado')
                if self.analysis_state in ('analysis', 'pending'):
                    return button(label, 'none', disabled=True, why=self.env._(
                        'Primero se aprueba el requerimiento'))
                policy, _rows = self._assembly_policy()
                if policy == 'approval':
                    label = self.env._('Enviar a aprobación')
                return button(label, 'assembly', disabled=not self._stage_totals('assembly'),
                              why='' if self._stage_totals('assembly') else self.env._(
                                  'No hay material para pedir'))
            delivery = self._stage_delivery('assembly')
            return button(self.env._('Ver entrega'), 'delivery',
                          delivery_id=delivery.id) if delivery else False
        if not self._stage_requested('cut'):
            return self._work_main_cut(button)
        step = self._step()
        if step == 1:
            delivery = self._pending_cut_delivery()
            return button(self.env._('Ver entrega'), 'delivery',
                          delivery_id=delivery.id) if delivery else False
        started = self.sudo().global_cut_id.construction_cut_started
        if step == 2:
            return button(self.env._('Terminar corte') if started else self.env._('Iniciar corte'),
                          'screen', tag='al_construction_request_cut')
        label, screen = self._stage_screen()
        return button(label, 'screen', tag='al_construction_request_%s' % screen) if screen \
            else False

    def _stage_screen(self):
        """(botón, pantalla) de lo que toca después del corte, según la etapa."""
        self.ensure_one()
        return {
            'cut_packing': (self.env._('Ver packing'), 'pieces'),
            'transfer': (self.env._('Recibir piezas'), 'arrival'),
            'assembly': (self.env._('Ver armado'), 'assembly'),
            'assembly_packing': (self.env._('Ver packing'), 'finished'),
            'site_dispatch': (self.env._('Ver despacho'), 'finished'),
        }.get(self.board_stage, ('', False))

    def _work_main_cut(self, button):
        totals = self._stage_totals('cut')
        why = '' if totals else self.env._('No hay material para pedir')
        if totals and self.company_id.construction_use_breakdown \
                and self.company_id.construction_breakdown_required and not self.breakdown_date \
                and self.real_source != 'manual':
            why = self.env._('Falta cargar el despiece')
        if self.analysis_state != 'analysis':
            return button(self.env._('Pedir material'), 'request', disabled=bool(why), why=why)
        rows, policy = self._analysis_excess(), self._analysis_policy()[0]
        if rows and policy == 'approval':
            return button(self.env._('Enviar a aprobación'), 'send', disabled=bool(why), why=why)
        if rows and policy == 'block':
            return button(self.env._('Aprobar y pedir'), 'approve', disabled=True, why=self.env._(
                'La obra no deja pedir sobre la tolerancia: corrige las cantidades'))
        return button(self.env._('Aprobar y pedir'), 'approve', disabled=bool(why), why=why)

    def _stage_delivery(self, stage):
        """La entrega por hacer de una parte; si no queda, la última."""
        pickings = self.sudo()._stage_pickings(stage).filtered(
            lambda p: p.state != 'cancel' and p.picking_type_id.warehouse_id
            == self._stage_warehouse(stage))
        return (pickings.filtered(lambda p: p.state != 'done') or pickings.sorted(
            'id', reverse=True))[:1]

    # ------------------------------------------------------------------
    # Datos de la pantalla
    # ------------------------------------------------------------------
    def get_work_data(self):
        data = super().get_work_data()
        data['work'] = self._work_data()
        data['groups'] = self._work_groups()
        return data

    def _work_data(self):
        see_amounts = can_see_amounts(self.env)
        stages = [stage for stage in STAGES if stage == 'cut' or self._assembly_orders()]
        return {
            'header': self._work_header(), 'see_amounts': see_amounts,
            'currency': self.currency_id.symbol,
            'stages': {stage: self._work_stage(stage, see_amounts) for stage in stages},
            'menu': self._work_menu(),
        }

    def _work_menu(self):
        """Las opciones de «Más» que dependen del estado y del permiso."""
        cut = self._can_edit() and self._can_operate_stage('cut')
        requested = bool(self.cut_requested_date)
        return {
            'breakdown': bool(cut and self.company_id.construction_use_breakdown),
            'attach': bool(cut and not requested),
            'withdraw': bool(cut and not requested and self.analysis_state == 'pending'),
            'withdraw_assembly': bool(
                self.assembly_deviation_state == 'pending' and self._can_edit()
                and self._can_operate_stage('assembly')),
            'reopen': bool(cut and not requested and self.analysis_state == 'approved'
                           and self.company_id.construction_block_analysis),
            'complement': bool(self._can_edit() and requested),
            'cancel': bool(cut and self.global_cut_id and self._stage_state('cut') == 'ordered'
                           and self._step() == 1),
        }

    def get_history(self):
        """Los mensajes del requerimiento, del más nuevo al más antiguo.
        También los de un cancelado (M135-02)."""
        self.ensure_one()
        self.check_access('read')
        messages = self.message_ids.filtered(lambda m: m.message_type != 'user_notification')
        return [{
            'id': message.id, 'author': message.author_id.name or '',
            'date': self._event_moment(message.date), 'body': message.body or '',
            'changes': [
                '%s: %s → %s' % (value['fieldInfo']['changedField'],
                                 value['oldValue'] or '–', value['newValue'] or '–')
                for value in message.sudo().tracking_value_ids._tracking_value_format()]}
            for message in messages[:80]]

    def get_work_refresh(self):
        """Lo que cambia con cada cantidad: la cabecera, las tablas y el botón."""
        self._check_screen()
        return self._work_data()

    # ------------------------------------------------------------------
    # Cambios en la tabla
    # ------------------------------------------------------------------
    def _product_lines(self, stage, product_id):
        lines = self._stage_lines(stage).filtered(lambda m: m.product_id.id == product_id)
        if not lines:
            raise UserError(self.env._('El material ya no está en el requerimiento.'))
        return lines

    def _set_product_qty(self, lines, qty):
        """El cambio del total va a lo cargado en todo el requerimiento; si no
        alcanza, baja lo de los niveles."""
        Material_sudo = self.env['construction.manufacturing.request.material'].sudo()
        root = lines.filtered(lambda m: not m.task_id)[:1]
        delta = qty - sum(lines.mapped('qty'))
        if delta > 0 and not root:
            Material_sudo.create({
                'request_id': self.id, 'stage': lines[0].stage, 'qty': delta,
                'product_id': lines[0].product_id.id, 'cover_mode': lines[0].cover_mode})
            return
        # sudo: el bloque lo escribe el requerimiento, ya comprobado quién.
        for line in (root | (lines - root).sorted('id', reverse=True)).sudo():
            new = max(line.qty + delta, 0.0)
            delta -= new - line.qty
            line.qty = new
            if not delta:
                break
        if qty:
            lines.filtered(lambda m: m.task_id and not m.qty).sudo().unlink()

    def _whole_qty(self, product, qty):
        """Un tablero se pide en planchas enteras."""
        if qty > 0 and product._construction_is_whole(self.company_id, 'production'):
            return product._construction_whole_qty(qty, self.company_id)
        return qty

    def action_row_set(self, stage, product_id, qty, known_qty=None):
        """Cambia «A pedir». Si otra persona lo cambió antes, no escribe."""
        self.ensure_one()
        self._check_stage_editable(stage)
        lines = self._product_lines(stage, product_id)
        qty = self._whole_qty(lines.product_id, qty)
        total, uom = sum(lines.mapped('qty')), lines.product_id.uom_id
        changed = known_qty is not None and uom.compare(total, known_qty)
        if qty < 0:
            raise UserError(self.env._('La cantidad no puede ser negativa.'))
        if not changed and uom.compare(total, qty):
            self._set_product_qty(lines, qty)
            self._analysis_material_changed(stage)
        return {'changed_at': fields.Datetime.context_timestamp(
            self, max(lines.mapped('write_date'))).strftime('%H:%M') if changed else False,
            'work': self._work_data()}

    def action_row_plan(self, stage, product_id):
        """«Al plan»: la cantidad del plan, en planchas enteras si es tablero."""
        self.ensure_one()
        self._check_stage_editable(stage)
        lines = self._product_lines(stage, product_id)
        product = lines.product_id
        plan = sum(by_product.get(product, 0.0)
                   for by_product in self.sudo()._plan_qty(stage).values())
        return self.action_row_set(stage, product_id, self.sudo()._compare_plan(product, plan))

    def action_row_add(self, stage, product_id, qty, task_id=False):
        """«Agregar»: si el material ya está en la lista, suma."""
        product = self.env['product.product'].browse(product_id).exists()
        mode = self._stage_lines(stage).filtered(
            lambda m: m.product_id == product)[:1].cover_mode or 'auto'
        self.action_material_add(stage, product_id, self._whole_qty(product, qty), task_id)
        if mode != 'auto':
            self.action_set_cover(stage, product_id, mode)
        return {'work': self._work_data()}

    def _stage_snapshot(self, lines):
        return [{'product_id': line.product_id.id, 'task_id': line.task_id.id, 'qty': line.qty,
                 'cover_mode': line.cover_mode} for line in lines]

    def action_row_remove(self, stage, product_id):
        """«Quitar»; devuelve lo quitado para «Deshacer»."""
        self.ensure_one()
        self._check_stage_editable(stage)
        lines = self._product_lines(stage, product_id)
        undo = self._stage_snapshot(lines)
        lines.sudo().unlink()
        self._analysis_material_changed(stage)
        return {'undo': {'lines': undo, 'products': [product_id]}, 'work': self._work_data()}

    def action_row_cover(self, stage, product_id, mode):
        self.action_set_cover(stage, product_id, mode)
        return {'work': self._work_data()}

    def action_stage_restore(self, stage, undo):
        """«Deshacer»: deja los materiales como estaban."""
        self.ensure_one()
        self._check_stage_editable(stage)
        lines = self._stage_lines(stage)
        if undo.get('products'):
            lines = lines.filtered(lambda m: m.product_id.id in undo['products'])
        lines.sudo().unlink()
        values = []
        for data in undo.get('lines') or []:
            task = self.env['project.task'].browse(data.get('task_id') or [])
            self._check_level(task)
            if not data['qty'] >= 0:
                raise UserError(self.env._('La cantidad no puede ser negativa.'))
            values.append({
                'request_id': self.id, 'stage': stage, 'product_id': data['product_id'],
                'task_id': task.id, 'qty': data['qty'],
                'cover_mode': data.get('cover_mode') or 'auto'})
        self.env['construction.manufacturing.request.material'].sudo().create(values)
        self._analysis_material_changed(stage)
        return {'work': self._work_data()}

    # ------------------------------------------------------------------
    # Copiar material de otro
    # ------------------------------------------------------------------
    def _copy_source_domain(self, stage):
        return Domain('project_id', '=', self.project_id.id) & Domain('id', '!=', self.id) \
            & Domain('is_global', '=', True) & Domain('state', '!=', 'cancel') \
            & Domain('company_id', '=', self.company_id.id) \
            & Domain('material_ids', 'any', [('stage', '=', stage)])

    def _option_label(self):
        """«Piso 4 · 17 muebles»."""
        spaces = self.sudo().space_task_ids
        return ' · '.join(filter(None, [
            self._floors_label(spaces.construction_floor_task_id),
            '%s %s' % (len(spaces), self._noun(len(spaces)))]))

    def get_copy_sources(self, stage):
        self._check_screen()
        self._check_stage_editable(stage)
        return [{'id': request.id, 'number': request.name, 'detail': request._option_label()}
                for request in self.search(self._copy_source_domain(stage), limit=80)]

    def action_copy_from(self, stage, source_id):
        """Las cantidades del otro reemplazan «A pedir»; el plan no cambia."""
        self.ensure_one()
        self._check_stage_editable(stage)
        source = self.search(self._copy_source_domain(stage) & Domain('id', '=', source_id))
        if not source:
            raise UserError(self.env._('Elige un requerimiento de la misma obra con material.'))
        lines = self._stage_lines(stage)
        undo = self._stage_snapshot(lines)
        lines.sudo().unlink()
        self.env['construction.manufacturing.request.material'].sudo().create([{
            'request_id': self.id, 'stage': stage, 'product_id': product.id, 'qty': qty}
            for product, qty in source.sudo()._stage_totals(stage).items()])
        self._analysis_material_changed(stage)
        self.message_post(body=self.env._(
            '%(user)s copió el material de %(origin)s.', user=self.env.user.name,
            origin=source.name))
        return {'undo': {'lines': undo}, 'number': source.name, 'work': self._work_data()}

    def action_attach_printed(self, filename, content):
        """«Adjuntar orden impresa»: queda en el historial."""
        self.ensure_one()
        self._check_stage_manager('cut')
        # sudo: el encargado de planta solo lee el requerimiento.
        attachment = self.env['ir.attachment'].sudo().create({
            'name': filename or self.env._('Orden de corte impresa'), 'datas': content,
            'res_model': self._name, 'res_id': self.id})
        self.message_post(body=self.env._('%s adjuntó la orden impresa.', self.env.user.name),
                          attachment_ids=attachment.ids)
        return True

    # ------------------------------------------------------------------
    # Paneles
    # ------------------------------------------------------------------
    def _count_materials(self, count):
        return self.env._('1 material') if count == 1 else self.env._('%s materiales', count)

    def _panel_coverage(self, stage):
        """Cuántos materiales salen de cada origen; uno con dos cuenta en los
        dos."""
        covers = list(self._stage_coverage(stage).values())
        rows = [(self.env._('Completos en %s', self._warehouse_label(stage)), len([
            c for c in covers if not (c['transfer'] or c['buy'] or c['missing'])]), '')]
        other = self._warehouse_name(self._other_warehouse(stage))
        for key, label, tone in (
                ('transfer', self.env._('Se traen de %s', other), ''),
                ('buy', self.env._('Se compran'), ''),
                ('missing', self.env._('Falta sin pedir'), 'red')):
            count = len([c for c in covers if c[key]])
            if count:
                rows.append((label, count, tone))
        return {
            'rows': [{'label': label, 'count': count, 'tone': tone}
                     for label, count, tone in rows],
            'transfer': any(c['transfer'] for c in covers), 'buy': any(c['buy'] for c in covers),
            'none': len([c for c in covers if c['none'] and c['buy']]),
        }

    def _panel_effect(self, coverage, waits):
        documents = [self.env._('entrega')]
        if coverage['transfer']:
            documents.append(self.env._('traslado'))
        if coverage['buy']:
            documents.append(self.env._('requerimiento de compra'))
        if waits:
            return self.env._('Al aprobarse, el pedido sale solo: %s.', self._join(documents))
        articles = {0: self.env._('la entrega')}
        named = [articles[0]] + [self.env._('el %s', name) for name in documents[1:]]
        return (self.env._('Se crea %s.', named[0]) if len(named) == 1
                else self.env._('Se crean %s.', self._join(named)))

    def _join(self, names):
        if len(names) < 2:
            return ''.join(names)
        return self.env._('%(first)s y %(last)s', first=', '.join(names[:-1]), last=names[-1])

    def _panel_excess(self, rows):
        families = self.env['construction.material.family'].sudo()._by_product(
            [product for product, _qty, _plan in rows])
        return [{
            'name': product.construction_plant_name or product.name,
            'qty': '+%s %s' % (self._qty_text(qty - plan), self._unit_label(
                product, families[product].kind, qty - plan)),
        } for product, qty, plan in rows]

    def get_request_panel(self, stage):
        """Los paneles «Enviar a aprobación», «Aprobar y pedir material»,
        «Pedir material» y «Pedir accesorios para armado»."""
        self._check_screen()
        self._check_stage_manager(stage)
        coverage = self._panel_coverage(stage)
        notify = bool(coverage['none'] and self.company_id.construction_shortage_notify)
        if stage == 'cut':
            analysis = self.analysis_state == 'analysis'
            rows = self._analysis_excess() if analysis else []
            policy = self._analysis_policy()[0]
            date = self._proposed_cut_date(self._needed_date())
        else:
            policy, rows = self._assembly_policy()
            analysis = False
            date = max(self.date_cut or self._needed_date() or fields.Date.context_today(self),
                       fields.Date.context_today(self))
        waits = bool(rows and policy == 'approval')
        if stage == 'assembly':
            title, confirm = self.env._('Pedir accesorios para armado'), self.env._(
                'Pedir para armado')
            label = self.env._('Accesorios listos para armar el')
        else:
            label = self.env._('Material listo para cortar el')
            title, confirm = (self.env._('Aprobar y pedir material'), self.env._(
                'Aprobar y pedir')) if analysis else (
                self.env._('Pedir material'), self.env._('Pedir material'))
        if waits:
            title = confirm = self.env._('Enviar a aprobación')
        data = {
            'stage': stage, 'title': title, 'confirm': confirm, 'coverage': coverage['rows'],
            'excess': self._panel_excess(rows), 'reason_required': waits,
            'warn': bool(rows and policy == 'warn'), 'date_label': label,
            'date': fields.Date.to_string(date), 'effect': self._panel_effect(coverage, waits),
            'approves': bool(analysis), 'notice': '', 'groups': [], 'partners': [],
        }
        if notify:
            data['notice'] = self.env._(
                'Ninguna planta tiene %s. Se avisa a quien pidió el requerimiento y a su jefe.',
                self._count_materials(coverage['none']))
        if stage == 'assembly':
            dialog = self.get_assembly_dialog_data()
            data.update(groups=dialog['groups'], partners=dialog['partners'])
        return data

    def action_approve_and_request(self, date=None, reason=None):
        """Aprobar y pedir en un paso. Si excede y la obra pide aprobación, la
        solicitud sale y el pedido espera con su fecha."""
        self.ensure_one()
        self._check_analysis()
        self.lock_for_update()
        request = self.sudo()
        request._check_cut_ready()
        rows = request._analysis_excess()
        waits = bool(rows and request._analysis_policy()[0] == 'approval')
        if waits and not (reason or '').strip():
            raise UserError(self.env._('Escribe el motivo del exceso.'))
        date = fields.Date.to_date(date) or self._proposed_cut_date(self._needed_date())
        if waits:
            request.cut_pending_request = {
                'date': fields.Date.to_string(date), 'user_id': self.env.user.id}
        self.action_analysis_approve(reason)
        if not waits:
            self.action_request_cut(date)
        return {'state': self.analysis_state}

    def _analysis_set_approved(self, approver, rows, reason=None, channel='view'):
        res = super()._analysis_set_approved(approver, rows, reason, channel)
        data = self.cut_pending_request
        if not data:
            return res
        self.cut_pending_request = False
        requester = self.env['res.users'].browse(data.get('user_id') or []).exists()
        try:
            # El pedido es de quien lo envió, con sus permisos; un fallo no
            # anula la aprobación.
            with self.env.cr.savepoint():
                self.with_user(requester or self.env.user).action_request_cut(data.get('date'))
        except (UserError, AccessError) as error:
            self._schedule('analysis_cut', self._plant_managers('cut'), note=self.env._(
                'El exceso se aprobó, pero el pedido no se pudo crear: %s Pide el material para '
                'corte.', error))
        return res

    def _analysis_cleared_values(self):
        return dict(super()._analysis_cleared_values(), cut_pending_request=False)

    def action_request_cut(self, date=None):
        res = super().action_request_cut(date)
        self.sudo().activity_unlink([ACTIVITY % 'analysis_cut'])
        return res

    def action_request_assembly(self, date=None, contracts=None, comment=None):
        self.ensure_one()
        if self.is_global and self.analysis_state in ('analysis', 'pending'):
            self._check_stage_operator('assembly')
            raise UserError(self.env._('Primero se aprueba el requerimiento.'))
        return super().action_request_assembly(date, contracts, comment)
