# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError


class ConstructionSiteDayOff(models.Model):
    _inherit = 'construction.site.day.off'

    sale_order_id = fields.Many2one(
        'sale.order', string='Cotización', ondelete='cascade', index=True)

    _order_date_unique = models.Constraint(
        'UNIQUE(sale_order_id, date)',
        'Ese día no laborable ya está en la lista de la cotización.')


class SaleOrder(models.Model):
    _name = 'sale.order'
    # Paquete 20, CR-162: el plazo contractual y el calendario se acuerdan en la
    # oferta; la obra los toma al nacer de la venta.
    _inherit = ['sale.order', 'construction.site.calendar.mixin']

    construction_site_name = fields.Char(
        string='Nombre de la obra',
        help='La obra que crea esta venta se llama «<código> <nombre de la obra>» '
             '(p. ej. «ROOFG-04-25 ROOF GARDEN»).')
    # Paquete 15, CR-126: la obra nace con su gerente de proyecto.
    construction_site_manager_id = fields.Many2one(
        'res.users', string='Gerente de proyecto de la obra', copy=False,
        domain=[('share', '=', False)], compute='_compute_construction_site_manager_id',
        store=True, readonly=False,
        help='La obra que crea esta venta nace con este gerente de proyecto: sus documentos le '
             'piden el primer nivel de aprobación.')
    construction_creates_site = fields.Boolean(
        string='Crea una obra', compute='_compute_construction_creates_site')
    # Paquete 14, CR-111: el plazo que el presupuestador escribe en OBRA.
    construction_date_start = fields.Date(
        string='Inicio de la obra', copy=False,
        help='Con «Fin de la obra», el plazo que toma la obra al confirmar la venta.')
    construction_date_end = fields.Date(string='Fin de la obra', copy=False)
    construction_day_off_ids = fields.One2many(
        'construction.site.day.off', 'sale_order_id',
        string='Otros días no laborables de la obra', copy=True)

    # Paquete 17 de CREVAL, CR-138: en la venta de una obra por partidas el
    # importe de cada línea es su subtotal con dos decimales y el subtotal de
    # la venta es su suma. Rige en las cotizaciones (borrador o enviadas); al
    # confirmar, la venta lo guarda para conservar su total. Las ventas ya
    # confirmadas antes del paquete conservan el suyo.
    construction_line_rounding = fields.Boolean(
        string='Importe por línea redondeado', copy=False, readonly=True,
        help='La venta de obra se totalizó con el importe de cada línea redondeado a dos '
             'decimales: el subtotal es la suma de las líneas.')

    _construction_dates_order = models.Constraint(
        'CHECK(construction_date_end >= construction_date_start)',
        'El fin de la obra no puede ser anterior a su inicio.')

    def _construction_is_site_order(self):
        """Venta de una obra: su proyecto es una obra o creó una."""
        self.ensure_one()
        # sudo: quien factura no siempre lee los proyectos; solo se pregunta
        # si la venta es de una obra.
        order_sudo = self.sudo()
        return bool(order_sudo.project_id.is_construction_site) or bool(
            self.env['project.project'].sudo().search_count(
                [('construction_sale_order_id', '=', self.id)], limit=1))

    def _fetch_duplicate_orders(self):
        """Paquete 11, CR-100: Odoo busca las órdenes con la misma
        Referencia del cliente con SQL, sin reglas de acceso. Un vendedor que
        solo ve sus documentos no podía abrir la cotización cuando el código
        de obra ya estaba en la venta de otro vendedor (error de acceso al
        leer el aviso de duplicadas). El aviso muestra solo las que puede
        leer; el código repetido lo avisa la validación de la obra."""
        result = super()._fetch_duplicate_orders()
        if self.env.su or not result:
            return result
        ids = {order_id for duplicates in result.values() for order_id in duplicates}
        readable = set(self.browse(list(ids))._filtered_access('read').ids)
        return {order: [i for i in duplicates if i in readable]
                for order, duplicates in result.items()}

    def _construction_linked_site(self):
        """Obra a la que la venta ya está enlazada (CR-99): su «Proyecto» si
        es una obra o la obra de la que es «Orden de venta del contrato»."""
        self.ensure_one()
        # sudo: quien vende puede no leer Proyecto; solo se busca la obra.
        order_sudo = self.sudo()
        if order_sudo.project_id.is_construction_site:
            return order_sudo.project_id
        return self.env['project.project'].sudo().search(
            [('construction_sale_order_id', 'in', self.ids), ('is_construction_site', '=', True)],
            limit=1)

    def _construction_creates_site(self):
        """CR-100, punto 1: la venta crea obra si tiene una línea de un
        servicio «Crea una obra» y no está enlazada a una obra."""
        self.ensure_one()
        return bool(self.order_line.filtered(
            lambda l: not l.display_type and l.product_id.construction_creates_site)) \
            and not self._construction_linked_site()

    @api.depends('order_line.product_id', 'order_line.display_type', 'project_id')
    def _compute_construction_creates_site(self):
        for order in self:
            order.construction_creates_site = order._construction_creates_site()

    @api.depends('company_id', 'order_line.product_id')
    def _compute_construction_site_manager_id(self):
        for order in self:
            if not order.construction_site_manager_id and order.state in ('draft', 'sent') \
                    and order.order_line.product_id.filtered('construction_creates_site'):
                order.construction_site_manager_id = \
                    order.company_id.construction_default_manager_id

    def _construction_check_site_manager(self):
        """Paquete 15, CR-126: la venta que crea obra dice quién la dirige."""
        for order in self:
            if order._construction_creates_site() and not order.construction_site_manager_id:
                raise UserError(self.env._(
                    'Indique el gerente de proyecto de la obra antes de confirmar la '
                    'cotización.'))

    def _construction_check_site_code(self):
        """Paquete 11 de CREVAL, CR-100: la venta que crea obra necesita el
        código (Referencia del cliente), el nombre de la obra y un código que
        no use otra obra activa de la compañía. Un solo aviso con todo.
        Paquete 21, CR-164: con el código automático no se pide la referencia
        sino la abreviatura del cliente, y las obras archivadas también cuentan."""
        for order in self:
            if not order._construction_creates_site():
                continue
            problems = []
            code = order._construction_code_for_site()
            automatic = order.company_id.construction_code_auto
            if automatic:
                if order._construction_uses_abbreviation() and \
                        order.sudo().construction_abbreviation_missing:
                    # sudo: solo el nombre del cliente, para el aviso.
                    client_sudo = order.partner_id.commercial_partner_id.sudo()
                    problems.append(self.env._(
                        'Complete la Abreviatura del cliente %s.',
                        (client_sudo.name or '').rstrip('.')))
            elif not code:
                problems.append(self.env._('Complete la Referencia del cliente (código de obra).'))
            if not (order.construction_site_name or '').strip():
                problems.append(self.env._('Complete el Nombre de la obra.'))
            Project_sudo = self.env['project.project'].sudo()
            if code and 'construction_code' in Project_sudo._fields:
                # sudo: la unicidad se mira en todas las obras de la compañía,
                # aunque el vendedor no las vea.
                sites = Project_sudo.with_context(active_test=not automatic).search([
                    ('is_construction_site', '=', True), ('company_id', 'in',
                                                          (order.company_id.id, False)),
                    ('construction_code', '=ilike', code)])
                same = sites.filtered(
                    lambda p: (p.construction_code or '').strip().lower() == code.lower())[:1]
                if same:
                    problems.append(self.env._(
                        'El código de obra %(code)s ya lo usa la obra «%(site)s». Use otro código '
                        'o elija esa obra en Proyecto (pestaña «Otra información»).',
                        code=code, site=same.display_name))
            if problems:
                raise UserError('\n'.join(
                    [self.env._('No se puede crear la obra de %s:', order.name)]
                    + ['• %s' % problem for problem in problems]))

    def _sale_approval_check_request(self):
        """CR-100, punto 2: también al «Solicitar aprobación»
        (al_sale_approval), antes de crear la solicitud."""
        self._construction_check_site_code()
        self._construction_check_site_manager()
        parent = getattr(super(), '_sale_approval_check_request', None)
        if parent:
            parent()

    def _construction_rounds_lines(self):
        """¿Se totaliza con el importe de cada línea redondeado (CR-138)? En
        la cotización por partidas (`_construction_is_budget_quote`, paquete
        13) mientras es cotización; confirmada, según lo que guardó."""
        self.ensure_one()
        if self.state in ('draft', 'sent'):
            return self._construction_is_budget_quote()
        return self.construction_line_rounding

    def action_confirm(self):
        """CREVAL, paquete 5, CR-44, punto 5 (decisión D2 del 02-nov): al
        confirmar la cotización de una obra sin contrato de obra, nace su
        contrato en borrador con cliente, obra y orden. Si ya tiene uno, no se
        crea otro. Paquete 11, CR-100: antes, el código y el nombre de la
        obra."""
        self._construction_check_site_code()
        self._construction_check_site_manager()
        self._construction_fix_site_code()
        # Paquete 17, CR-138: la venta confirmada conserva el total por línea.
        self.filtered(lambda o: o.state in ('draft', 'sent') and not o.construction_line_rounding
                      and o._construction_is_budget_quote()).write(
            {'construction_line_rounding': True})
        res = super().action_confirm()
        for order in self.filtered(lambda o: o.state == 'sale'):
            # CREVAL 8, CR-66: primero el vínculo de la obra; el contrato y la
            # hoja de planificación lo leen.
            order._construction_link_project_order()
            order._construction_set_site_dates()
            order._construction_create_draft_contract()
        return res

    def _construction_link_project_order(self):
        """CREVAL 8, CR-66: la obra elegida en «Proyecto» toma la cotización
        que se confirma como «Orden de venta del contrato» si no tiene una
        vigente. Si la tiene, no se reemplaza y la orden lo avisa."""
        self.ensure_one()
        # sudo: quien confirma es de Ventas y puede no escribir en la obra; el
        # vínculo lo pone el sistema y el historial conserva a quien confirmó.
        project_sudo = self.sudo().project_id
        if not project_sudo.is_construction_site:
            return False
        current_sudo = project_sudo.construction_sale_order_id
        if current_sudo == self:
            return False
        if current_sudo and current_sudo.state != 'cancel':
            self.message_post(body=self.env._(
                'La obra %(project)s ya tiene la orden de venta del contrato %(order)s; no se '
                'reemplazó. Si corresponde esta orden, cámbiela en la obra, pestaña «Calendario '
                'e ingresos», campo «Orden de venta del contrato».',
                project=project_sudo.display_name, order=current_sudo.name))
            return False
        project_sudo._track_set_log_message(self.env._(
            'Al confirmar la cotización %s.', self.name))
        project_sudo.construction_sale_order_id = self.id
        return True

    def _construction_contract_start(self):
        return self.construction_date_start

    @api.depends('construction_date_start', 'construction_contract_days')
    def _compute_construction_contract_end(self):
        return super()._compute_construction_contract_end()

    def _construction_set_site_calendar(self):
        """Paquete 20, CR-162: la obra de la venta toma el plazo contractual y
        el calendario de la cotización. Un dato que la obra ya tiene no se
        cambia."""
        self.ensure_one()
        # sudo: como el plazo, lo pone el sistema al confirmar la venta.
        project_sudo = self._construction_linked_site().sudo()
        if not project_sudo or \
                project_sudo.construction_sale_order_id not in (self, self.browse()):
            return []
        mine, current = self._construction_calendar_vals(), \
            project_sudo._construction_calendar_vals()
        return project_sudo._construction_set_calendar({
            name: value for name, value in mine.items() if value and not current[name]})

    def _construction_set_site_dates(self):
        """Paquete 14, CR-111: la obra de la venta toma el plazo de la
        cotización. Si la obra ya tiene uno distinto, no se cambia y la orden
        lo avisa."""
        self.ensure_one()
        self._construction_set_site_calendar()
        start, end = self.construction_date_start, self.construction_date_end
        # sudo: quien confirma o envía puede no escribir en la obra; el plazo
        # lo pone el sistema y el historial conserva a quien lo hizo.
        project_sudo = self._construction_linked_site().sudo()
        if not project_sudo or not start or not end or \
                project_sudo.construction_sale_order_id not in (self, self.browse()):
            return False
        current = (project_sudo.date_start, project_sudo.date)
        if current == (start, end):
            return False
        if any(current):
            self.message_post(body=self.env._(
                'La obra %s ya tiene su plazo; no se cambió por el de la cotización.',
                project_sudo.display_name))
            return False
        project_sudo._track_set_log_message(self.env._('Plazo de la cotización %s.', self.name))
        project_sudo.write({'date_start': start, 'date': end})
        return True

    def _construction_draft_contract_project(self):
        self.ensure_one()
        # sudo: quien confirma la venta puede no leer proyectos; solo se busca
        # la obra de la venta.
        order_sudo = self.sudo()
        project = order_sudo.project_id if order_sudo.project_id.is_construction_site else \
            self.env['project.project'].sudo().search(
                [('construction_sale_order_id', '=', self.id)], limit=1)
        return project

    def _construction_create_draft_contract(self):
        self.ensure_one()
        project = self._construction_draft_contract_project()
        if not project:
            return False
        # sudo: el contrato de obra lo arma el sistema al confirmar la venta;
        # quien confirma es de Ventas y puede no administrar contratos.
        Contract_sudo = self.env['construction.contract'].sudo()
        if Contract_sudo.search_count([('project_id', '=', project.id),
                                       ('state', '!=', 'cancel')], limit=1):
            return False
        vals = {
            'name': self.env._('Venta %s', self.name),
            'project_id': project.id, 'company_id': self.company_id.id,
            'partner_id': self.partner_id.commercial_partner_id.id,
            'sale_order_id': self.id, 'currency_id': self.currency_id.id,
            'client_order_ref': self.client_order_ref or False,
        }
        template_name = self.company_id['construction_sale_milestone_template'] \
            if 'construction_sale_milestone_template' in self.company_id._fields else False
        if template_name:
            template = self.env['construction.milestone.template'].sudo().search(
                [('name', '=', template_name)], limit=1)
            if template:
                vals['milestone_template_id'] = template.id
        contract_sudo = Contract_sudo.create(vals)
        self.message_post(body=self.env._(
            'Contrato de obra %(contract)s creado en borrador para %(project)s.',
            contract=contract_sudo.name, project=project.display_name))
        return contract_sudo
