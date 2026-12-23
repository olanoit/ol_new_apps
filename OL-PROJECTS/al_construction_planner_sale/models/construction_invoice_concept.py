# -*- coding: utf-8 -*-
"""Forma y concepto de la factura elegidos al facturar (paquete 27 de CREVAL,
CR-209).

La forma del contrato es la propuesta; quien factura elige otra para esa
factura en la ventana «Crear factura»: por partida, una línea con el texto de
la plantilla o una línea con un concepto escrito a mano. La valorización
guarda la forma usada y el concepto."""
from odoo import fields, models
from odoo.exceptions import UserError

INVOICE_FORMS = [
    ('by_partida', 'Por partida'),
    ('single', 'Una línea con el texto de la plantilla'),
    ('manual', 'Una línea con concepto escrito a mano'),
]
# Descripción del ítem en el comprobante electrónico: «an..500», Anexo VII de
# la R.S. 114-2019/SUNAT. La localización la envía completa, con los saltos de
# línea como espacios.
CONCEPT_MAX_LENGTH = 500


class ConstructionValuation(models.Model):
    _inherit = 'construction.valuation'

    invoice_form_used = fields.Selection(
        INVOICE_FORMS, string='Forma usada en la factura', readonly=True, copy=False,
        help='La que eligió quien facturó; el contrato conserva la suya.')
    invoice_concept = fields.Text(
        string='Concepto de la factura', readonly=True, copy=False,
        help='El que escribió a mano quien facturó.')

    def _construction_contract_invoice_form(self):
        """La forma que propone el contrato o la compañía."""
        return super()._construction_invoice_form()

    def _construction_invoice_form(self):
        """La elegida en «Crear factura», la usada en la factura vigente o la
        del contrato, en ese orden."""
        self.ensure_one()
        chosen = self.env.context.get('construction_invoice_form')
        if chosen in dict(INVOICE_FORMS):
            return chosen
        # sudo: quien ve la valorización no siempre lee la factura; solo se
        # mira si sigue vigente.
        if self.invoice_form_used and self.sudo().invoice_id.state in ('draft', 'posted'):
            return self.invoice_form_used
        return super()._construction_invoice_form()

    def _construction_concept_problem(self, concept):
        """Por qué el concepto no sirve para la factura, o ``False``."""
        concept = (concept or '').strip()
        if not concept:
            return self.env._('Escriba el concepto de la factura.')
        if len(concept) > CONCEPT_MAX_LENGTH:
            return self.env._(
                'El concepto tiene %(count)s caracteres y el comprobante electrónico admite '
                '%(max)s: acórtelo.', count=len(concept), max=CONCEPT_MAX_LENGTH)
        return False

    def _construction_single_line_text(self):
        """El texto de la única línea: el concepto tal como se escribió, sin
        agregarle el fondo ni la amortización, o la plantilla con sus datos."""
        self.ensure_one()
        if self._construction_invoice_form() != 'manual':
            return super()._construction_single_line_text()
        concept = self.env.context.get('construction_invoice_concept') or ''
        problem = self._construction_concept_problem(concept)
        if problem:
            raise UserError(problem)
        return concept.replace('\r\n', '\n').strip()

    def _construction_last_concept(self):
        """El último concepto que se escribió para el mismo contrato."""
        self.ensure_one()
        contract = self.contract_id or self.works_contract_id
        domain = [('invoice_concept', '!=', False)]
        if contract:
            domain += ['|', ('contract_id', '=', contract.id),
                       ('works_contract_id', '=', contract.id)]
        else:
            domain += [('sale_order_id', '=', self.sale_order_id.id)]
        return self.search(domain, order='invoice_datetime desc, id desc', limit=1).invoice_concept

    def _construction_invoice_defaults(self):
        """Con qué abre «Crear factura»: lo de la factura anulada, si la hubo;
        si no, la forma del contrato y el texto de la plantilla."""
        self.ensure_one()
        # sudo: solo se mira si la factura anterior está anulada.
        cancelled = self.invoice_form_used and self.sudo().invoice_id.state == 'cancel'
        form = self.invoice_form_used if cancelled else self._construction_contract_invoice_form()
        concept = self.invoice_concept if cancelled else False
        if not concept:
            try:
                concept = self._construction_template_text()
            except UserError:
                # Falta un dato de la plantilla: se escribe el concepto completo.
                concept = False
        return {'invoice_form': form, 'concept': concept}

    # ------------------------------------------------------------------
    # Detracción: con una sola línea la decide el producto de la factura
    # ------------------------------------------------------------------
    def _construction_detraction_check(self):
        """(mensaje, falta) sobre el tipo de detracción del producto de la
        factura, o ``(False, False)`` si no corresponde: contrato sin
        detracción, factura por partida o base sin la localización."""
        self.ensure_one()
        Move = self.env['account.move']
        contract = self._construction_terms_contract_for_invoice()
        pct = self.detraction_pct or contract.detraction_pct
        product = self.company_id.construction_invoice_product_id
        if not pct or self._construction_invoice_form() == 'by_partida' or not product \
                or not hasattr(Move, '_l10n_pe_product_detraction_percent'):
            return False, False
        if not Move._l10n_pe_product_detraction_percent(product):
            return self.env._(
                'El contrato tiene detracción de %(pct)s %% y el producto de la factura «%(product)s» '
                'no tiene tipo de detracción: la factura saldría sin ella. Asígnelo en la ficha del '
                'producto.', pct='%g' % pct, product=product.display_name), True
        dtype = product.product_tmpl_id._l10n_pe_detraction_type()
        return self.env._('El producto de la factura tiene tipo de detracción: %s.',
                          ('%s %s' % (dtype.code, dtype.name)) if dtype else
                          '%g %%' % Move._l10n_pe_product_detraction_percent(product)), False

    def _construction_invoice_review(self, vals_list, invoice_date):
        review = super()._construction_invoice_review(vals_list, invoice_date)
        message, missing = self._construction_detraction_check()
        if missing:
            review['problems'].append(message)
        return review

    def _construction_after_invoice(self, invoice):
        """La valorización guarda la forma y el concepto con que se facturó."""
        res = super()._construction_after_invoice(invoice)
        if self.invoice_form_used == 'manual':
            self.message_post(body=self.env._(
                'Concepto de la factura escrito por %(user)s: %(concept)s',
                user=self.env.user.name, concept=self.invoice_concept))
        return res

    def _construction_invoice_trace(self, invoice):
        vals = super()._construction_invoice_trace(invoice)
        form = self._construction_invoice_form()
        return dict(vals, invoice_form_used=form,
                    invoice_concept=self._construction_single_line_text()
                    if form == 'manual' else False)
