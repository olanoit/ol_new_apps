# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields, models

from odoo.addons.al_construction_planner.models.common import GUARANTEE_RELEASES, VALUATION_UNITS


class ResCompany(models.Model):
    _inherit = 'res.company'

    # Paquete 16 de CREVAL, CR-134: umbrales de «Espera» en la lista de
    # valorizaciones por facturar.
    construction_invoice_wait_warning_days = fields.Integer(
        string='Espera en ámbar desde (días)', default=3)
    construction_invoice_wait_danger_days = fields.Integer(
        string='Espera en rojo desde (días)', default=7)

    # Paquete 7 de CREVAL, CR-64, punto 5: sin seguimiento de servicio, para
    # no crear tareas ni proyectos al agregarlo a la orden confirmada.
    construction_change_product_id = fields.Many2one(
        'product.product', string='Producto «Adicional de obra»',
        domain=[('type', '=', 'service')],
        help='La línea que el cambio cobrable agrega a la orden de venta del contrato.')
    # Paquete 7 de CREVAL, CR-61, punto 4 (decisión del 10-nov).
    construction_default_progress_source = fields.Selection(
        [('qty', 'Cantidad validada'), ('valued', 'Avance valorizado')],
        string='Avance de la partida en obras nuevas', default='valued',
        help='«Avance valorizado» pondera todos los recursos de la partida (contrata, personal '
             'propio y material); las obras existentes conservan el suyo.')
    # CREVAL, paquete 5, CR-40 (decisión del 05-nov): parámetros de la hoja de
    # presupuesto; los valores los define cada compañía.
    construction_budget_overhead_pct = fields.Float(
        string='Gastos generales por defecto (%)', default=0.0,
        help='OBRA de una hoja de presupuesto nueva, si la cotización no los trae.')
    construction_budget_contingency_pct = fields.Float(
        string='Imprevistos por defecto (%)', default=0.0,
        help='OBRA de una hoja de presupuesto nueva, si la cotización no los trae.')
    construction_budget_profit_pct = fields.Float(
        string='Utilidad por defecto (%)', default=0.0,
        help='OBRA de una hoja de presupuesto nueva, si la cotización no la trae.')
    construction_budget_margin_pct = fields.Float(
        string='Margen por defecto (%)', default=0.0,
        help='Margen de las partidas que no escriben el suyo (hoja de presupuesto de venta).')
    construction_budget_price_days = fields.Integer(
        string='Días de un precio antiguo', default=90,
        help='INSUMOS avisa del precio de más de estos días.')
    construction_budget_control_pct = fields.Float(
        string='Umbral de CONTROL (%)', default=5.0,
        help='CONTROL marca en rojo la partida planificada que supera lo vendido en más de este porcentaje.')
    # Paquete 13 de CREVAL, CR-108: filas con que nacen las hojas de trabajo
    # (presupuesto, planificación y venta) de las dos verticales.
    construction_worksheet_rows = fields.Integer(
        string='Filas de la hoja de trabajo', default=600,
        help='Filas de datos con que nace una hoja nueva de presupuesto, de planificación o de '
             'venta, con sus listas, su estado y su pie. «Filas» de la obra manda si está '
             'lleno; al cargar datos se suman 100 filas a lo cargado.')

    def _construction_sheet_default_rows(self):
        self.ensure_one()
        return max(self.construction_worksheet_rows or 600, 10)

    # Ruta del ingreso (P-21): valores por defecto del calendario de
    # valorización, facturación y cobranza de las obras nuevas.
    construction_valuation_every = fields.Integer(
        string='Valorizar cada (semanas)', default=2,
        help='Cada cuántas semanas de la obra se corta una valorización.')
    construction_valuation_unit = fields.Selection(
        VALUATION_UNITS, string='Frecuencia de valorización', default='week')
    construction_valuation_submit_days = fields.Integer(
        string='Días para presentar', default=2, help='Desde el corte de la valorización.')
    construction_client_confirm_days = fields.Integer(
        string='Días para la confirmación del cliente', default=5,
        help='Desde la presentación de la valorización.')
    construction_invoice_days = fields.Integer(
        string='Días para facturar', default=2, help='Desde la confirmación del cliente.')
    construction_collection_days = fields.Integer(
        string='Plazo de cobro (días)', default=30,
        help='Desde la factura. La obra toma el plazo de pago del cliente del contrato si lo '
             'tiene; si no, este.')
    construction_advance_pct = fields.Float(string='Adelanto (%)', default=0.0)
    construction_advance_amortization_pct = fields.Float(
        string='Amortización del adelanto por valorización (%)', default=0.0,
        help='Previsión: en la práctica la amortización la decide el cliente en cada '
             'valorización.')
    construction_guarantee_pct = fields.Float(string='Fondo de garantía (%)', default=5.0)
    construction_guarantee_release = fields.Selection(
        GUARANTEE_RELEASES, string='Cobro del fondo de garantía', default='close')
    construction_income_calendar_id = fields.Many2one(
        'resource.calendar', string='Días hábiles del ingreso', check_company=True,
        help='Horario que define los días hábiles de las fechas de presentación, '
             'confirmación, factura y cobro de las valorizaciones (p. ej. lunes a viernes, '
             'aunque la obra trabaje los sábados). Sin horario, el de la compañía. Los '
             'feriados son los de la compañía.')
    # Paquete 1.17, M117-25.
    construction_invoice_form = fields.Selection(
        [('by_partida', 'Por partida'), ('single', 'Una línea por valorización')],
        string='Forma de la factura por defecto', default='by_partida')
    construction_invoice_product_id = fields.Many2one(
        'product.product', string='Producto de la factura de valorización',
        domain="[('type', '=', 'service')]")
    construction_invoice_text = fields.Char(
        string='Texto de la factura de valorización',
        help='Con {numero}, {obra}, {os}, {fondo}, {amortizacion}, {avance}, {avance_acumulado}, '
             '{corte} y {valorizado}. Cada contrato de obra puede tener el suyo.')
    construction_guarantee_account_id = fields.Many2one(
        'account.account', string='Cuenta del fondo de garantía', check_company=True,
        domain="[('account_type', 'in', ('asset_receivable', 'asset_current'))]",
        help='Paquete 17 (CR-142): ya no genera líneas en la factura. La factura de cada '
             'valorización va por lo confirmado más IGV y su cuenta por cobrar se divide en lo que '
             'se cobra ahora y el fondo retenido, con su vencimiento. La cuenta queda como '
             'referencia para contabilidad.')
    construction_advance_account_id = fields.Many2one(
        'account.account', string='Cuenta del adelanto de clientes', check_company=True,
        domain="[('account_type', 'in', ('liability_current', 'liability_payable', "
               "'asset_receivable'))]",
        help='Paquete 17 (CR-142): ya no genera líneas en la factura. La amortización del '
             'adelanto se descuenta como deducción del anticipo facturado en la venta (mecanismo de '
             'anticipos de la localización).')

    # Hoja de trabajo (CR-18, e): la vista previa del envío marca en rojo la
    # partida cuyo precio o metrado cambia más que este porcentaje.
    construction_sheet_change_pct = fields.Float(
        string='Cambio que se marca en el envío (%)', default=20.0,
        help='En la revisión del libro o de la hoja de trabajo, las partidas cuyo precio o '
             'metrado ofertado cambia más que este porcentaje, o que bajan a 0, salen en rojo.')
    # Paquete 30, CR-219.
    construction_contract_category_id = fields.Many2one(
        'product.category', string='Categoría de las contratas',
        help='La lista «Contrata (servicio)» de las hojas muestra los servicios de esta categoría '
             'y de sus subcategorías. Vacía: se muestran todos los servicios.')

    def _construction_contract_products(self):
        """Los servicios activos de la categoría de las contratas y de sus
        subcategorías; ``None`` sin categoría: no hay filtro."""
        self.ensure_one()
        category = self.construction_contract_category_id
        if not category:
            return None
        return self.env['product.product'].with_company(self).search([
            ('type', '=', 'service'), ('categ_id', 'child_of', category.id),
            ('company_id', 'in', (self.id, False))], order='name, id')

    def _construction_contract_codes(self):
        """Los códigos con que se elige una contrata de la categoría: el del
        servicio y el de sus actividades; ``None`` sin categoría."""
        products = self._construction_contract_products()
        if products is None:
            return None
        activities = self.env['construction.labor.activity'].search([
            ('product_id', 'in', products.ids), ('company_id', 'in', (self.id, False))])
        return set(products.mapped('default_code')) | set(activities.mapped('code')) - {False}

    def _construction_is_working_day(self, day, cache=None):
        """Día hábil del ingreso: con horario en el calendario de días hábiles
        del ingreso o, sin él, en el de la compañía (sin horario, todos los
        días de la semana) y sin feriado."""
        self.ensure_one()
        if cache is not None and day in cache:
            return cache[day]
        calendar = self.construction_income_calendar_id or self.resource_calendar_id
        weekdays = {int(a.dayofweek) for a in calendar.attendance_ids if not a.display_type}
        working = (not weekdays or day.weekday() in weekdays) and \
            not self._construction_is_holiday(day)
        if cache is not None:
            cache[day] = working
        return working

    def _construction_next_working_day(self, day, cache=None):
        """``day`` o el siguiente día hábil (especificación, P-21: una fecha
        del ingreso que cae en día no hábil pasa al siguiente día hábil)."""
        self.ensure_one()
        for _attempt in range(31):
            if self._construction_is_working_day(day, cache):
                return day
            day += timedelta(days=1)
        return day
