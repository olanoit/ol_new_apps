# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    represent_id = fields.Many2one(
        comodel_name='res.partner',
        string='Representante',
        # is_company (almacenado), no company_type: en v19 company_type es un
        # compute sin search y el name_search del widget rompe con
        # "Cannot convert res.partner.company_type to SQL".
        domain=[('is_company', '=', False)],
        help='Persona cuya firma aparece en el bloque de firmas del reporte de comprobantes.',
    )
    company_eslogan_pdf = fields.Text(
        string='Eslogan',
        help='Texto mostrado bajo los datos de la compañía en el reporte de comprobantes.',
    )
    active_fep_signatures = fields.Boolean(
        string='Activar firmas',
        help='Muestra el bloque de firma y "recibido conforme" en el reporte A4 de comprobantes.',
    )
    cpe_min_detail_lines = fields.Integer(
        string='Filas mínimas del detalle',
        default=10,
        help='El detalle del comprobante A4 se completa con filas en blanco hasta '
             'llegar a este número, para que un comprobante con pocos productos no '
             'se vea compacto. Con 0 no se agregan filas.',
    )

    # Datos opcionales del comprobante impreso (A4 y ticket). Todos se
    # imprimen por defecto; lo que exige la representación impresa (adquirente,
    # fechas, moneda, forma de pago, cuotas, detracción, documento que modifica,
    # QR y leyendas) no tiene casilla.
    cpe_print_terms = fields.Boolean(
        string='Términos y condiciones', default=True,
        help='Sección «Términos y condiciones» al final, con el campo del mismo nombre de la factura.')
    cpe_print_gloss = fields.Boolean(
        string='Glosa', default=True,
        help='Glosa de la factura, bajo el importe en letras (en el ticket, antes del usuario).')
    cpe_print_bank_accounts = fields.Boolean(
        string='Cuentas bancarias', default=True,
        help='Tabla con las cuentas bancarias de la compañía.')
    cpe_print_product_code = fields.Boolean(
        string='Código del producto', default=True,
        help='Columna «Código» (referencia interna) en el detalle.')
    cpe_print_sale_order = fields.Boolean(
        string='Pedido de venta', default=True,
        help='Número del pedido de venta de origen.')
    cpe_print_customer_po = fields.Boolean(
        string='Orden de compra del cliente', default=True,
        help='Orden de compra externa (O/C) del cliente.')
    cpe_print_salesperson = fields.Boolean(
        string='Vendedor', default=True,
        help='Vendedor de la factura (en el ticket, el usuario).')
    cpe_print_payment_term = fields.Boolean(
        string='Condición de pago', default=True,
        help='Nombre del plazo de pago. La forma de pago (contado o crédito) y las cuotas se imprimen siempre.')

    def _register_hook(self):
        """Paquete 14 de CREVAL, CR-122: la hoja de estilos por compañía con las
        reglas del comprobante (``cpe_company_style``). Odoo solo la rehace al
        cambiar el diseño, y mientras se actualiza un módulo aún no ve las
        plantillas que heredan de la suya: se rehace con todo cargado. Si no
        cambia, no escribe."""
        super()._register_hook()
        self._update_asset_style()


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    active_fep_signatures = fields.Boolean(
        related='company_id.active_fep_signatures', readonly=False)
    company_eslogan_pdf = fields.Text(
        related='company_id.company_eslogan_pdf', readonly=False)
    represent_id = fields.Many2one(
        related='company_id.represent_id', readonly=False)
    cpe_min_detail_lines = fields.Integer(
        related='company_id.cpe_min_detail_lines', readonly=False)
    cpe_print_terms = fields.Boolean(related='company_id.cpe_print_terms', readonly=False)
    cpe_print_gloss = fields.Boolean(related='company_id.cpe_print_gloss', readonly=False)
    cpe_print_bank_accounts = fields.Boolean(
        related='company_id.cpe_print_bank_accounts', readonly=False)
    cpe_print_product_code = fields.Boolean(
        related='company_id.cpe_print_product_code', readonly=False)
    cpe_print_sale_order = fields.Boolean(related='company_id.cpe_print_sale_order', readonly=False)
    cpe_print_customer_po = fields.Boolean(related='company_id.cpe_print_customer_po', readonly=False)
    cpe_print_salesperson = fields.Boolean(related='company_id.cpe_print_salesperson', readonly=False)
    cpe_print_payment_term = fields.Boolean(
        related='company_id.cpe_print_payment_term', readonly=False)
