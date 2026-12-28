# -*- coding: utf-8 -*-
"""Lo que Ventas agrega a «Cargar desde Project» (paquete 30 de CREVAL, CR-225):
lo que va fuera de la venta y la ventana «Homologar partidas»."""
from odoo import models

from odoo.addons.al_construction_planner.models.construction_project_compare import Comparison
from odoo.addons.al_construction_planner.models.construction_project_load import next_item


class ConstructionProjectLoad(models.Model):
    _inherit = 'construction.project.load'

    def _measured_values(self, comparison, row, parent, item, values):
        values = super()._measured_values(comparison, row, parent, item, values)
        values['construction_out_of_sale'] = row['what'] == 'outside'
        divided = any(other.get('create') and other['what'] == 'sub' and other['holder'] is row
                      for other in comparison.rows)
        if row['what'] == 'outside' and not divided \
                and self.project_id.construction_level_template_id.apu_any_level:
            values['construction_has_apu'] = True
        return values

    def _homologation_wizard(self):
        """El que ya homologa las hojas; no se guarda."""
        return self.env['construction.budget.book.wizard'].new({
            'project_id': self.project_id.id,
            'company_id': (self.project_id.company_id or self.env.company).id,
            'currency_id': (self.project_id.company_id or self.env.company).currency_id.id})

    def _homologation_rows(self, comparison):
        return [row for row in comparison.rows if row.get('homologate')
                and row['kind'] != 'refused' and comparison._applies(row)]

    def homologation_data(self):
        """Las partidas nuevas del archivo que el catálogo no reconoce."""
        self._checked()
        comparison = Comparison(self)
        titles, issues, codes = {}, [], self._used_items()
        for row in self._homologation_rows(comparison):
            holder = row['holder'] if row['what'] == 'outside' else False
            code = self._code_of(comparison, holder) if holder else ''
            if code:
                titles[code] = comparison.by_id[holder].name
                parent = comparison.by_id[holder].parent_id
                titles.setdefault(code[:2], parent.name or '')
            # El código que recibirá al aplicar.
            item = next_item(codes, code) if code else ''
            codes.add(item)
            issues.append({
                'kind': 'answer', 'sheet': 'PLAN', 'row': row['number'],
                'item': item, 'name': row['name'], 'uom': None,
                'reason': ''})
        return self._homologation_wizard()._homologation_data(
            {'catalog_issues': issues, 'titles': titles, 'partidas': []})

    def homologation_apply(self, answers):
        """Guarda las respuestas y compara otra vez."""
        self._checked()
        wizard = self._homologation_wizard()
        wizard._homologation_apply(answers)
        company = self.project_id.company_id or self.env.company
        found = {}
        for row in self._homologation_rows(Comparison(self)):
            # Aprobada o propuesta: la elegida o la que se acaba de pedir.
            record, _match = self.env['construction.partida']._construction_match(
                row['name'], None, wizard._homologation_partner(), company, similar=False)
            if record:
                found[row['id']] = {'partida_id': record.id}
        self._store_answers(found)
        return self._payload()
