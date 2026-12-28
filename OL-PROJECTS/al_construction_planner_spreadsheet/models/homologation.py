# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-226: «Homologar partidas» en la hoja de presupuesto y
en la de planificación, y lo que «Validar» dice de las partidas por aprobar."""
from odoo import api, models

from .budget_sheet import CRONOGRAMA
from .project_project import PARTIDA_LIST


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    def _get_spreadsheet_metadata(self, access_token=None):
        data = super()._get_spreadsheet_metadata(access_token)
        # sudo: solo dice si la compañía de la hoja presupuesta con el catálogo.
        document_sudo = self.sudo()
        order_sudo = document_sudo.construction_sale_order_id or \
            document_sudo.construction_project_id.construction_sale_order_id
        company = document_sudo.construction_project_id.company_id or order_sudo.company_id
        data['construction_homologates'] = bool(
            document_sudo.construction_sheet_kind == 'budget' and order_sudo and company
            and self.env['construction.partida']._construction_homologation_applies(company))
        return data

    def _construction_homologation_issues(self, wizard, book):
        """Los pendientes del catálogo como errores de «Validar». Deja en el
        contexto (``construction_homologation``) lo que pintan las ventanas."""
        errors = wizard._homologation_errors(book)
        found = self.env.context.get('construction_homologation')
        if found is not None and 'catalog_issues' in book:
            # Validar pone al día la solicitud: metrado, costo o su retiro.
            wizard._homologation_sync(book)
            if errors:
                found.update(wizard._homologation_data(book))
        plan_name = next(header for key, header, _kind, _width in CRONOGRAMA if key == 'name')
        return [(sheet, row, plan_name if sheet == 'PLAN' else column, message)
                for sheet, row, column, message in errors]

    def action_construction_validate(self, sheets):
        found = {}
        result = super(DocumentsDocument, self.with_context(
            construction_homologation=found)).action_construction_validate(sheets)
        result['homologation'] = self._construction_homologation_places(found, sheets)
        if self.construction_sheet_kind == 'budget':
            # Las aprobadas o unidas desde la última vez, sin «Traer de Odoo».
            result['partidas'] = self._construction_partida_list()
        return result

    @api.model
    def _construction_homologation_places(self, found, sheets):
        """Los mismos datos con la pestaña y la fila que ve la persona."""
        if not found:
            return False
        if self._construction_by_levels():
            Project = self.env['project.project']
            for entry in [place for row in found['rows'] for place in row['places']] \
                    + found['pending']:
                entry['sheet'], entry['row'] = Project._construction_sheet_place(
                    sheets, entry['sheet'], entry['row'])
        return found

    def _construction_partida_list(self):
        """La lista de partidas de LISTAS, con sus encabezados."""
        if not self.env['construction.partida']._construction_catalog_active():
            return False
        from .budget_sheet import PARTIDA_PICK_LIST
        Project = self.env['project.project']
        order = self._construction_order()
        project = self.construction_project_id or order.project_id
        levels = self._construction_by_levels()
        rows = Project._construction_partida_rows(
            project.company_id or order.company_id or self.env.company,
            order.partner_id or project.partner_id)
        if levels:
            rows = Project._construction_partida_pick_rows(rows)
        return {'headers': [header for _key, header in (
                    PARTIDA_PICK_LIST if levels else PARTIDA_LIST)],
                'rows': [[str(value or '') for value in row] for row in rows]}

    def _construction_homologation_wizard(self, sheets):
        self.check_access('write')
        return self._construction_book_wizard(
            self._construction_sheets_to_book(sheets),
            'plan' if self.construction_budget_role == 'plan' else 'budget').with_context(
            construction_validate_only=True)

    def construction_homologation(self, sheets):
        """Menú «Homologar partidas»: las filas que esperan respuesta."""
        self.ensure_one()
        wizard = self._construction_homologation_wizard(sheets)
        book, _errors, _warnings = wizard._parse()
        data = wizard._homologation_data(book)
        wizard.unlink()
        return self._construction_homologation_places(data, sheets)

    def construction_homologation_apply(self, sheets, answers):
        """«Continuar»: guarda alias y propuestas.

        :return: ``{'values': {clave: lo que se escribe en la fila},
            'partidas': la lista de LISTAS}``
        """
        self.ensure_one()
        wizard = self._construction_homologation_wizard(sheets)
        values = wizard._homologation_apply(answers)
        # El metrado y el costo que ya tenga la fila, para quien aprueba.
        book, _errors, _warnings = wizard._parse()
        wizard._homologation_sync(book, withdraw=False)
        wizard.unlink()
        return {'values': values, 'partidas': self._construction_partida_list()}

    def construction_homologation_search(self, term):
        self.ensure_one()
        self.check_access('read')
        order = self._construction_order()
        company = self.construction_project_id.company_id or order.company_id or self.env.company
        return self.env['construction.budget.book.wizard'].homologation_search(
            term, company.id, order.partner_id.id)

    def construction_homologation_remind(self, partida_ids):
        """«Recordar a quien aprueba»."""
        self.ensure_one()
        self.check_access('write')
        partidas = self.env['construction.budget.book.wizard']._homologation_remind(partida_ids)
        return ', '.join(dict.fromkeys(
            partida._construction_pending_who() for partida in partidas))


class ConstructionBudgetBookWizard(models.TransientModel):
    _inherit = 'construction.budget.book.wizard'

    def _homologation_from_sheet(self):
        return bool(self.spreadsheet_id) or super()._homologation_from_sheet()
