# -*- coding: utf-8 -*-
"""Datos de «Packing de piezas» y «Llegada de piezas» (paquete 1.34)."""
from odoo import api, models


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    def _screen(self, context, meta, **extra):
        return dict(super()._screen(context, meta, **extra), number=self.name)

    def _pending_data(self):
        """Las piezas pendientes sin recibir, para las tres pantallas."""
        return [p._data() for p in self.sudo().pending_piece_ids if not p.received]

    # ------------------------------------------------------------------
    # Packing de piezas
    # ------------------------------------------------------------------
    def get_pieces_screen(self):
        data = super().get_pieces_screen()
        data['replacements'] = [p for p in self._pending_data() if p['dispatchable']]
        data['packing'] = False
        cut = not self.unit_ids or 'waiting' in self.unit_ids.mapped('state')
        if self._packing_by() == 'unit' or cut:
            return data
        # sudo: el almacén lee lo que cuenta; abrir pone las medidas al día.
        self.sudo()._packing_sync()
        data['packing'] = self.sudo()._packing_screen(data['can_edit'])
        data['context'] = self.env._('Packing · %s', self._warehouse_label('cut'))
        return data

    def _packing_screen(self, can_edit):
        """Se llama con sudo, después de comprobar el acceso a la pantalla."""
        groups = self.packing_group_ids.sorted(lambda g: (g.destination, g.sequence, g.id))
        manual, closed = not self.piece_ids, bool(self.packing_closed_date)
        packs = groups.pack_ids
        why = '' if closed else self._packing_why()
        needs = dates = taken = None
        if not manual and groups.line_ids.pending_ids:
            needs, dates = self._packing_needs(), self._unit_dates()
            taken = self._packing_taken()
        rows = []
        for group in groups:
            ordered, counted = group._order_qty(), group._counted_qty()
            state = 'todo' if not group._is_counted() else 'missing' if counted < ordered \
                else 'done'
            rows.append({
                'id': group.id, 'name': group._label(), 'destination': group.destination,
                'order': ordered, 'counted': counted, 'state': state,
                'state_label': {
                    'todo': self.env._('Por contar'), 'done': self.env._('Completo'),
                    'missing': self.env._('Falta %s', ordered - counted)}[state],
                'manual_packs': group.manual_packs, 'manual_pieces': group.manual_pieces,
                'removable': group.manual and bool(group.piece_type_id),
                'lines': [{
                    'id': line.id, 'size': line._size(), 'material': line.material_code or '',
                    'type': line.piece_type_id.name if group.apartment_task_id else '',
                    'order': line.qty_order, 'counted': line.qty_counted if line.counted else None,
                } for line in group.line_ids],
                'pendings': [dict(
                    pending._data(), options=[
                        {'id': unit.id, 'name': unit.name}
                        for unit, left in self._packing_candidates(
                            pending.line_id, needs, taken, dates)
                        if left > 0 or unit == pending.unit_id])
                    for pending in group.line_ids.pending_ids if pending.origin == 'packing'],
                'packs': [{'id': pack.id, 'number': pack.number, 'qty': pack.qty,
                           'state': pack.state, 'package': pack.package_id.name}
                          for pack in group.pack_ids]})
        solo = [{
            'id': unit.id, 'name': unit.name, 'destination': self._solo_destination(unit),
        } for unit in self.unit_ids.filtered(lambda u: not u.needs_assembly)]
        used = groups.piece_type_id
        target = self._warehouse_label('assembly') or self.env._('Obra')
        return {
            'manual': manual, 'by': self._packing_by(), 'groups': rows, 'solo': solo,
            'closed': closed, 'why': why, 'can_close': can_edit and not closed and not why,
            'can_reopen': can_edit and closed and all(p.state == 'packed' for p in packs),
            'can_count': can_edit and not closed,
            'left': len(packs.filtered(lambda p: p.state == 'packed')),
            'counted': sum(row['counted'] for row in rows),
            'order': sum(row['order'] for row in rows), 'packs': len(packs), 'target': target,
            'types': [{'id': t.id, 'name': t.name} for t in self.env['construction.piece.type']
                      .search([('company_id', '=', self.company_id.id)])
                      if t not in used] if manual and self._packing_by() == 'type' else [],
        }

    def action_print_packs(self, group_ids):
        """«Imprimir N etiquetas» del tipo elegido."""
        self._check_screen()
        # sudo: la pantalla ya comprobó el acceso al requerimiento.
        packs = self.sudo().packing_group_ids.filtered(lambda g: g.id in group_ids).pack_ids
        return self.env.ref('al_construction_planner_mrp_furniture.action_report_piece_pack') \
            .report_action(packs.sudo(False), config=False)

    # ------------------------------------------------------------------
    # Llegada de piezas
    # ------------------------------------------------------------------
    def get_arrival_screen(self):
        data = super().get_arrival_screen()
        pendings = self._pending_data()
        data['pendings'] = pendings
        data['packing'] = False
        if self._packing_by() == 'unit':
            return data
        request_sudo = self.sudo()
        packs = request_sudo.packing_group_ids.pack_ids
        guides = []
        for trip, own in packs.filtered(
                lambda p: p.state == 'dispatched' and p.group_id.destination == 'assembly'
                ).grouped('trip').items():
            guide = own.out_picking_id[:1]
            guides.append({
                'id': trip, 'name': self._guide_name(guide) if guide
                else self.env._('viaje %s, sin guía', trip),
                'groups': [{
                    'id': group.id, 'name': group._label(),
                    'packs': [{
                        'id': pack.id, 'number': pack.number, 'qty': pack.qty,
                        'code': pack.package_id.name,
                        'lines': [{'id': line.id, 'text': ', '.join(filter(None, [
                            line._size(), line.material_code]))}
                            for line in pack.content_ids.line_id]} for pack in mine]}
                    for group, mine in own.grouped('group_id').items()]})
        data['packing'] = {'guides': sorted(guides, key=lambda g: g['id'])}
        # Un bulto ya recibido o de otra guía también se reconoce al leerlo.
        data['codes'] = {pack.package_id.name: {
            'pack': pack.id, 'trip': pack.trip, 'state': pack.state} for pack in packs}
        return data

    @api.model
    def get_screen_list(self, screen):
        """«Llegada de piezas» también lista lo que solo espera una pieza y lo
        despachado sin ningún mueble completo; «Packing», las reposiciones."""
        result = super().get_screen_list(screen)
        if screen not in ('arrival', 'pieces'):
            return result
        known = {row['id'] for row in result}
        domain = [('is_global', '=', True), ('state', '!=', 'cancel'), ('id', 'not in', list(known)),
                  ('pending_piece_ids', 'any', [('received', '=', False)])]
        for request in self.search(domain, order='date_cut, id', limit=100):
            count = len([p for p in request._pending_data()
                         if screen == 'arrival' or p['dispatchable']])
            if count:
                result.append({
                    'id': request.id, 'title': request._title(),
                    'detail': self.env._('1 pieza pendiente') if count == 1
                    else self.env._('%s piezas pendientes', count),
                    'day': request._day_label(request.date_cut)})
        if screen == 'arrival':
            known = {row['id'] for row in result}
            for request in self.search([
                    ('is_global', '=', True), ('state', '!=', 'cancel'),
                    ('id', 'not in', list(known)), ('packing_group_ids.pack_ids', 'any', [
                        ('state', '=', 'dispatched'), ('group_id.destination', '=', 'assembly')])]):
                count = len(request.sudo().packing_group_ids.pack_ids.filtered(
                    lambda p: p.state == 'dispatched'))
                result.append({
                    'id': request.id, 'title': request._title(),
                    'detail': self.env._('%s bultos', count),
                    'day': request._day_label(request.date_cut)})
        return result
