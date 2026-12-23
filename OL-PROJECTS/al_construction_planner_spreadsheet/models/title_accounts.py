# -*- coding: utf-8 -*-
"""Paquete 22 de CREVAL, CR-169: «Cuentas de catálogo de los títulos» desde la
hoja de presupuesto o la de planificación."""
from odoo import models
from odoo.exceptions import UserError

from odoo.addons.al_construction_planner.models.common import Collector


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    def _get_spreadsheet_metadata(self, access_token=None):
        data = super()._get_spreadsheet_metadata(access_token)
        # sudo: solo dice si los niveles de la obra usan catálogo.
        document_sudo = self.sudo()
        order_sudo = document_sudo.construction_sale_order_id or \
            document_sudo.construction_project_id.construction_sale_order_id
        data['construction_catalog_levels'] = bool(
            order_sudo and document_sudo._construction_by_levels()
            and document_sudo._construction_levels_wizard()._catalog_levels())
        return data

    def _construction_levels_wizard(self):
        order = self._construction_order()
        return self.env['construction.budget.book.wizard'].new({
            'sale_order_id': order.id,
            'project_id': (self.construction_project_id or order.project_id).id})

    def action_construction_validate(self, sheets):
        pending = Collector()
        result = super(DocumentsDocument, self.with_context(
            construction_catalog_pending=pending)).action_construction_validate(sheets)
        result['catalog_titles'] = len(pending)
        return result

    def construction_catalog_titles(self, sheets):
        """Los títulos de los niveles en modo Catálogo y las cuentas de cada uno.

        :return: ``{'titles': [{'item', 'items', 'name', 'level', 'depth',
            'account', 'suggested'}], 'choices': {nivel: [{'value', 'label',
            'text'}]}}``; ``text`` es lo que se escribe en la hoja.
        """
        self.ensure_one()
        self.check_access('read')
        wizard = self._construction_book_wizard(
            self._construction_sheets_to_book(sheets)).with_context(
            construction_validate_only=True)
        book, _errors, _warnings = wizard._parse()
        company = wizard.company_id or self.env.company
        Alias, Task = self.env['construction.level.account.alias'], wizard.env['project.task']
        choices, accounts = {}, {}
        for depth, level in wizard._catalog_levels().items():
            accounts[depth] = level._construction_catalog_accounts(company)
            choices[depth] = [{
                'value': account.id, 'label': ' · '.join(filter(None, [account.name, account.code])),
                # El nombre, si la hoja encuentra con él esta cuenta; si no, el código.
                'text': account.name if Task._construction_catalog_account(
                    level, account.name) == account else account.code or account.name,
            } for account in accounts[depth]]
        titles = []
        for title in wizard._catalog_titles(book):
            if not title['items']:
                continue
            depth, level = title['depth'], title['level']
            suggested = Alias.browse() if title['account'] else Alias.with_env(
                wizard.env)._construction_suggest(level, title['name'], accounts[depth], company)
            titles.append({
                'item': title['code'], 'items': title['items'], 'name': title['name'],
                'level': '%s (N%s)' % (level.name, depth + 1), 'depth': depth,
                'account': title['account'].id or False, 'suggested': suggested.id or False,
                'label': title['account'].name or '',
            })
        wizard.unlink()
        return {'titles': titles, 'choices': choices}

    def construction_catalog_remember(self, values):
        """Guarda la cuenta de cada título para los próximos presupuestos.

        :param values: ``[{'depth', 'name', 'account'}]``.
        """
        self.ensure_one()
        self.check_access('write')
        wizard = self._construction_levels_wizard()
        company = wizard.company_id or self.env.company
        levels = wizard._catalog_levels()
        # sudo: quien cotiza deja su elección sin administrar la configuración;
        # solo se guardan cuentas del catálogo del nivel.
        Alias_sudo = self.env['construction.level.account.alias'].sudo()
        for value in values:
            level = levels.get(value['depth'])
            account = level and level.sudo()._construction_catalog_accounts(company).filtered(
                lambda one, value=value: one.id == value['account'])
            if not account:
                raise UserError(self.env._('La cuenta elegida no es del catálogo de ese nivel.'))
            Alias_sudo._construction_remember(level.sudo(), value['name'], account, company)
        return True


class ConstructionBudgetBookWizard(models.TransientModel):
    _inherit = 'construction.budget.book.wizard'

    def _from_worksheet(self):
        return bool(self.spreadsheet_id) and self.spreadsheet_id._construction_by_levels()
