# -*- coding: utf-8 -*-
"""Paquete 22 de CREVAL, CR-172: al validar la hoja, las unidades sin
equivalencia se eligen en una ventana."""
from odoo import models

from odoo.addons.al_construction_planner.models.common import Collector


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    def action_construction_validate(self, sheets):
        unknown = Collector()
        result = super(DocumentsDocument, self.with_context(
            construction_unknown_uoms=unknown)).action_construction_validate(sheets)
        Book = self.env['construction.budget.book.wizard']
        result['unknown_uoms'] = Book._uom_unknown(
            Book._uom_partida_rows(unknown), self._construction_uom_company()) if unknown else []
        return result

    def _construction_uom_company(self):
        return self._construction_order().company_id or self.company_id or self.env.company

    def construction_uom_choices(self):
        """Las unidades de Odoo: ``[{'value', 'label'}]``."""
        self.check_access('read')
        return [{'value': uom.id, 'label': uom.name} for uom in self.env['uom.uom'].search([])]

    def construction_uom_remember(self, values):
        """:param values: ``[{'text', 'uom'}]``, lo elegido en la ventana."""
        self.ensure_one()
        self.check_access('write')
        for value in values:
            self.env['construction.uom.alias']._construction_remember(
                value['text'], self.env['uom.uom'].browse(value['uom']).exists(),
                self._construction_uom_company())
        return True
