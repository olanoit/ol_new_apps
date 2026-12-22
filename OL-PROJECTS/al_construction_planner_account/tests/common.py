# -*- coding: utf-8 -*-
"""Obras de prueba del paquete 9 (datos ficticios, como los [E] del
requerimiento): partidas con contrata, avance validado y orden del contrato
con gastos generales."""
from odoo import Command
from odoo.tests import TransactionCase, new_test_user

PHOTO = (b'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAE'
         b'hQGAhKmMIQAAAABJRU5ErkJggg==')
FEATURE = 'al_construction_planner_account.group_planner_feature_accrual'


class AccrualFixture:
    """Datos comunes a las pruebas de servidor y de pantalla."""

    @classmethod
    def _accrual_setup(cls):
        cls.env['tier.definition'].search(
            [('model', '=', 'construction.resource.plan')]).active = False
        cls.company = cls.env.company
        cls.company.construction_accrual_cutoff_day = 28
        cls.feature = cls.env.ref(FEATURE)
        cls.env.ref('base.group_user').sudo()._apply_group(cls.feature)
        base_profile = cls.env.ref('al_construction_planner.profile_construction')
        cls.profile = base_profile.copy({'name': 'Construcción ZZ (test)', 'code': 'zz_accrual',
                                         'feature_accrual': True})
        # La compañía queda con un perfil sin la función: solo cuentan las
        # obras de prueba (las demás de la base no entran al cierre).
        cls.company.construction_profile_id = base_profile.copy(
            {'name': 'Sin devengado (test)', 'code': 'zz_off', 'feature_accrual': False})

        grp = 'al_construction_planner.group_planner_'
        cls.validator = new_test_user(cls.env, 'zz_validador', name='Validador (test)',
                                      groups=f'{grp}planner')
        cls.accountant = new_test_user(
            cls.env, 'zz_contador', name='Contador (test)',
            groups='base.group_user,account.group_account_invoice')
        cls.coordinator = new_test_user(cls.env, 'zz_coordinador', name='Coordinador (test)',
                                        groups=f'{grp}user')
        cls.planner = new_test_user(cls.env, 'zz_planificador', name='Planificador (test)',
                                    groups=f'{grp}planner')
        Job = cls.env['hr.job']
        cls.job_accountant = Job.create({'name': 'Contador ZZ (test)', 'company_id': cls.company.id})
        cls.job_coordinator = Job.create({'name': 'Coordinador ZZ (test)',
                                          'company_id': cls.company.id})
        for user, job in ((cls.accountant, cls.job_accountant),
                          (cls.coordinator, cls.job_coordinator)):
            cls.env['hr.employee'].create({'name': user.name, 'user_id': user.id,
                                           'job_id': job.id, 'company_id': cls.company.id})
        Scope = cls.env['construction.accrual.scope']
        cls.scope_accountant = Scope.create({
            'job_id': cls.job_accountant.id, 'sites': 'all', 'see_qty': True, 'see_cost': True,
            'see_sale': True, 'see_entries': True, 'approve_closing': True})
        cls.scope_coordinator = Scope.create({
            'job_id': cls.job_coordinator.id, 'sites': 'own', 'see_qty': True,
            'approve_consumption': True})

        cls.unit = cls.env.ref('uom.product_uom_unit')
        cls.customer = cls.env['res.partner'].create({'name': 'Cliente ZZ (test)',
                                                      'is_company': True})
        cls.partida_product = cls.env['product.product'].create({
            'name': 'Partida ZZ (test)', 'type': 'service', 'invoice_policy': 'delivery'})
        if 'service_type' in cls.partida_product._fields:
            cls.partida_product.service_type = 'manual'

    @classmethod
    def _make_site(cls, name, partidas, overhead=0.0, user=None):
        """Obra con una partida por elemento de ``partidas`` = (nombre,
        precio, cantidad presupuestada). Devuelve (obra, {nombre: (tarea,
        actividad, línea de venta)})."""
        project = cls.env['project.project'].create({
            'name': name, 'is_construction_site': True, 'company_id': cls.company.id,
            'construction_profile_id': cls.profile.id,
            # Paquete 23: la obra opera con su coordinador.
            'user_id': (user or cls.env.user).id})
        project._create_analytic_account()
        # Las partidas cuelgan de los niveles de la plantilla del perfil.
        template = cls.profile.level_template_id
        project.construction_level_template_id = template
        levels = template.line_ids.sorted('sequence')
        space_line = levels.filtered(lambda l: l.level == 'space')[:1]
        Task = cls.env['project.task']
        parent = Task
        for level in levels:
            if level == space_line:
                break
            parent = Task.create({'name': level.name, 'project_id': project.id,
                                  'construction_level_line_id': level.id,
                                  'parent_id': parent.id or False})
        lines = [Command.create({'product_id': cls.partida_product.id, 'name': pname,
                                 'product_uom_qty': 1, 'price_unit': price, 'tax_ids': False})
                 for pname, price, _qty in partidas]
        if overhead:
            lines.append(Command.create({'product_id': cls.partida_product.id,
                                         'name': 'Gastos generales y utilidad',
                                         'product_uom_qty': 1, 'price_unit': overhead,
                                         'tax_ids': False}))
        order = cls.env['sale.order'].create({'partner_id': cls.customer.id, 'order_line': lines})
        order.action_confirm()
        project.construction_sale_order_id = order
        plan = cls.env['construction.resource.plan'].create({'project_id': project.id})
        result = {}
        for pname, _price, qty in partidas:
            sale_line = order.order_line.filtered(lambda l, n=pname: l.name == n)
            task = Task.create({
                'name': pname, 'project_id': project.id, 'construction_level': 'space',
                'construction_level_line_id': space_line.id, 'parent_id': parent.id or False,
                'sale_line_id': sale_line.id})
            activity = cls.env['construction.labor.activity'].create({
                'code': 'ZZ-%s-%s' % (project.id, len(result)), 'name': '%s (test)' % pname,
                'stage': 'installation', 'default_price': 1.0, 'uom_id': cls.unit.id})
            cls.env['construction.resource.plan.line'].create({
                'plan_id': plan.id, 'task_id': task.id, 'product_uom_id': cls.unit.id,
                'resource_type': 'contract', 'stage': 'installation',
                'activity_id': activity.id, 'qty_planned': qty, 'price_unit_planned': 1.0})
            result[pname] = (task, activity, sale_line)
        # Estas pruebas miden el devengado, no si la planificación está completa.
        project.company_id.construction_send_parts = ''
        plan.action_request_approval()
        assert plan.state == 'approved', plan.state
        return project, result

    def _report(self, partida, qty, day, validate=True):
        task, activity, _sale_line = partida
        progress = self.env['construction.task.progress'].create({
            'task_id': task.id, 'activity_id': activity.id, 'date': day, 'qty': qty,
            'attachment_ids': [Command.create({'name': 'foto.jpg', 'datas': PHOTO})]})
        if validate:
            progress.with_user(self.validator).action_validate()
        return progress


class AccrualCommon(AccrualFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._accrual_setup()
