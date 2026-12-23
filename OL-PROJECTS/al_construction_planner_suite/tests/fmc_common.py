# -*- coding: utf-8 -*-
"""Obra ZZ-FMC del paquete 27 de CREVAL: datos y cifras del documento."""
from datetime import date

from odoo import Command

from .test_income import PHOTO, IncomeCommon

CUTOFF_1, CUTOFF_2 = date(2026, 12, 15), date(2026, 12, 31)
# ítem, nombre, unidad, metrado, precio, % acumulado en la 1 y en la 2
PARTIDAS = [
    ('section', '01 ARQUITECTURA'),
    ('subsection', '01.01 TABIQUERÍA'),
    ('01.01.01', 'Tabique de drywall 12 cm', 'm2', 100, 110.0, 30, 70),
    ('01.01.02', 'Tabique de drywall resistente al fuego', 'm2', 50, 165.0, 0, 50),
    ('subsection', '01.02 FALSO CIELO RASO'),
    ('01.02.01', 'Falso cielo raso de baldosa acústica', 'm2', 200, 62.0, 20, 50),
    ('01.02.02', 'Cenefa de drywall', 'm', 80, 35.0, 0, 0),
    ('section', '02 INSTALACIONES ELÉCTRICAS'),
    ('subsection', '02.01 SALIDAS'),
    ('02.01.01', 'Salida de tomacorriente doble', 'pto', 40, 95.0, 50, 75),
    ('02.01.02', 'Salida de alumbrado', 'pto', 35, 110.0, 40, 70),
]
FOOTER = [('overhead', 'GASTOS GENERALES', 8.0, 3368.0), ('profit', 'UTILIDAD', 7.0, 2947.0),
          ('discount', 'DESCUENTO', 2.0, -968.3)]


class FmcCommon(IncomeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.env['tier.definition'].search([('model', '=', 'construction.change.order')]).active = False
        cls.igv = cls.tax or env['account.tax'].create({
            'name': 'IGV 18% (test FMC)', 'amount': 18.0, 'amount_type': 'percent',
            'type_tax_use': 'sale', 'company_id': cls.company.id})
        cls.company.construction_change_product_id = env['product.product'].create(
            {'name': 'Adicional de obra (test)', 'type': 'service',
             'taxes_id': [Command.set(cls.igv.ids)]})
        cls.company.construction_invoice_product_id = env['product.product'].create(
            {'name': 'SERVICIO POR VALORIZACION (test FMC)', 'type': 'service',
             'taxes_id': [Command.set(cls.igv.ids)]})
        cls.contact = env['res.partner'].create({
            'name': 'ZZ Jefa de Proyectos del cliente', 'parent_id': cls.customer.id,
            'type': 'contact'})
        cls.site_address = env['res.partner'].create({
            'name': 'ZZ Oficina piso 17', 'parent_id': cls.customer.id, 'type': 'delivery',
            'street': 'Av. Ejemplo 123, piso 17', 'city': 'San Isidro'})
        cls.fmc = env['project.project'].create({
            'name': 'ZZ Oficina piso 17 (Prueba)', 'is_construction_site': True,
            'company_id': cls.company.id, 'date_start': date(2026, 12, 1),
            'date': date(2027, 2, 28), 'construction_valuation_basis': 'progress',
            'construction_progress_source': 'qty'})
        cls.fmc._create_analytic_account()
        cls.fmc_order = env['sale.order'].create({
            'partner_id': cls.contact.id, 'partner_invoice_id': cls.customer.id,
            'partner_shipping_id': cls.site_address.id})
        cls._fmc_lines()
        cls.fmc_order.action_confirm()
        cls.fmc.construction_sale_order_id = cls.fmc_order
        cls._fmc_plan()
        cls.fmc_contract = env['construction.contract'].create({
            'name': 'Contrato de obra FMC (test)', 'project_id': cls.fmc.id,
            'partner_id': cls.customer.id, 'sale_order_id': cls.fmc_order.id,
            'client_order_ref': '4500012345', 'invoice_form': 'by_partida', 'advance_pct': 30.0,
            'guarantee_pct': 5.0, 'collection_days': 15})
        cls.fmc_contract.action_activate()

    @classmethod
    def _fmc_lines(cls):
        env = cls.env
        uoms = {name: env['uom.uom'].search([('name', '=', name)], limit=1)
                or env['uom.uom'].create({'name': name}) for name in ('m2', 'm', 'pto')}
        product = env['product.product'].create({
            'name': 'Partida de obra (test)', 'type': 'service', 'invoice_policy': 'delivery'})
        if 'service_type' in product._fields:
            product.service_type = 'manual'
        cls.lines, sequence = {}, 0
        Line = env['sale.order.line']
        for row in PARTIDAS:
            sequence += 10
            if row[0] in ('section', 'subsection'):
                Line.create({'order_id': cls.fmc_order.id, 'sequence': sequence,
                             'display_type': 'line_' + row[0], 'name': row[1].split(' ', 1)[1]})
                continue
            item, name, uom, qty, price = row[:5]
            cls.lines[item] = Line.create({
                'order_id': cls.fmc_order.id, 'sequence': sequence, 'product_id': product.id,
                'name': '%s %s' % (item, name), 'construction_budget_item': item,
                'product_uom_qty': qty, 'price_unit': price, 'tax_ids': [Command.set(cls.igv.ids)]})
            cls.lines[item].product_uom_id = uoms[uom]
            cls.lines[item].price_unit = price
        for role, name, pct, amount in FOOTER:
            sequence += 10
            cls.lines[role] = Line.create({
                'order_id': cls.fmc_order.id, 'sequence': sequence, 'product_id': product.id,
                'name': name, 'construction_line_role': role, 'construction_footer_pct': pct,
                'product_uom_qty': 1, 'price_unit': amount, 'tax_ids': [Command.set(cls.igv.ids)]})
        cls.uoms = uoms

    @classmethod
    def _fmc_plan(cls):
        env = cls.env
        cls.point = env['construction.labor.activity'].create({
            'code': 'FMC-PTO', 'name': 'Salida (test FMC)', 'stage': 'installation',
            'default_price': 60.0, 'uom_id': cls.uoms['pto'].id})
        cls.fmc_plan = env['construction.resource.plan'].create({'project_id': cls.fmc.id})
        cls.tasks, cls.plan_lines = {}, {}
        Task = env['project.task']
        floor = Task.create({'name': 'Piso 17', 'project_id': cls.fmc.id,
                             'construction_level': 'floor'})
        office = Task.create({'name': 'Oficina', 'project_id': cls.fmc.id,
                              'construction_level': 'apartment', 'parent_id': floor.id})
        for item in ('01.01.01', '01.01.02', '01.02.01', '01.02.02', '02.01.01', '02.01.02'):
            sale_line = cls.lines[item]
            cls.tasks[item] = env['project.task'].create({
                'name': sale_line.name, 'project_id': cls.fmc.id, 'construction_level': 'space',
                'parent_id': office.id, 'sale_line_id': sale_line.id})
            cls.plan_lines[item] = env['construction.resource.plan.line'].create({
                'plan_id': cls.fmc_plan.id, 'task_id': cls.tasks[item].id,
                'resource_type': 'contract', 'stage': 'installation', 'activity_id': cls.point.id,
                'product_uom_id': sale_line.product_uom_id.id,
                'qty_planned': sale_line.product_uom_qty, 'price_unit_planned': 30000.0 / 505})
        cls.fmc_plan.action_request_approval()
        assert cls.fmc_plan.state == 'approved', cls.fmc_plan.state

    # ------------------------------------------------------------------
    def _valued(self, cutoff, pcts):
        """Valorización por avance al corte con el % cerrado de cada línea."""
        valuation = self.env['construction.valuation']._create_from_progress(self.fmc, cutoff)
        for line in valuation.line_ids:
            pct = pcts.get(line.sale_line_id)
            if pct:
                line.write({'pct_manual': pct, 'manual_reason': 'Acta con el cliente'})
            elif pct == 0 and line.amount_delivered:
                line.write({'amount_confirmed': 0.0, 'manual_reason': 'Acta con el cliente'})
        valuation._construction_sync_proportional()
        return valuation

    def _confirm_fmc(self, valuation):
        valuation.with_user(self.projects_user).action_send()
        self._confirm_valuation(valuation)

    def _first(self, confirm=True):
        valuation = self._valued(CUTOFF_1, {
            self.lines[row[0]]: row[5] for row in PARTIDAS if len(row) > 2})
        if confirm:
            self._confirm_fmc(valuation)
        return valuation

    def _change(self, approve=True, **vals):
        door = self.env['product.product'].create({
            'name': 'ZZ-MAMPARA PV-01', 'type': 'consu'})
        change = self.env['construction.change.order'].create(dict({
            'project_id': self.fmc.id, 'kind': 'additional', 'date': date(2026, 12, 20),
            'contract_id': self.fmc_contract.id,
            'reason': 'Puerta de vidrio y salidas de datos',
            'line_ids': [
                Command.create({
                    'sequence': 1, 'task_id': self.tasks['01.01.01'].id,
                    'resource_type': 'material', 'product_id': door.id, 'qty': 1,
                    'price_unit': 2000.0, 'price_rule': 'new_price', 'sale_price_unit': 3200.0,
                    'client_description': 'Puerta de vidrio templado'}),
                Command.create({
                    'sequence': 2, 'task_id': self.tasks['02.01.01'].id,
                    'resource_type': 'contract', 'activity_id': self.point.id, 'qty': 6,
                    'price_unit': 60.0, 'price_rule': 'new_price', 'sale_price_unit': 100.0,
                    'client_description': 'Salida de datos'})]}, **vals))
        if approve:
            change.with_user(self.manager).action_approve()
        return change

    def _second(self, change=None):
        pcts = {self.lines[row[0]]: row[6] for row in PARTIDAS if len(row) > 2}
        if change:
            pcts[change.sale_line_id] = 50
        return self._valued(CUTOFF_2, pcts)

    def _validated(self, plan_line, qty, day):
        progress = self.env['construction.task.progress'].create({
            'task_id': plan_line.task_id.id, 'activity_id': plan_line.activity_id.id,
            'plan_line_id': plan_line.id, 'date': day, 'qty': qty,
            'attachment_ids': [Command.create({'name': 'foto.jpg', 'datas': PHOTO})]})
        progress.with_user(self.planner).action_validate()
        return progress

    def _line(self, valuation, sale_line):
        return valuation.line_ids.filtered(lambda l: l.sale_line_id == sale_line)
