# -*- coding: utf-8 -*-
"""Hoja con cambios sin pasar (paquete 22 de CREVAL, CR-170): la cotización dice
si lo que tiene es lo de su hoja de presupuesto."""
import json

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_datetime

from odoo.addons.al_construction_planner_sale.wizards.budget_import_wizard import _number

from .budget_sheet import FROM_SCHEDULE
from .plan_to_sheet import DATA_SHEETS
from .project_project import FOOTER_LABELS

# Lo que cambia un dato. El ancho de una columna, un color o la pestaña ERRORES
# de «Validar» no.
DATA_COMMANDS = ('CLEAR_CELL', 'CLEAR_CELLS', 'DELETE_CONTENT', 'REMOVE_COLUMNS_ROWS',
                 'MOVE_COLUMNS_ROWS', 'MOVE_RANGES', 'DELETE_SHEET')
SHEET_STATES = [
    ('none', 'Sin hoja'), ('passed', 'Pasada a la cotización'),
    ('pending', 'Con cambios sin pasar')]
POLICIES = [('warn', 'Avisar'), ('stop', 'Detener')]


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    # Al rehacer la hoja se borran sus revisiones: aquí queda lo que faltaba.
    construction_unsent_date = fields.Datetime(
        string='Última edición sin pasar', readonly=True, copy=False)

    def _construction_restart_sheet(self, data, **values):
        return super()._construction_restart_sheet(data, **dict(
            {'construction_unsent_date': self._construction_last_edit()}, **values))

    def restore_spreadsheet_version(self, revision_id, spreadsheet_snapshot):
        result = super().restore_spreadsheet_version(revision_id, spreadsheet_snapshot)
        if self.construction_sheet_kind:
            # sudo: marca del sistema; el permiso de escritura ya se comprobó.
            self.sudo().construction_unsent_date = fields.Datetime.now()
        return result

    def _construction_sheet_revisions(self):
        """(revisiones con su mensaje, uuid de las deshechas), de la primera a la
        última; también las que ya están en la copia guardada."""
        # sudo: las revisiones de la hoja solo las lee el sistema.
        revisions = [(revision, json.loads(revision.commands or '{}')) for revision in
                     self.sudo().with_context(active_test=False).spreadsheet_revision_ids.sorted('id')]
        undone = set()
        for _revision, message in revisions:
            if message.get('type') == 'REVISION_UNDONE':
                undone.add(message.get('undoneRevisionId'))
            elif message.get('type') == 'REVISION_REDONE':
                undone.discard(message.get('redoneRevisionId'))
        return revisions, undone

    def _construction_last_edit(self):
        """Fecha de la última edición de datos que no está en el último envío; o
        ``False``. Lo que se deshizo no cuenta."""
        self.ensure_one()
        document_sudo = self.sudo()
        since = document_sudo.construction_send_date
        carried = document_sudo.construction_unsent_date
        dates = [carried] if carried and (not since or carried > since) else []
        revisions, undone = self._construction_sheet_revisions()
        edits = {revision.revision_uuid: revision.create_date for revision, message in revisions
                 if self._construction_edits_data(message.get('commands') or [])}
        for uuid, date in edits.items():
            if (not since or date > since) and uuid not in undone:
                dates.append(date)
        # Deshacer o rehacer algo que ya se había pasado también es un cambio.
        for revision, message in revisions:
            target = message.get('undoneRevisionId') or message.get('redoneRevisionId')
            if since and target in edits and edits[target] <= since < revision.create_date:
                dates.append(revision.create_date)
        return max(dates, default=False)

    @api.model
    def _construction_edits_data(self, commands):
        # Las fechas que la hoja toma del Cronograma al abrir ya están en Odoo.
        if any(command.get('content') == FROM_SCHEDULE for command in commands):
            return False
        return any(
            command.get('sheetId') in DATA_SHEETS and (
                command.get('type') in DATA_COMMANDS
                or command.get('type') == 'UPDATE_CELL' and 'content' in command)
            for command in commands)

    def _construction_changed_since_send(self):
        """¿Se escribió en las pestañas del plan después del último envío?"""
        return bool(self._construction_last_edit())

    def _construction_obra_footer(self):
        """``{concepto: %}`` de los porcentajes del pie escritos en OBRA."""
        self.ensure_one()
        data = json.loads(self.sudo()._get_spreadsheet_serialized_snapshot() or '{}')
        sheet = next((one for one in data.get('sheets', []) if one['name'] == 'OBRA'), None)
        if not sheet:
            return {}
        cells = {ref: cell.get('content', '') if isinstance(cell, dict) else cell
                 for ref, cell in sheet.get('cells', {}).items()}
        revisions, undone = self._construction_sheet_revisions()
        for revision, message in revisions:
            if not revision.active or revision.revision_uuid in undone:
                continue
            for command in message.get('commands') or []:
                if command.get('sheetId') == sheet['id'] and command.get('type') == 'UPDATE_CELL' \
                        and command.get('col') == 1 and 'content' in command:
                    cells['B%s' % (command['row'] + 1)] = command['content']
        result = {}
        for row in range(1, sheet.get('rowNumber', 60) + 1):
            label = cells.get('A%s' % row)
            pct = _number(cells.get('B%s' % row)) if label in FOOTER_LABELS else None
            if pct:
                result[label] = pct
        return result


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_pending_sheet_policy = fields.Selection(
        POLICIES, string='Hoja de presupuesto con cambios sin pasar', default='warn', required=True,
        help='Al solicitar la aprobación de una cotización o confirmarla. Avisar: sigue y queda '
             'en el historial. Detener: primero se usa «Pasar a la cotización».')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_pending_sheet_policy = fields.Selection(
        related='company_id.construction_pending_sheet_policy', readonly=False)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    construction_budget_sheet_state = fields.Selection(
        SHEET_STATES, string='Hoja de presupuesto', compute='_compute_construction_budget_sheet')
    construction_budget_sheet_warning = fields.Html(
        compute='_compute_construction_budget_sheet', sanitize=False)

    def _construction_budget_sheet(self):
        """La hoja de presupuesto de la cotización, si tiene."""
        self.ensure_one()
        # sudo: quien aprueba ve si el monto coincide con la hoja aunque no
        # tenga acceso a Documentos; no se le muestra su contenido.
        return self.env['documents.document'].sudo().search([
            ('construction_sale_order_id', '=', self._origin.id),
            ('construction_source_id', '=', False), ('construction_sheet_kind', '=', 'budget'),
            ('construction_budget_role', 'in', ('sale', False)),
            ('handler', '=', 'spreadsheet')], limit=1) if self._origin else \
            self.env['documents.document']

    @api.depends('state', 'order_line.construction_line_role', 'amount_total')
    def _compute_construction_budget_sheet(self):
        for order in self:
            sheet = order._construction_budget_sheet()
            state = warning = False
            if not sheet:
                state = 'none' if order._construction_is_budget_quote() else False
            elif not sheet._construction_last_edit():
                state = 'passed'
            else:
                state = 'pending'
                if order.state in ('draft', 'sent'):
                    footer = order._construction_missing_footer(sheet)
                    warning = Markup('<b>%s</b><br/>%s') % (
                        self.env._('La hoja de presupuesto tiene cambios que no están en esta '
                                   'cotización.'),
                        ' '.join(filter(None, [
                            self.env._('Total de la cotización: %s.',
                                       order.currency_id.format(order.amount_total)),
                            footer and self.env._('En la pestaña OBRA: %s, sin líneas en la '
                                                  'cotización.', footer)])))
            order.construction_budget_sheet_state = state
            order.construction_budget_sheet_warning = warning

    def _construction_missing_footer(self, sheet):
        """«Gastos generales 8 % y Utilidad 7 %»: lo de OBRA sin su línea."""
        self.ensure_one()
        roles = set(self.order_line.mapped('construction_line_role'))
        missing = ['%s %s %%' % (label[:-2], '%g' % round(pct, 4))
                   for label, pct in sheet._construction_obra_footer().items()
                   if FOOTER_LABELS[label] not in roles]
        if len(missing) < 2:
            return ''.join(missing)
        return self.env._('%(list)s y %(last)s', list=', '.join(missing[:-1]), last=missing[-1])

    def _construction_check_pending_sheet(self):
        """CR-170, punto 4: antes de solicitar la aprobación y de confirmar."""
        for order in self.filtered(lambda one: one.state in ('draft', 'sent')):
            sheet = order._construction_budget_sheet()
            edited = sheet and sheet._construction_last_edit()
            if not edited:
                continue
            when = lambda value: format_datetime(  # noqa: E731
                self.env, value, tz=self.env.context.get('tz') or self.env.user.tz
                or order.company_id.partner_id.tz or 'America/Lima', dt_format='dd/MM/yyyy HH:mm')
            footer = order._construction_missing_footer(sheet)
            lines = [self.env._('La hoja de presupuesto de %s tiene cambios que no están en la '
                                'cotización:', order.name)]
            if footer:
                lines.append(self.env._('• %s en OBRA, sin líneas en la cotización.', footer))
            lines.append(self.env._(
                '• Última edición de la hoja: %(edited)s. Último envío: %(sent)s.',
                edited=when(edited), sent=when(sheet.construction_send_date)
                if sheet.construction_send_date else self.env._('ninguno')))
            if order.company_id.construction_pending_sheet_policy == 'stop':
                raise UserError('\n'.join(lines) + '\n\n' + self.env._(
                    'Abra la «Hoja de presupuesto» y use «Pasar a la cotización», o deshágalos en '
                    'la hoja.'))
            order.message_post(body=Markup('<br/>').join(lines))

    def _sale_approval_check_request(self):
        self._construction_check_pending_sheet()
        return super()._sale_approval_check_request()

    def action_confirm(self):
        self._construction_check_pending_sheet()
        return super().action_confirm()
