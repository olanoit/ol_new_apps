# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-182: responsables de la obra. Datos ficticios."""
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged

from .test_creval_package_14_purchase import MR, CrevalPurchaseCommon

PLANNER = 'al_construction_planner.'
RESIDENT = ('construction_resident_id', 'user_id', 'construction_operations_manager_id')


class Package23Common(CrevalPurchaseCommon):
    """Dos obras ZZ, cada una con residente, coordinador y gerente propios."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        planner = PLANNER + 'group_planner_plan_planner,' + MR + 'group_construction_requester'
        users = {}
        for site in 'ab':
            users['resident_' + site] = new_test_user(
                env, 'p23_r_' + site, name='Residente %s (test)' % site.upper(),
                groups=planner + ',' + PLANNER + 'group_planner_own_sites')
            users['coordinator_' + site] = new_test_user(
                env, 'p23_c_' + site, name='Coordinador %s (test)' % site.upper(),
                groups=planner + ',project.group_project_manager')
            users['boss_' + site] = new_test_user(
                env, 'p23_g_' + site, name='Gerente %s (test)' % site.upper(),
                groups=PLANNER + 'group_planner_operations_manager,'
                       'project.group_project_manager')
        for name, user in users.items():
            setattr(cls, name, user)
        cls.site_a, cls.site_b = env['project.project'].create([{
            'name': 'ZZ-%s Obra (test)' % site.upper(), 'is_construction_site': True,
            'construction_code': 'ZZ-%s' % site.upper(),
            'construction_resident_id': users['resident_' + site].id,
            'user_id': users['coordinator_' + site].id,
            'construction_operations_manager_id': users['boss_' + site].id,
        } for site in 'ab'])
        cls.company.construction_default_operations_manager_id = cls.boss_a

    def _request_for(self, site, user, **vals):
        return self.env['construction.material.request'].with_user(user).create({
            'project_id': site.id, 'date_required': self.today, **vals,
            'line_ids': [Command.create({
                'product_id': self.board.id, 'product_qty': 3,
                'product_uom_id': self.board.uom_id.id})]})


@tagged('post_install', '-at_install')
class TestCrevalPackage23Responsibles(Package23Common):

    def _activities(self, site):
        return site.activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref(
                PLANNER + 'mail_activity_construction_assign'))

    def test_site_born_from_the_sale(self):
        """Criterios 1 y 2."""
        seller = new_test_user(self.env, 'p23_v', name='Vendedor (test)',
                               groups='sales_team.group_sale_salesman_all_leads')
        service = self.env['product.product'].create({
            'name': 'Obra nueva (test)', 'type': 'service', 'service_tracking': 'project_only',
            'construction_creates_site': True})
        order = self.env['sale.order'].with_user(seller).create({
            'partner_id': self.vendor.id, 'client_order_ref': 'ZZ-V',
            'construction_site_name': 'Oficina',
            'order_line': [Command.create({'product_id': service.id})]})
        self.assertEqual(order.construction_budget_analyst_id, seller)
        order.action_confirm()
        site = self.env['project.project'].search(
            [('construction_sale_order_id', '=', order.id)])
        self.assertEqual([site[name] for name in RESIDENT],
                         [self.env['res.users'], self.env['res.users'], self.boss_a])
        self.assertEqual(site.construction_missing_responsibles, 'coordinador y residente')
        activity = self._activities(site)
        self.assertEqual(activity.user_id, self.boss_a)
        self.assertIn('Asignar responsables', activity.summary)
        self.assertFalse(self.env['mail.mail'].search([
            ('model', '=', 'project.project'), ('res_id', '=', site.id)]))
        # Sin plan, la gerencia elige al coordinador y él, al residente.
        site.with_user(self.boss_a).user_id = self.coordinator_a
        site.with_user(self.coordinator_a).construction_resident_id = self.resident_a
        self.assertFalse(site.construction_missing_responsibles)
        self.assertFalse(self._activities(site))

    def test_resident_required_to_operate(self):
        """Criterio 3."""
        request = self._request_for(self.site_a, self.resident_a)
        self.site_a.construction_resident_id = False
        self.company.construction_require_resident = True
        message = 'A la obra ZZ-A le falta: Residente de obra'
        with self.assertRaisesRegex(UserError, message):
            request.sudo().action_request_approval()
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'construction_project_id': self.site_a.id})
        self.assertEqual(order.construction_site_id, self.site_a)
        with self.assertRaisesRegex(UserError, message):
            order.button_confirm()
        plan = self.env['construction.resource.plan'].with_user(self.coordinator_a).create(
            {'project_id': self.site_a.id})
        task = self.env['project.task'].with_user(self.coordinator_a).create(
            {'name': '01 Muro (test)', 'project_id': self.site_a.id})
        with self.assertRaisesRegex(UserError, message):
            plan.action_request_approval()
        with self.assertRaisesRegex(UserError, message):
            self.env['construction.task.progress'].create({'task_id': task.id, 'qty': 1})
        self.site_a.invalidate_recordset(['construction_missing_effect'])
        self.assertIn('Hasta elegir a quien ejecuta no se piden materiales',
                      self.site_a.construction_missing_effect)

    def test_distinct_people(self):
        """Criterio 4."""
        with self.assertRaisesRegex(ValidationError, 'El residente debe ser otra persona'):
            self.site_a.construction_resident_id = self.coordinator_a
        self.company.construction_distinct_resident = False
        self.site_a.construction_resident_id = self.coordinator_a
        self.company.construction_distinct_resident = True
        # La obra anterior sigue operando y sale en el filtro.
        self.site_a.name = 'ZZ-A Otro nombre (test)'
        self.assertIn(self.site_a, self.env['project.project'].search(
            [('construction_same_resident', '=', True)]))
        self._request_for(self.site_a, self.coordinator_a).action_request_approval()

    def test_who_assigns(self):
        """Criterio 5: también por importación y con el asistente."""
        site = self.site_a.with_user(self.coordinator_a)
        for vals in ({'user_id': self.coordinator_b.id},
                     {'construction_operations_manager_id': self.boss_b.id}):
            with self.assertRaisesRegex(UserError, 'No puede cambiar'):
                site.write(vals)
        result = self.env['project.project'].with_user(self.coordinator_a).load(
            ['.id', 'user_id/.id'], [[str(self.site_a.id), str(self.coordinator_b.id)]])
        self.assertFalse(result['ids'])
        self.assertEqual(self.site_a.user_id, self.coordinator_a)
        site.construction_resident_id = self.resident_b
        self.assertEqual(self.site_a.construction_resident_id, self.resident_b)
        with self.assertRaisesRegex(UserError, 'No puede cambiar'):
            self.site_b.with_user(self.coordinator_a).construction_resident_id = self.resident_a
        # Quien aprueba la ejecución ya no reasigna.
        approver = new_test_user(self.env, 'p23_x', name='Aprueba (test)',
                                 groups=PLANNER + 'group_planner_exec_approver')
        self.assertFalse(approver.has_group(PLANNER + 'group_planner_assign_manager'))
        with self.assertRaisesRegex(ValidationError, 'no es de la gerencia de operaciones'):
            self.site_a.construction_operations_manager_id = approver
        wizard = self.env['construction.assign.responsibles.wizard'].with_user(
            self.boss_a).create({
                'project_ids': [Command.set((self.site_a | self.site_b).ids)],
                'operations_manager_id': self.boss_b.id})
        wizard.action_apply()
        self.assertEqual((self.site_a | self.site_b).construction_operations_manager_id,
                         self.boss_b)

    def test_replaced_manager_takes_the_pending(self):
        """Criterio 6."""
        Request = self.env['construction.material.request']
        self.env['tier.definition'].create({
            'name': 'Gerente de la obra (test)', 'review_type': 'field',
            'model_id': self.env['ir.model']._get(Request._name).id,
            'reviewer_field_id': self.env['ir.model.fields']._get(
                Request._name, 'construction_operations_manager_id').id})
        requests = Request
        for _index in range(2):
            request = self._request_for(self.site_a, self.resident_a)
            request.action_request_approval()
            requests |= request
        reviews = requests.sudo().review_ids
        self.assertEqual(reviews.reviewer_ids, self.boss_a)
        self.assertEqual(requests.sudo().activity_ids.user_id, self.boss_a)
        self.site_a.construction_operations_manager_id = self.boss_b
        self.assertEqual(reviews.reviewer_ids, self.boss_b)
        self.assertEqual(len(requests.sudo().activity_ids), 2)
        self.assertEqual(requests.sudo().activity_ids.user_id, self.boss_b)
        for request in requests:
            request.with_user(self.boss_b).validate_tier()
            self.assertEqual(request.state, 'approved')

    def test_own_sites(self):
        """Criterio 7."""
        self.site_a.message_unsubscribe(self.resident_a.partner_id.ids)
        sites = self.env['project.project'].with_user(self.resident_a).search(
            [('is_construction_site', '=', True)])
        self.assertEqual(sites, self.site_a)

    def test_documents_show_the_names(self):
        """Criterio 9 y punto 4."""
        request = self._request_for(self.site_a, self.resident_a)
        self.assertEqual(
            (request.construction_resident_id, request.project_manager_id,
             request.construction_operations_manager_id),
            (self.resident_a, self.coordinator_a, self.boss_a))
        request.action_request_approval()
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'construction_project_id': self.site_a.id})
        buyer_order = order.with_user(self.logistics_a)
        self.assertEqual(
            [buyer_order.construction_resident_id.name, buyer_order.construction_coordinator_id.name,
             buyer_order.construction_operations_manager_id.name],
            ['Residente A (test)', 'Coordinador A (test)', 'Gerente A (test)'])
        with Form(buyer_order) as form:
            self.assertEqual(form.construction_coordinator_id, self.coordinator_a)

    def test_labels(self):
        """Criterios 10 y 11: una obra no dice «Gerente de proyecto»."""
        Project = self.env['project.project'].with_context(lang='es_PE')
        arch = Project.get_view(self.env.ref('project.edit_project').id, 'form')['arch']
        self.assertIn('string="Gerente de proyecto" invisible="is_construction_site"', arch)
        self.assertIn('string="Coordinador de obra" invisible="not is_construction_site"', arch)
        design = self.env['project.project'].create({'name': 'Diseño (test)'})
        self.assertEqual(design.user_id, self.env.user)
        self.assertFalse(design.construction_operations_manager_id)
