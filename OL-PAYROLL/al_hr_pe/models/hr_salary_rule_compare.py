# -*- coding: utf-8 -*-
"""«Comparar con el módulo»: la fórmula del módulo y la de la base lado a
lado, con las líneas distintas resaltadas (paquete 2 de nómina, AC-03)."""
from difflib import SequenceMatcher

from markupsafe import Markup, escape

from odoo import api, fields, models

from .hr_salary_rule_module import normalize_code


def _highlighted(lines, changed):
    rows = []
    for index, line in enumerate(lines):
        css = 'd-block bg-warning-subtle' if index in changed else 'd-block'
        rows.append(Markup('<span class="%s">%s</span>') % (css, escape(line) or Markup('&#160;')))
    # pre-wrap: una línea de 100 caracteres se lee sin desplazamiento
    # horizontal en la mitad de la ventana.
    return Markup('<pre class="mb-0 p-2 bg-light border rounded" '
                  'style="white-space: pre-wrap; font-size: 12px;">%s</pre>') % Markup('').join(rows)


def diff_html(left, right):
    """Dos bloques HTML con las líneas que no coinciden resaltadas."""
    left_lines, right_lines = left.splitlines(), right.splitlines()
    left_changed, right_changed = set(), set()
    matcher = SequenceMatcher(None, left_lines, right_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != 'equal':
            left_changed.update(range(i1, i2))
            right_changed.update(range(j1, j2))
    return (_highlighted(left_lines, left_changed),
            _highlighted(right_lines, right_changed))


class L10nPeSalaryRuleCompare(models.TransientModel):
    _name = 'l10n_pe.salary.rule.compare'
    _description = 'Comparar una regla salarial con el módulo'

    rule_id = fields.Many2one('hr.salary.rule', string='Regla', required=True,
                              ondelete='cascade')
    rule_state = fields.Selection(related='rule_id.l10n_pe_module_state')
    subtitle = fields.Char(compute='_compute_comparison')
    module_html = fields.Html(string='Fórmula del módulo', sanitize=False,
                              compute='_compute_comparison')
    base_html = fields.Html(string='Fórmula de la base', sanitize=False,
                            compute='_compute_comparison')
    can_reapply = fields.Boolean(compute='_compute_comparison')

    @staticmethod
    def _text(amount, condition, show_condition):
        if not show_condition:
            return normalize_code(amount)
        return '# Condición\n%s\n\n# Fórmula\n%s' % (
            normalize_code(condition), normalize_code(amount))

    @api.depends('rule_id')
    def _compute_comparison(self):
        for wizard in self:
            rule = wizard.rule_id
            restored = bool(rule.l10n_pe_restored_date)
            if restored:
                base_amount = rule.l10n_pe_saved_amount_code
                base_condition = rule.l10n_pe_saved_condition_code
                when, who = rule.l10n_pe_saved_write_date, rule.l10n_pe_saved_write_uid
                prefix = 'Fórmula de la base guardada antes de la actualización del %s.' % (
                    fields.Datetime.context_timestamp(wizard, rule.l10n_pe_restored_date
                                                       ).strftime('%d/%m/%Y'))
            else:
                base_amount, base_condition = rule.amount_python_compute, rule.condition_python
                when, who = rule.write_date, rule.write_uid
                prefix = 'Fórmula vigente en la base.'
            show_condition = bool(rule.l10n_pe_module_condition_code) and (
                normalize_code(base_condition) != rule.l10n_pe_module_condition_code)
            module_text = self._text(rule.l10n_pe_module_amount_code,
                                     rule.l10n_pe_module_condition_code, show_condition)
            base_text = self._text(base_amount, base_condition, show_condition)
            wizard.module_html, wizard.base_html = diff_html(module_text, base_text)
            wizard.subtitle = '%s Modificada por %s el %s.' % (
                prefix, who.name or '—',
                fields.Datetime.context_timestamp(wizard, when).strftime('%d/%m/%Y')
                if when else '—')
            wizard.can_reapply = restored and bool(
                rule.l10n_pe_saved_amount_code or rule.l10n_pe_saved_condition_code)

    def action_reapply(self):
        self.ensure_one()
        self.rule_id.action_l10n_pe_reapply_saved_formula()
        return {'type': 'ir.actions.act_window_close'}
