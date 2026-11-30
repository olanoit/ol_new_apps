# -*- coding: utf-8 -*-
from markupsafe import Markup

from odoo import fields, models
from odoo.exceptions import UserError

# Tipos que el emisor electrónico entrega en XML (catálogo 01).
XML_DOC_TYPES = ('01', '03', '07', '08')
ONLY_SIRE = '2'
# Líneas por pulsación: cada una es una consulta a SUNAT y una importación.
DOWNLOAD_BATCH = 10


class L10nPeSireRce(models.Model):
    _inherit = 'l10n_pe.sire.rce'

    def _l10n_pe_missing_xml_lines(self):
        self.ensure_one()
        return self.sire_line_ids.filtered(
            lambda line: line.compare_state == ONLY_SIRE and line.tipo_cp in XML_DOC_TYPES
            and line.estado_cp != '2' and line.nro_doc_identidad)

    def _l10n_pe_xml_mailbox(self):
        """Correo del diario de compras que recibe los XML, si lo tiene."""
        self.ensure_one()
        journals = self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.company_id),
            ('type', '=', 'purchase')])
        return next((journal.alias_email for journal in journals if journal.alias_email), False)

    def action_l10n_pe_request_missing_xml(self):
        """Una actividad por proveedor con los comprobantes «Solo en SIRE»."""
        self.ensure_one()
        lines = self._l10n_pe_missing_xml_lines()
        if not lines:
            raise UserError(self.env._(
                'No hay comprobantes «Solo en SIRE» que pedir: compare primero el periodo.'))
        mailbox = self._l10n_pe_xml_mailbox()
        Partner = self.env['res.partner']
        activity_type = self.env.ref('mail.mail_activity_data_todo')
        summary = self.env._('Pedir XML del periodo %s', self.display_name)
        created, unknown = 0, []
        by_ruc = lines.grouped('nro_doc_identidad')
        partners = {}
        for partner in Partner.search([
                *Partner._check_company_domain(self.company_id),
                ('vat', 'in', list(by_ruc)), ('parent_id', '=', False)],
                order='company_id, id'):
            partners.setdefault(partner.vat, partner)
        for ruc, ruc_lines in by_ruc.items():
            partner = partners.get(ruc)
            if not partner:
                unknown.append('%s (%s)' % (ruc_lines[0].razon_social or '—', ruc))
                continue
            if partner.activity_ids.filtered(lambda a: a.summary == summary):
                continue  # ya se pidió en este periodo
            items = Markup('').join(
                Markup('<li>%s %s-%s · %s · %s %s</li>') % (
                    line.tipo_cp, line.serie_cp or '', line.nro_cp or '',
                    line.fecha_emision or '', line.moneda or '', line.total_cp)
                for line in ruc_lines.sorted(lambda l: (l.fecha_emision or l.create_date.date(),
                                                         l.serie_cp or '', l.nro_cp or '')))
            note = Markup('<p>%s</p><ul>%s</ul>') % (
                self.env._('SUNAT registra estos comprobantes y no están en Odoo:'), items)
            if mailbox:
                note += Markup('<p>%s</p>') % self.env._(
                    'Pida al proveedor que envíe el XML a %s.', mailbox)
            partner.activity_schedule(
                activity_type_id=activity_type.id, summary=summary, note=note,
                user_id=self.env.user.id)
            created += 1
        message = self.env._('%(count)s proveedores con actividad para pedir su XML.',
                             count=created)
        if unknown:
            message += '\n' + self.env._('RUC sin contacto en Odoo: %s', ', '.join(unknown[:15]))
        if not mailbox:
            message += '\n' + self.env._(
                'El diario de compras no tiene correo para recibir XML: configúrelo en el diario.')
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'warning' if unknown or not mailbox else 'success',
                'title': self.env._('XML pendientes de proveedores'),
                'message': message,
                'sticky': bool(unknown),
            },
        }

    # ------------------------------------------------------------------
    # Descarga del XML desde SUNAT (consultacpe)
    # ------------------------------------------------------------------

    def action_l10n_pe_download_missing_xml(self):
        """Descarga de SUNAT el XML de los comprobantes «Solo en SIRE» y crea
        cada compra con la importación de XML. Va por lotes: cada llamada
        procesa hasta ``DOWNLOAD_BATCH`` líneas pendientes."""
        self.ensure_one()
        lines = self._l10n_pe_missing_xml_lines().filtered(
            lambda line: line.l10n_pe_xml_state != 'done')
        if not lines:
            raise UserError(self.env._(
                'No hay comprobantes «Solo en SIRE» pendientes de descargar: compare primero '
                'el periodo.'))
        journal = self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.company_id),
            ('type', '=', 'purchase')], limit=1)
        if not journal:
            raise UserError(self.env._('La compañía no tiene un diario de compras.'))
        api = self.env['l10n_pe.cpe.download']
        token = api._l10n_pe_cpe_token(self.company_id)
        batch = lines[:DOWNLOAD_BATCH]
        imported = failed = 0
        for line in batch:
            try:
                with self.env.cr.savepoint():
                    move = line._l10n_pe_download_and_import(api, token, journal)
            except UserError as error:
                line.write({'l10n_pe_xml_state': 'error',
                            'l10n_pe_xml_message': str(error.args[0] if error.args else error)})
                failed += 1
                continue
            line.write({'l10n_pe_xml_state': 'done', 'l10n_pe_xml_move_id': move.id,
                        'l10n_pe_xml_message': False})
            imported += 1
        pending = len(lines) - len(batch)
        message = self.env._(
            'Descarga de SUNAT: %(imported)s comprobantes importados, %(failed)s con error.',
            imported=imported, failed=failed)
        if pending:
            message += ' ' + self.env._('Quedan %s por descargar: vuelva a pulsar el botón.',
                                        pending)
        self.message_post(body=message)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'warning' if failed or pending else 'success',
                'title': self.env._('XML descargados de SUNAT'),
                'message': message,
                'sticky': bool(failed),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }


class L10nPeSireRceLine(models.Model):
    _inherit = 'l10n_pe.sire.rce.line'

    l10n_pe_xml_state = fields.Selection(
        [('done', 'Importado'), ('error', 'Error')], string='XML de SUNAT', copy=False,
        readonly=True)
    l10n_pe_xml_move_id = fields.Many2one(
        'account.move', string='Compra importada', copy=False, readonly=True,
        index='btree_not_null')
    l10n_pe_xml_message = fields.Char(string='Resultado de la descarga', copy=False,
                                      readonly=True)

    def _l10n_pe_download_and_import(self, api, token, journal):
        """Descarga el XML de la línea y crea la compra. Si la importación no
        crea líneas (otro adquirente, ya registrada) se lanza el motivo."""
        self.ensure_one()
        files = api._l10n_pe_cpe_download(
            self.company_id, token, self.nro_doc_identidad, self.tipo_cp, self.serie_cp,
            self.nro_cp)
        attachments = api._l10n_pe_cpe_attachments(files)
        # El tipo final (nota de crédito) lo decide la raíz del XML.
        moves = journal.with_context(default_move_type='in_invoice') \
            ._create_document_from_attachment(attachments.ids)
        move = moves[:1]
        if not move.invoice_line_ids:
            reason = ' '.join(filter(None, move.message_ids.mapped('preview')))[:300] \
                or self.env._('no se pudo leer el XML')
            raise UserError(self.env._('No se importó: %s', reason))
        return move
