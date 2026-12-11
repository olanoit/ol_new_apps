# -*- coding: utf-8 -*-
"""Asistentes del catálogo de partidas (paquete 10 de CREVAL, CR-84):
unir o rechazar propuestas e «Importar catálogo»."""
import io

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes

from ..models.construction_partida import normalize_name

#: Encabezados del libro del catálogo (se comparan normalizados).
HEADERS = {
    'codigo': 'code', 'partida': 'name', 'und': 'uom', 'unidad': 'uom',
    'especialidad': 'specialty', 'especialidad principal': 'specialty',
    'sub especialidad': 'group', 'subespecialidad': 'group',
    'partida base': 'base', 'analisis base': 'recipe',
    'analisis de precios unitarios base': 'recipe', 'estado': 'state',
}
ALIAS_HEADERS = {'partida': 'partida', 'codigo': 'partida', 'alias': 'alias',
                 'cliente': 'partner', 'codigo del cliente': 'customer_code'}
TEMPLATE_COLUMNS = ['Código', 'Partida', 'Und', 'Especialidad', 'Sub-especialidad',
                    'Partida base', 'Análisis base', 'Alias · Todos']


class ConstructionPartidaResolveWizard(models.TransientModel):
    _name = 'construction.partida.resolve.wizard'
    _description = 'Unir o rechazar partidas propuestas'

    kind = fields.Selection([('merge', 'Unir'), ('reject', 'Rechazar')], required=True)
    partida_ids = fields.Many2many('construction.partida', string='Propuestas')
    target_id = fields.Many2one(
        'construction.partida', string='Partida existente',
        domain="[('state', '=', 'approved'), ('id', 'not in', partida_ids)]")
    reason = fields.Text(string='Motivo')

    def action_confirm(self):
        self.ensure_one()
        if self.kind == 'merge':
            if not self.target_id:
                raise UserError(self.env._('Elija la partida a la que se unen.'))
            self.partida_ids.action_merge(self.target_id)
        else:
            self.partida_ids.action_reject(self.reason)
        return {'type': 'ir.actions.act_window_close'}


class ConstructionPartidaImportWizard(models.TransientModel):
    """«Importar catálogo» (CR-84, punto 13): el libro de partidas del
    cliente con su especialidad, sub-especialidad, unidad, partida base de
    cada variante y alias por cliente. Una columna «Alias · <cliente>» por
    cliente (varios alias en la celda, separados por «;») o una hoja «Alias»
    con Partida, Alias, Cliente y Código del cliente."""
    _name = 'construction.partida.import.wizard'
    _description = 'Importar el catálogo de partidas'

    file = fields.Binary(string='Libro (.xlsx)')
    filename = fields.Char()
    result_html = fields.Html(string='Resultado', readonly=True, sanitize=False)
    template_file = fields.Binary(readonly=True)
    template_name = fields.Char(default='catalogo_de_partidas.xlsx')

    def _construction_check_import(self):
        if not self.env['construction.partida']._construction_is_admin():
            raise UserError(self.env._('Importa el catálogo quien lo administra.'))

    def action_download_template(self):
        from openpyxl import Workbook
        from openpyxl.styles import Font
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = 'Partidas'
        sheet.append(TEMPLATE_COLUMNS)
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        alias = workbook.create_sheet('Alias')
        alias.append(['Partida', 'Alias', 'Cliente', 'Código del cliente'])
        stream = io.BytesIO()
        workbook.save(stream)
        self.template_file = BinaryBytes(stream.getvalue())
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': '/web/content/%s/%s/template_file/%s?download=true' % (
                    self._name, self.id, self.template_name)}

    def action_import(self):
        self.ensure_one()
        self._construction_check_import()
        if not self.file:
            raise UserError(self.env._('Elija el libro del catálogo.'))
        from openpyxl import load_workbook
        try:
            workbook = load_workbook(io.BytesIO(self.file.content), data_only=True,
                                     read_only=True)
        except Exception as error:  # noqa: BLE001 - el libro llega del usuario
            raise UserError(self.env._('No se pudo leer el libro: %s', error)) from error
        sheets = {normalize_name(name): workbook[name] for name in workbook.sheetnames}
        main = sheets.get('partidas') or workbook[workbook.sheetnames[0]]
        result = self._import_rows(list(main.iter_rows(values_only=True)))
        if 'alias' in sheets:
            self._import_alias_sheet(list(sheets['alias'].iter_rows(values_only=True)), result)
        self.result_html = self._result_html(result)
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'new'}

    # ------------------------------------------------------------------
    @api.model
    def _text(self, value):
        if value is None:
            return ''
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return str(value).strip()

    def _uom(self, name, cache):
        key = normalize_name(name)
        if key not in cache:
            Uom = self.env['uom.uom']
            uoms = Uom.search([])
            found = uoms.filtered(lambda u: normalize_name(u.name) == key)[:1]
            if not found and name:
                # La tabla de equivalencias de unidades («und», «GLB», «M2»).
                # sudo: la tabla de equivalencias es configuración del
                # planificador; quien administra el catálogo solo la lee.
                found = self.env['construction.uom.alias'].sudo()._find(
                    self._text(name), self.env.company).sudo(False)
            cache[key] = found
        return cache[key]

    def _specialty(self, value, cache):
        key = normalize_name(value)
        if key not in cache:
            Account = self.env['account.analytic.account']
            text = self._text(value).upper()
            account = Account.search([('construction_prefix', '=', text)], limit=1) \
                if len(text) == 3 else Account
            if not account:
                accounts = Account.search([('construction_prefix', '!=', False)])
                account = accounts.filtered(lambda a: normalize_name(a.name) == key)[:1]
            cache[key] = account
        return cache[key]

    def _group(self, name, specialty, cache):
        key = (normalize_name(name), specialty.id)
        if key not in cache:
            Group = self.env['construction.partida.group']
            groups = Group.search([('specialty_account_id', '=', specialty.id),
                                   ('company_id', '=', self.env.company.id)])
            group = groups.filtered(lambda g: normalize_name(g.name) == key[0])[:1]
            if not group:
                group = Group.sudo().create({'name': self._text(name),
                                             'specialty_account_id': specialty.id})
            cache[key] = group
        return cache[key]

    def _partner(self, name, cache):
        key = normalize_name(name)
        if key in ('', 'todos', 'todos los clientes'):
            return self.env['res.partner']
        if key not in cache:
            # Odoo 20: is_company se deduce del RUC; basta la entidad comercial.
            partners = self.env['res.partner'].search([('name', 'ilike', self._text(name)),
                                                       ('parent_id', '=', False)], limit=5)
            cache[key] = partners.filtered(lambda p: normalize_name(p.name) == key)[:1] \
                or partners[:1]
        return cache[key]

    def _import_rows(self, rows):
        Partida = self.env['construction.partida'].sudo()
        result = {'created': 0, 'updated': 0, 'variants': 0, 'aliases': 0, 'errors': []}
        if not rows:
            return result
        header = [normalize_name(self._text(h)) for h in rows[0]]
        columns, alias_columns = {}, {}
        for index, name in enumerate(header):
            if name.startswith('alias'):
                alias_columns[index] = self._text(rows[0][index]).split('·', 1)[-1] \
                    if '·' in self._text(rows[0][index]) else ''
            elif name in HEADERS:
                columns.setdefault(HEADERS[name], index)
        if 'name' not in columns or 'uom' not in columns:
            raise UserError(self.env._('El libro necesita las columnas «Partida» y «Und».'))
        caches = {'uom': {}, 'specialty': {}, 'group': {}, 'partner': {}}
        pending_variants = []
        company = [('company_id', '=', self.env.company.id)]

        def cell(row, key):
            index = columns.get(key)
            return self._text(row[index]) if index is not None and index < len(row) else ''

        def save(row, number, base=None):
            name, uom_name = cell(row, 'name'), cell(row, 'uom')
            uom = self._uom(uom_name, caches['uom'])
            if not uom:
                result['errors'].append(self.env._('Fila %(row)s: la unidad «%(uom)s» no existe.',
                                                   row=number, uom=uom_name))
                return
            specialty = self._specialty(cell(row, 'specialty'), caches['specialty']) \
                if cell(row, 'specialty') else (base.specialty_account_id if base else False)
            if not specialty and not base:
                result['errors'].append(self.env._(
                    'Fila %(row)s: la especialidad «%(value)s» no tiene prefijo del catálogo.',
                    row=number, value=cell(row, 'specialty')))
                return
            values = {'name': name, 'uom_id': uom.id, 'state': 'approved',
                      'specialty_account_id': specialty.id if specialty else False}
            if cell(row, 'group') and specialty:
                values['group_id'] = self._group(cell(row, 'group'), specialty,
                                                 caches['group']).id
            if base:
                values['base_id'] = base.id
            recipe_name = cell(row, 'recipe')
            if recipe_name:
                recipe = self.env['construction.execution.template'].search(
                    ['|', ('code', '=', recipe_name), ('name', '=ilike', recipe_name)], limit=1) \
                    if 'code' in self.env['construction.execution.template']._fields else \
                    self.env['construction.execution.template'].search(
                        [('name', '=ilike', recipe_name)], limit=1)
                values['recipe_id'] = recipe.id or False
            code = cell(row, 'code')
            partida = Partida.search(company + [('code', '=', code)], limit=1) if code \
                else Partida
            if not partida:
                partida = Partida.search(company + [('normalized_name', '=', normalize_name(name)),
                                                    ('uom_id', '=', uom.id)], limit=1)
            if partida and partida.state == 'archived':
                result['errors'].append(self.env._(
                    'Fila %(row)s: «%(name)s» está archivada (rechazada o unida); no se '
                    'cambia.', row=number, name=partida.display_name))
                return
            if partida:
                # El estado no se toca: una propuesta se resuelve en su ficha.
                values.pop('state')
                partida.write(values)
                result['updated'] += 1
            else:
                if code:
                    values['code'] = code
                partida = Partida.create(values)
                result['variants' if base else 'created'] += 1
            for index, client in alias_columns.items():
                value = self._text(row[index]) if index < len(row) else ''
                for alias in filter(None, (a.strip() for a in value.replace('\n', ';')
                                           .split(';'))):
                    self._add_alias(partida, alias, client, '', caches, result)

        for number, row in enumerate(rows[1:], 2):
            if not cell(row, 'name'):
                continue
            if cell(row, 'base'):
                pending_variants.append((number, row))
                continue
            save(row, number)
        for number, row in pending_variants:
            base_value = cell(row, 'base')
            base = Partida.search(company + [('code', '=', base_value)], limit=1) or \
                Partida.search(company + [('normalized_name', '=', normalize_name(base_value)),
                                          ('base_id', '=', False)], limit=1)
            if not base:
                result['errors'].append(self.env._(
                    'Fila %(row)s: la partida base «%(base)s» no existe.', row=number,
                    base=base_value))
                continue
            save(row, number, base)
        return result

    def _add_alias(self, partida, name, client, customer_code, caches, result):
        partner = self._partner(client, caches['partner'])
        if client and normalize_name(client) not in ('todos', 'todos los clientes') \
                and not partner:
            result['errors'].append(self.env._(
                'El cliente «%(client)s» no existe: el alias «%(alias)s» queda para todos.',
                client=client, alias=name))
        Alias = self.env['construction.partida.alias'].sudo()
        exists = Alias.search_count([('partida_id', '=', partida.id), ('name', '=ilike', name),
                                     ('partner_id', '=', partner.id or False)], limit=1)
        if not exists and normalize_name(name) != partida.normalized_name:
            Alias.create({'partida_id': partida.id, 'name': name,
                          'partner_id': partner.id or False, 'customer_code': customer_code,
                          'origin': 'import'})
            result['aliases'] += 1

    def _import_alias_sheet(self, rows, result):
        if not rows:
            return
        header = [ALIAS_HEADERS.get(normalize_name(self._text(h))) for h in rows[0]]
        Partida = self.env['construction.partida'].sudo()
        caches = {'partner': {}}
        company = [('company_id', '=', self.env.company.id)]
        for number, row in enumerate(rows[1:], 2):
            values = {key: self._text(row[i]) for i, key in enumerate(header)
                      if key and i < len(row)}
            if not values.get('partida') or not values.get('alias'):
                continue
            partida = Partida.search(company + [('code', '=', values['partida'])], limit=1) or \
                Partida.search(company + [('normalized_name', '=',
                                           normalize_name(values['partida']))], limit=1)
            if not partida:
                result['errors'].append(self.env._(
                    'Alias, fila %(row)s: la partida «%(partida)s» no existe.', row=number,
                    partida=values['partida']))
                continue
            self._add_alias(partida, values['alias'], values.get('partner', ''),
                            values.get('customer_code', ''), caches, result)

    def _result_html(self, result):
        lines = [
            self.env._('Partidas creadas: %s', result['created']),
            self.env._('Variantes creadas: %s', result['variants']),
            self.env._('Partidas actualizadas: %s', result['updated']),
            self.env._('Alias nuevos: %s', result['aliases']),
        ]
        html = Markup('<ul>%s</ul>') % Markup('').join(Markup('<li>%s</li>') % l for l in lines)
        if result['errors']:
            html += Markup('<p class="text-danger mb-1">%s</p><ul>%s</ul>') % (
                self.env._('Revise:'),
                Markup('').join(Markup('<li>%s</li>') % e for e in result['errors'][:200]))
        return html
