# -*- coding: utf-8 -*-
"""Texto de la factura de la valorización (paquete 22 de CREVAL, CR-173):
avance, avance acumulado, corte y valorizado, texto propio del contrato de
obra y ejemplo en Ajustes."""
from datetime import date
from string import Formatter

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang

from .construction_valuation import DEFAULT_INVOICE_TEXT, DONE_STATES

# Las nueve variables, en el orden de la ayuda de Ajustes.
INVOICE_TEXT_VARIABLES = (
    'numero', 'obra', 'os', 'fondo', 'amortizacion', 'avance', 'avance_acumulado', 'corte',
    'valorizado')


class ConstructionContract(models.Model):
    _inherit = 'construction.contract'

    invoice_text = fields.Char(
        string='Texto de la factura', tracking=True,
        help='Con «Una línea por valorización». Vacío: el de la compañía (Ajustes › Planificación '
             'de obra). Admite {numero}, {obra}, {os}, {fondo}, {amortizacion}, {avance}, '
             '{avance_acumulado}, {corte} y {valorizado}.')


class ConstructionValuation(models.Model):
    _inherit = 'construction.valuation'

    def _construction_contract_partidas(self):
        """Las partidas del contrato: sin el pie del presupuesto y sin las
        líneas de los cambios de obra (adicionales y deductivos), que se miden
        aparte del avance del contrato."""
        self.ensure_one()
        lines = self.sale_order_id.order_line.filtered(
            lambda l: not l.display_type and not l.is_downpayment
            and not l._construction_is_footer())
        changes = self.env['construction.change.order'].search([
            ('sale_line_id', 'in', lines.ids)])
        return lines - changes.sale_line_id

    def _construction_contract_progress(self):
        """Avance del periodo y acumulado del contrato, como fracción: lo
        confirmado de sus partidas entre el precio total de esas partidas."""
        self.ensure_one()
        # sudo: contabilidad factura sin ver siempre toda la venta ni las
        # demás valorizaciones de la obra; solo se suman sus importes.
        valuation_sudo = self.sudo()
        partidas_sudo = valuation_sudo._construction_contract_partidas()
        total = sum(line._construction_price(self.cutoff_date, self.currency_id)
                    for line in partidas_sudo)
        if not total:
            return 0.0, 0.0

        def confirmed(valuation):
            return sum(valuation.line_ids.filtered(
                lambda l: l.sale_line_id in partidas_sudo).mapped('amount_confirmed'))
        previous_sudo = valuation_sudo.search([
            ('sale_order_id', '=', valuation_sudo.sale_order_id.id),
            ('state', 'in', DONE_STATES),
            ('id', '!=', self.id), ('cutoff_date', '<=', self.cutoff_date),
        ]).filtered(lambda v: (v.cutoff_date, v.id) < (self.cutoff_date, self.id))
        before = 0.0
        for valuation in previous_sudo:
            amount = confirmed(valuation)
            if valuation.currency_id != self.currency_id:
                # Valorización anterior al paquete 16, en moneda de la compañía.
                amount = valuation.currency_id._convert(
                    amount, self.currency_id, self.company_id, valuation.cutoff_date)
            before += amount
        period = confirmed(valuation_sudo)
        return period / total, (before + period) / total

    def _construction_invoice_text_values(self):
        """``{variable: (valor, mensaje si falta)}``."""
        self.ensure_one()
        contract = self._construction_terms_contract_for_invoice()
        period, cumulative = self._construction_contract_progress()
        return {
            'numero': ('%s' % self.sequence_number, False),
            'obra': (self.project_id.name or '', False),
            'os': (contract.client_order_ref or '', self.env._(
                'Falta la O.S. del cliente: llénela en el contrato %s.',
                contract.display_name or '')),
            'fondo': (formatLang(self.env, self.amount_guarantee), False),
            'amortizacion': (formatLang(self.env, self.amount_amortization), False),
            'avance': ('%.2f %%' % (period * 100.0), False),
            'avance_acumulado': ('%.2f %%' % (cumulative * 100.0), False),
            'corte': (self.cutoff_date.strftime('%d/%m/%Y') if self.cutoff_date else '', False),
            'valorizado': (formatLang(self.env, self.amount_confirmed), False),
        }

    @api.model
    def _construction_fill_invoice_text(self, template, values, where):
        """La plantilla con sus datos. Una variable que no existe o un dato
        vacío lo dice, con el lugar donde se corrige (``where``)."""
        text = template
        for _literal, field, _spec, _conv in Formatter().parse(template):
            if field is None:
                continue
            if field not in values:
                raise UserError(self.env._(
                    'La plantilla del texto de la factura usa {%(field)s}, que no existe. Se '
                    'corrige en %(where)s.', field=field, where=where))
            value, message = values[field]
            if not value:
                raise UserError(message or self.env._('Falta el dato {%s} de la factura.', field))
            text = text.replace('{%s}' % field, value)
        return text

    def _construction_template_text(self):
        """La plantilla del contrato o de la compañía con sus datos."""
        self.ensure_one()
        template, where = self._construction_invoice_template()
        return self._construction_fill_invoice_text(
            template, self._construction_invoice_text_values(), where)

    def _construction_invoice_template(self):
        """(plantilla, dónde se corrige): la del contrato de obra o la de la
        compañía."""
        self.ensure_one()
        contract = self._construction_terms_contract_for_invoice()
        if contract.invoice_text:
            return contract.invoice_text, self.env._('el contrato %s', contract.display_name)
        return (self.company_id.construction_invoice_text or DEFAULT_INVOICE_TEXT,
                self.env._('Ajustes › Planificación de obra'))


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_invoice_text_example = fields.Char(
        string='Ejemplo del texto', compute='_compute_construction_invoice_text_example')

    @api.depends('construction_invoice_text')
    def _compute_construction_invoice_text_example(self):
        Valuation = self.env['construction.valuation']
        values = {
            'numero': '2', 'obra': self.env._('Edificio Los Álamos'), 'os': 'OS-1045',
            'fondo': formatLang(self.env, 600.0), 'amortizacion': formatLang(self.env, 2400.0),
            'avance': '30.00 %', 'avance_acumulado': '75.00 %',
            'corte': date(2027, 1, 31).strftime('%d/%m/%Y'),
            'valorizado': formatLang(self.env, 12000.0),
        }
        values = {name: (values[name], False) for name in INVOICE_TEXT_VARIABLES}
        for settings in self:
            try:
                settings.construction_invoice_text_example = \
                    Valuation._construction_fill_invoice_text(
                        settings.construction_invoice_text or DEFAULT_INVOICE_TEXT, values,
                        self.env._('Ajustes › Planificación de obra'))
            except UserError as error:
                settings.construction_invoice_text_example = error.args[0]
            except ValueError:
                settings.construction_invoice_text_example = self.env._(
                    'Revise las llaves del texto: cada variable va entre { y }.')
