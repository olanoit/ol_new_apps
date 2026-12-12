# -*- coding: utf-8 -*-
"""Paquete 1.32, entrega 3 (M132-05 y M132-06): valorización de contrata, meta
de valorización y metrado por la tabla de rutas, con los dos motores y usuarios
sin administrador."""
from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import HttpCase, new_test_user, tagged

from .common import PlannerCommon
from .test_approvals_v19 import ApprovalRoutesMixin
from .test_contracts import TestContracts


def _refuse(request, user, reason):
    request.env['construction.approval.refuse.wizard'].with_user(user).create({
        'approval_ids': [Command.set(request.ids)], 'reason': reason}).action_refuse()


@tagged('post_install', '-at_install')
class TestPackage132Settlement(ApprovalRoutesMixin, TestContracts):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.plan.company_id
        cls._setup_routes()
        cls.plan.exceed_tolerance = 100.0

    def _settle(self, report, day, qty):
        self._report('Dpto 501', 'INB', qty, report).with_user(self.planner).action_validate()
        settlement = self.env['construction.contract.settlement']._prepare_settlements(
            day, self.project)
        settlement.with_user(self.planner).action_submit()
        return settlement

    def _first(self):
        self._assign_installation()
        self._confirm_order()
        return self._settle(date(2026, 11, 3), date(2026, 11, 5),
                            self._line('Dpto 501', 'INB').qty_planned)

    def _repeated(self):
        first = self._first()
        first.with_user(self.planner).action_validate()
        self.assertEqual(first.state, 'approved', 'Sin rutas, se aprueba al validar')
        return self._settle(date(2026, 11, 10), date(2026, 11, 12), 1.0)

    def test_one_step(self):
        """Criterio 1: validada, crea su solicitud; aprobada, sigue como siempre."""
        self._route('Valorización: jefatura', 'contract_settlement', basis='amount',
                    users=self.head)
        settlement = self._first()
        settlement.with_user(self.planner).action_validate()
        self.assertEqual(settlement.state, 'validated')
        self.assertFalse(settlement.review_ids)
        request = settlement.construction_approval_id
        self.assertEqual(request.category_id.name, 'Aprobación de contrata')
        self.assertNotEqual(request.category_id,
                            self.env['approval.category']._construction_category(self.company))
        self.assertAlmostEqual(request.construction_amount, settlement.amount_gross)
        self.assertEqual(settlement.construction_approval_step_label, 'Tramo 1 de 1')
        boxes = settlement._construction_review_boxes()
        self.assertEqual([box['name'] for box in boxes], [''])
        with self.assertRaises(UserError):
            settlement.with_user(self.planner).action_construction_approve()
        settlement.with_user(self.head).action_construction_approve()
        self.assertEqual(settlement.state, 'approved')
        self.assertTrue(settlement.invoice_id)
        self.assertFalse(settlement.head_authorized_by)
        boxes = settlement._construction_review_boxes()
        self.assertEqual([box['name'] for box in boxes], [self.head.name])
        self.assertTrue(boxes[0]['date'])

    def test_repeat_step(self):
        """Criterio 2: el pago repetido agrega su tramo, sin «Autorizar»."""
        second = self._repeated()
        self.assertFalse(second.needs_head_authorization)
        self.assertIn('no hay un tramo', second.construction_repeat_notice)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            second.with_user(self.planner).action_validate()
        self._route('Valorización: jefatura', 'contract_settlement', basis='amount',
                    users=self.head)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            second.with_user(self.planner).action_validate()
        self._route('Pago repetido: gerencia', 'contract_settlement', 'repeat', basis='amount',
                    users=self.boss)
        second.invalidate_recordset()
        self.assertIn('Pago repetido: gerencia', second.construction_repeat_notice)
        second.with_user(self.planner).action_validate()
        self.assertEqual(second.construction_approval_step_label, 'Tramo 1 de 2')
        second.with_user(self.head).action_construction_approve()
        self.assertFalse(second.head_authorized_by)
        second.with_user(self.boss).action_construction_approve()
        self.assertEqual(second.state, 'approved')
        self.assertEqual(second.head_authorized_by, self.boss)
        self.assertTrue(second.head_authorized_on)
        log = self.env['construction.exceed.log'].search([
            ('res_id', '=', second.id), ('kind', '=', 'repeat_payment')])
        self.assertEqual(len(log), 1)
        self.assertAlmostEqual(log.qty, 1.0)

    def test_refuse_and_cancel(self):
        """Criterio 3: rechazada vuelve a «Presentada» con el motivo."""
        self._route('Valorización: jefatura', 'contract_settlement', basis='amount',
                    users=self.head)
        settlement = self._first()
        settlement.with_user(self.planner).action_validate()
        _refuse(settlement.construction_approval_id, self.head, 'Falta una foto')
        self.assertEqual(settlement.state, 'submitted')
        self.assertIn('Falta una foto', ' '.join(settlement.message_ids.mapped('body')))
        settlement.with_user(self.planner).action_validate()
        request = settlement.construction_approval_id
        settlement.with_user(self.planner).action_cancel()
        self.assertEqual(settlement.state, 'cancel')
        self.assertEqual(request.request_status, 'cancel')

    def test_tier_engine(self):
        """Criterio 4: con la validación por niveles, la regla y «Autorizar»."""
        self._route('Valorización: jefatura', 'contract_settlement', basis='amount',
                    users=self.head)
        self.company.construction_approval_engine = 'tier'
        settlement = self._first()
        settlement.with_user(self.planner).action_validate()
        self.assertEqual(settlement.state, 'validated')
        self.assertTrue(settlement.review_ids)
        self.assertFalse(settlement.construction_approval_count)
        settlement.with_user(self.manager).validate_tier()
        self.assertEqual(settlement.state, 'approved')
        second = self._settle(date(2026, 11, 10), date(2026, 11, 12), 1.0)
        self.assertTrue(second.needs_head_authorization)
        self.assertFalse(second.construction_repeat_notice)
        with self.assertRaises(UserError):
            second.with_user(self.planner).action_validate()
        second.with_user(self.manager).action_head_authorize()
        self.assertEqual(second.head_authorized_by, self.manager)


# Solo las pruebas de este paquete: las de la base son de la validación por
# niveles.
for _name in dir(TestContracts):
    if _name.startswith('test_') and callable(getattr(TestContracts, _name)):
        setattr(TestPackage132Settlement, _name, None)
del TestContracts


class Package132Common(ApprovalRoutesMixin, PlannerCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_routes()
        cls.supervisor = new_test_user(
            cls.env, 'm132_supervisor', groups='al_construction_planner.group_planner_user',
            name='Supervisor de obra (test)', password='m132_supervisor')
        cls.head.password = 'jefatura_test'
        # Las metas son de obras con compañía.
        cls.project.company_id = cls.company

    def _measure(self, **measured):
        measurement = self.env['construction.measurement'].with_user(self.supervisor).create(
            {'task_id': self.space_501.id})
        for line in measurement.line_ids:
            # 4.00 planificado en cada medida, como los datos del requerimiento.
            line.sudo().qty_planned = 4.0
            line.qty_measured = measured.get(line.driver, 4.0)
        return measurement

    def _target(self, amount):
        return self.env['construction.valuation.target'].with_user(self.head).create({
            'project_id': self.project.id, 'month': date(2026, 11, 1),
            'amount_proposed': amount})


@tagged('post_install', '-at_install')
class TestPackage132MeasurementTarget(Package132Common):

    def setUp(self):
        super().setUp()
        self._generate_and_approve()

    def test_measurement(self):
        """Criterios 2 y 3: 15 % y 5 %, con un tramo desde 10 %."""
        self._route('Metrado: jefatura', 'measurement', threshold=10.0, users=self.head)
        measurement = self._measure(ml_low=4.60, ml_high=4.20)
        lines = {line.driver: line for line in measurement.line_ids}
        self.assertAlmostEqual(lines['ml_low'].excess_pct, 15.0)
        self.assertAlmostEqual(lines['ml_high'].excess_pct, 5.0)
        self.assertTrue(lines['ml_low'].construction_over_route)
        self.assertFalse(lines['ml_high'].construction_over_route)
        measurement.with_user(self.supervisor).action_submit()
        self.assertEqual(measurement.state, 'submitted')
        self.assertFalse(measurement.review_ids)
        request = measurement.construction_approval_id
        self.assertAlmostEqual(request.construction_excess_pct, 15.0)
        self.assertEqual(request.category_id.name, 'Aprobación de obra')
        with self.assertRaises(UserError):
            measurement.with_user(self.supervisor).write({'state': 'approved'})
        with self.assertRaises(UserError):
            measurement.with_user(self.supervisor).write(
                {'construction_approval_engine': 'tier'})
        _refuse(request, self.head, 'Medir otra vez')
        self.assertEqual(measurement.state, 'draft')
        lines['ml_low'].with_user(self.supervisor).qty_measured = 4.6
        measurement.with_user(self.supervisor).action_submit()
        measurement.construction_approval_id.with_user(self.head).action_approve()
        self.assertEqual(measurement.state, 'approved')

    def test_measurement_under_the_first_step(self):
        self._route('Metrado: jefatura', 'measurement', threshold=10.0, users=self.head)
        measurement = self._measure(ml_high=4.20)
        with self.assertRaises(UserError):
            measurement.with_user(self.supervisor).write({'state': 'approved'})
        measurement.with_user(self.supervisor).action_submit()
        self.assertEqual(measurement.state, 'approved')
        self.assertFalse(measurement.construction_approval_count)

    def test_measurement_back_to_draft(self):
        self._route('Metrado: jefatura', 'measurement', users=self.head)
        measurement = self._measure(ml_low=4.60)
        measurement.with_user(self.supervisor).action_submit()
        request = measurement.construction_approval_id
        measurement.with_user(self.supervisor).action_draft()
        self.assertEqual(request.request_status, 'cancel')
        self.assertEqual(measurement.state, 'draft')

    def test_target(self):
        """Criterio 1: la meta propuesta crea su solicitud; aprobada, cambia el
        monto; rechazada, sigue la anterior."""
        target = self._target(120000.0)
        target.action_propose()
        self.assertEqual(target.state, 'approved', 'Sin rutas se aprueba al proponerla')
        self._route('Meta: gerencia', 'valuation_target', basis='amount', users=self.boss)
        target.amount_proposed = 165000.0
        target.action_propose()
        self.assertEqual(target.state, 'proposed')
        self.assertEqual(target.amount_approved, 120000.0)
        self.assertFalse(target.review_ids)
        with self.assertRaises(UserError):
            target.action_approve()
        with self.assertRaises(UserError):
            target.amount_proposed = 999999.0
        with self.assertRaises(UserError):
            target.write({'state': 'approved'})
        target.with_user(self.boss).action_approve()
        self.assertEqual(target.state, 'approved')
        self.assertEqual(target.amount_approved, 165000.0)
        self.assertEqual(target.approved_by_id, self.boss)
        self.assertIn('Meta aprobada:', ' '.join(target.message_ids.mapped('body')))
        target.amount_proposed = 90000.0
        target.action_propose()
        _refuse(target.construction_approval_id, self.boss, 'Muy baja')
        self.assertEqual(target.state, 'draft')
        self.assertEqual(target.amount_approved, 165000.0)

    def test_tier_engine(self):
        """Criterio 4: con la validación por niveles, como siempre."""
        self._route('Meta: gerencia', 'valuation_target', basis='amount', users=self.boss)
        self._route('Metrado: jefatura', 'measurement', users=self.head)
        self.company.construction_approval_engine = 'tier'
        target = self._target(1000.0)
        target.action_propose()
        self.assertEqual(target.state, 'proposed')
        self.assertTrue(target.review_ids)
        target.with_user(self.boss).validate_tier()
        self.assertEqual(target.state, 'approved')
        measurement = self._measure(ml_low=4.60)
        measurement.with_user(self.supervisor).action_submit()
        self.assertTrue(measurement.review_ids)
        measurement.with_user(self.head).validate_tier()
        self.assertEqual(measurement.state, 'approved')
        self.assertFalse(measurement.construction_approval_count)


@tagged('post_install', '-at_install')
class TestPackage132E3Screens(Package132Common, HttpCase):

    def test_measurement_and_target(self):
        """Criterio 5: cada clic de las maquetas, sin error."""
        self._generate_and_approve()
        self._route('Metrado: jefatura', 'measurement', threshold=10.0, users=self.head)
        self._route('Meta: jefatura', 'valuation_target', basis='amount', users=self.head)
        measurement = self._measure(ml_low=4.60, ml_high=4.20)
        measurement.with_user(self.supervisor).action_submit()
        target = self._target(165000.0).with_user(self.boss)
        target.action_propose()
        self.start_tour(
            '/odoo/action-al_construction_planner.action_construction_measurement/%s'
            % measurement.id, 'al_planner_132_measurement', login='jefatura_test')
        self.assertEqual(measurement.state, 'approved')
        self.start_tour(
            '/odoo/action-al_construction_planner_sale.action_construction_valuation_target/%s'
            % target.id, 'al_planner_132_target', login='jefatura_test')
        self.assertEqual(target.state, 'draft')
