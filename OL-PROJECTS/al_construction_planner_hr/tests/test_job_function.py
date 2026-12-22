# -*- coding: utf-8 -*-
"""CR-182, punto 20: la función se propone desde el puesto. Datos ficticios."""
from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestJobFunction(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        ref = lambda role: env['construction.site.function'].search([('role', '=', role)])  # noqa: E731
        cls.resident, cls.manager = ref('resident'), ref('operations_manager')
        cls.job, cls.boss_job = env['hr.job'].create([
            {'name': 'Residente (test)', 'company_id': env.company.id},
            {'name': 'Gerente (test)', 'company_id': env.company.id}])
        env['construction.job.function'].create([
            {'job_id': cls.job.id, 'function_ids': [Command.set(cls.resident.ids)]},
            {'job_id': cls.boss_job.id, 'function_ids': [Command.set(cls.manager.ids)]}])
        cls.boss, cls.user = (
            new_test_user(env, login, name=login, groups='base.group_user')
            for login in ('p23_hr_boss', 'p23_hr_user'))
        cls.officer = new_test_user(env, 'p23_hr_officer', groups='hr.group_hr_user')
        cls.boss_employee = env['hr.employee'].create(
            {'name': 'Jefe (test)', 'user_id': cls.boss.id, 'job_id': cls.boss_job.id})

    def test_proposed_from_the_employee(self):
        employee = self.env['hr.employee'].with_user(self.officer).create({
            'name': 'Persona (test)', 'user_id': self.user.id, 'job_id': self.job.id,
            'parent_id': self.boss_employee.id})
        self.assertEqual(self.user.construction_function_ids, self.resident)
        self.assertEqual(self.user.construction_boss_id, self.boss)
        # Lo escrito no cambia con la ficha.
        self.user.construction_boss_id = self.officer
        employee.job_id = self.boss_job
        self.assertEqual(self.user.construction_function_ids, self.resident)
        self.assertEqual(self.user.construction_boss_id, self.officer)

    def test_a_job_does_not_give_the_group(self):
        """La gerencia trae un grupo: no la da la ficha, sí quien configura."""
        self.assertFalse(self.boss.construction_function_ids)
        self.env['res.users']._construction_propose_positions(self.env.company)
        self.assertEqual(self.boss.construction_function_ids, self.manager)
        self.assertTrue(self.boss.has_group(
            'al_construction_planner.group_planner_operations_manager'))
