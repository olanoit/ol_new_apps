# -*- coding: utf-8 -*-
"""Paquete 26 de CREVAL en la aplicación: quien registra un avance no lo valida
(CR-201), el rótulo de la línea del plan (CR-196) y la elección de la línea
cuando la partida tiene más de una (CR-202). Datos ficticios."""
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, new_test_user, tagged

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE
from odoo.addons.al_construction_planner.models.construction_progress_validation import (
    VALIDATE_ACTIVITY,
)
from odoo.addons.al_construction_planner_subcontract.tests.test_contract_terms_creval import (
    PHOTO, ContractTermsCommon,
)

PLANNER = 'al_construction_planner.'
RULE = 'Un avance lo valida una persona distinta de quien lo registró.'


class Package26Common(ContractTermsCommon):
    """Obra ZZ con residente, coordinador y gerente; la partida 04.01 con dos
    líneas: contrata con orden, 100 m² (40 validados), y personal propio, 20 m²."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        executor = PLANNER + 'group_planner_plan_planner,' + PLANNER + 'group_planner_exec_validator'
        cls.resident, cls.coordinator = (
            new_test_user(env, login, name=name, groups=executor + ',project.group_project_manager')
            for login, name in (('p26_residente', 'ZZ Residente'),
                                ('p26_coordinador', 'ZZ Coordinador')))
        cls.boss = new_test_user(
            env, 'p26_gerente', name='ZZ Gerente',
            groups=executor + ',' + PLANNER + 'group_planner_operations_manager,'
                   'project.group_project_manager')
        cls.foreman = new_test_user(
            env, 'p26_capataz', name='ZZ Capataz', groups='base.group_portal')
        cls.project.write({
            'construction_resident_id': cls.resident.id, 'user_id': cls.coordinator.id,
            'construction_operations_manager_id': cls.boss.id, 'construction_work_form': 'full'})
        cls.profile = env['construction.vertical.profile'].create({
            'name': 'Construcción ZZ (test)', 'code': 'zz_p26',
            'level_template_id': cls.project.construction_level_template_id.id,
            'feature_progress_other_validator': True})
        cls.project.construction_profile_id = cls.profile
        cls.wall = cls.plan.line_ids.filtered(lambda l: l.activity_id == cls.act_wall)
        cls.seal = cls.plan.line_ids.filtered(lambda l: l.activity_id == cls.act_seal)
        cls.wall.with_context(construction_plan_force=PLAN_FORCE).qty_planned = 100.0
        _wizard, cls.order = cls._assign(cls)
        cls.order.button_confirm()
        cls.own_line = env['construction.resource.plan.line'].with_context(
            construction_plan_force=PLAN_FORCE).create({
                'plan_id': cls.plan.id, 'task_id': cls.partida.id, 'resource_type': 'labor',
                'activity_id': cls.act_wall.id, 'stage': 'creval_tab', 'qty_planned': 20.0,
                'price_unit_planned': 30.0, 'product_uom_id': cls.m2.id})
        cls._progress(cls, 40.0).action_validate()

    def _progress(self, qty, user=None, line=None, **vals):
        line = line or self.wall
        Progress = self.env['construction.task.progress']
        return (Progress.with_user(user) if user else Progress).create({
            'task_id': line.task_id.id, 'activity_id': line.activity_id.id,
            'plan_line_id': line.id, 'qty': qty,
            'attachment_ids': [Command.create({'name': 'foto.jpg', 'datas': PHOTO})], **vals})

    def _photo(self):
        return self.env['ir.attachment'].with_user(self.coordinator).create(
            {'name': 'foto.jpg', 'datas': PHOTO, 'res_model': 'construction.task.progress'})

    def _activities(self, site=None):
        return (site or self.project).sudo().activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref(VALIDATE_ACTIVITY))


@tagged('post_install', '-at_install')
class TestCrevalPackage26(Package26Common):

    # CR-201 -----------------------------------------------------------
    def test_rule_in_the_app(self):
        """Uno y en lote, validar y rechazar; otra persona sí; sin la función,
        como antes."""
        first = self._progress(10.0, self.resident)
        second = self._progress(5.0, self.resident)
        other = self._progress(1.0, self.coordinator)
        for call in (lambda: first.action_validate(), lambda: (first | other).action_validate(),
                     lambda: first._action_reject('No'), lambda: first.action_open_reject_wizard(),
                     lambda: first.write({'state': 'validated'})):
            with self.assertRaisesRegex(UserError, RULE):
                call()
        self.assertEqual((first | second | other).mapped('state'), ['draft'] * 3)
        (first | second).with_user(self.coordinator).action_validate()
        self.assertEqual(set((first | second).mapped('state')), {'validated'})
        self.assertEqual((first | second).construction_purchase_order_id, self.order)
        self.assertEqual(set((first | second).mapped('valuation_state')), {'to_value'})
        # Con sudo cuenta la persona de la sesión; no se salta cambiando quién reporta.
        third = self._progress(2.0, self.resident)
        with self.assertRaisesRegex(UserError, RULE):
            third.sudo().action_validate()
        third.reported_by_id = self.boss
        with self.assertRaisesRegex(UserError, RULE):
            third.action_validate()
        with self.assertRaisesRegex(UserError, RULE):
            self._progress(1.0, self.resident, state='validated')
        self.profile.feature_progress_other_validator = False
        third.action_validate()
        self.assertEqual(third.state, 'validated')
        self.assertFalse(self._activities())

    def test_rejected_goes_back_to_reported(self):
        """Quien registró corrige lo que le rechazaron: volver a reportado no
        valida nada."""
        progress = self._progress(10.0, self.resident)
        progress.with_user(self.coordinator)._action_reject('Falta medir')
        progress.action_reset()
        self.assertEqual(progress.state, 'draft')
        self.assertEqual(self._activities().summary, 'Validar avances: 1 por validar')

    def test_single_activity(self):
        first = self._progress(10.0, self.resident)
        activity = self._activities()
        self.assertEqual((activity.user_id, activity.summary),
                         (self.coordinator, 'Validar avances: 1 por validar'))
        self.assertIn('1 avance registrado por ZZ Residente espera su validación.', activity.note)
        second = self._progress(5.0, self.resident)
        self.assertEqual(self._activities(), activity)
        self.assertEqual(activity.summary, 'Validar avances: 2 por validar')
        self.assertIn('2 avances registrados por ZZ Residente esperan su validación.', activity.note)
        action = self.env.ref(PLANNER + 'action_construction_progress_to_validate_site')
        self.assertIn('/odoo/%s/action-%s' % (self.project.id, action.xml_id), activity.note)
        self.assertIn('Ver avances por validar', activity.note)
        # El avance del capataz no tiene a quién se le impida: no cuenta.
        self._progress(1.0, line=self.own_line, reported_by_id=self.foreman.id)
        self.assertEqual(activity.summary, 'Validar avances: 2 por validar')
        # El que registra el coordinador va al gerente, en su propia actividad.
        own = self._progress(1.0, self.coordinator)
        boss_activity = self._activities() - activity
        self.assertEqual((boss_activity.user_id, boss_activity.summary),
                         (self.boss, 'Validar avances: 1 por validar'))
        own.with_user(self.boss).action_validate()
        self.assertEqual(self._activities(), activity)
        first.with_user(self.coordinator)._action_reject('No')
        self.assertEqual(activity.summary, 'Validar avances: 1 por validar')
        second.with_user(self.coordinator).action_validate()
        self.assertFalse(self._activities())

    def test_activity_follows_the_work_form(self):
        self._progress(10.0, self.resident)
        self.assertEqual(self._activities().user_id, self.coordinator)
        self.project.write({'construction_work_form': 'no_coordinator'})
        self.assertEqual(self._activities().user_id, self.boss)
        self.assertEqual(self.project._construction_progress_validator(self.resident),
                         (self.boss, 'el gerente de operaciones'))
        self.project.write({'construction_work_form': 'coordinator_executes',
                            'user_id': self.coordinator.id})
        self.assertEqual(self._activities().user_id, self.boss)

    def test_profiles(self):
        ref = self.env.ref
        self.assertTrue(ref(PLANNER + 'profile_construction').feature_progress_other_validator)
        self.assertTrue(
            ref(PLANNER + 'profile_construction_prof4').feature_progress_other_validator)
        self.assertFalse(ref(PLANNER + 'profile_furniture').feature_progress_other_validator)
        # Una obra de mobiliario valida como siempre.
        self.project.construction_profile_id = ref(PLANNER + 'profile_furniture')
        progress = self._progress(1.0, self.resident)
        progress.action_validate()
        self.assertEqual(progress.state, 'validated')
        self.assertFalse(self._activities())
        for name in ('action_construction_progress_to_validate',
                     'action_construction_progress_to_validate_site'):
            self.assertIn('Los avances reportados esperan aquí su validación.',
                          ref(PLANNER + name).help)

    # CR-196 -----------------------------------------------------------
    def test_executor_label(self):
        self.assertEqual(self.wall._construction_executor_label(),
                         '%s · orden %s' % (self.contractor.name, self.order.name))
        self.assertEqual(self.own_line._construction_executor_label(), 'Personal propio')
        # La misma orden que fijó la validación.
        self.assertEqual(self.wall.progress_ids.construction_purchase_order_id, self.order)
        self.order.button_cancel()
        self.assertEqual(self.wall._construction_executor_label(self.contractor),
                         '%s · sin orden' % self.contractor.name)

    # CR-202 -----------------------------------------------------------
    def test_line_choice(self):
        Progress = self.env['construction.task.progress'].with_user(self.coordinator)
        vals = {'task_id': self.partida.id, 'activity_id': self.act_wall.id, 'qty': 1.0,
                'attachment_ids': [Command.create({'name': 'foto.jpg', 'datas': PHOTO})]}
        with self.assertRaisesRegex(UserError, 'más de una línea del plan: indique cuál'):
            Progress.create(vals)
        with Form(Progress) as form:
            form.task_id = self.partida
            form.activity_id = self.act_wall
            self.assertTrue(form.needs_plan_line_choice)
            self.assertFalse(form.plan_line_id)
            self.assertEqual(set(form.available_plan_line_ids.ids),
                             {self.wall.id, self.own_line.id})
            form.qty = 2.0
            form.plan_line_id = self.wall
            self.assertEqual(form.partner_id, self.contractor)
            form.plan_line_id = self.own_line
            self.assertFalse(form.partner_id)
            form.attachment_ids.add(self._photo())
        progress = self.own_line.progress_ids
        self.assertEqual((len(progress), progress.qty), (1, 2.0))
        self.assertFalse(progress.partner_id)
        progress.plan_line_id = self.wall
        self.assertEqual(progress.partner_id, self.contractor)
        with Form(Progress) as form:
            form.task_id = self.extra_task
            form.activity_id = self.act_seal
            self.assertFalse(form.needs_plan_line_choice)
            self.assertEqual(form.plan_line_id, self.seal)
            form.qty = 1.0
            form.attachment_ids.add(self._photo())
        # De una partida de una línea a una de dos: también se indica.
        with self.assertRaisesRegex(UserError, 'indique cuál'):
            self.seal.progress_ids.write({'task_id': self.partida.id,
                                          'activity_id': self.act_wall.id})

    def test_line_names(self):
        lines = (self.wall | self.own_line).with_context(construction_progress_executor=True)
        self.assertEqual(lines.mapped('display_name'), [
            '%s · orden %s · saldo 60 %s' % (self.contractor.name, self.order.name, self.m2.name),
            'Personal propio · saldo 20 %s' % self.m2.name])
        self.assertNotIn('saldo', self.wall.display_name)
        found = self.env['construction.resource.plan.line'].with_context(
            construction_progress_executor=True).name_search(
            self.contractor.name, [('id', 'in', lines.ids)])
        self.assertEqual([row[0] for row in found], self.wall.ids)

    def test_cr202_the_form_offers_the_activities(self):
        """El formulario nuevo ya tiene compañía: sin ella, la lista de
        actividades salía vacía."""
        progress = self.env['construction.task.progress'].new({})
        self.assertEqual(progress.company_id, self.env.company)
        progress.task_id = self.partida
        self.assertEqual(progress.company_id, self.project.company_id)
