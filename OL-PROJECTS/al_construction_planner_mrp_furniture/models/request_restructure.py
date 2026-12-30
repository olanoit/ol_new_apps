# -*- coding: utf-8 -*-
"""Paquete 1.33, M133-09: partir y fusionar requerimientos, y avisar a quien
pidió y a su jefe.

Solo antes de pedir material: mueve órdenes en borrador y el material de sus
niveles. Tras el cambio el requerimiento vuelve a «Por aprobar» y se compara
de nuevo con su plan."""
from collections import defaultdict

from markupsafe import Markup, escape

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.tools.misc import format_date, formatLang

from .request_global import ACTIVITY, PROJECT_HEAD
from .request_global_screens import WORK_TAG
from .request_workbench import STAGES

#: Materiales que nombra el aviso; los demás van en «y N más».
NOTICE_ROWS = 10


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    split_from_id = fields.Many2one(
        'construction.manufacturing.request', string='Se partió de', readonly=True, copy=False,
        index='btree_not_null', check_company=True)
    merged_into_id = fields.Many2one(
        'construction.manufacturing.request', string='Se fusionó en', readonly=True, copy=False,
        index='btree_not_null', check_company=True,
        help='Sus muebles y su material pasaron a este requerimiento.')

    @api.model
    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {'split_from_id', 'merged_into_id'}

    @api.depends('merged_into_id')
    def _compute_state(self):
        merged = self.filtered('merged_into_id')
        merged.state = 'cancel'
        return super(ConstructionManufacturingRequest, self - merged)._compute_state()

    # ------------------------------------------------------------------
    # Quién y cuándo
    # ------------------------------------------------------------------
    def _can_restructure(self):
        """El encargado de la planta de corte y la jefatura de proyectos,
        mientras no se haya pedido material."""
        self.ensure_one()
        return self._is_restructurable() and (
            self.env.user.has_group(PROJECT_HEAD)
            or (self._can_edit() and self._can_operate_stage('cut')))

    def _is_restructurable(self):
        self.ensure_one()
        return bool(self.is_global and self.state == 'draft' and not self.merged_into_id
                    and not any(self._stage_requested(stage) for stage in STAGES))

    def _check_restructure(self):
        self._check_screen()
        self.lock_for_update()
        if not self._is_restructurable():
            raise UserError(self.env._(
                '%s ya pidió material: anula el pedido antes de partirlo o fusionarlo.',
                self.name))
        if not self._can_restructure():
            raise AccessError(self.env._(
                'Parten y fusionan requerimientos el encargado de la planta de corte y la '
                'jefatura de proyectos.'))

    def _work_menu(self):
        allowed = self._can_restructure()
        return dict(super()._work_menu(), split=allowed and len(self.space_task_ids) > 1,
                    merge=allowed)

    # ------------------------------------------------------------------
    # Partir
    # ------------------------------------------------------------------
    def get_split_panel(self):
        self._check_screen()
        request = self.sudo()
        needed = request.date_cut or request._needed_date()
        return {
            'groups': [{'key': group['key'], 'name': group['name'], 'items': [
                {'id': item['task_id'], 'name': item['name']} for item in group['items']]}
                for group in self._work_groups()['apartment']],
            'number': self.name, 'total': len(request.space_task_ids),
            'nouns': [self._noun(1), self._noun(2)],
            'date': fields.Date.to_string(needed or fields.Date.context_today(self)),
            'notifies': self.company_id.construction_split_notify,
        }

    def action_split(self, space_ids, date, reason):
        """Los muebles elegidos pasan a un requerimiento nuevo."""
        self.ensure_one()
        self._check_restructure()
        request = self.sudo()
        spaces = request.space_task_ids.filtered(lambda s: s.id in set(space_ids or []))
        if not spaces or spaces == request.space_task_ids:
            raise UserError(self.env._('Marca una parte de los muebles, no todos.'))
        reason = (reason or '').strip()
        if not reason:
            raise UserError(self.env._('Escribe el motivo: va en el aviso y en el historial.'))
        date = fields.Date.to_date(date)
        if not date:
            raise UserError(self.env._('Indica la fecha del requerimiento nuevo.'))
        label = request._moved_label(spaces)
        request._restructure_reopen()
        name = self._construction_next_number(request.company_id)
        reference = self.env['stock.reference'].sudo().create({'name': name})
        new = request.create(dict(request._split_values(spaces), name=name, date_cut=date,
                                  reference_id=reference.id))
        # Lo que carga la creación se reemplaza por lo que pasa del original.
        new.material_ids.unlink()
        request._split_material(new, spaces)
        request._split_orders(new, spaces)
        request.piece_ids.filtered(lambda p: p.task_id in spaces).request_id = new
        if not new.piece_ids:
            new.write({'breakdown_date': False, 'real_source': False})
        request.write(dict(
            request._space_type_values(request.space_task_ids - spaces, (
                request.space_type_keys or '').split(',') if request.space_type_keys else []),
            space_task_ids=[Command.unlink(space.id) for space in spaces]))
        new._construction_schedule_review()
        left = request.date_cut or request._needed_date()
        text = self.env._(
            '%(what)s pasan a %(new)s, para el %(date)s.', what=label, new=new.name,
            date=self._long_day(date)) if len(spaces) > 1 else self.env._(
            '%(what)s pasa a %(new)s, para el %(date)s.', what=label, new=new.name,
            date=self._long_day(date))
        count = len(request.space_task_ids)
        verb = self.env._('Queda') if count == 1 else self.env._('Quedan')
        text += ' ' + (self.env._('%(verb)s %(count)s para el %(date)s.', verb=verb, count=count,
                                  date=self._long_day(left)) if left
                       else '%s %s.' % (verb, count))
        for record, other in ((self, new), (self.browse(new.id), request)):
            record._log_event(self.env._('Se partió: %s', text), self.env._('Motivo: %s', reason))
            record.sudo().message_post(body=Markup('%s %s') % (
                self.env._('Requerimiento relacionado:'), other._get_html_link()))
        if request.company_id.construction_split_notify:
            self._notify_requesters(request.user_id, self.env._('se partió'),
                                    [text, self.env._('Motivo: %s', reason)], new)
        return {'number': new.name, 'id': new.id}

    def _split_values(self, spaces):
        """Cabecera del requerimiento nuevo: de la misma persona, con las
        mismas plantas, el mismo plan y la misma prioridad."""
        self.ensure_one()
        return dict(self._space_type_values(
            spaces, self.space_type_keys.split(',') if self.space_type_keys else []), **{
                'company_id': self.company_id.id, 'project_id': self.project_id.id,
                'plan_id': self.plan_id.id, 'date': self.date, 'user_id': self.user_id.id,
                'operation_request_id': self.operation_request_id.id,
                'waived_parts': self.waived_parts, 'group_by': self.group_by,
                'picking_type_id': self.picking_type_id.id, 'priority': self.priority,
                'production_head_ids': [Command.set(self.production_head_ids.ids)],
                'space_task_ids': [Command.set(spaces.ids)], 'split_from_id': self.id,
                'real_source': self.real_source, 'real_date': self.real_date,
                'breakdown_date': self.breakdown_date})

    def _moved_label(self, spaces):
        """«4 muebles del Dpto 403», «3 muebles de Dpto 401 y Dpto 402»."""
        apartments = list(dict.fromkeys(
            (s.construction_apartment_task_id or s.parent_id).name or '' for s in spaces.sorted(
                lambda s: ((s.construction_apartment_task_id or s.parent_id).name or '', s.id))))
        apartments = [name for name in apartments if name]
        what = '%s %s' % (len(spaces), self._noun(len(spaces)))
        if not apartments:
            return what
        if len(apartments) == 1:
            return self.env._('%(what)s del %(where)s', what=what, where=apartments[0])
        return self.env._('%(what)s de %(first)s y %(last)s', what=what,
                          first=', '.join(apartments[:-1]), last=apartments[-1])

    def _split_material(self, new, spaces):
        """El material de los niveles que pasan va con ellos. Lo de todo el
        requerimiento: el plan de cada parte se recalcula y lo agregado a mano
        se queda en el original."""
        Material_sudo = self.env['construction.manufacturing.request.material'].sudo()
        values = []
        by_pieces = self.real_source == 'breakdown'
        for stage in STAGES:
            plan = self._plan_qty(stage)
            for line in self._stage_lines(stage):
                if line.task_id:
                    own = self._level_spaces(line.task_id)
                    if own and own <= spaces:
                        line.request_id = new
                    continue
                product, uom = line.product_id, line.product_id.uom_id
                total = sum(by.get(product, 0.0) for by in plan.values())
                moved = sum(by.get(product, 0.0) for space, by in plan.items() if space in spaces)
                stay = total - moved
                if by_pieces and stage == 'cut':
                    shares = self._real_by_space({product: line.qty})
                    qty = sum(by.get(product, 0.0) for space, by in shares.items()
                              if space in spaces)
                    keep = self._compare_plan(product, line.qty - qty)
                    qty = self._compare_plan(product, qty)
                else:
                    base = self._compare_plan(product, total)
                    extra = line.qty - base
                    ratio = line.qty / base if base and extra < 0 else 1.0
                    qty = self._compare_plan(product, moved * ratio)
                    keep = self._compare_plan(product, stay * ratio) + max(extra, 0.0)
                if uom.compare(qty, 0.0) > 0:
                    values.append({
                        'request_id': new.id, 'stage': stage, 'product_id': product.id,
                        'qty': qty, 'qty_plan': moved, 'cover_mode': line.cover_mode})
                if uom.compare(keep, 0.0) > 0:
                    line.write({'qty': keep, 'qty_plan': stay})
                elif uom.compare(qty, 0.0) > 0:
                    line.unlink()
        Material_sudo.create(values)

    def _level_spaces(self, task):
        """Muebles del requerimiento que cuelgan de un nivel."""
        path = task.construction_path or ''
        return self.space_task_ids.filtered(lambda s: s == task or bool(
            path and (s.construction_path or '').startswith(path)))

    def _split_orders(self, new, spaces):
        """Las órdenes de los muebles que pasan; la que tiene muebles de las
        dos partes se divide."""
        moved = self.env['mrp.production'].sudo()
        for order in self.production_ids.filtered(lambda p: p.state != 'cancel'):
            own = order.construction_space_task_ids & spaces
            if not own:
                continue
            if own == order.construction_space_task_ids:
                moved |= order
                continue
            moved |= self._split_order(order, own)
        self._move_orders(moved, new)

    def _split_order(self, order, spaces):
        """Una orden en borrador nueva con ``spaces``; la original queda con
        los demás. Los componentes de la lista se recalculan con la cantidad;
        los agregados a mano se reparten."""
        total = len(order.construction_space_task_ids)
        loose = order.move_raw_ids.filtered(lambda m: not m.bom_line_id and m.state == 'draft')
        qty = order.product_uom_id.round(order.product_qty * len(spaces) / total)
        left = order.product_uom_id.round(order.product_qty - qty)
        values = {
            'move_raw_ids': [
                Command.create(dict(values, product_uom_qty=values['product_uom_qty']
                                    * len(spaces) / total)) for values in loose.copy_data()],
            'product_qty': order.product_qty,
            'construction_plan_id': order.construction_plan_id.id,
            'construction_space_task_ids': [Command.set(spaces.ids)],
            'construction_mrp_request_id': order.construction_mrp_request_id.id,
            'construction_group_task_id': order.construction_group_task_id.id,
            'construction_typology_id': order.construction_typology_id.id,
            'project_id': order.project_id.id, 'origin': order.origin,
            'date_start': order.date_start,
        }
        modules = order.construction_module_task_ids
        own = modules.filtered(lambda m: m.construction_space_task_id in spaces)
        copied = order.copy(values)
        # Con la cantidad cambian los componentes y los productos de la lista.
        copied.product_qty = qty
        copied.construction_module_task_ids = own
        for move in loose:
            move.product_uom_qty -= move.product_uom_qty * len(spaces) / total
        order.write({
            'product_qty': left, 'construction_module_task_ids': [Command.set((modules - own).ids)],
            'construction_space_task_ids': [Command.unlink(space.id) for space in spaces]})
        (order | copied)._construction_sync_allocations()
        return copied

    def _move_orders(self, orders, target):
        """Las órdenes pasan a otro requerimiento con su número y su
        referencia: lo que nazca de ellas lleva el nuevo."""
        self.ensure_one()
        for order in orders:
            order.write({
                'construction_mrp_request_id': target.id,
                'origin': (order.origin or '').replace(self.name, target.name)})
        moves = orders.move_raw_ids | orders.move_finished_ids
        if self.reference_id:
            self.reference_id.write({
                'production_ids': [Command.unlink(order.id) for order in orders],
                'move_ids': [Command.unlink(move.id) for move in moves]})
        if target.reference_id:
            target.reference_id.write({
                'production_ids': [Command.link(order.id) for order in orders],
                'move_ids': [Command.link(move.id) for move in moves]})

    # ------------------------------------------------------------------
    # Fusionar
    # ------------------------------------------------------------------
    def _merge_candidates(self):
        """Los de la misma obra, el mismo plan y las mismas plantas, sin pedir
        material."""
        self.ensure_one()
        others = self.search(
            Domain('project_id', '=', self.project_id.id) & Domain('id', '!=', self.id)
            & Domain('plan_id', '=', self.sudo().plan_id.id)
            & Domain('company_id', '=', self.company_id.id) & Domain('is_global', '=', True)
            & Domain('state', '=', 'draft'), order='name')
        plants = {stage: self._stage_warehouse(stage) for stage in STAGES}

        def same_plants(other):
            # Sin armado, la planta de armado no cuenta.
            return all(not plants[stage] or not warehouse or plants[stage] == warehouse
                       for stage in STAGES for warehouse in (other._stage_warehouse(stage),))
        return others.filtered(lambda r: r._is_restructurable() and same_plants(r))

    def _merge_date(self, other):
        dates = [date for date in (
            self.date_cut or self._needed_date(), other.date_cut or other._needed_date()) if date]
        return min(dates) if dates else False

    def get_merge_panel(self):
        self._check_screen()
        request = self.sudo()
        options = []
        for other in self._merge_candidates():
            other_sudo = other.sudo()
            count = len(other_sudo.space_task_ids)
            date = request._merge_date(other_sudo)
            total = len(request.space_task_ids | other_sudo.space_task_ids)
            options.append({
                'id': other.id, 'number': other.name,
                'detail': ' · '.join(filter(None, [
                    other._floors_label(other_sudo.space_task_ids.construction_floor_task_id),
                    '%s %s' % (count, other._noun(count))])),
                'result': ' · '.join(filter(None, [
                    '%s %s' % (total, self._noun(total)),
                    self.env._('fecha %s, la más próxima', format_date(
                        self.env, date, date_format='dd/MM')) if date else ''])),
            })
        return {'number': self.name, 'options': options,
                'notifies': self.company_id.construction_split_notify}

    def action_merge(self, other_id, reason):
        """El requerimiento abierto recibe los muebles y el material del otro,
        que queda cancelado y enlazado."""
        self.ensure_one()
        self._check_restructure()
        reason = (reason or '').strip()
        if not reason:
            raise UserError(self.env._('Escribe el motivo: va en el aviso y en el historial.'))
        other = self._merge_candidates().filtered(lambda r: r.id == other_id)
        if not other:
            raise UserError(self.env._(
                'Elige un requerimiento de esta obra, de las mismas plantas y sin pedir a corte.'))
        other._check_restructure()
        request, source = self.sudo(), other.sudo()
        spaces = source.space_task_ids
        count = len(spaces)
        date = request._merge_date(source)
        # Paquete 1.35, M135-05: si ninguna está confirmada, sigue al plan.
        confirmed = request.date_cut or source.date_cut
        floors = source._floors_label(spaces.construction_floor_task_id)
        users = request.user_id | source.user_id
        request._restructure_reopen()
        source._restructure_reopen()
        request._merge_material(source)
        source._move_orders(source.production_ids.filtered(lambda p: p.state != 'cancel'), request)
        source.piece_ids.request_id = request
        keys = [key for key in (request.space_type_keys, source.space_type_keys)]
        # Un requerimiento de todo el piso no lleva tipos; con él, el que queda tampoco.
        keys = list(dict.fromkeys(','.join(keys).split(','))) if all(keys) else []
        request.write(dict(
            request._space_type_values(request.space_task_ids | spaces, keys)
            or {'space_type_keys': False, 'space_type_label': False},
            space_task_ids=[Command.link(space.id) for space in spaces],
            priority=max(request.priority or '0', source.priority or '0'),
            date_cut=date if confirmed else False,
            breakdown_date=max(filter(None, (request.breakdown_date, source.breakdown_date)),
                               default=False)))
        source.merged_into_id = request
        source.activity_ids.unlink()
        request._refresh_stage_heads()
        text = self.env._(
            'Sus %(count)s %(noun)s%(floors)s pasan a %(target)s%(date)s. %(merged)s queda '
            'cancelado.', count=count, noun=self._noun(count),
            floors=self.env._(' del %s', floors) if floors and not floors.startswith('Pisos')
            else self.env._(' de %s', floors) if floors else '', target=self.name,
            date=self.env._(', para el %s', self._long_day(date)) if date else '',
            merged=other.name)
        for record, related in ((other, request), (self, source)):
            record._log_event(self.env._('Se fusionó %(name)s: %(text)s', name=other.name,
                                         text=text), self.env._('Motivo: %s', reason))
            record.sudo().message_post(body=Markup('%s %s') % (
                self.env._('Requerimiento relacionado:'), related._get_html_link()))
        if request.company_id.construction_split_notify:
            other._notify_requesters(users, self.env._('se fusionó'),
                                     [text, self.env._('Motivo: %s', reason)], request)
        return {'number': other.name}

    def _merge_material(self, source):
        """Las cantidades del mismo material y nivel se suman. El plan de las
        dos partes se redondea junto: media plancha de cada uno es una."""
        for stage in STAGES:
            own = {(line.task_id, line.product_id): line for line in self._stage_lines(stage)}
            plans = [defaultdict(float), defaultdict(float)]
            for plan, request in zip(plans, (self, source)):
                for by_product in request._plan_qty(stage).values():
                    for product, qty in by_product.items():
                        plan[product] += qty
            for line in source._stage_lines(stage):
                mine = own.get((line.task_id, line.product_id))
                if not mine:
                    line.request_id = self
                    continue
                qty = mine.qty + line.qty
                if not line.task_id:
                    product = line.product_id
                    exact = [plan.get(product, 0.0) for plan in plans]
                    qty += self._compare_plan(product, sum(exact)) - sum(
                        self._compare_plan(product, part) for part in exact)
                mine.write({'qty': max(qty, 0.0), 'qty_plan': mine.qty_plan + line.qty_plan})
                line.unlink()

    # ------------------------------------------------------------------
    # De nuevo «Por aprobar»
    # ------------------------------------------------------------------
    def _restructure_reopen(self):
        """La aprobación era por otro alcance: se anula, y la solicitud
        abierta se retira."""
        for request in self:
            request._analysis_cancel_approval()
            values = request._analysis_cleared_values()
            if not request.company_id.construction_block_analysis:
                # La empresa no usa el paso de aprobar.
                values['analysis_state'] = 'approved'
            request.write(values)
            request.material_ids.write({'qty_approved': 0.0})
            request.activity_unlink([ACTIVITY % 'analysis_approval', ACTIVITY % 'analysis_cut'])

    # ------------------------------------------------------------------
    # Avisos
    # ------------------------------------------------------------------
    def _long_day(self, date):
        """«vie 14/08»; con el año si no es el de hoy."""
        if not date:
            return ''
        if date.year == fields.Date.context_today(self).year:
            return self._day_label(date)
        return format_date(self.env, date, date_format='EEE dd/MM/yyyy').replace('.', '')

    def _requester_boss(self, user):
        """El jefe de quien pidió, con la regla del requerimiento interno."""
        return user._construction_department_head(self.company_id)

    def _notify_requesters(self, users, what, lines, target):
        """Notificación a quien pidió y a su jefe, menos a quien hace la
        acción. ``lines``: el texto; ``target``: el requerimiento que abre."""
        self.ensure_one()
        recipients = self.env['res.users']
        for user in users:
            boss = self._requester_boss(user)
            recipients |= user | boss
            if not boss:
                self.sudo().message_post(body=self.env._(
                    'Sin jefe registrado: solo se avisó a quien pidió.'))
        self._notify_users(recipients, what, lines, target)

    def _notify_users(self, users, what, lines, target):
        """La notificación con el botón que abre ``target``."""
        recipients = (users - self.env.user).filtered('active')
        if not recipients:
            return
        url = '%s/odoo/%s?request_id=%s' % (self.get_base_url(), WORK_TAG, target.id)
        body = Markup('').join(Markup('%s<br/>') % line for line in lines) + Markup(
            '<p style="margin:8px 0"><a href="%s" style="display:inline-block;padding:5px 12px;'
            'border:1px solid #714B67;border-radius:4px;color:#714B67;text-decoration:none">%s'
            '</a></p>') % (url, self.env._('Abrir %s', target.name))
        # sudo: quien opera la planta no siempre lee los contactos avisados.
        self.sudo().message_notify(
            partner_ids=recipients.partner_id.ids, author_id=self.env.user.partner_id.id,
            subject='%s · %s' % (self.name, what), body=body)

    def _after_shortage_purchase(self, stage, purchase):
        super()._after_shortage_purchase(stage, purchase)
        if not self.company_id.construction_shortage_notify:
            return
        request = self.sudo()
        rows = purchase.sudo().line_ids
        count = len(rows)
        noun = self.env._('1 material') if count == 1 else self.env._('%s materiales', count)
        furniture = len(request.space_task_ids)
        lines = [self.env._(
            '%(title)s · %(furniture)s %(noun)s. Ninguna planta tiene %(count)s y se pidieron a '
            'Compras (%(purchase)s):', title=self._title(), furniture=furniture,
            noun=self._noun(furniture), count=noun, purchase=purchase.name) if count > 1
            else self.env._(
            '%(title)s · %(furniture)s %(noun)s. Ninguna planta tiene %(count)s y se pidió a '
            'Compras (%(purchase)s):', title=self._title(), furniture=furniture,
            noun=self._noun(furniture), count=noun, purchase=purchase.name)]
        families = self.env['construction.material.family'].sudo()._by_product(
            list(rows.product_id))
        for row in rows[:NOTICE_ROWS]:
            product = row.product_id
            qty = row.product_uom_id._compute_quantity(row.product_qty, product.uom_id)
            lines.append('%s, %s %s' % (
                product.construction_plant_name or product.name,
                formatLang(self.env, qty, digits=0 if qty == int(qty) else 2),
                self._unit_label(product, families[product].kind, qty)))
        if count > NOTICE_ROWS:
            lines.append(self.env._('y %s más', count - NOTICE_ROWS))
        others = len(set(request._stage_totals(stage)) - set(rows.product_id))
        date = request.date_cut if stage == 'cut' else request.date_assembly
        if others and date:
            lines.append((self.env._('El otro sale para el %s.', self._long_day(date)))
                         if others == 1 else self.env._(
                'Los otros %(count)s salen para el %(date)s.', count=others,
                date=self._long_day(date)))
        self._notify_requesters(request.user_id, self.env._('falta material'), lines, request)
