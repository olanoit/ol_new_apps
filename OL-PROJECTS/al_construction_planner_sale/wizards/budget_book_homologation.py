# -*- coding: utf-8 -*-
"""Homologar las partidas del libro y de la hoja (paquete 30 de CREVAL, CR-226).

Toda fila cuyo nombre no es una partida del catálogo ni un alias espera una
respuesta: es una del catálogo (y el nombre queda como alias) o es nueva (y se
pide su aprobación). Con una sin responder o sin aprobar, el presupuesto no
pasa a la cotización ni el plan al planificador; la hoja se sigue trabajando."""
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.al_construction_planner.models.common import budget_code_levels
from odoo.addons.al_construction_planner.models.construction_partida import (
    ITEM_PREFIX, normalize_name, same_unit)


class ConstructionBudgetBookWizard(models.TransientModel):
    _inherit = 'construction.budget.book.wizard'

    homologation_count = fields.Integer(
        string='Partidas por homologar', readonly=True,
        help='Nombres del libro que no son del catálogo y esperan respuesta.')
    homologation_pending = fields.Integer(string='Partidas por aprobar', readonly=True)
    homologation_html = fields.Html(string='Partidas por resolver', readonly=True, sanitize=False)

    # ------------------------------------------------------------------
    # Qué partida es cada fila
    # ------------------------------------------------------------------
    def _homologation_company(self):
        return self.company_id or self.env.company

    def _homologation_partner(self):
        partner = self.sale_order_id.partner_id or self.project_id.partner_id
        return partner.commercial_partner_id

    def _homologation_origin(self, sheet):
        """Quién propone: la obra, lo que agregó fuera de la venta; la
        cotización, lo demás."""
        return self.project_id if sheet == 'PLAN' else self.sale_order_id

    def _homologation_plan_rows(self, book):
        """Lo que la obra agregó fuera de la venta; «Validar» lee también así
        la hoja de planificación que no se mide por su contenido."""
        return self._plan_out_of_sale(book) \
            if self.site_plan or self.target == 'plan' else []

    def _homologation_match(self, name, picked, uom, section=None, code=None):
        """(partida, coincidencia) de una fila: la elegida de la lista, por su
        código, o la que se llama así, ella o un alias."""
        Partida = self.env['construction.partida']
        company = self._homologation_company()
        code = code or self._catalog_code(picked)
        if code:
            record = Partida.search([('company_id', '=', company.id), ('code', '=', code),
                                     ('state', '!=', 'archived')], limit=1)
            if record:
                return record, 'alias' if '→' in picked else 'exact'
            # Su código cambió (la aprobaron): vale el nombre elegido.
            picked = ''
        record, match = Partida._construction_match(
            picked or name, uom, self._homologation_partner(), company, section=section,
            similar=False)
        if record.state == 'proposed' and not record._construction_is_for(picked or name, uom):
            # Con otra unidad es otra partida: se homologa otra vez.
            return Partida.browse(), 'none'
        return record, match

    def _homologation_resolve(self, book):
        """La partida de cada fila de PRESUPUESTO y de las que la obra agregó
        fuera de la venta. En ``book['catalog_issues']``, las que esperan una
        respuesta o una aprobación."""
        issues = []
        plan = self._homologation_plan_rows(book)
        for partida in book['partidas']:
            record, match = self._homologation_match(
                partida['name'], partida.get('partida_catalog') or '', partida['uom'],
                section=partida['specialty'], code=partida.get('catalog_code'))
            partida['catalog_partida'] = record.id or False
            partida['catalog_match'] = match if record else 'none'
            # Con la hoja de la obra, lo vendido ya pasó por la cotización.
            if not self.site_plan:
                issues.append(self._homologation_issue(
                    'PRESUPUESTO', partida, partida['uom'], record))
        for item, row in plan:
            uom = self._uom(row['uom']) if row.get('uom') else False
            name = row.get('name') or item
            record, _match = self._homologation_match(name, '', uom)
            row['catalog_partida'] = record.id or False
            issues.append(self._homologation_issue('PLAN', dict(row, item=item, name=name), uom,
                                                   record))
        book['catalog_issues'] = [issue for issue in issues if issue]

    def _homologation_issue(self, sheet, row, uom, record):
        """Lo que le falta a la partida de una fila, o nada."""
        issue = {'sheet': sheet, 'row': row['row'], 'item': row['item'] or '',
                 'name': row['name'], 'uom': uom or False, 'partida': record}
        if not record:
            rejected = self._homologation_origin(sheet) and self.env[
                'construction.partida']._construction_origin_proposals(
                self._homologation_origin(sheet)).filtered(
                lambda p: p._construction_is_for(row['name'], uom))[:1]
            reason = rejected.rejection_reason if rejected and rejected.state == 'archived' else ''
            return dict(issue, kind='answer', reason=reason or '',
                        missing=self.env._('Homologar'), who=self.env._('Quien cotiza'))
        if record.state == 'proposed':
            return dict(issue, kind='approval', missing=record._construction_pending_text(),
                        who=record._construction_pending_who())
        if uom and record.proposed_uom_id and not same_unit(record.uom_id, uom) \
                and same_unit(record.proposed_uom_id, uom) \
                and record in self.env['construction.partida']._construction_origin_proposals(
                    self._homologation_origin(sheet)):
            # El metrado no se convierte solo: lo dice quien cotiza.
            return dict(issue, kind='unit', who=self.env._('Quien cotiza'), missing=self.env._(
                'La aprobaron en %s: cambie la unidad y el metrado', record.uom_id.name))
        return None

    def _homologation_errors(self, book):
        """Los mismos pendientes como errores del libro: (hoja, fila, columna,
        mensaje)."""
        errors = []
        for issue in book.get('catalog_issues') or []:
            if issue['kind'] == 'answer':
                message = self.env._(
                    '«%s» no está en el catálogo: elija su partida con «Homologar partidas».',
                    issue['name'])
                if issue['reason']:
                    message += ' ' + self.env._('Fue rechazada: %s', issue['reason'])
            else:
                message = self.env._('«%(name)s»: %(missing)s. Le toca a: %(who)s.', **{
                    key: issue[key] for key in ('name', 'missing', 'who')})
            errors.append((issue['sheet'], issue['row'], 'name', message))
        return errors

    def _homologation_sync(self, book, withdraw=True):
        """Al validar: las propuestas de esta cotización que ninguna fila usa ya
        (se cambió su nombre o su unidad) se retiran, y las demás toman el
        metrado y el costo de hoy."""
        if 'catalog_issues' not in book:
            return
        Partida = self.env['construction.partida']
        rows = {'PRESUPUESTO': {}, 'PLAN': {}}
        if not self.site_plan:
            for partida in book['partidas']:
                if partida.get('catalog_partida'):
                    rows['PRESUPUESTO'].setdefault(partida['catalog_partida'], partida)
        for item, row in self._homologation_plan_rows(book):
            if row.get('catalog_partida'):
                rows['PLAN'].setdefault(row['catalog_partida'], dict(row, item=item))
        for sheet, used in rows.items():
            origin = self._homologation_origin(sheet)
            if not origin or (sheet == 'PRESUPUESTO') == bool(self.site_plan):
                continue
            for record in Partida._construction_origin_proposals(origin).filtered(
                    lambda p: p.state == 'proposed'):
                row = used.get(record.id)
                if not row and not withdraw:
                    continue
                if not row:
                    record._construction_withdraw(self.env._(
                        'Retirada: su fila cambió de nombre o de unidad, o se quitó.'))
                    continue
                if sheet == 'PLAN':
                    qty, cost = row.get('qty_site'), self._homologation_plan_cost(book, row)
                else:
                    qty, cost = row['qty_real'], self._homologation_unit_cost(book, row)
                record._construction_update_origin(row['item'], qty, cost)

    def _homologation_unit_cost(self, book, partida):
        # Un APU con errores no tiene costo todavía.
        apu = book['apus'].get(partida['apu']) if partida['apu'] else None
        if partida['apu'] and (not apu or any(
                line['insumo'] not in book['insumos'] for line in apu['lines'])):
            return 0.0
        return self._partida_offer(book, partida)[0]

    def _homologation_plan_cost(self, book, row):
        apu = book['apus'].get(row.get('apu'))
        if apu and all(line['insumo'] in book['insumos'] for line in apu['lines']):
            return self._apu_unit_cost(book, apu)
        return row.get('unit_cost') or 0.0

    # ------------------------------------------------------------------
    # La ventana «Homologar partidas»
    # ------------------------------------------------------------------
    def _homologation_data(self, book):
        """Lo que pinta la ventana: una fila por nombre y unidad, con las
        partidas sugeridas, y las listas para una partida nueva."""
        Partida = self.env['construction.partida']
        company, partner = self._homologation_company(), self._homologation_partner()
        rows, index = {}, None
        for issue in book.get('catalog_issues') or []:
            if issue['kind'] != 'answer':
                continue
            uom = issue['uom'] or self.env['uom.uom']
            key = '%s|%s|%s' % (issue['sheet'], normalize_name(issue['name']), uom.id or '')
            if key not in rows:
                index = index or Partida._construction_keyword_index(company, partner)
                specialty, group = self._homologation_sections(book, issue)
                rows[key] = {
                    'key': key, 'sheet': issue['sheet'], 'item': issue['item'],
                    'name': ITEM_PREFIX.sub('', issue['name']).strip() or issue['name'],
                    'uom_id': uom.id or False, 'uom': uom.name or '', 'reason': issue['reason'],
                    'specialty_id': specialty.id or False, 'group_id': group.id or False,
                    'suggestions': Partida._construction_suggest(
                        issue['name'], uom, company, index=index)._construction_options(),
                    'places': []}
            rows[key]['places'].append({key: issue[key] for key in ('sheet', 'row', 'item')})
        return dict(self._homologation_lists() if rows else {}, rows=list(rows.values()),
                    pending=self._homologation_pending(book))

    def _homologation_pending(self, book):
        return [{
            **{key: issue[key] for key in ('sheet', 'row', 'item', 'name', 'missing', 'who')},
            'partida_id': issue['partida'].id if issue['kind'] == 'approval' else False,
        } for issue in book.get('catalog_issues') or [] if issue['kind'] != 'answer']

    def _homologation_lists(self):
        company = self._homologation_company()
        specialties = self.env['account.analytic.account'].search([
            ('construction_prefix', '!=', False), ('company_id', 'in', (company.id, False))])
        groups = self.env['construction.partida.group'].search([('company_id', '=', company.id)])
        partner = self._homologation_partner()
        return {
            'partner': partner.name or '', 'partner_id': partner.id or False,
            'company_id': company.id,
            'specialties': [{'value': account.id, 'label': account.name}
                            for account in specialties],
            'groups': [{'value': group.id, 'label': group.name,
                        'specialty_id': group.specialty_account_id.id} for group in groups],
            'uoms': [{'value': uom.id, 'label': uom.name}
                     for uom in self.env['uom.uom'].search([])],
            # El libro de Excel se corrige en su archivo.
            'fixed_uom': not self._homologation_from_sheet(),
            'approval_text': self.env['construction.partida']._construction_approval_text(company),
        }

    def _homologation_sections(self, book, issue):
        """Especialidad y sub-especialidad que se proponen para una nueva: las
        del catálogo de su fila o las del título del que cuelga."""
        Group = self.env['construction.partida.group']
        partida = next((p for p in book['partidas'] if issue['sheet'] == 'PRESUPUESTO'
                        and p['row'] == issue['row']), {})
        codes = budget_code_levels(issue['item'])[:-1] if issue['item'] else []
        titles = [(book.get('titles') or {}).get(code) or '' for code in codes[:2]]
        titles = [title.split(' ', 1)[1] if title.startswith(code + ' ') else title
                  for title, code in zip(titles, codes)] + ['', '']
        specialty = self._catalog_specialty({
            'catalog': partida.get('catalog'), 'specialty': partida.get('specialty') or titles[0]})
        if not specialty:
            return specialty, Group
        wanted = {normalize_name(text) for text in (
            (partida.get('catalog') or [None, None])[1], partida.get('subspecialty'), titles[1])
            if text}
        return specialty, Group.search([
            ('company_id', '=', self._homologation_company().id),
            ('specialty_account_id', '=', specialty.id)]).filtered(
            lambda group: normalize_name(group.name) in wanted)[:1]

    def _homologation_apply(self, answers):
        """Guarda las respuestas de la ventana y devuelve, por clave, lo que se
        escribe en la fila.

        :param answers: ``[{'key', 'sheet', 'item', 'name', 'uom_id', 'answer':
            'catalog'|'new', 'partida_id', 'all_partners', 'values': {'name',
            'uom_id', 'specialty_id', 'group_id'}}]``
        """
        Partida = self.env['construction.partida']
        company, partner = self._homologation_company(), self._homologation_partner()
        origin = 'sheet' if self._homologation_from_sheet() else 'import'
        result = {}
        for answer in answers:
            written = (answer.get('name') or '').strip()
            if not written:
                raise UserError(self.env._('Falta el nombre de una partida.'))
            if answer.get('answer') == 'catalog':
                record = Partida.search(Partida._construction_catalog_domain(company) + [
                    ('id', '=', answer.get('partida_id') or 0)])
                if not record:
                    raise UserError(self.env._(
                        '«%s»: elija una partida aprobada del catálogo.', written))
                record._construction_add_alias(
                    written, None if answer.get('all_partners') else partner, origin)
            else:
                record = self._homologation_propose(answer, written, company, partner, origin)
            label = ' · '.join(filter(None, [record.name, record.uom_id.name, record.code]))
            same = normalize_name(written) == record.normalized_name
            result[answer['key']] = {
                'name': record.name,
                'partida_catalog': label if record.state == 'approved' else '',
                'uom': record.uom_id.name,
                # Con unidad escrita, el metrado de la fila es de esa unidad.
                'keep_uom': answer.get('answer') == 'catalog' and bool(answer.get('uom_id')),
                'specialty_catalog': record.specialty_account_id.name or '',
                'subspecialty_catalog': record.group_id.name or '',
                'client_description': '' if same else written,
                'save_alias': '' if same else 'Sí',
            }
        return result

    def _homologation_propose(self, answer, written, company, partner, alias_origin):
        """«Es una partida nueva»: con sus cuatro datos, y a aprobación."""
        values = answer.get('values') or {}
        name = (values.get('name') or '').strip()
        uom = self.env['uom.uom'].browse(values.get('uom_id') or []).exists()
        specialty = self.env['account.analytic.account'].search([
            ('id', '=', values.get('specialty_id') or 0), ('construction_prefix', '!=', False),
            ('company_id', 'in', (company.id, False))])
        group = self.env['construction.partida.group'].search([
            ('id', '=', values.get('group_id') or 0), ('company_id', '=', company.id),
            ('specialty_account_id', '=', specialty.id)])
        if not (name and uom and specialty and group):
            raise UserError(self.env._(
                '«%s»: una partida nueva lleva nombre, unidad, especialidad y sub-especialidad.',
                written))
        Partida = self.env['construction.partida']
        known, _match = Partida._construction_match(name, uom, partner, company, similar=False)
        if known and (known.state == 'approved' or known._construction_is_for(name, uom)):
            # Ya existe (en otra unidad, su variante) u otra fila la propuso.
            record = known
        else:
            record = Partida._construction_propose({
                'name': name, 'uom_id': uom.id, 'specialty_account_id': specialty.id,
                'group_id': group.id, 'company_id': company.id,
                'proposed_item': answer.get('item') or False,
                'proposed_currency_id': self.currency_id.id,
            }, origin=self._homologation_origin(answer.get('sheet')))
        record._construction_add_alias(written, partner, alias_origin)
        return record

    def _homologation_from_sheet(self):
        """Si las respuestas vienen de una hoja (lo dice su módulo)."""
        return False

    # ------------------------------------------------------------------
    # El libro de Excel
    # ------------------------------------------------------------------
    def _homologation_preview(self, book):
        """Lo que la revisión del libro dice de sus partidas por resolver."""
        issues = book.get('catalog_issues') or []
        self.write({
            'homologation_count': len({
                (issue['sheet'], normalize_name(issue['name']), issue['uom'] and issue['uom'].id)
                for issue in issues if issue['kind'] == 'answer'}),
            'homologation_pending': len(
                {issue['partida'].id for issue in issues if issue['kind'] == 'approval'}),
            'homologation_html': self._table_html(
                [self.env._('Hoja'), self.env._('Fila'), self.env._('Partida'),
                 self.env._('Falta'), self.env._('Le toca a')],
                Markup('').join(Markup(
                    '<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>') % (
                    issue['sheet'], issue['row'],
                    ' '.join(filter(None, [issue['item'], issue['name']])),
                    '. '.join(filter(None, [
                        issue['missing'], issue.get('reason') and self.env._(
                            'Fue rechazada: %s', issue['reason'])])), issue['who'])
                    for issue in issues), 'o_construction_homologation') if issues else False})

    def homologation_data(self):
        """Lo que pide la ventana desde la revisión del libro."""
        self.ensure_one()
        self.check_access('read')
        book, _errors, _warnings = self._parse()
        return self._homologation_data(book)

    def homologation_apply(self, answers):
        """«Continuar» en la revisión del libro: guarda y revisa otra vez."""
        self.ensure_one()
        self.check_access('write')
        for answer in answers:
            # El Excel no se escribe desde aquí: la unidad es la de su fila.
            values = answer.get('values')
            if values and answer.get('uom_id'):
                values['uom_id'] = answer['uom_id']
        self._homologation_apply(answers)
        return self.action_preview()

    @api.model
    def homologation_search(self, term, company_id, partner_id=False):
        """El buscador de la ventana."""
        Partida = self.env['construction.partida']
        company = self.env['res.company'].browse(company_id) & self.env.companies
        if not company or not (term or '').strip():
            return []
        return Partida._construction_search_words(
            term, company, self.env['res.partner'].browse(partner_id or []))._construction_options()

    def action_homologation_remind(self):
        self.ensure_one()
        book, _errors, _warnings = self._parse()
        self._homologation_remind([
            issue['partida'].id for issue in book.get('catalog_issues') or []
            if issue['kind'] == 'approval'])
        return self._reopen()

    @api.model
    def _homologation_remind(self, partida_ids):
        # Con el permiso de quien lo pide: solo las que puede leer.
        partidas = self.env['construction.partida'].search([
            ('id', 'in', partida_ids), ('state', '=', 'proposed')])
        partidas._construction_remind()
        return partidas
