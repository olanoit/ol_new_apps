# -*- coding: utf-8 -*-
"""Paquete 1.31, entrega 1: reparto de los accesorios entre las órdenes de
armado (M131-03) y textos de la pantalla de trabajo (M131-04).

Obra de test_stage_chain_v110: dos cocinas con corte y armado y un closet solo
con corte. El encargado de producción trabaja sin ser administrador."""
from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE

from .test_package_126_stage1 import TestPackage126Stage1
from .test_package_126_stage2 import Package126Flow


class Split131(TestPackage126Stage1):
    """La cocina del 302 es de otra tipología: una orden de armado por cocina,
    con 4 bisagras en la receta de la primera y 12 en la de la segunda."""

    @staticmethod
    def _rows():
        rows = TestPackage126Stage1._rows()
        rows['TIPOLOGIAS'].append({'code': 'C08', 'name': 'COCINA 08', 'family': 'Cocina',
                                   'product': 'COCINA 08 (test v131)'})
        rows['MODULOS'].append({'typology': 'C08', 'sequence': 1, 'code': 'MB8', 'type': 'Bajo',
                                'name': 'MOD BAJO C08'})
        rows['BOM'] += [{'typology': 'C08', 'module': 'MB8', 'product_code': code, 'qty': qty,
                         'stage': stage} for code, qty, stage in (
                             ('V110-MEL', 3, 'Producción'), ('V110-TOR', 4, 'Armado'),
                             ('V110-BIS', 12, 'Armado'))]
        next(row for row in rows['ARBOL'] if row['apartment'] == 'Dpto 302')['typology'] = 'C08'
        return rows

    def _without_recipe(self, stage='assembly'):
        """El plan no trae material de la etapa: se carga por nivel."""
        stages = self.request._stage_codes(stage)
        self.request._stage_lines(stage).sudo().unlink()
        lines = self.env['construction.resource.plan.line'].search([
            ('plan_id', '=', self.plan_126.id), ('resource_type', '=', 'material'),
            ('stage', 'in', stages)])
        lines.with_context(construction_plan_force=PLAN_FORCE).stage = 'installation'
        # La receta de la orden tampoco los trae.
        moves = self.request._assembly_accessory_moves(self.request._assembly_orders())
        moves._action_cancel()
        moves.unlink()
        self.assertFalse(self.request._stage_has_plan(stage))

    def _by_order(self, product):
        result = {}
        for order in self.request._assembly_orders():
            result[order.construction_space_task_ids.construction_apartment_task_id.name] = sum(
                order.move_raw_ids.filtered(
                    lambda m: m.product_id == product and m.state != 'cancel').mapped(
                        'product_uom_qty'))
        return result

    def _split_line(self, product):
        line = self.request._stage_lines('assembly').filtered(lambda m: m.product_id == product)
        return self.as_manager.get_assembly_split()['lines'].get(line.id)


@tagged('post_install', '-at_install')
class TestPackage131Split(Split131):

    def test_whole_units_and_the_rest_one_by_one(self):
        """Criterio 1: 40 bisagras entre 14 muebles, 3 en 12 y 2 en 2."""
        parts = self.request._split_qty(self.hinge, 40, [1] * 14)
        self.assertEqual(parts, [3] * 12 + [2] * 2)
        self.assertEqual(self.request._split_groups_text(parts), '3 en 12 y 2 en 2')
        self.assertEqual(sum(self.request._split_qty(self.hinge, 2.5, [1, 1])), 2.5)

    def test_meters_with_decimals(self):
        meter = self.env['product.product'].create({
            'name': 'Perfil de aluminio (test v131)', 'type': 'consu',
            'uom_id': self.env.ref('uom.product_uom_meter').id})
        parts = self.request._split_qty(meter, 10, [1] * 3)
        self.assertAlmostEqual(sum(parts), 10, places=6)
        self.assertEqual([round(p, 2) for p in parts], [3.34, 3.33, 3.33])

    def test_level_without_recipe(self):
        self._without_recipe()
        self.as_manager.action_material_add('assembly', self.hinge.id, 5)
        line = self._split_line(self.hinge)
        self.assertEqual(line['text'], 'Se reparte entre los 2 muebles por armar: 3 en 1 y 2 en 1')
        self.assertEqual([r['qty'] for r in line['rows']], ['3', '2'])
        # El encargado no ve montos.
        self.assertNotIn('amount', line)
        self.as_manager.action_request_assembly(None, self._contracts())
        self.assertEqual(self._by_order(self.hinge), {'Dpto 301': 3, 'Dpto 302': 2})
        self.assertEqual(sum(self.request._stage_pickings('assembly').move_ids.filtered(
            lambda m: m.product_id == self.hinge).mapped('product_uom_qty')), 5)
        self.assertIn('Repartido entre 2 muebles', self._split_line(self.hinge)['text'])

    def test_amounts_only_with_the_group(self):
        self._without_recipe()
        self.as_manager.action_material_add('assembly', self.hinge.id, 5)
        self.manager.group_ids |= self.env.ref('al_construction_planner.group_planner_amounts')
        line = self._split_line(self.hinge)
        self.assertEqual([r['amount'] for r in line['rows']], [15.0, 10.0])
        self.assertEqual(line['amount'], 25.0)

    def test_one_furniture_keeps_its_own(self):
        self._without_recipe()
        kitchen = self._space('Dpto 302')
        self.as_manager.action_material_add('assembly', self.hinge.id, 4, kitchen.id)
        self.assertFalse(self._split_line(self.hinge))
        self.as_manager.action_request_assembly(None, self._contracts())
        self.assertEqual(self._by_order(self.hinge), {'Dpto 301': 0, 'Dpto 302': 4})

    def test_cut_only_gets_nothing(self):
        self._without_recipe()
        closet = self._space('Dpto 301', 'Closet')
        with self.assertRaisesRegex(UserError, 'no tiene muebles por armar'):
            self.as_manager.action_material_add('assembly', self.hinge.id, 4, closet.id)
        # El departamento tiene cocina y closet: solo la cocina se arma.
        self.as_manager.action_material_add(
            'assembly', self.hinge.id, 4, closet.construction_apartment_task_id.id)
        self.assertEqual(self._split_line(self.hinge)['text'], 'Va completo a Cocina')
        self.as_manager.action_request_assembly(None, self._contracts())
        self.assertEqual(self._by_order(self.hinge), {'Dpto 301': 4, 'Dpto 302': 0})

    def test_recipe_correction_is_proportional(self):
        """Criterio 6: el aumento se reparte; ninguna orden lo recibe entero."""
        self.assertEqual(self._line(self.hinge, 'assembly').qty, 16)
        self.assertIn('según la receta', self._split_line(self.hinge)['text'])
        self.as_manager.action_material_set(self._line(self.hinge, 'assembly').id, 24)
        self.as_manager.action_request_assembly(None, self._contracts())
        self.assertEqual(self._by_order(self.hinge), {'Dpto 301': 6, 'Dpto 302': 18})
        self.assertEqual(self._by_order(self.screw), {'Dpto 301': 4, 'Dpto 302': 4})

    def test_recipe_reduced_is_never_negative(self):
        self.as_manager.action_material_set(self._line(self.hinge, 'assembly').id, 2)
        self.as_manager.action_request_assembly(None, self._contracts())
        self.assertEqual(self._by_order(self.hinge), {'Dpto 301': 1, 'Dpto 302': 1})

    def test_new_accessory_with_recipe_goes_by_furniture(self):
        slide = self.env['product.product'].create({
            'name': 'Corredera (test v131)', 'type': 'consu', 'is_storable': True})
        self.as_manager.action_material_add('assembly', slide.id, 3)
        self.as_manager.action_request_assembly(None, self._contracts())
        self.assertEqual(self._by_order(slide), {'Dpto 301': 2, 'Dpto 302': 1})

    def test_requested_before_is_not_recalculated(self):
        self.as_manager.action_request_assembly(None, self._contracts())
        moves = self.request._assembly_orders().move_raw_ids.filtered(
            lambda m: m.product_id == self.hinge)
        moves[0].product_uom_qty, moves[1].product_uom_qty = 16, 0
        line = self._split_line(self.hinge)
        self.assertEqual(sorted(r['qty'] for r in line['rows']), ['16'])

    # ------------------------------------------------------------------
    # M131-04
    # ------------------------------------------------------------------
    def test_where_the_cut_material_comes_from(self):
        self.company.construction_block_analysis = True
        self.request.sudo().analysis_state = 'analysis'
        origin = lambda: self.as_manager.get_work_data()['breakdown']['origin']  # noqa: E731
        self.company.write({'construction_use_breakdown': True,
                            'construction_breakdown_required': False})
        self.assertEqual(origin(), 'material del plan')
        self.company.construction_breakdown_required = True
        self.assertEqual(origin(), 'despiece por cargar')
        self.company.construction_breakdown_required = False
        self.as_manager.action_manual_start()
        self.as_manager.action_manual_finish()
        self.assertEqual(origin(), 'registrado a mano')

    def test_without_material_the_breakdown_is_missing(self):
        self.company.write({'construction_use_breakdown': True,
                            'construction_breakdown_required': False})
        self._without_recipe('cut')
        self.assertEqual(self.request._cut_origin(), 'despiece por cargar')
        self.as_manager.action_material_add('cut', self.board.id, 3)
        self.assertEqual(self.request._cut_origin(), 'registrado a mano')

    def test_one_group_by_contract(self):
        spaces = self.request._assembly_spaces()
        self.as_manager.action_request_assembly(None, [
            {'partner_id': self.contract_partner.id, 'space_ids': space.ids} for space in spaces])
        self.assertEqual(len(self.request.contract_ids), 1)
        self.assertEqual(self.request.contract_ids.space_task_ids, spaces)
        # Los que guardaron dos filas de la misma contrata se ven juntos.
        first = self.request.contract_ids
        first.sudo().space_task_ids = spaces[0]
        second = first.sudo().copy({'space_task_ids': [(6, 0, spaces[1].ids)]})
        self.request.invalidate_recordset()
        self.assertEqual(len(self.request.contract_ids), 2)
        data = self.as_manager.get_assembly_screen()
        self.assertEqual(len(data['contracts']), 1)
        hinges = next(a for a in data['accessories'][data['contracts'][0]['id']]
                      if a['id'] == self.hinge.id)
        self.assertEqual(hinges['qty'], '16')
        self.assertTrue(second._sheet_values()['accessories'])


@tagged('post_install', '-at_install')
class TestPackage131Texts(Package126Flow):

    def test_one_order_for_several_furniture(self):
        """Las dos cocinas iguales van en una orden, con la parte de cada una."""
        order = self.request._assembly_orders()
        self.assertEqual(len(order.construction_space_task_ids), 2)
        split = self.request._assembly_split()[self.hinge]
        self.assertEqual([(o, qty) for o, _s, qty in split], [(order, 4), (order, 4)])
        line = self._line(self.hinge, 'assembly')
        self.as_manager.action_material_set(line.id, 11)
        self.assertEqual([r['qty'] for r in self.as_manager.get_assembly_split()['lines'][
            line.id]['rows']], ['6', '5'])
        self._request_assembly()
        self.assertEqual(order.move_raw_ids.filtered(
            lambda m: m.product_id == self.hinge).product_uom_qty, 11)

    def test_cut_only_arrived_waits_for_the_warehouse(self):
        self._cut()
        self._dispatch(site=False)
        self._arrive()
        closet = self._unit('Closet', 'Dpto 301')
        self.assertEqual(closet.state, 'arrived')
        states = self.as_manager.get_work_data()['progress']
        self.assertEqual(states['states'][closet.task_id.id]['label'], 'Por recibir en almacén')
        self.assertIn('1 por recibir en almacén', states['summary'])
        self.assertIn('2 por armar', states['summary'])


@tagged('post_install', '-at_install')
class TestScreens131Split(HttpCase, Split131):
    """M131-03 y M131-04 en el navegador, con el encargado de producción."""
    browser_size = '1280x720'

    def test_tour_split(self):
        self.manager.password = self.manager.login
        self._without_recipe()
        self.start_tour('/odoo', 'al_construction_package131_split', login='m126_planta')
        self.assertEqual(self._by_order(self.hinge), {'Dpto 301': 3, 'Dpto 302': 2})
        self.assertEqual(len(self.request.contract_ids), 1)


# Las pruebas heredadas ya corren en su paquete.
for _class in (TestPackage131Split, TestPackage131Texts, TestScreens131Split):
    for _name in [n for n in dir(_class) if n.startswith('test_') and n not in vars(_class)
                  and callable(getattr(_class, n))]:
        setattr(_class, _name, None)
