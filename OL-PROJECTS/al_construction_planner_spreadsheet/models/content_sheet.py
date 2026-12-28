# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-185: «Validar» y el envío del plan con la regla
única de «completo»."""
from odoo import models
from odoo.tools import formatLang

from .budget_sheet import CRONOGRAMA
from .plan_to_sheet import FIELD_KEYS

AMOUNTS_GROUP = 'al_construction_planner.group_planner_amounts'


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    def _construction_validate_budget(self, sheets):
        """Lo que falta por parte, después de los errores de siempre. Deja en
        el contexto (``construction_content``) lo que pinta la ventana."""
        found = self.env.context.get('construction_content')
        if found is None or self.construction_budget_role != 'plan':
            return super()._construction_validate_budget(sheets)
        wizard = self._construction_book_wizard(sheets, 'plan')
        if not wizard._content_applies():
            wizard.unlink()
            return super()._construction_validate_budget(sheets)
        book, errors, warnings = wizard.with_context(construction_validate_only=True)._parse()
        # Una partida por homologar o aprobar no impide leer lo demás.
        pending = self._construction_homologation_issues(wizard, book)
        issues = self._construction_book_issues(errors + pending, warnings)
        # Con un error en el libro, un APU o un insumo puede no haberse leído.
        if not errors:
            issues += self._construction_content_issues(wizard, book, found)
        wizard.unlink()
        return issues

    def _construction_content_issues(self, wizard, book, found):
        project = wizard.project_id
        rows = wizard._content_rows(book)
        content = project._construction_content_evaluate(rows)
        blocking, warnings = project._construction_content_split(content)
        headers = {key: header for key, header, _kind, _width in CRONOGRAMA}
        labels = project._construction_part_labels()
        plan, issues = book.get('plan') or {}, []
        for kind, entries in (('error', blocking), ('warning', warnings)):
            for issue in entries:
                issues.append((
                    'PLAN', (plan.get(issue['key']) or {}).get('row') or 0,
                    headers[FIELD_KEYS.get(issue['field'], 'name')],
                    '%s · %s: %s' % (labels[issue['part']], ' '.join(
                        filter(None, [issue['item'], issue['name']])), issue['text']), kind))
        amounts = self.env.user.has_group(AMOUNTS_GROUP)
        parents = {row['parent'] for row in rows if row['parent']}
        money = lambda value: formatLang(  # noqa: E731
            self.env, value, currency_obj=wizard.currency_id)
        outside = [row for row in rows if row['outside']]
        clean = lambda entries: [{  # noqa: E731
            **{key: entry[key] for key in ('part', 'item', 'name', 'text')},
            'cell': {'item': entry['item'], 'key': FIELD_KEYS.get(entry['field'], 'name'),
                     'apu': entry['field'] in ('materials', 'labor')}} for entry in entries]
        found.update({
            'blocking': [dict(entry, part_name=labels[entry['part']])
                         for entry in clean(blocking)],
            'warnings': [dict(group, rows=clean(group['rows']))
                         for group in project._construction_content_groups(warnings)],
            'partidas': len(content['partidas']), 'outside_count': len(outside),
            'cost': money(sum(row['cost'] for row in rows if row['key'] not in parents))
            if amounts else False,
            'outside': [' · '.join(filter(None, [
                '%s %s' % (row['item'], row['name']),
                '%s %s' % (formatLang(self.env, row['qty'], digits=2), row['uom']),
                money(row['cost']) if amounts else ''])) for row in outside]})
        return issues

    def action_construction_validate(self, sheets):
        found = {}
        result = super(DocumentsDocument, self.with_context(
            construction_content=found)).action_construction_validate(sheets)
        # Lo que decide la ventana del envío; vacío en las demás hojas.
        result['content'] = found or False
        return result
