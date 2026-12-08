# -*- coding: utf-8 -*-
from odoo import fields, models


class AccountReport(models.Model):
    _inherit = 'account.report'

    l10n_pe_exclude_closing = fields.Selection(
        [('journal', 'Todos los asientos de los diarios de cierre'),
         ('balance', 'Solo el cierre y la reapertura del balance')],
        string='Sin asientos de cierre (PE)',
        help='Asientos de cierre que el informe no cuenta; siguen en el Libro '
             'diario y en el Libro mayor.\n'
             '* Todos: para los informes del ejercicio (Estado de resultados, '
             'hoja de trabajo), que saldrían en cero después del cierre.\n'
             '* Solo el balance: para el Balance, que así muestra el resultado '
             'ya trasladado a la 59 y no queda en cero al 31/12.')

    def _init_options_l10n_pe_exclude_closing(self, options, previous_options):
        # get_options() arma las opciones desde cero en cada llamada, así que
        # el dominio no se acumula. Las variantes se reenrutan antes de este
        # inicializador: self ya es la variante peruana.
        if self.l10n_pe_exclude_closing == 'journal':
            condition = ('journal_id.l10n_pe_journal_kind', '!=', 'closing')
        elif self.l10n_pe_exclude_closing == 'balance':
            condition = ('move_id.l10n_pe_closing_step', 'not in', ('balance', 'reopening'))
        else:
            return
        options['forced_domain'] = [*options.get('forced_domain', []), condition]

    def _l10n_pe_place_line_after(self, line_xmlid, previous_xmlid):
        """Pone la línea ``line_xmlid`` justo detrás de ``previous_xmlid``.

        Las líneas de l10n_pe_reports no traen secuencia y el informe las
        recorre por (secuencia, id): una línea añadida por otro módulo sale al
        final, debajo del total de Patrimonio y Pasivos, aunque su padre esté
        arriba. Se numeran las líneas en su orden actual y la nueva se coloca
        detrás de su hermana.
        """
        line = self.env.ref(line_xmlid, raise_if_not_found=False)
        previous = self.env.ref(previous_xmlid, raise_if_not_found=False)
        if not line or not previous:
            return
        lines = line.report_id.line_ids.sorted(lambda l: (l.sequence or 0, l.id)) - line
        for index, report_line in enumerate(lines, start=1):
            report_line.sequence = index * 10
        line.sequence = previous.sequence + 5
