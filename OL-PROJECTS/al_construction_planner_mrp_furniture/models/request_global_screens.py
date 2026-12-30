# -*- coding: utf-8 -*-
"""Datos de las pantallas del paquete 1.26: inicio, vista de trabajo, ventanas
de pedido y preparación del almacén. Todo en palabras: sin códigos de orden,
de producto ni de ubicación."""
import copy
import re
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.tools.misc import format_date, formatLang

from odoo.addons.al_construction_planner.models.common import plural_label

from .global_order_config import MODULE, PLANT_MANAGER_GROUP
from .request_flow import ASSEMBLED_STATES

REQUESTS_MENU = 'al_construction_planner_mrp.menu_mrp_manufacturing_requests'
PLANNER_REQUESTS_MENU = 'al_construction_planner_mrp.menu_planner_manufacturing_requests'
#: Paquete 1.27, M127-08: se ocultan sin «Fabricación en bloque».
BLOCK_MENUS = tuple(MODULE + '.' + name for name in (
    'menu_stock_prepare_material', 'menu_mrp_material_families', 'menu_mrp_request_cut',
    'menu_mrp_request_assembly', 'menu_stock_request_pieces', 'menu_stock_request_arrival',
    'menu_stock_request_finished', 'menu_mrp_cut_cost', 'menu_mrp_breakdown_column',
    'menu_mrp_breakdown_equivalence', 'menu_mrp_plants', 'menu_mrp_requests',
    'menu_mrp_requests_mine', 'menu_mrp_requests_board', 'menu_mrp_request_finished',
    'menu_mrp_piece_types', 'menu_mrp_request_stages'))
BOARD_MENU = MODULE + '.menu_mrp_requests_board'

HOME_TAG = 'al_construction_request_home'
WORK_TAG = 'al_construction_request_work'
PREPARE_TAG = 'al_construction_request_prepare'
#: Paquete 1.28, M128-09: columnas del inicio con los nombres del tablero.
HOME_COLUMNS = ['analysis', 'order', 'wait', 'cut', 'cut_packing', 'transfer', 'assembly',
                'assembly_packing']


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    # ------------------------------------------------------------------
    # Palabras
    # ------------------------------------------------------------------
    def _day_label(self, date):
        if not date:
            return ''
        return format_date(self.env, date, date_format='EEE dd/MM').replace('.', '')

    def _moment_label(self, moment):
        if not moment:
            return ''
        local = fields.Datetime.context_timestamp(self, moment)
        if local.date() == fields.Date.context_today(self):
            return self.env._('hoy %s', local.strftime('%H:%M'))
        return '%s %s' % (self._day_label(local.date()), local.strftime('%H:%M'))

    def _event_moment(self, moment):
        """«vie 11/12 10:54», siempre con el día (M128-08)."""
        if not moment:
            return ''
        local = fields.Datetime.context_timestamp(self, moment)
        return '%s %s' % (self._day_label(local.date()), local.strftime('%H:%M'))

    def _site_label(self):
        # Solo el nombre de la obra: la planta puede no leer su ficha.
        project_sudo = self.sudo().project_id
        code = getattr(project_sudo, 'construction_code', False) or ''
        name = project_sudo.name or ''
        if code and name.startswith(code):
            name = name[len(code):].strip(' -·') or name
        return name

    def _floors_label(self, floors):
        names = floors.sorted('name').mapped('name')
        if len(names) < 2:
            return names[0] if names else ''
        numbers = [re.findall(r'\d+', name) for name in names]
        if all(len(found) == 1 for found in numbers):
            values = sorted(int(found[0]) for found in numbers)
            if len(values) > 2 and values == list(range(values[0], values[-1] + 1)):
                return self.env._('Pisos %(first)s a %(last)s', first=values[0], last=values[-1])
            names = [str(value) for value in values]
            return self.env._('Pisos %(first)s y %(last)s', first=', '.join(names[:-1]),
                              last=names[-1])
        return self.env._('%(first)s y %(last)s', first=', '.join(names[:-1]), last=names[-1])

    def _title(self):
        floors = self.sudo().space_task_ids.construction_floor_task_id
        return ' · '.join(filter(None, [self._site_label(), self._floors_label(floors)]))

    def _unit_label(self, product, family_kind, qty):
        one = abs(qty - 1.0) < 1e-9
        if family_kind == 'board':
            return self.env._('plancha') if one else self.env._('planchas')
        if family_kind == 'edge':
            return 'm'
        # Paquete 1.33: el juego, el par y el kilo se dicen como son.
        if product and product.uom_id != self.env.ref('uom.product_uom_unit'):
            return product.uom_id.name
        return self.env._('unid.')

    def _noun(self, count):
        """«muebles» en mobiliario; el nombre del nivel en otra vertical."""
        if self.sudo().space_task_ids.construction_typology_id:
            return self.env._('mueble') if count == 1 else self.env._('muebles')
        name = (self.sudo().space_task_ids[:1].construction_level_name or '').lower()
        return (name or self.env._('nivel')) + ('' if count == 1 else 's')

    def _construction_furniture_by_apartment(self):
        """Paquete 1.29, M129-02, «Ver muebles»: los muebles del
        requerimiento por piso y departamento."""
        spaces = self.sudo().space_task_ids
        groups = {}
        for space in spaces.sorted(lambda s: (
                s.construction_floor_task_id.sequence, s.construction_floor_task_id.name or '',
                s.construction_apartment_task_id.name or '~', s.sequence, s.name or '')):
            apartment = space.construction_apartment_task_id
            floor = space.construction_floor_task_id.name or ''
            apartment_name = apartment.name or self.env._('Sin departamento')
            # «PISO 11 · DUCTOS» ya dice el piso.
            name = apartment_name if floor and floor.lower() in apartment_name.lower() \
                else ' · '.join(filter(None, [floor, apartment_name]))
            groups.setdefault(name, []).append({
                'id': space.id,
                'name': self.env['stock.picking']._construction_space_name(space),
                'furniture': space.construction_typology_id.name or ''})
        return [{'name': name, 'count': len(items), 'spaces': items}
                for name, items in groups.items()]

    def _warehouse_label(self, stage):
        # sudo (paquete 1.29, M129-03): quien está limitado a un almacén ve
        # solo el nombre del otro; el método que llama ya comprobó el acceso
        # al requerimiento.
        if stage == 'cut':
            picking_type_sudo = self._cut_picking_type().sudo()
        else:
            picking_type_sudo = self.sudo()._assembly_orders()[:1].picking_type_id
        return self._warehouse_name(picking_type_sudo.warehouse_id)

    def _warehouse_name(self, warehouse):
        """El nombre sin «Almacén», que las pantallas ya dicen. Solo el
        nombre, con sudo: el almacén puede ser otro que el del usuario
        (paquete 1.29, M129-03)."""
        name = warehouse.sudo().name or ''
        return re.sub(r'^almac[eé]n( de)?\s+', '', name, flags=re.IGNORECASE) or name

    # ------------------------------------------------------------------
    # Estado, de los documentos
    # ------------------------------------------------------------------
    def _stage_state(self, stage):
        if not self._stage_requested(stage):
            return 'todo'
        pickings = self.sudo()._stage_pickings(stage).filtered(lambda p: p.state != 'cancel')
        if not pickings:
            return 'ordered'
        done = pickings.filtered(lambda p: p.state == 'done')
        if done == pickings:
            return 'delivered'
        return 'partial' if done else 'ordered'

    def _step(self):
        """0 a 5: pedir, entregar, cortar, despachar, armar, en almacén."""
        self.ensure_one()
        request = self.sudo()
        cut = request.global_cut_id
        if not cut:
            return 0
        if cut.state != 'done':
            pickings = request._stage_pickings('cut').filtered(
                lambda p: p.state != 'cancel'
                and not p.move_ids.construction_source_production_id)
            pending = pickings.filtered(lambda p: p.state != 'done')
            return 1 if pending and cut.state not in ('progress', 'to_close') else 2
        states = set(request.unit_ids.mapped('state'))
        if states and states <= {'stock', 'to_site', 'site'}:
            return 5
        if states & {'waiting', 'cut', 'received', 'dispatched'} and not states & {
                'assembling', 'assembled', 'packed', 'stock', 'to_site'}:
            return 3
        return 4 if states else 3

    def _pending_cut_delivery(self):
        """La entrega de material para corte que falta entregar (M128-08)."""
        return self.sudo()._stage_pickings('cut').filtered(
            lambda p: p.state not in ('done', 'cancel')
            and not p.move_ids.construction_source_production_id)[:1]

    def _check_screen(self):
        self.ensure_one()
        self.check_access('read')
        self._check_global()

    def _can_edit(self):
        return self.env.user.has_group(PLANT_MANAGER_GROUP)

    # ------------------------------------------------------------------
    # Pantalla 1 · inicio
    # ------------------------------------------------------------------
    @api.model
    def get_home_data(self, mine=True, opened=True):
        self.check_access('read')
        domain = Domain('is_global', '=', True) & Domain('state', '!=', 'cancel')
        if opened:
            domain &= Domain('state', '!=', 'done')
        if mine:
            domain &= Domain('production_head_ids', 'in', self.env.uid) \
                | Domain('production_head_ids', '=', False)
        columns = {key: [] for key in HOME_COLUMNS}
        for request in self.search(domain, limit=200):
            step = request._step()
            if opened and request.board_stage in ('site_dispatch', 'site', 'closed'):
                continue
            columns[request._home_column(step)].append(request._home_card(step))
        return {
            'columns': columns, 'titles': self._home_columns(), 'mine': mine, 'opened': opened,
            'is_manager': self.env.user.has_group(PLANT_MANAGER_GROUP),
            'use_global': self.env.company.construction_global_order,
            'legacy_action': self._legacy_home_action(),
        }

    def _legacy_home_action(self):
        """Paquete 1.28, M128-12: quien no es jefe de planta abre, con
        «Fabricación en bloque» y su tablero, el tablero y la lista del 1.27;
        si no, la lista del 1.25."""
        company = self.env.company
        if company.construction_global_order and company.construction_block_board:
            return MODULE + '.action_construction_request_board'
        return 'al_construction_planner_mrp.action_construction_manufacturing_request'

    def _home_column(self, step):
        """M128-09: la columna sale de la etapa del tablero; el corte se abre
        en por pedir, esperando material y cortando."""
        stage = self.board_stage
        if stage == 'analysis':
            return 'analysis'
        if stage == 'cut':
            return HOME_COLUMNS[min(step, 2) + 1]
        # Después del corte manda la etapa del tablero, para que el mismo
        # requerimiento tenga el mismo nombre en las dos pantallas.
        key = self.sudo().board_stage_id.key
        return key if key in HOME_COLUMNS[4:] else HOME_COLUMNS[3 if key == 'cut' else -1]

    @api.model
    def _home_columns(self):
        """Títulos del inicio: los de «Etapas del requerimiento»."""
        rows = {row.key: row.name for row in
                self.env['construction.request.stage']._board_rows(self.env.company)}
        cut = rows.get('cut', '')
        labels = {'order': self.env._('%s · por pedir', cut),
                  'wait': self.env._('%s · esperando material', cut),
                  'cut': self.env._('%s · cortando', cut)}
        return [{'key': key, 'label': labels.get(key) or rows[key]} for key in HOME_COLUMNS
                if key in labels or key in rows]

    def _home_card(self, step):
        alerts = []
        if step == 0:
            if not self._stage_lines('cut'):
                alerts.append(self.env._('Sin plan: cargar material'))
            excess = len(self._excess_rows('cut'))
            if excess:
                alerts.append(self.env._('1 material sobre el plan') if excess == 1 else
                              self.env._('%s materiales sobre el plan', excess))
        assembly = self._assembly_orders()
        if step and assembly and not self.assembly_requested_date:
            alerts.append(self.env._('Armado aún sin pedir material'))
            if any(not partner for partner, _spaces in self._assembly_contracts()):
                alerts.append(self.env._('Falta contrata'))
        units = self.sudo().unit_ids.filtered('needs_assembly')
        done = len(units.filtered(lambda u: u.state in ASSEMBLED_STATES))
        count = len(self.space_task_ids)
        if not step and self.company_id.construction_use_breakdown and not self.breakdown_date \
                and self.real_source != 'manual':
            alerts.append(self.env._('Despiece por cargar'))
        detail = [self.env._('%(count)s %(noun)s', count=count, noun=self._noun(count))]
        needed = self.date_cut or self._needed_date()
        cut_sudo = self.sudo().global_cut_id
        started = cut_sudo.construction_cut_started if step == 2 else False
        if started:
            detail.append(self.env._('cortando desde %s', self._moment_label(started)))
        elif needed:
            detail.append(self.env._('se necesita el %s', self._day_label(needed)))
        labels = {
            0: self.env._('Pedir para corte') if self._stage_lines('cut')
            else self.env._('Cargar material'),
            1: self.env._('Ver pedido'),
            2: self.env._('Terminar corte') if started else self.env._('Iniciar corte')}
        label, screen = self._stage_screen() if step > 2 else ('', False)
        return {
            'id': self.id, 'number': self.name, 'title': self._title(),
            'detail': ' · '.join(detail), 'alerts': alerts,
            'screen': screen or {2: 'cut'}.get(step, 'work'),
            'button': label or labels.get(step, ''),
            'progress': round(100 * done / len(units)) if step == 4 and units else None,
        }

    # ------------------------------------------------------------------
    # Pantallas 2 y 3 · vista de trabajo
    # ------------------------------------------------------------------
    def get_work_data(self):
        self._check_screen()
        can_edit = self._can_edit()
        data = {
            'id': self.id, 'header': self._header_data(), 'step': self._step(),
            # Paquete 1.28, M128-08: «Ver entrega» del paso 3 abre esta entrega.
            'delivery_id': self._pending_cut_delivery().id,
            'tree': self._tree_data(), 'tree_type': self._tree_data('type'), 'can_edit': can_edit,
            # Paquete 1.28, M128-12: por qué no hay botones.
            'readonly_text': '' if can_edit else self.env._(
                'Solo lectura: analiza y pide el jefe de planta de producción'),
            'can_cancel': bool(can_edit and self.global_cut_id
                               and self._stage_state('cut') == 'ordered'
                               and self._step() == 1),
            'stages': {'cut': self._stage_data('cut')},
            'breakdown': self._breakdown_data(), 'progress': self._progress_data(),
            'can_complement': bool(can_edit and self.cut_requested_date),
            'excess_approval': bool(
                self.global_cut_id
                and self.global_cut_id.sudo()._construction_global_excess_pending()
                and self.env.user.has_group(
                    'al_construction_planner.group_planner_project_head')),
        }
        data['manual_warning'] = self._manual_warning() if not self.cut_requested_date else False
        if self._assembly_orders():
            data['stages']['assembly'] = self._stage_data('assembly')
        return data

    def _manual_warning(self):
        """Paquete 1.29, M129-04: el aviso del paso «Pedir para corte»."""
        manual = self._manual_spaces()
        if not manual:
            return False
        count = len(manual)
        rest = len(self.sudo().space_task_ids - manual)
        families = self.env['stock.picking']._construction_families_text(manual)
        noun = self.env._('mueble') if count == 1 else self.env._('muebles')
        # Paquete 1.30, M130-04: ninguno trae lista.
        rest_text = self.env._('Los %(rest)s restantes se piden con su lista.', rest=rest) \
            if rest else self.env._('Ninguno trae lista.')
        return {
            'count': count, 'ids': manual.ids,
            'text': self.env._(
                '%(count)s %(noun)s sin lista de fabricación por etapa (%(families)s). '
                '%(rest_text)s El material de estos %(count)s se agrega con «Agregar material» '
                'antes de pedir; si no, se piden sin material y quedan '
                'marcados «A mano».',
                count=count, noun=noun, families=families, rest_text=rest_text),
            'link': self.env._('Ver los %s muebles', count) if count > 1
            else self.env._('Ver el mueble'),
        }

    def _header_data(self):
        request = self.sudo()
        spaces = request.space_task_ids
        apartments = spaces.construction_apartment_task_id
        count = len(spaces)
        meta = [[str(count), self._noun(count) + (
            ' ' + self.env._('en %s departamentos', len(apartments))
            if len(apartments) > 1 else '')]]
        needed = self.date_cut or self._needed_date()
        if needed:
            meta.append([self._day_label(needed), self.env._('Se necesita el'),
                         self._late_text()])
        cut, assembly = self._warehouse_label('cut'), self._warehouse_label('assembly')
        if cut:
            meta.append([cut, self.env._('Corte en'), '', self._stage_head_text('cut')])
        if assembly:
            meta.append([assembly, self.env._('Armado en'), '',
                         self._stage_head_text('assembly')])
        return {
            'context': self.env._(
                'Requerimiento de fabricación %(name)s · pedido por %(user)s el %(day)s',
                name=self.name, user=request.user_id.name,
                day=self._day_label(fields.Datetime.context_timestamp(self, self.date).date())),
            'title': self._title(), 'meta': meta,
        }

    def _stage_head_text(self, stage):
        """Gancho: quién tiene la parte (paquete 1.31, M131-01)."""
        return ''

    def _late_text(self):
        """Paquete 1.28, M128-12: «Atrasado N días» si la necesidad del plan
        ya pasó y el corte no terminó."""
        needed = self._needed_date()
        today = fields.Date.context_today(self)
        if not needed or needed >= today or self._step() > 2:
            return ''
        days = (today - needed).days
        return self.env._('Atrasado 1 día') if days == 1 else \
            self.env._('Atrasado %s días', days)

    def _tree_data(self, view='apartment'):
        """Nodos en orden, con su nivel visual (paquete 1.26; jerarquía del
        paquete 1.27, M127-07).

        * ``apartment`` (por defecto): Piso › Departamento › Tipo de ambiente
          (singular con uno, plural con varios, «N modelos») › ambiente
          («modelo CL-01 · corte y armado»). Los ductos y lo que no cuelga de
          un departamento siguen como hoy, sin el nivel de tipo.
        * ``type``: Piso › Tipo de ambiente («en 3 departamentos») › ambiente
          con su departamento («Cocina · Dpto 201»).

        El tipo es el de la vertical (``_construction_space_types``); sin
        tipos, el árbol es el del 1.26."""
        request = self.sudo()
        spaces = request.space_task_ids
        floors = spaces.construction_floor_task_id
        assembly = request._assembly_spaces()
        types = spaces._construction_space_types()
        ancestors = {}
        for space in spaces:
            chain, node = [], space.parent_id
            while node:
                chain.insert(0, node)
                node = node.parent_id
            ancestors[space] = chain
        # La raíz es el tramo que comparten todos: el piso, o uno virtual.
        common = []
        for level in zip(*ancestors.values()):
            if len(set(level)) > 1:
                break
            common.append(level[0])
        root_task = floors if len(floors) == 1 else self.env['project.task']
        if not root_task and not floors and common:
            root_task = common[-1]
        depth = common.index(root_task) + 1 if root_task in common else len(
            [node for node in common if node not in floors])
        count = len(spaces)
        pieces = {space.id: int(qty) for space, qty in self.env['construction.breakdown.piece']
                  .sudo()._read_group([('request_id', '=', self.id)], ['task_id'], ['qty:sum'])}
        states = {unit.task_id.id: unit.state for unit in request.unit_ids}
        # Paquete 1.29, M129-04: muebles sin lista de fabricación por etapa.
        manual = set(request._manual_spaces().ids)
        root_name = self._floors_label(floors) or root_task.name or self._site_label()
        nodes = [{
            'key': 'root', 'task_id': False, 'parent': False, 'level': 1, 'kind': 'floor',
            'name': root_name, 'sub': '', 'count': '%s %s' % (count, self._noun(count)),
            'space': False, 'spaces': spaces.ids,
        }]
        by_key = {'root': nodes[0]}
        ordered = spaces.sorted(lambda s: [(n.sequence, n.name or '') for n in ancestors[s]]
                                + [(s.sequence, s.name or '')])

        def space_node(space, parent, level, name, group):
            typology = space.construction_typology_id
            work = self.env._('corte y armado') if space in assembly else self.env._('solo corte')
            code = typology.code or typology.name
            model = self.env._('modelo %s', code) if code and space.id in types else code
            if space.id in manual:
                model = self.env._('modelo %s · sin lista de fabricación', code) if code \
                    else self.env._('sin lista de fabricación')
                work = ''
            return {
                'key': str(space.id), 'task_id': space.id, 'parent': parent, 'level': level,
                'kind': types.get(space.id, (False, ''))[0] or 'space',
                'name': name, 'space': True, 'spaces': [space.id], 'count': '',
                'sub': ' · '.join(filter(None, [model, work])),
                'assembly': space in assembly,
                'measured': self._measured_label(space),
                'pieces': pieces.get(space.id, 0), 'state': states.get(space.id, False),
                'group': group,
                'manual': space.id in manual,
            }

        def type_name(label, amount):
            return label if amount == 1 else plural_label(label)

        if view == 'type' and types:
            groups = {}
            for space in ordered:
                key, label = types.get(space.id, ('space', self.env._('Otros')))
                groups.setdefault(key, (label, []))[1].append(space)
            for key, (label, members) in groups.items():
                apartments = {m.construction_apartment_task_id for m in members} - {
                    self.env['project.task']}
                node_key = 'type:%s' % key
                nodes.append({
                    'key': node_key, 'task_id': False, 'parent': 'root', 'level': 2,
                    'kind': key, 'name': type_name(label, len(members)), 'space': False,
                    'virtual': True, 'spaces': [m.id for m in members],
                    'count': str(len(members)),
                    'sub': self.env._('en %s departamentos', len(apartments))
                    if len(apartments) > 1 else '',
                    'title': self.env._('%(type)s de todo el %(floor)s',
                                        type=plural_label(label), floor=root_name),
                })
                for space in members:
                    apartment = space.construction_apartment_task_id
                    name = ' · '.join(filter(None, [space.name, apartment.name]))
                    nodes.append(space_node(space, node_key, 3, name, ''))
            return nodes

        for space in ordered:
            parent = 'root'
            for offset, node in enumerate(ancestors[space][depth:]):
                key = str(node.id)
                if key not in by_key:
                    by_key[key] = {
                        'key': key, 'task_id': node.id, 'parent': parent, 'level': 2 + offset,
                        'kind': 'apartment', 'name': node.name, 'sub': '', 'space': False,
                        'spaces': [], 'count': ''}
                    nodes.append(by_key[key])
                by_key[key]['spaces'].append(space.id)
                by_key[key]['count'] = str(len(by_key[key]['spaces']))
                parent = key
            group = by_key[parent]['name'] if parent != 'root' else ''
            kind, label = types.get(space.id, (False, ''))
            # M127-07: dentro del departamento, los ambientes del mismo tipo
            # van juntos. Los ductos ya son su propio grupo.
            if kind and kind != 'duct' and parent != 'root' \
                    and space.parent_id.construction_level == 'apartment':
                key = 'type:%s:%s' % (parent, kind)
                if key not in by_key:
                    by_key[key] = {
                        'key': key, 'task_id': False, 'parent': parent,
                        'level': by_key[parent]['level'] + 1, 'kind': kind, 'label': label,
                        'space': False, 'virtual': True, 'spaces': [], 'count': '',
                        'name': label, 'sub': ''}
                    nodes.append(by_key[key])
                group_node = by_key[key]
                group_node['spaces'].append(space.id)
                amount = len(group_node['spaces'])
                group_node.update(
                    name=type_name(label, amount), count=str(amount),
                    sub=self.env._('%s modelos', amount) if amount > 1 else
                    self.env._('1 modelo'),
                    title=' · '.join([type_name(label, amount), group]))
                parent = key
            nodes.append(space_node(space, parent, by_key[parent]['level'] + 1, space.name,
                                    group))
        # Paquete 1.28, M128-12: un tipo con un solo ambiente no se repite
        # («Cocina › Cocina»): el ambiente queda bajo el departamento.
        single = {node['key']: node for node in nodes
                  if node.get('virtual') and node.get('label') and len(node['spaces']) == 1}
        if single:
            for node in nodes:
                group = single.get(node['parent'])
                if group:
                    node.update(parent=group['parent'], level=group['level'])
            nodes = [node for node in nodes if node['key'] not in single]
        # La lista se dibuja en orden: cada nodo seguido de sus hijos, en el
        # orden en que aparecieron (un departamento con «Cocina, Closet 1, Baño,
        # Closet 2» muestra los dos closets juntos).
        children = defaultdict(list)
        for node in nodes[1:]:
            children[node['parent']].append(node)
        result = []

        def walk(node):
            result.append(node)
            for child in children[node['key']]:
                walk(child)

        walk(nodes[0])
        return result

    def _product_data(self, product, family):
        template = product.product_tmpl_id
        return {
            'product_id': product.id, 'name': template.construction_plant_name or product.name,
            'detail': template.construction_plant_detail or '',
            'color': template.construction_swatch_color or '#eceef1',
            'family': family.id, 'kind': family.kind or 'accessory',
            'decimals': 2 if family.kind == 'board' else 0,
        }

    def _stage_data(self, stage):
        lines = self._stage_lines(stage).sudo()
        plan_qty = self._plan_qty(stage)
        products = lines.product_id
        for by_product in plan_qty.values():
            for product in by_product:
                products |= product
        families = self.env['construction.material.family'].sudo()._by_product(products)
        order = {family.id: index for index, family in enumerate(
            self.env['construction.material.family'].sudo().search([]))}
        excess = {product.id for product, *_rest in self._excess_rows(stage)} \
            if not self._stage_requested(stage) else set()
        plan_total = defaultdict(float)
        for by_product in plan_qty.values():
            for product, qty in by_product.items():
                plan_total[product] += qty
        rows = []
        for line in lines:
            row = self._product_data(line.product_id, families[line.product_id])
            plan = plan_total.get(line.product_id, 0.0)
            compare = self._compare_plan(line.product_id, plan)
            row.update({
                'id': line.id, 'qty': line.qty, 'plan': plan,
                # M128-02: plan en planchas enteras del tablero indivisible.
                'plan_whole': compare if compare != plan else False,
                # Lo pedido, como sale del almacén (planchas enteras).
                'qty_whole': self._compare_plan(line.product_id, line.qty)
                if compare != plan else False,
                'task_key': str(line.task_id.id) if line.task_id else 'root',
                'over': line.product_id.id in excess and not line.task_id,
                'remnant': bool(row['kind'] == 'board' and self._remnant_covers(line)),
                'unit': self._unit_label(line.product_id, row['kind'], 2)})
            rows.append(row)
        plan_rows = [{
            'space': space.id, 'product_id': product.id, 'qty': qty,
        } for space, by_product in plan_qty.items() for product, qty in by_product.items()]
        infos = {product.id: dict(self._product_data(product, families[product]),
                                  unit=self._unit_label(product, families[product].kind, 2))
                 for product in products}
        return {
            'key': stage, 'state': self._stage_state(stage),
            'requested': self._stage_requested(stage), 'has_plan': bool(plan_qty),
            'warehouse': self._warehouse_label(stage), 'lines': rows, 'plan': plan_rows,
            'products': infos,
            'families': [{'id': family.id, 'name': family.name, 'kind': family.kind}
                         for family in sorted(set(families.values()),
                                              key=lambda f: order.get(f.id, 99))],
            'excess': len(excess), 'tolerance': self.sudo().plan_id.exceed_tolerance,
        }

    def _remnant_covers(self, line):
        """Un retazo libre del tablero alcanza para la fracción."""
        product = line.product_id
        fraction = line.qty - int(line.qty)
        area = product.construction_sheet_area_m2
        if not product.construction_remnant_tmpl_id or not area or fraction <= 1e-6:
            return False
        quants = self.env['stock.quant'].sudo().search([
            ('product_id', 'in', product.construction_remnant_tmpl_id.product_variant_ids.ids),
            ('location_id.usage', '=', 'internal'), ('company_id', '=', self.company_id.id),
            ('quantity', '>', 0)])
        return any(q.lot_id.construction_area_m2 >= fraction * area
                   and q.quantity - q.reserved_quantity > 0 for q in quants)

    def _search_families(self, stage):
        """Familias que se piden en la parte; con una sola planta, todas."""
        families = self.env['construction.material.family'].sudo().search([])
        return families._used_in(stage) if self._stage_codes('assembly') else families

    def _search_family_domain(self, families):
        """Paquete 1.33, M133-02: la familia, en la consulta. La categoría
        manda; sin categoría configurada, la forma del producto, como en
        ``_by_product``."""
        every = self.env['construction.material.family'].sudo().search([])
        by_categ, by_kind = {}, {}
        for family in every:
            by_kind.setdefault(family.kind, family)
            for categ in family.categ_ids:
                by_categ.setdefault(categ.id, family)
        allowed, loose = [], [False]
        # sudo: solo se lee la jerarquía de categorías.
        for categ in self.env['product.category'].sudo().search([]):
            node, family = categ, None
            while node and not family:
                family, node = by_categ.get(node.id), node.parent_id
            if not family:
                loose.append(categ.id)
            elif family in families:
                allowed.append(categ.id)
        meter = self.env.ref('uom.product_uom_meter')
        meters = self.env['uom.uom'].sudo().search([]).filtered(
            lambda u: u._has_common_reference(meter)).ids
        whole = Domain('construction_is_indivisible', '=', True)
        shapes = {'board': whole, 'edge': ~whole & Domain('uom_id', 'in', meters),
                  'accessory': ~whole & Domain('uom_id', 'not in', meters)}
        shape = Domain.OR(domain for kind, domain in shapes.items()
                          if by_kind.get(kind) in families
                          or (kind == 'accessory' and not by_kind.get(kind)))
        return Domain('categ_id', 'in', allowed) | (Domain('categ_id', 'in', loose) & shape)

    def search_material(self, stage, term):
        """M133-02: los productos de las familias de la parte, primero los que
        tienen existencias en su planta y luego por nombre."""
        self._check_screen()
        self._check_stage_manager(stage)
        return self._search_material(stage, term, self._stage_warehouse(stage))

    def _search_material(self, stage, term, warehouse):
        term = (term or '').strip()
        labels = {'cut': self.env._('Para corte'), 'assembly': self.env._('Para armado')}
        result = {'groups': [], 'total': 0, 'text': ''}
        if len(term) < 3 or stage not in labels:
            return result
        domain = Domain('type', '=', 'consu') & Domain('construction_is_remnant', '=', False) \
            & self._search_family_domain(self._search_families(stage))
        words = Domain.AND(
            Domain('construction_plant_name', 'ilike', word)
            | Domain('name', 'ilike', word) | Domain('default_code', 'ilike', word)
            for word in term.split())
        # «Escanea»: el código de barras, completo.
        domain &= words | Domain('barcode', '=', term)
        found = self.env['product.product'].with_company(self.company_id).search(domain)
        result['total'] = len(found)
        if not found:
            result['text'] = self.env._('Nada con “%(term)s” en %(stage)s', term=term,
                                        stage=labels[stage])
            return result
        # sudo (M129-03): el almacén de la parte puede no ser el del usuario.
        location = warehouse.sudo().lot_stock_id
        stock = {product.id: quantity - reserved for product, quantity, reserved in
                 self.env['stock.quant'].sudo()._read_group(
                     [('product_id', 'in', found.ids), ('location_id', 'child_of', location.ids)],
                     ['product_id'], ['quantity:sum', 'reserved_quantity:sum'])} if location else {}
        limit = self.company_id.sudo().construction_material_search_limit or 30
        shown = found.sorted(lambda p: (
            p.uom_id.compare(stock.get(p.id, 0.0), 0.0) <= 0,
            p.construction_plant_name or p.name or '', p.id))[:limit]
        families = self.env['construction.material.family'].sudo()._by_product(shown)
        groups = {}
        for product in shown:
            family = families[product]
            data = self._product_data(product, family)
            free = max(stock.get(product.id, 0.0), 0.0)
            data.update({
                'code': product.default_code or '', 'has_stock': free > 0,
                'unit': self._unit_label(product, data['kind'], 2),
                'stock': self.env._('%(qty)s %(unit)s en planta', qty=self._qty_text(free),
                                    unit=self._unit_label(product, data['kind'], free))})
            groups.setdefault(family, []).append(data)
        result['groups'] = [
            {'id': family.id, 'name': family.name or self.env._('Otros'), 'rows': rows}
            for family, rows in sorted(groups.items(), key=lambda g: (g[0].sequence, g[0].id))]
        if result['total'] > limit:
            result['text'] = self.env._('Se muestran %(limit)s de %(total)s: escribe otra palabra',
                                        limit=limit, total=result['total'])
        else:
            result['text'] = self.env._('1 resultado') if result['total'] == 1 else \
                self.env._('%s resultados', result['total'])
        return result

    # ------------------------------------------------------------------
    # Pantallas 4 y 5 · ventanas de pedido
    # ------------------------------------------------------------------
    def get_cut_dialog_data(self):
        self._check_screen()
        self._check_stage_manager('cut')
        totals = self._stage_totals('cut')
        families = self.env['construction.material.family'].sudo()._by_product(totals)
        boards = sum(product._construction_whole_qty(qty, self.company_id)
                     for product, qty in totals.items() if families[product].kind == 'board')
        edges = sum(qty for product, qty in totals.items() if families[product].kind == 'edge')
        parts = []
        if boards:
            parts.append('%s %s' % (formatLang(self.env, boards, digits=0),
                                    self.env._('plancha') if boards == 1
                                    else self.env._('planchas')))
        if edges:
            parts.append(self.env._('%s m de canto', formatLang(self.env, edges, digits=0)))
        needed = self._needed_date()
        count, assembly = len(self.space_task_ids), len(self._assembly_spaces())
        rows, approved = self._cut_dialog_excess(self._excess_rows('cut'))
        # «12 %» sobre el plan, con quién aprueba.
        excess = [self.env._(
            '%(name)s va %(pct)s %% sobre el plan (%(qty)s contra %(plan)s). El pedido sale '
            'igual; la jefatura de proyectos lo aprueba antes de terminar el corte.',
            name=product.construction_plant_name or product.name,
            pct=formatLang(self.env, (qty - plan) / plan * 100, digits=0),
            qty=formatLang(self.env, qty, digits=2), plan=formatLang(self.env, plan, digits=2))
            if plan else self.env._(
                '%s no está en el plan. El pedido sale igual; la jefatura de proyectos lo '
                'aprueba antes de terminar el corte.',
                product.construction_plant_name or product.name)
            for product, qty, plan in rows]
        today = fields.Date.context_today(self)
        return {
            'title': self._title(),
            # Paquete 1.28, M128-06: la necesidad, si no pasó; si pasó, el día hábil siguiente.
            'date': fields.Date.to_string(self._proposed_cut_date(needed)),
            'needed': self._day_label(needed),
            'needed_date': fields.Date.to_string(needed) if needed else False,
            'late': bool(needed and needed < today),
            'total': ' · '.join(parts),
            'materials': len(totals), 'warehouse': self._warehouse_label('cut'),
            'breakdown': bool(self.breakdown_date),
            # Paquete 1.30, M130-03: sin plan, las cantidades son las registradas a mano.
            'no_budget': not self.plan_id,
            'blocked': bool(self.company_id.construction_use_breakdown
                            and self.company_id.construction_breakdown_required
                            and not self.breakdown_date),
            'spaces': count, 'noun': self._noun(count), 'assembly': assembly,
            'cut_only': count - assembly, 'assembly_warehouse': self._warehouse_label('assembly'),
            'excess': excess, 'approved': approved,
            'stock': self._cut_stock_data(totals, families),
        }

    def _cut_stock_data(self, totals, families):
        """Paquete 1.28, M128-07: lo que hay en el almacén del corte para lo
        que se pide. Disponible = existencias libres (sin lo reservado para
        otros movimientos) en la ubicación de existencias del almacén."""
        # sudo (M129-03): el almacén del corte puede no ser el del usuario;
        # las existencias ya se leen con sudo.
        warehouse = self._cut_picking_type().sudo().warehouse_id
        location = warehouse.lot_stock_id
        if not location:
            return False
        Quant_sudo = self.env['stock.quant'].sudo()
        short, complete = [], []
        for product, qty in sorted(totals.items(), key=lambda item: item[0].display_name):
            kind = families[product].kind
            name = product.construction_plant_name or product.name
            demand = product._construction_whole_qty(qty, self.company_id) \
                if product._construction_is_whole(self.company_id, 'production') else qty
            available = Quant_sudo._get_available_quantity(product, location)
            if product.uom_id.compare(available, demand) >= 0:
                complete.append(name)
                continue
            data = self._product_data(product, families[product])
            short.append({
                'product_id': product.id, 'name': name, 'demand': demand,
                'available': max(available, 0.0), 'missing': demand - max(available, 0.0),
                'unit': self._unit_label(product, kind, demand),
                'decimals': data['decimals'],
            })
        return {
            'warehouse': self._warehouse_name(warehouse), 'total': len(totals),
            'complete': len(complete), 'complete_names': ', '.join(complete), 'short': short,
        }

    def _cut_dialog_excess(self, rows):
        """Gancho (M128-03): ([(producto, pedido, plan)] que se avisan, línea
        del desvío ya aprobado o falso)."""
        return rows, False

    def _proposed_cut_date(self, needed):
        """M128-06: la fecha de necesidad si no pasó; si pasó (o no hay), el
        día hábil siguiente según el calendario de la compañía."""
        today = fields.Date.context_today(self)
        if needed and needed >= today:
            return needed
        if not needed:
            return today
        calendar = self.company_id.resource_calendar_id
        day = today + timedelta(days=1)
        for _attempt in range(14):
            if not calendar or calendar._works_on_date(day):
                return day
            day += timedelta(days=1)
        return today + timedelta(days=1)

    def get_assembly_dialog_data(self):
        self._check_screen()
        self._check_stage_manager('assembly')
        totals = self._stage_totals('assembly')
        top = sorted(totals.items(), key=lambda item: -item[1])[:4]
        groups = []
        for partner, spaces in self._assembly_contracts():
            labels = defaultdict(list)
            for space in spaces.sudo():
                labels[space.name].append(
                    space.construction_apartment_task_id.name or
                    space.construction_floor_task_id.name or '')
            groups.append({
                'partner_id': partner.id, 'name': partner.name or '', 'space_ids': spaces.ids,
                'spaces': ' · '.join('%s %s' % (name, ', '.join(filter(None, where)))
                                     for name, where in sorted(labels.items()))})
        # Las contratas de las obras de la compañía, para elegir.
        partners = self.env['construction.resource.plan.line'].sudo().search([
            ('company_id', '=', self.company_id.id), ('resource_type', '=', 'contract'),
            ('partner_id', '!=', False)]).partner_id if 'company_id' in self.env[
                'construction.resource.plan.line']._fields else self.env['res.partner']
        if not partners:
            partners = self.env['res.partner'].sudo().search(
                [('is_company', '=', True)], limit=80)
        return {
            'title': self._title(), 'products': len(totals),
            'spaces': len(self._assembly_spaces()), 'noun': self._noun(2),
            'warehouse': self._warehouse_label('assembly'),
            'date': fields.Date.to_string(
                self.date_cut or self._needed_date() or fields.Date.context_today(self)),
            'top': ', '.join('%s %s' % (
                formatLang(self.env, qty, digits=0),
                product.construction_plant_name or product.name) for product, qty in top),
            'groups': groups,
            'partners': [{'id': p.id, 'name': p.name} for p in partners.sorted('name')],
        }

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def action_open_work(self):
        self.ensure_one()
        return {'type': 'ir.actions.client', 'tag': WORK_TAG, 'name': self._title(),
                'context': {'active_id': self.id}, 'params': {'request_id': self.id}}

    def get_native_action(self):
        """«Ver en Odoo»: el formulario nativo."""
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'views': [(False, 'form')], 'target': 'current'}


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    construction_is_stage_delivery = fields.Boolean(
        compute='_compute_construction_is_cut_delivery',
        help='Entrega de material para corte o de accesorios para armado.')
    construction_is_cut_delivery = fields.Boolean(
        compute='_compute_construction_is_cut_delivery',
        search='_search_construction_is_cut_delivery')

    @api.depends('move_ids.construction_supply_stage', 'construction_mrp_request_id')
    def _compute_construction_is_cut_delivery(self):
        for picking in self:
            picking.construction_is_cut_delivery = any(
                stage == 'cut' for stage in picking.move_ids.mapped('construction_supply_stage'))
            # Paquete 1.33, M133-05: los accesorios tienen la misma pantalla.
            picking.construction_is_stage_delivery = bool(
                picking.construction_mrp_request_id.is_global
                and picking._construction_delivery_stage())

    def _search_construction_is_cut_delivery(self, operator, value):
        if operator != 'in':
            return NotImplemented
        return [('move_ids.construction_supply_stage', '=', 'cut')]

    def _check_cut_delivery(self):
        self.ensure_one()
        self.check_access('read')
        if not self.construction_is_stage_delivery:
            raise UserError(self.env._(
                'No es una entrega de material de un requerimiento de fabricación.'))

    def _check_keeper(self):
        self._check_cut_delivery()
        # El jefe de planta ve la preparación; la hace el almacén. Los usuarios
        # de Fabricación llevan Inventario, por eso se pregunta por el almacenero.
        user = self.env.user
        keeper = self.picking_type_id.sudo().warehouse_id.construction_keeper_id
        if not user.has_group('stock.group_stock_user') or (
                user.has_group(PLANT_MANAGER_GROUP) and keeper and keeper != user
                and not user.has_group('stock.group_stock_manager')):
            raise AccessError(self.env._('El material lo entrega el almacén.'))
        self._check_stage_keeper()

    def _check_stage_keeper(self):
        self.construction_mrp_request_id._check_stage_operator(
            self._construction_delivery_stage(), strict=False)

    def _construction_delivery_managers(self, stage):
        return self.construction_mrp_request_id.sudo()._plant_managers(stage)

    def action_open_prepare(self):
        self._check_cut_delivery()
        return {'type': 'ir.actions.client', 'tag': PREPARE_TAG,
                'name': self.env._('Preparar material'),
                'context': {'active_id': self.id}, 'params': {'picking_id': self.id}}

    @api.model
    def get_prepare_list(self):
        """Entregas de material para corte y de accesorios por preparar."""
        pickings = self.search([
            ('picking_type_id.company_id', 'in', self.env.companies.ids),
            ('move_ids.construction_supply_stage', 'in', ('cut', 'assembly')),
            ('state', 'not in', ('done', 'cancel', 'draft'))], order='scheduled_date, id')
        result = []
        for picking in pickings:
            if not picking.construction_is_stage_delivery:
                continue
            request = picking.construction_mrp_request_id
            stage = picking._construction_delivery_stage()
            result.append({'id': picking.id, 'title': '%s · %s · %s' % (
                request.name, request._title(), self.env._('para corte')
                if stage == 'cut' else self.env._('para armado')),
                           'warehouse': request._warehouse_name(
                               picking.picking_type_id.sudo().warehouse_id),
                           'day': request._day_label(request.date_cut if stage == 'cut'
                                                     else request.date_assembly)})
        return result

    def _construction_prepare_groups(self):
        """[(lo que se separa, lo que espera)]: una fila por material, y una
        por retazo."""
        groups = {}
        for move in self.move_ids.filtered(lambda m: m.state != 'cancel'):
            key = move.id if move.product_id.construction_is_remnant else -move.product_id.id
            groups.setdefault(key, []).append(move.id)
        Move = self.env['stock.move']
        result = []
        for ids in groups.values():
            moves = Move.browse(ids)
            waiting = moves.filtered(self._construction_waits)
            result.append((moves - waiting, waiting))
        return result

    def get_prepare_data(self):
        self._check_cut_delivery()
        request, stage = self.construction_mrp_request_id, self._construction_delivery_stage()
        families = self.env['construction.material.family'].sudo()._by_product(
            self.move_ids.product_id)
        splits = request._work_split() if stage == 'assembly' else {}
        rows = []
        for ready, waiting in self._construction_prepare_groups():
            moves = ready | waiting
            product, uom = moves.product_id, moves[0].product_uom
            family = families[product]
            data = request._product_data(product, family)
            location = moves.move_line_ids.location_id[:1] or moves[0].location_id
            total = sum(moves.mapped('product_uom_qty'))
            qty = sum(ready.mapped('product_uom_qty'))
            remnant = product.construction_is_remnant
            lot = moves.move_line_ids.lot_id[:1]
            if remnant:
                data['name'] = product.name
            available = self._construction_move_available(ready) if ready else 0.0
            done = bool(ready) and all(ready.mapped('picked'))
            missing = qty - available if ready and uom.compare(qty, available) > 0 \
                and self.state not in ('done', 'cancel') else 0.0
            tags = [tag for tag in (self._construction_supply_tag(
                move, len(moves) == 1) for move in waiting) if tag]
            data.update({
                'id': moves[0].id, 'demand': total, 'deliver': qty,
                # Paquete 1.28, M128-07: lo que hay para esta entrega.
                'available': available, 'enough': bool(ready) and not missing,
                'missing': missing, 'tags': tags, 'partial': bool(ready and waiting),
                'qty': sum(ready.mapped('quantity')) if done else min(qty, available),
                'done': done, 'location': location._construction_plant_name(),
                'location_order': location.complete_name or '', 'remnant': remnant,
                'share': splits.get(product.id, False),
                'unit': self.env._('retazo %s', lot.name or '') if remnant
                else request._unit_label(product, family.kind, total)})
            if remnant and lot:
                data['location'] = self.env._(
                    'Retazos · %(width)s × %(length)s', width=lot.construction_width_mm,
                    length=lot.construction_length_mm)
            rows.append(data)
        rows.sort(key=lambda row: (row['location_order'], row['name']))
        warehouse = request._warehouse_name(self.picking_type_id.sudo().warehouse_id)
        short = len([row for row in rows if row['missing']])
        cut = stage == 'cut'
        return {
            'id': self.id, 'state': self.state, 'title': request._title(), 'stage': stage,
            'number': request.name, 'request_id': request.id, 'stages': request._work_stages(),
            'can_edit': self._can_prepare(),
            'context': self.env._('Preparar material · %(warehouse)s · va a %(place)s',
                                  warehouse=warehouse, place=self.env._('Corte') if cut
                                  else self.env._('Armado')),
            'serves': self._construction_prepare_serves(),
            'furniture': request._construction_furniture_by_apartment(),
            'meta': [
                [request._moment_label(request.cut_requested_date), self.env._('pedido')],
                [request._day_label(request.date_cut), self.env._('para el')],
                [self.name, self.env._('Entrega')]] if cut else [
                [self.env._('%s por armar', len(request.sudo()._assembly_spaces())),
                 self.env._('Muebles')],
                [', '.join(request.sudo().contract_ids.partner_id.mapped('name'))
                 or self.env._('por asignar'), self.env._('Contrata')],
                [self.name, self.env._('Entrega')]],
            'rows': rows,
            'can_request': bool(short and request._can_request_missing(stage)
                                and self.state not in ('done', 'cancel')),
            'short': self.env._(
                '1 material no tiene stock suficiente en %(warehouse)s. Marca «Falta» o entrega '
                'lo que hay.', warehouse=warehouse) if short == 1 else self.env._(
                '%(count)s materiales no tienen stock suficiente en %(warehouse)s. Marca «Falta» '
                'o entrega lo que hay.', count=short, warehouse=warehouse) if short else '',
            'families': [{'id': f.id, 'name': f.name, 'kind': f.kind}
                         for f in self.env['construction.material.family'].sudo().search([])
                         if f in families.values()],
        }

    def _construction_prepare_serves(self):
        """M129-02: la franja «Atiende» de «Preparar material», sin la obra
        (ya está en el título)."""
        parts = self.sudo()._construction_serves_values().get(self.sudo())
        if not parts:
            return ''
        return self._construction_serves_join(dict(parts, site='', orders=0))

    def _construction_move_available(self, move):
        """M128-07: disponible para los movimientos de un material, en su
        unidad: lo libre en su ubicación de origen (sin lo reservado para
        otros movimientos) más lo ya reservado para ellos."""
        product = move.product_id
        # sudo: el almacenero lee las existencias; no cambia nada.
        free = self.env['stock.quant'].sudo()._get_available_quantity(
            product, move[0].location_id)
        own = sum(line.product_uom_id._compute_quantity(line.quantity, product.uom_id)
                  for line in move.move_line_ids if not line.picked)
        return max(product.uom_id._compute_quantity(free + own, move[0].product_uom), 0.0)

    def _can_prepare(self):
        try:
            self._check_keeper()
        except (AccessError, UserError):
            return False
        return self.state not in ('done', 'cancel')

    def action_prepare_move(self, move_id, done, qty=None):
        """Marca una fila; con «Falta», la cantidad que se entrega."""
        self._check_keeper()
        ready = next((ready for ready, waiting in self._construction_prepare_groups()
                      if move_id in (ready | waiting).ids), self.env['stock.move']).filtered(
            lambda m: m.state not in ('done', 'cancel'))
        if not ready:
            raise UserError(self.env._('El material ya no está en esta entrega.'))
        uom, demand = ready[0].product_uom, sum(ready.mapped('product_uom_qty'))
        qty = demand if qty is None else float(qty)
        if qty < 0 or uom.compare(qty, demand) > 0:
            raise UserError(self.env._('Se entrega entre 0 y lo pedido.'))
        # Paquete 1.28, M128-07: no se marca más de lo que hay (ni stock negativo).
        if done and not all(ready.mapped('picked')) and uom.compare(
                qty, self._construction_move_available(ready)) > 0:
            raise UserError(self.env._(
                'No hay stock suficiente de %s: marca «Falta» y entrega lo que hay.',
                ready.product_id.construction_plant_name or ready.product_id.name))
        if not done:
            ready.picked = False
            return True
        for move in ready:
            own = min(move.product_uom_qty, qty)
            qty -= own
            move.quantity = own
            move.picked = True
        return True

    def action_deliver_to_cut(self):
        """Valida la entrega. Lo que faltó queda en una entrega pendiente, con
        aviso al encargado de la parte. Paquete 1.33, M133-04: lo que espera
        un traslado o una compra no detiene lo disponible."""
        self._check_keeper()
        stage = self._construction_delivery_stage()
        groups = [(ready.filtered(lambda m: m.state not in ('done', 'cancel')), waiting)
                  for ready, waiting in self._construction_prepare_groups()]
        unmarked = [ready for ready, _waiting in groups if ready
                    and not all(ready.mapped('picked'))]
        # Se puede dejar sin marcar solo lo que no alcanza en la planta.
        pending = [ready for ready in unmarked if ready[0].product_uom.compare(
            self._construction_move_available(ready), sum(ready.mapped('product_uom_qty'))) >= 0]
        marked = [ready for ready, _waiting in groups if ready and all(ready.mapped('picked'))]
        if pending or not marked:
            raise UserError(self.env._('Faltan %(pending)s de %(total)s.',
                                       pending=len(pending or unmarked or groups),
                                       total=len(groups)))
        request = self.construction_mrp_request_id
        moves = self.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        rest = moves.filtered(lambda m: not m.picked)
        short = moves.filtered(
            lambda m: m.picked and m.product_uom.compare(m.quantity, m.product_uom_qty) < 0)
        names = [self.env._(
            '%(name)s: %(qty)s de %(demand)s',
            name=m.product_id.construction_plant_name or m.product_id.name,
            qty=formatLang(self.env, m.quantity if m in short else 0.0, digits=2),
            demand=formatLang(self.env, m.product_uom_qty, digits=2)) for m in short | rest]
        result = self.with_context(skip_backorder=True).button_validate()
        if self.state != 'done':
            return result
        managers = self._construction_delivery_managers(stage)
        if names:
            request._schedule('material_short', managers, note=' · '.join(names))
        if stage == 'cut':
            request._schedule('start_cut', managers, date=request.date_cut)
        if names:
            request._notify_keeper(stage)
        return True

    def get_formview_action(self, access_uid=None):
        if len(self) == 1 and self.construction_is_stage_delivery and self._can_prepare() \
                and not self.env.context.get('construction_native'):
            return self.action_open_prepare()
        return super().get_formview_action(access_uid)


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    def load_web_menus(self, debug):
        """Paquete 1.27, M127-08: los menús de la fabricación en bloque se ven
        solo en la compañía que la tiene prendida. Prendida, «Requerimientos de
        fabricación» abre el inicio de los requerimientos y Manufactura abre en
        él para el jefe de planta. Se resuelve aquí y no en ``load_menus`` (en
        caché por usuario, no por compañía)."""
        menus = super().load_web_menus(debug)
        IMD = self.env['ir.model.data']
        company = self.env.company
        xmlids = () if company.construction_global_order and company.construction_block_board \
            else (BOARD_MENU,) if company.construction_global_order else BLOCK_MENUS
        hidden = {IMD._xmlid_to_res_id(xmlid, raise_if_not_found=False)
                  for xmlid in xmlids} & set(menus)
        if hidden:
            menus = copy.deepcopy(menus)
            for entry in menus.values():
                if entry.get('children'):
                    entry['children'] = [c for c in entry['children'] if c not in hidden]
            for menu_id in hidden:
                menus.pop(menu_id, None)
        if not company.construction_global_order:
            return menus
        if self.env.company.construction_block_board:
            # Paquete 1.27, M127-06: en Planificación de obra, el tablero por etapa.
            board = IMD._xmlid_to_res_id(MODULE + '.action_construction_request_board_planner',
                                         raise_if_not_found=False)
            menu_id = IMD._xmlid_to_res_id(PLANNER_REQUESTS_MENU, raise_if_not_found=False)
            if board and menu_id in menus:
                menus[menu_id].update({'actionID': board,
                                       'actionModel': 'ir.actions.act_window',
                                       'actionPath': False})
        # sudo: un usuario no lee las acciones de cliente; solo se toma su id y su ruta.
        action_sudo = self.env.ref(MODULE + '.action_construction_request_home').sudo()
        targets = [IMD._xmlid_to_res_id(REQUESTS_MENU, raise_if_not_found=False)]
        if self.env.user.has_group(PLANT_MANAGER_GROUP):
            targets.append(IMD._xmlid_to_res_id('mrp.menu_mrp_root', raise_if_not_found=False))
        for menu_id in targets:
            if menu_id in menus:
                menus[menu_id].update({
                    'actionID': action_sudo.id, 'actionModel': 'ir.actions.client',
                    'actionPath': action_sudo.path})
        return menus
