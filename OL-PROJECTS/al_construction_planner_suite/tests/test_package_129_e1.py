# -*- coding: utf-8 -*-
"""Paquete 1.29, entrega 1, M129-03: las pantallas del requerimiento de
fabricación abren con usuarios limitados a un almacén. Los dos grupos de
límite son configuración de la base: la prueba los crea con las reglas de
dev1 («Solo almacén BRE/PPD – …»). Las acciones siguen limitadas al almacén
del usuario. Datos ficticios."""
from odoo import Command
from odoo.exceptions import AccessError

from odoo.tests import HttpCase, tagged

from odoo.addons.al_construction_planner_subcontract.tests.test_package129_purchase_access \
    import TestPackage129PurchaseAccess

from .test_package_126_stage2 import Package126Flow

RULES = (
    ('stock.warehouse', "[('id', '=', {wh})]"),
    ('stock.picking.type', "[('warehouse_id', '=', {wh})]"),
    ('stock.picking', "['|', ('picking_type_id.warehouse_id', '=', {wh}), "
                      "('location_id.warehouse_id', '=', {wh})]"),
    ('stock.move', "['|', ('location_id.warehouse_id', '=', {wh}), "
                   "('location_dest_id.warehouse_id', '=', {wh})]"),
    ('stock.move.line', "['|', ('location_id.warehouse_id', '=', {wh}), "
                        "('location_dest_id.warehouse_id', '=', {wh})]"),
    ('stock.quant', "[('location_id.warehouse_id', '=', {wh})]"),
    ('stock.location', "['|', ('warehouse_id', '=', False), ('warehouse_id', '=', {wh})]"),
)


@tagged('post_install', '-at_install')
class TestPackage129Delivery1(Package126Flow):

    @classmethod
    def _limit_group(cls, warehouse, name):
        group = cls.env['res.groups'].create({'name': name})
        cls.env['ir.rule'].create([{
            'name': '%s – %s' % (name, model), 'model_id': cls.env['ir.model']._get(model).id,
            'domain_force': domain.format(wh=warehouse.id), 'groups': [Command.link(group.id)],
        } for model, domain in RULES])
        return group

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.only_cut = cls._limit_group(cls.wh_cut, 'Almacén – solo corte (test 1.29)')
        cls.only_asm = cls._limit_group(cls.wh_asm, 'Almacén – solo armado (test 1.29)')
        (cls.keeper | cls.pieces_keeper).group_ids = [Command.link(cls.only_cut.id)]
        cls.keeper_asm.group_ids = [Command.link(cls.only_asm.id)]

    def _limit(self, user, group):
        user.group_ids = [Command.link(group.id)]
        self.env.invalidate_all()

    def _open_screens(self, user):
        as_user = self.request.with_user(user)
        data = as_user.get_work_data()
        self.assertTrue(data)
        as_user.get_screen_list('pieces')
        return as_user

    # ------------------------------------------------------------------
    # Almacenero del corte
    # ------------------------------------------------------------------
    def test_cut_keeper_opens_his_screens(self):
        self.as_manager.action_request_cut()
        as_keeper = self._open_screens(self.keeper)
        delivery = self._delivery().with_user(self.keeper)
        data = delivery.get_prepare_data()
        self.assertTrue(data['rows'])
        for row in data['rows']:
            delivery.action_prepare_move(row['id'], True)
        delivery.action_deliver_to_cut()
        self.as_manager.action_cut_start()
        self.as_manager.action_cut_finish()
        as_pieces = self._open_screens(self.pieces_keeper)
        screen = as_pieces.get_pieces_screen()
        self.assertTrue(screen)
        self._dispatch(site=False)
        self.assertTrue(set(self.request.unit_ids.mapped('state')) <= {'dispatched', 'site'})
        as_keeper.get_work_data()
        # Las acciones del otro almacén siguen negadas.
        self._request_assembly_without_validating()
        assembly_picking = self.request._stage_pickings('assembly')
        self.assertTrue(assembly_picking)
        with self.assertRaises(AccessError):
            assembly_picking.with_user(self.keeper).button_validate()

    def _request_assembly_without_validating(self):
        self.as_manager.action_request_assembly(None, self._contracts())

    # ------------------------------------------------------------------
    # Almacenero del armado
    # ------------------------------------------------------------------
    def test_assembly_keeper_opens_his_screens(self):
        self.as_manager.action_request_cut()
        cut_delivery = self._delivery()
        with self.assertRaises(AccessError):
            cut_delivery.with_user(self.keeper_asm).button_validate()
        self._open_screens(self.keeper_asm)
        delivery = cut_delivery.with_user(self.keeper)
        for row in delivery.get_prepare_data()['rows']:
            delivery.action_prepare_move(row['id'], True)
        delivery.action_deliver_to_cut()
        self.as_manager.action_cut_start()
        self.as_manager.action_cut_finish()
        self._dispatch(site=False)
        as_keeper = self._open_screens(self.keeper_asm)
        screen = as_keeper.get_arrival_screen()
        self.assertEqual(len(screen['guides']), 1)
        self._arrive()
        # El de solo corte espera la conformidad (paquete 1.34).
        self.assertEqual(set(self.request.unit_ids.mapped('state')), {'arrived', 'packed'})

    # ------------------------------------------------------------------
    # Encargado de producción con el límite de su almacén
    # ------------------------------------------------------------------
    def test_plant_manager_limited_to_cut(self):
        self._limit(self.manager, self.only_cut)
        self._open_screens(self.manager)
        self.as_manager.get_cut_dialog_data()
        self.as_manager.action_request_cut()
        self.assertTrue(self.request.global_cut_id)
        self.as_manager.get_cut_data()

    def test_plant_manager_limited_to_assembly(self):
        self._limit(self.manager, self.only_asm)
        self._open_screens(self.manager)
        self.as_manager.get_cut_dialog_data()
        self.as_manager.action_request_cut()
        self.assertTrue(self.request.global_cut_id)
        self.as_manager.get_assembly_dialog_data()

    def test_every_screen_opens_with_each_limit(self):
        """Las cinco pantallas, con el pedido ya despachado, para los dos
        almaceneros y para un encargado de producción con cada límite."""
        manager_asm = self.manager.copy({'login': 'm129_planta_b', 'name': 'Planta B (test)'})
        self.manager.group_ids = [Command.link(self.only_cut.id)]
        manager_asm.group_ids = [Command.link(self.only_asm.id)]
        self.env.invalidate_all()
        self.as_manager.action_request_cut()
        cut_delivery = self._delivery()
        for user in (self.keeper, self.manager):
            data = cut_delivery.with_user(user).get_prepare_data()
            self.assertIn('va a Corte', data['context'])
        delivery = cut_delivery.with_user(self.keeper)
        for row in delivery.get_prepare_data()['rows']:
            delivery.action_prepare_move(row['id'], True)
        delivery.action_deliver_to_cut()
        self.as_manager.action_cut_start()
        self.as_manager.action_cut_finish()
        self._dispatch(site=False)
        for user in (self.keeper, self.pieces_keeper, self.keeper_asm, self.manager, manager_asm):
            as_user = self._open_screens(user)
            header = as_user.get_work_data()
            self.assertTrue(as_user.get_pieces_screen())
            self.assertTrue(as_user.get_arrival_screen())
            as_user.get_screen_list('arrival')
            self.assertTrue(header, user.login)


@tagged('post_install', '-at_install')
class TestScreens129Delivery1(HttpCase, TestPackage129Delivery1):
    """M129-03: la vista de trabajo, clic a clic, con «solo corte»."""
    browser_size = '1280x800'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.keeper.password = cls.keeper.login

    def test_tour_limited_keeper_work_view(self):
        self.as_manager.action_request_cut()
        self.start_tour('/odoo', 'al_construction_package129_limited_work', login=self.keeper.login)


@tagged('post_install', '-at_install')
class TestPackage129PurchaseAccessApprovals(TestPackage129PurchaseAccess):
    """M129-05 con el otro motor de aprobación de la suite (Aprobaciones)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.construction_approval_engine = 'approvals'

    def test_engine_approvals_purchase_flow(self):
        self.assertEqual(self.env.company.construction_approval_engine, 'approvals')
        self.test_purchase_user_opens_edits_and_confirms()

    def test_engine_approvals_counters(self):
        self.test_counters_are_zero_without_terms()

    def test_engine_approvals_approver(self):
        self.test_purchase_approver_approves()

    def test_engine_approvals_executor(self):
        self.test_executor_still_sees_deductions()
