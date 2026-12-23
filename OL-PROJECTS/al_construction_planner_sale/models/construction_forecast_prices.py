# -*- coding: utf-8 -*-
"""Precios de la previsión con el pie del presupuesto (paquete 29 de CREVAL,
CR-212).

La previsión cierra en la venta sin IGV: cada partida lleva su parte de los
gastos generales, los imprevistos, la utilidad y el descuento, con el mismo
alcance que la valorización real (``_construction_sync_proportional``). Las
líneas de los cambios de obra van con su propio precio, sin pie."""
from collections import defaultdict

from odoo import fields, models
from odoo.tools.misc import formatLang


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_forecast_prices(self, day=None):
        """``{partida: precio con su parte del pie}`` de la venta de la obra,
        en la moneda de la compañía y al cambio de un solo día (hoy)."""
        self.ensure_one()
        day = day or fields.Date.context_today(self)
        partidas = self._construction_partida_lines()
        own = {line: line._construction_price(day) for line in partidas}
        prices = dict(own)
        contracted = partidas - partidas._construction_from_change()
        sections = self._construction_line_sections() \
            if self.construction_proportional_scope == 'section' else {}
        for footer in self._construction_proportional_lines():
            section = sections.get(footer)
            base = contracted.filtered(
                lambda l, s=section: s and sections.get(l) == s) or contracted
            direct = sum(own[line] for line in base)
            if not direct:
                continue
            amount = footer._construction_price(day)
            for line in base:
                prices[line] += amount * own[line] / direct
        return prices

    def _construction_undated_partidas(self, plan=None):
        """Partidas con precio y sin fechas en el plan: se suman en la última
        valorización prevista.

        :return: ``{'count', 'amount', 'amount_full', 'footer', 'text',
            'lines': [...]}`` o ``False`` si no hay."""
        self.ensure_one()
        if not self.construction_sale_order_id:
            return False
        planned = self._construction_planned_by_day(
            self._construction_progress_lines(self._construction_lines_by_partida(plan)))
        currency = (self.company_id or self.env.company).currency_id
        today = fields.Date.context_today(self)
        prices = self._construction_forecast_prices(today)
        lines = [{
            'id': line.id, 'name': line._construction_line_label(),
            'amount': currency.round(line._construction_price(today)),
            'amount_full': currency.round(prices[line]),
        } for line, by_day in planned.items()
            if not sum(by_day.values()) and not currency.is_zero(prices[line])]
        if not lines:
            return False
        roles = defaultdict(bool)
        for footer in self._construction_proportional_lines():
            if not currency.is_zero(footer._construction_price(today)):
                roles[footer.construction_line_role] = True
        names = [label.lower() for role, label in self.env['sale.order.line']._fields[
            'construction_line_role']._description_selection(self.env) if roles.get(role)]
        footer = (self.env._('%(first)s y %(last)s', first=', '.join(names[:-1]), last=names[-1])
                  if len(names) > 1 else ''.join(names))
        amount = sum(line['amount'] for line in lines)
        full = sum(line['amount_full'] for line in lines)

        def money(value):
            return formatLang(self.env, value, currency_obj=currency)

        amounts = money(amount) if not footer or currency.is_zero(full - amount) else self.env._(
            '%(amount)s (%(full)s con %(footer)s)', amount=money(amount), full=money(full),
            footer=footer)
        text = self.env._('1 partida sin fechas en el plan, por %s: se suma en la última '
                          'valorización.', amounts) if len(lines) == 1 else self.env._(
            '%(count)s partidas sin fechas en el plan, por %(amounts)s: se suman en la última '
            'valorización.', count=len(lines), amounts=amounts)
        return {'count': len(lines), 'amount': amount, 'amount_full': full, 'footer': footer,
                'text': text, 'lines': lines}
