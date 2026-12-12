# -*- coding: utf-8 -*-
"""Paquete 1.29: la transferencia de un requerimiento de fabricación se
identifica por el requerimiento (M129-01) y dice qué atiende: obra, piso,
departamentos y muebles (M129-02). El código sale enseguida en las
transferencias que no son de obra (regla 7.3)."""
from markupsafe import Markup

from odoo import fields, models

from odoo.addons.al_construction_planner.models.common import plural_label

# Hasta dónde se sigue la cadena de movimientos para llegar a la orden que
# consume lo que se entrega (entrega → recepción → producción).
SERVE_DEPTH = 4


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _construction_serve_data(self):
        """{movimiento: (ambientes, órdenes)} de los movimientos de un
        requerimiento: el mueble del movimiento, o los ambientes de la orden
        que consume lo entregado siguiendo la cadena."""
        result = {}
        # sudo: el almacenero ve a qué mueble va lo que entrega; no lee las
        # órdenes ni las tareas de la obra.
        for move_sudo in self.sudo().filtered('reference_ids'):
            requests = move_sudo.reference_ids.construction_mrp_request_ids
            if not requests:
                continue
            unit = move_sudo.construction_request_unit_id
            if unit:
                result[move_sudo.id] = (unit.task_id, unit.production_id)
                continue
            frontier, orders = move_sudo, self.env['mrp.production'].sudo()
            for _depth in range(SERVE_DEPTH):
                orders = frontier.raw_material_production_id | frontier.production_id
                if orders or not frontier.move_dest_ids:
                    break
                frontier = frontier.move_dest_ids
            spaces = orders.construction_space_task_ids
            if orders & requests.global_cut_id:
                # La orden global de corte atiende todo el requerimiento.
                spaces |= requests.space_task_ids
            result[move_sudo.id] = (spaces, orders)
        return result

    def _assign_picking_post_process(self, new=False):
        res = super()._assign_picking_post_process(new=new)
        moves = self.filtered('reference_ids')
        if moves:
            moves.picking_id._construction_set_request_origin()
        return res


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    construction_serves_text = fields.Char(
        string='Atiende', compute='_compute_construction_serves',
        groups='stock.group_stock_user',
        help='Obra, piso, departamentos y muebles que atiende la transferencia.')
    construction_serves_short = fields.Char(
        string='Atiende', compute='_compute_construction_serves',
        groups='stock.group_stock_user')

    # Paquete 1.29, M129-07: pestaña «Detalle RQF», de solo lectura.
    construction_detail_html = fields.Html(
        string='Detalle RQF', compute='_compute_construction_detail', sanitize=False,
        groups='stock.group_stock_user',
        help='Piso, departamento, ambiente y mueble a los que va el material.')

    def _construction_detail_rows(self):
        """[(requerimiento, piso, departamento, ambiente, mueble)] de los
        muebles que cuenta la franja «Atiende», en el orden de «Ver muebles»
        (``_construction_furniture_by_apartment``): piso, departamento y orden
        del árbol; el grupo de ductos («PISO 4 · DUCTOS») queda al final de su
        piso porque se ordena después de los departamentos."""
        self.ensure_one()
        requests = self._construction_requests_by_picking(purchases=True).get(self)
        if not requests:
            return []
        moves = self.move_ids.filtered(lambda m: m.state != 'cancel')
        spaces = self.env['project.task'].sudo()
        for found in moves._construction_serve_data().values():
            spaces |= found[0]
        # sudo: solo los nombres; el almacenero no lee el requerimiento ni
        # las tareas de la obra (como la franja).
        requests_sudo = requests.sudo()

        def request_name(space):
            return (requests_sudo.filtered(lambda r: space in r.space_task_ids)[:1]
                    or requests_sudo[:1]).name or ''

        ordered = spaces.sorted(lambda s: (
            request_name(s), s.construction_floor_task_id.sequence,
            s.construction_floor_task_id.name or '',
            s.construction_apartment_task_id.name or '~', s.sequence, s.name or ''))
        return [(request_name(space), space.construction_floor_task_id.name or '',
                 space.construction_apartment_task_id.name or '',
                 self._construction_space_name(space), space.construction_typology_id.name or '')
                for space in ordered]

    def _compute_construction_detail(self):
        for picking in self:
            rows = picking._construction_detail_rows() if picking.id else []
            if not rows:
                picking.construction_detail_html = False
                continue
            several = len({row[0] for row in rows}) > 1
            heads = ([self.env._('Requerimiento')] if several else []) + [
                self.env._('Piso'), self.env._('Departamento'), self.env._('Ambiente'),
                self.env._('Mueble')]
            widths = (['12%', '12%', '19%', '28%', ''] if several else ['14%', '22%', '32%', ''])
            cols = Markup('').join(Markup('<col style="width:%s"/>') % w if w else Markup('<col/>')
                                   for w in widths)
            head = Markup('').join(Markup('<th>%s</th>') % h for h in heads)
            body = Markup('').join(
                Markup('<tr>%s</tr>') % Markup('').join(
                    Markup('<td>%s</td>') % value for value in (row if several else row[1:]))
                for row in rows)
            count = self.env._('1 mueble') if len(rows) == 1 else self.env._(
                '%s muebles', len(rows))
            picking.construction_detail_html = Markup(
                '<table class="table table-sm o_cp_detail_rqf mb-1"><colgroup>%s</colgroup>'
                '<thead><tr>%s</tr></thead><tbody>%s</tbody></table>'
                '<div class="text-muted small o_cp_detail_rqf_count">%s</div>') % (
                cols, head, body, count)

    @staticmethod
    def _construction_space_name(space):
        """El ambiente sin el mueble, si su nombre lo trae al final
        («Dormitorio 3 · CLOSET CL12» → «Dormitorio 3»)."""
        name = space.name or ''
        furniture = space.construction_typology_id.name
        suffix = ' · %s' % furniture if furniture else ''
        if suffix and name.endswith(suffix) and len(name) > len(suffix):
            return name[:-len(suffix)]
        return name

    def _construction_and_join(self, items):
        items = [item for item in items if item]
        if len(items) < 2:
            return ''.join(items)
        return self.env._('%(list)s y %(last)s', list=', '.join(items[:-1]), last=items[-1])

    def _construction_apartments_text(self, apartments):
        """«Dptos 1101, 1102 y 1103»: el prefijo común una vez y en plural."""
        names = apartments.sorted(lambda a: (a.sequence, a.name or '')).mapped('name')
        if not names:
            return ''
        if len(names) == 1:
            return names[0]
        split = [name.split(' ', 1) for name in names]
        if all(len(part) == 2 for part in split) and len({part[0] for part in split}) == 1:
            return '%s %s' % (plural_label(split[0][0]),
                              self._construction_and_join([part[1] for part in split]))
        return self._construction_and_join(names)

    def _construction_families_text(self, spaces):
        """«3 cocinas y 10 closets»: los rótulos de la vertical, en el orden
        del catálogo de familias."""
        types = spaces._construction_space_types()
        counts = {}
        for space in spaces:
            key, label = types.get(space.id, (False, ''))
            if label:
                counts.setdefault(key, [label, 0])[1] += 1
        family = self.env['construction.typology']._fields.get('family')
        catalog = [value for value, _label in family._description_selection(self.env)] \
            if family else []
        ordered = sorted(counts.items(), key=lambda item: (
            catalog.index(item[0]) if item[0] in catalog else len(catalog), item[1][0]))
        return self._construction_and_join([
            '%s %s' % (count, (label if count == 1 else plural_label(label)).lower())
            for _key, (label, count) in ordered])

    def _construction_serves_parts(self, spaces, orders, requests):
        """(obra, piso, departamentos, muebles, familias, órdenes de armado)."""
        request = requests[:1]
        apartments = spaces.construction_apartment_task_id
        # Con varios departamentos, lo que no lleva el prefijo de la mayoría
        # («Dpto») es una agrupación del piso (ductos): se nombra por su tipo.
        prefixes = [(a.name or '').split(' ', 1)[0] for a in apartments]
        main = max(set(prefixes), key=prefixes.count) if len(apartments) > 1 else False
        if main and prefixes.count(main) > 1:
            apartments = apartments.filtered(lambda a: (a.name or '').split(' ', 1)[0] == main)
        loose = spaces.filtered(lambda s: s.construction_apartment_task_id not in apartments)
        types = spaces._construction_space_types()
        floor_text = request._floors_label(spaces.construction_floor_task_id)
        apartments_text = self._construction_apartments_text(apartments)
        if loose:
            labels = []
            for space in loose:
                label = types.get(space.id, (False, ''))[1]
                if label and plural_label(label).lower() not in labels:
                    labels.append(plural_label(label).lower())
            extra = self.env._('%s del piso', self._construction_and_join(labels)) \
                if labels else ''
            apartments_text = self._construction_and_join([apartments_text, extra]) \
                if apartments_text else extra
        families = self._construction_families_text(spaces)
        noun = self.env._('mueble') if len(spaces) == 1 else self.env._('muebles')
        # Las órdenes que consumen lo entregado, menos la global de corte.
        assembly = orders - requests.global_cut_id
        return {
            'site': request.sudo().project_id.name or '',
            'code': getattr(request.sudo().project_id, 'construction_code', False)
            or request._site_label(),
            'floor': floor_text, 'apartments': apartments_text,
            'count': '%s %s' % (len(spaces), noun),
            'families': families, 'orders': len(assembly),
        }

    def _construction_serves_values(self):
        """{transferencia: partes} de las que atienden muebles."""
        moves = self.move_ids.filtered(lambda m: m.state != 'cancel')
        data = moves._construction_serve_data()
        result = {}
        for picking, requests in self._construction_requests_by_picking(
                purchases=True).items():
            spaces = self.env['project.task'].sudo()
            orders = self.env['mrp.production'].sudo()
            for move in picking.move_ids:
                found = data.get(move.id)
                if found:
                    spaces |= found[0]
                    orders |= found[1]
            if spaces:
                result[picking] = picking._construction_serves_parts(spaces, orders, requests)
        return result

    def _construction_serves_join(self, parts, full=True):
        count = parts['count']
        if full and parts['families']:
            count = '%s (%s)' % (count, parts['families'])
        items = [parts['site'] if full else parts['code'], parts['floor'], parts['apartments'],
                 count]
        if full and parts['orders']:
            items.append(self.env._('%s órdenes de armado', parts['orders'])
                         if parts['orders'] > 1 else self.env._('1 orden de armado'))
        return ' · '.join(filter(None, items))

    def _compute_construction_serves(self):
        values = self._construction_serves_values()
        for picking in self:
            parts = values.get(picking)
            picking.construction_serves_text = parts and picking._construction_serves_join(parts)
            picking.construction_serves_short = parts and picking._construction_serves_join(
                parts, full=False) or '—'

    def _construction_requests_by_picking(self, purchases=False):
        """{transferencia: requerimientos}, solo las que tienen alguno. Sin
        ``purchases`` se saltan las recepciones de compra (M129-01)."""
        result = {}
        # sudo: solo se lee a qué requerimiento van los movimientos; el
        # almacenero no tiene por qué ver el requerimiento.
        purchased = 'purchase_line_id' in self.env['stock.move']._fields
        for picking_sudo in self.sudo().filtered('move_ids.reference_ids'):
            # La recepción de una compra sigue con la orden de compra.
            if purchased and not purchases and picking_sudo.move_ids.purchase_line_id:
                continue
            requests = picking_sudo.move_ids.reference_ids.construction_mrp_request_ids
            if requests:
                result[picking_sudo.sudo(False)] = requests.sorted('name')
        return result

    def _construction_request_origin_text(self, requests):
        return ', '.join(requests.mapped('name'))

    def _construction_set_request_origin(self, note=False):
        """M129-01: «Documento origen» = el requerimiento (varios, separados
        por coma). Devuelve las transferencias cambiadas. Con ``note`` deja en
        el historial el origen anterior."""
        changed = self.browse()
        for picking, requests in self._construction_requests_by_picking().items():
            origin = self._construction_request_origin_text(requests)
            if picking.origin == origin:
                continue
            previous = picking.origin
            # sudo: el origen se corrige también en transferencias hechas o de
            # otro almacén; solo cambia este campo de texto.
            picking.sudo().origin = origin
            if note:
                picking.sudo().message_post(body=Markup('%s') % self.env._(
                    'Documento origen: %(old)s → %(new)s', old=previous or '—', new=origin))
            changed |= picking
        return changed

    def _construction_serves_report_text(self):
        """La franja del comprobante impreso. Lo imprime también quien no es
        de Inventario (ventas): se lee con sudo solo el texto."""
        self.ensure_one()
        parts = self.sudo()._construction_serves_values().get(self.sudo())
        return parts and self._construction_serves_join(parts) or ''
