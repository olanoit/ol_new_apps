# -*- coding: utf-8 -*-
"""Obra ZZ-CVS del paquete 29 de CREVAL: cotización, plan y condiciones del
documento. Datos ficticios."""
from datetime import date, datetime

from odoo import Command
from odoo.tests import TransactionCase, new_test_user

from .test_income import PHOTO

PLANNER = 'al_construction_planner.'
# ítem, nombre, precio, costo del plan, etapa «Ejecución»
PARTIDAS = [
    ('01.01.01', 'Tabique de drywall 12 cm', 20000.0, 16000.0, date(2027, 1, 4), date(2027, 1, 30)),
    ('01.02.01', 'Falso cielo raso de baldosa acústica', 30000.0, 24000.0, date(2027, 2, 1),
     date(2027, 2, 27)),
    ('02.01.01', 'Salida de tomacorriente doble', 25000.0, 18000.0, date(2027, 3, 1),
     date(2027, 3, 31)),
    ('03.01.01', 'Mobiliario suelto', 5000.0, 0.0, None, None),
]
FOOTER = [('overhead', 'GASTOS GENERALES', 6400.0), ('profit', 'UTILIDAD', 5600.0)]


class CvsCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = env['res.company'].create({'name': 'ZZ Constructora (test 29)'})
        env.user.company_ids |= cls.company
        env.user.company_id = cls.company
        cls.env = env = env(context=dict(env.context, allowed_company_ids=cls.company.ids))
        calendar = env['resource.calendar'].create({
            'name': 'Lunes a sábado (test 29)', 'company_id': cls.company.id,
            'attendance_ids': [Command.clear()] + [Command.create({
                'name': 'Día %s' % day, 'dayofweek': str(day), 'hour_from': 8, 'hour_to': 17})
                for day in range(6)]})
        cls.company.write({
            'construction_income_calendar_id': calendar.id,
            'construction_valuation_every': 2, 'construction_valuation_unit': 'week',
            'construction_valuation_submit_days': 2, 'construction_client_confirm_days': 5,
            'construction_invoice_days': 2, 'construction_collection_days': 30,
            'construction_advance_pct': 0.0, 'construction_guarantee_pct': 5.0})
        # Semana Santa de 2027.
        env['resource.calendar.leaves'].create([{
            'name': 'Feriado (test 29)', 'company_id': cls.company.id, 'calendar_id': False,
            'date_from': datetime(2027, 3, day, 5), 'date_to': datetime(2027, 3, day, 22)}
            for day in (25, 26)])
        cls.customer = env['res.partner'].create({'name': 'ZZ BANCO S.A. (test)',
                                                  'is_company': True})
        cls.product = env['product.product'].create({
            'name': 'Partida de obra (test 29)', 'type': 'service', 'invoice_policy': 'delivery',
            'taxes_id': [Command.clear()]})
        cls.site = env['project.project'].create({
            'name': 'ZZ Oficina piso 18 (Prueba)', 'is_construction_site': True,
            'company_id': cls.company.id, 'partner_id': cls.customer.id,
            'date_start': date(2027, 1, 4), 'date': date(2027, 3, 31),
            'construction_week_start_day': '0', 'construction_valuation_basis': 'progress',
            'construction_progress_source': 'qty'})
        cls.site._create_analytic_account()
        cls.order = env['sale.order'].create({'partner_id': cls.customer.id})
        cls.lines = {}
        for sequence, row in enumerate(PARTIDAS):
            cls.lines[row[0]] = cls._sale_line(row[1], row[2], sequence=sequence,
                                               construction_budget_item=row[0])
        for sequence, (role, name, amount) in enumerate(FOOTER, start=50):
            cls.lines[role] = cls._sale_line(name, amount, sequence=sequence,
                                             construction_line_role=role)
        cls.site.construction_sale_order_id = cls.order
        cls._cvs_plan()
        # Al confirmarse la venta nace un contrato en borrador: cada prueba crea
        # el suyo.
        env['construction.contract'].search([('project_id', '=', cls.site.id)]).unlink()

    @classmethod
    def _sale_line(cls, name, price, **vals):
        return cls.env['sale.order.line'].create(dict({
            'order_id': cls.order.id, 'product_id': cls.product.id, 'name': name,
            'product_uom_qty': 1, 'price_unit': price, 'tax_ids': [Command.clear()]}, **vals))

    @classmethod
    def _cvs_plan(cls):
        env = cls.env
        env['tier.definition'].search([('model', 'in', (
            'construction.resource.plan', 'construction.change.order'))]).active = False
        cls.activity = env['construction.labor.activity'].create({
            'code': 'CVS-01', 'name': 'Partida de obra (test 29)', 'stage': 'installation',
            'default_price': 1.0, 'uom_id': env.ref('uom.product_uom_unit').id,
            'company_id': cls.company.id})
        cls.plan = env['construction.resource.plan'].create({'project_id': cls.site.id})
        Task = env['project.task']
        floor = Task.create({'name': 'Piso 18', 'project_id': cls.site.id,
                             'construction_level': 'floor'})
        office = Task.create({'name': 'Oficina', 'project_id': cls.site.id,
                              'construction_level': 'apartment', 'parent_id': floor.id})
        cls.tasks, cls.plan_lines = {}, {}
        for item, name, _price, cost, start, end in PARTIDAS:
            task = cls.tasks[item] = Task.create({
                'name': '%s %s' % (item, name), 'project_id': cls.site.id,
                'construction_level': 'space', 'parent_id': office.id,
                'sale_line_id': cls.lines[item].id})
            if not cost:
                continue
            env['construction.space.stage'].create({
                'space_task_id': task.id, 'stage': 'installation', 'date_start': start,
                'date_end': end})
            cls.plan_lines[item] = env['construction.resource.plan.line'].create({
                'plan_id': cls.plan.id, 'task_id': task.id, 'resource_type': 'contract',
                'stage': 'installation', 'activity_id': cls.activity.id,
                'product_uom_id': cls.activity.uom_id.id, 'qty_planned': 100,
                'price_unit_planned': cost / 100})
        cls.plan.action_request_approval()
        assert cls.plan.state == 'approved', cls.plan.state

    @classmethod
    def _contract(cls, activate=True, **vals):
        contract = cls.env['construction.contract'].create(dict({
            'name': 'Venta S00095', 'project_id': cls.site.id, 'partner_id': cls.customer.id,
            'sale_order_id': cls.order.id, 'advance_pct': 10.0, 'guarantee_pct': 5.0,
            'guarantee_return_days': 180, 'collection_days': 15,
            'valuation_frequency': 'monthly'}, **vals))
        if activate:
            contract.action_activate()
        return contract

    def _user(self, login, groups):
        return new_test_user(self.env, login, name='ZZ %s' % login, company_id=self.company.id,
                             company_ids=[Command.set(self.company.ids)],
                             groups='base.group_user,' + ','.join(PLANNER + g for g in groups))

    def _validated(self, item, qty, day):
        line = self.plan_lines[item]
        progress = self.env['construction.task.progress'].create({
            'task_id': line.task_id.id, 'activity_id': line.activity_id.id,
            'plan_line_id': line.id, 'date': day, 'qty': qty,
            'attachment_ids': [Command.create({'name': 'foto.jpg', 'datas': PHOTO})]})
        progress.action_validate()
        return progress
