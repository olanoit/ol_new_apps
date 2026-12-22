# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-185: las partidas del libro, como las mide la regla
de «completo» del núcleo (``_construction_content_evaluate``)."""
from odoo import models

from odoo.addons.al_construction_planner.models.common import norm

from .budget_book_contractors import BUDGET_SOURCE


class ConstructionBudgetBookWizard(models.TransientModel):
    _inherit = 'construction.budget.book.wizard'

    def _content_applies(self):
        """¿Se mide este envío por su contenido? Solo el plan de una obra cuya
        plantilla de niveles lo pide."""
        self.ensure_one()
        return self.target == 'plan' and bool(self.project_id) \
            and self.project_id._construction_by_content()

    def _check_subpartidas(self, book):
        # La regla ya lo dice, en Alcance y con su fila.
        return [] if self._content_applies() else super()._check_subpartidas(book)

    def _content_rows(self, book):
        """Las filas de la regla desde el libro ya leído. La clave es el ítem."""
        self.ensure_one()
        plan, contracts = book.get('plan') or {}, book.get('contracts') or {}
        names, apus = book.get('level_names') or {}, book.get('apus') or {}
        sold = [partida for partida in book['partidas'] if partida['item']]
        tasks = {task.construction_item: task.id for task in self.env['project.task'].search([
            ('project_id', '=', self.project_id.id), ('construction_item', '!=', False)])}
        crewed_ids = self.project_id._construction_content_crew(list(tasks.values()))
        crewed = {item for item, task_id in tasks.items() if task_id in crewed_ids}

        def resources(code):
            """(materiales, ¿tiene mano de obra?) de un APU."""
            apu, materials, labor = apus.get(code), [], False
            for line in (apu or {}).get('lines', []):
                insumo = book['insumos'].get(line['insumo']) or {}
                if insumo.get('kind') == 'material':
                    price = line['price'] if line['price'] is not None else insumo['price']
                    materials.append((self._detail_qty(apu, line), price or 0.0))
                labor = labor or insumo.get('kind') == 'labor'
            return materials, labor

        def make(item, name, qty, uom, unit_cost, mode, apu, parent=False, outside=False):
            row = plan.get(item) or {}
            materials, labor = resources(apu)
            group = item.split('.')[0]
            source = 'budget' if norm(row.get('date_source') or '') == BUDGET_SOURCE \
                else 'planner'
            return {
                'key': item, 'item': item, 'name': name, 'parent': parent, 'group': group,
                'group_name': ' '.join(filter(None, [group, names.get(group)])),
                'uom': uom, 'qty': qty or 0.0, 'start': row.get('start'), 'end': row.get('end'),
                # Una hoja sin la casilla solo trae lo que escribió quien
                # planifica.
                'source': source if row.get('start') or row.get('end') else 'none',
                'confirmed': row.get('confirmed') if book.get('has_confirmed') else True,
                'cost': (unit_cost or 0.0) * (qty or 0.0), 'mode': mode,
                'partner': bool(row.get('partner_id')), 'materials': materials,
                'labor': labor or item in crewed, 'outside': outside}

        rows, by_item = [], {}
        for partida in sold:
            item = partida['item']
            row = plan.get(item) or {}
            mode = row.get('mode') or partida['mode'] \
                or (apus.get(partida['apu']) or {}).get('mode') or False
            contract = contracts.get(item) or {}
            cost = self._partida_offer(book, partida)[0] or contract.get('cost')
            by_item[item] = make(
                item, partida['name'], row.get('qty_site') or partida['qty_real'],
                partida['uom'].name if partida['uom'] else '', cost, mode, partida['apu'])
            by_item[item].update(unit_cost=cost, apu=partida['apu'])
            rows.append(by_item[item])
        for item, row in self._plan_out_of_sale(book):
            apu = row.get('apu')
            unit_cost = row.get('unit_cost') or (
                self._apu_unit_cost(book, apus[apu]) if apu in apus else 0.0)
            mode = row.get('mode') or (apus.get(apu) or {}).get('mode') or False
            by_item[item] = make(item, row.get('name') or item, row.get('qty_site'),
                                 row.get('uom') or '', unit_cost, mode, apu, outside=True)
            by_item[item].update(unit_cost=unit_cost, apu=apu)
            rows.append(by_item[item])
        # Una subpartida usa el APU, la unidad y el costo unitario de su partida,
        # también si la partida está fuera de la venta.
        children = self._plan_subpartidas(book)
        for parent in sorted(children, key=lambda code: code.count('.')):
            above = by_item.get(parent)
            for item, row in children[parent] if above else []:
                by_item[item] = make(
                    item, row.get('name') or item, row.get('qty_site'), above['uom'],
                    above['unit_cost'], row.get('mode') or above['mode'], above['apu'],
                    parent=parent)
                by_item[item].update(unit_cost=above['unit_cost'], apu=above['apu'])
                rows.append(by_item[item])
        return rows
