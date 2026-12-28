# -*- coding: utf-8 -*-
"""Importación del presupuesto con secciones (requerimiento CREVAL v1.0, 6.4).

El presupuesto de la obra entra a la cotización con una sección por nivel 1 y
una subsección por nivel 2 (las partidas como líneas), y de la cotización a
los niveles del plan de la obra. Las unidades escritas de varias formas
(«UND», «Und»; «GLB»; «M», «ML») se leen con la tabla de equivalencias; los
ítems pueden tener cualquier formato, faltar o repetirse: los duplicados se
avisan antes de crear."""
import base64
import io
from collections import Counter

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.al_construction_planner.models.common import (
    EXECUTION_MODES, budget_code_levels, budget_item_texts, norm,
)
from odoo.addons.al_construction_planner.models.construction_recipe_calc import uom_key
from odoo.addons.al_construction_planner.models.construction_level_analytic import TASK_CODE

COLUMNS = [
    ('item', ('item', 'ítem', 'partida n', 'codigo', 'código'), False),
    ('name', ('descripcion', 'descripción', 'partida', 'nombre'), True),
    ('uom', ('unidad', 'und', 'unid', 'u.m.'), False),
    ('qty', ('metrado', 'cantidad', 'cant.'), False),
    ('price', ('precio unitario', 'precio', 'p.u.', 'costo unitario'), False),
    ('amount', ('parcial', 'importe', 'total'), False),
]


def _text(value):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _number(value):
    if value in (None, ''):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(' ', '')
    if ',' in text and '.' in text:
        text = text.replace(',', '')
    else:
        text = text.replace(',', '.')
    try:
        return float(text)
    except ValueError:
        return None



def _task_code(name):
    """Código al inicio del nombre de una tarea («3.90 MUROS» → «3.90»)."""
    match = TASK_CODE.match(name or '')
    return match.group(1).rstrip('.') if match else False

class ConstructionBudgetImportWizard(models.TransientModel):
    _name = 'construction.budget.import.wizard'
    _inherit = 'construction.uom.match.mixin'
    _description = 'Importar el presupuesto de la obra a la cotización'

    sale_order_id = fields.Many2one('sale.order', string='Cotización', required=True,
                                    readonly=True)
    company_id = fields.Many2one(related='sale_order_id.company_id')
    currency_id = fields.Many2one(related='sale_order_id.currency_id')
    file = fields.Binary(string='Presupuesto (Excel)', required=True)
    filename = fields.Char(string='Nombre del archivo')
    product_id = fields.Many2one(
        'product.product', string='Producto de las partidas', check_company=True,
        domain=[('sale_ok', '=', True)],
        help='Vacío: un servicio «Partida de presupuesto» (se crea si no existe).')
    state = fields.Selection([('upload', 'Archivo'), ('preview', 'Revisión'), ('done', 'Hecho')],
                             default='upload')
    preview_html = fields.Html(string='Revisión', readonly=True, sanitize=False)
    warnings_html = fields.Html(readonly=True, sanitize=False)
    uom_line_ids = fields.One2many('construction.uom.match.line', 'import_id',
                                   string='Unidades sin equivalencia')
    uom_note = fields.Char(readonly=True)
    amount_file = fields.Monetary(string='Costo directo del archivo', readonly=True,
                                  currency_field='currency_id')

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------
    def _rows(self):
        try:
            import openpyxl
        except ImportError as error:
            raise UserError(self.env._('Falta la librería openpyxl en el servidor.')) from error
        book = openpyxl.load_workbook(io.BytesIO(base64.b64decode(self.file)), data_only=True)
        sheet = book.worksheets[0]
        rows = list(sheet.iter_rows(values_only=True))
        header_index, index = None, {}
        for position, row in enumerate(rows[:20]):
            names = [norm(_text(cell)) for cell in row]
            found = {}
            for key, aliases, _required in COLUMNS:
                for alias in aliases:
                    if norm(alias) in names:
                        found[key] = names.index(norm(alias))
                        break
            if 'name' in found and ('qty' in found or 'price' in found):
                header_index, index = position, found
                break
        if header_index is None:
            raise UserError(self.env._(
                'No se encuentra la fila de encabezados (Ítem, Descripción, Unidad, Metrado, '
                'Precio unitario, Parcial).'))
        result = []
        for number, row in enumerate(rows[header_index + 1:], start=header_index + 2):
            values = {key: row[i] if i < len(row) else None for key, i in index.items()}
            if not _text(values.get('name')) and not _text(values.get('item')):
                continue
            values['_row'] = number
            result.append(values)
        # Paquete 22, CR-168: el ítem, como se lee en el archivo.
        column = index.get('item')
        texts, adjusted = budget_item_texts([] if column is None else [
            (values['item'], sheet.cell(values['_row'], column + 1).number_format)
            for values in result])
        for values, text in zip(result, texts):
            values['item'] = text
        return result, adjusted

    def _uom(self, text):
        text = _text(text)
        if not text:
            return self.env['uom.uom']
        uom = self.env['construction.uom.alias']._find(text, self.company_id)
        Uom = self.env['uom.uom']
        return uom or Uom.search([('name', '=ilike', text)], limit=1) or (
            uom_key(text) and Uom.search([('name', '=ilike', uom_key(text))], limit=1)) or Uom

    def _parse(self):
        """Filas → [{kind: section|subsection|line, depth, item, name, qty,
        uom, price, amount}] y avisos."""
        entries, warnings = [], []
        rows, adjusted = self._rows()
        if adjusted:
            warnings.append(self.env._(
                'Se ajustaron %(count)s ítems con residuo decimal; p. ej. %(old)s → %(new)s.',
                count=len(adjusted), old=adjusted[0][0], new=adjusted[0][1]))
        for row in rows:
            item = _text(row.get('item'))
            name = _text(row.get('name'))
            qty = _number(row.get('qty'))
            price = _number(row.get('price'))
            amount = _number(row.get('amount'))
            depth = len(budget_code_levels(item.replace(' ', '')))
            if qty is None and price is None:
                kind = 'section' if depth <= 1 else 'subsection'
                entries.append({'kind': kind, 'depth': depth or 1, 'item': item, 'name': name,
                                'row': row['_row']})
                continue
            uom = self._uom(row.get('uom'))
            qty = qty or 0.0
            price = price if price is not None else ((amount or 0.0) / qty if qty else 0.0)
            entries.append({'kind': 'line', 'depth': depth, 'item': item, 'name': name,
                            'qty': qty, 'price': price,
                            'amount': amount if amount is not None else qty * price,
                            'uom': uom, 'uom_text': _text(row.get('uom')),
                            'row': row['_row']})
        items = Counter(e['item'] for e in entries if e['item'])
        for item, count in items.items():
            if count > 1:
                warnings.append(self.env._('El ítem %(item)s aparece %(count)s veces.',
                                           item=item, count=count))
        titles = Counter(norm(e['name']) for e in entries if e['kind'] != 'line')
        for title, count in titles.items():
            if count > 1:
                warnings.append(self.env._('El título «%(title)s» se repite %(count)s veces.',
                                           title=title, count=count))
        unnumbered = [e for e in entries if e['kind'] == 'line' and not e['item']]
        if unnumbered:
            warnings.append(self.env._('%s partidas sin número de ítem.', len(unnumbered)))
        return entries, warnings

    # ------------------------------------------------------------------
    # Pasos
    # ------------------------------------------------------------------
    def action_preview(self):
        self.ensure_one()
        entries, warnings = self._parse()
        lines = [e for e in entries if e['kind'] == 'line']
        if not lines:
            raise UserError(self.env._('El archivo no tiene partidas con metrado o precio.'))
        total = sum(e['amount'] for e in lines)
        body = Markup('<p>%s</p>') % self.env._(
            '%(sections)s secciones, %(subsections)s subsecciones y %(lines)s partidas; costo '
            'directo %(amount)s.', sections=len([e for e in entries if e['kind'] == 'section']),
            subsections=len([e for e in entries if e['kind'] == 'subsection']), lines=len(lines),
            amount=self.currency_id.format(total))
        # Paquete 22, CR-172: las unidades desconocidas, en su tabla.
        self._uom_set_lines([
            (e['uom_text'], ' '.join(filter(None, [e['item'], e['name']])))
            for e in lines if e['uom_text'] and not e['uom']])
        notes = False
        if warnings:
            notes = Markup('<p class="text-warning mb-1">%s</p><ul>%s</ul>') % (
                self.env._('Revise antes de crear:'),
                Markup('').join(Markup('<li>%s</li>') % w for w in warnings))
        self.write({
            'state': 'preview', 'preview_html': body, 'warnings_html': notes, 'amount_file': total,
            'uom_note': self._uom_recognized([e['uom_text'] for e in lines], self.company_id)})
        return self._reopen()

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'name': self.env._('Importar presupuesto'),
                'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'new'}

    def _partida_product(self):
        if self.product_id:
            return self.product_id
        product = self.env['product.product'].search([
            ('default_code', '=', 'PARTIDA-PPTO'),
            ('company_id', 'in', (self.company_id.id, False))], limit=1)
        if not product:
            # sudo: quien importa el presupuesto no siempre crea productos; es
            # un servicio genérico para las líneas de la cotización.
            product = self.env['product.product'].sudo().create({
                'name': self.env._('Partida de presupuesto'), 'default_code': 'PARTIDA-PPTO',
                'type': 'service', 'sale_ok': True, 'purchase_ok': False,
                'company_id': self.company_id.id}).sudo(False)
        return product

    def action_import(self):
        self.ensure_one()
        order = self.sale_order_id
        if order.state not in ('draft', 'sent'):
            raise UserError(self.env._('El presupuesto entra a una cotización en borrador.'))
        self._uom_remember()
        entries, _warnings = self._parse()
        product = self._partida_product()
        sequence = max(order.order_line.mapped('sequence') or [0])
        commands = []
        for entry in entries:
            sequence += 1
            label = ' '.join(filter(None, [entry['item'], entry['name']])) or entry['name']
            if entry['kind'] in ('section', 'subsection'):
                commands.append(Command.create({
                    'display_type': 'line_section' if entry['kind'] == 'section'
                    else 'line_subsection',
                    'name': label, 'sequence': sequence}))
                continue
            values = {'product_id': product.id, 'name': label, 'sequence': sequence,
                      'product_uom_qty': entry['qty'], 'price_unit': entry['price'],
                      'construction_budget_item': entry['item'] or False}
            if entry['uom']:
                values['product_uom_id'] = entry['uom'].id
            commands.append(Command.create(values))
        order.write({'order_line': commands})
        # Paquete 22, CR-170, punto 6: dónde se definen los porcentajes del pie.
        message = '%s %s' % (self.env._(
            'Presupuesto importado de %(file)s: costo directo %(amount)s.',
            file=self.filename or '', amount=self.currency_id.format(self.amount_file)), self.env._(
            'Los gastos generales, la utilidad y el descuento se definen en la pestaña OBRA de '
            'la hoja de presupuesto.'))
        order.message_post(body=message)
        self.state = 'done'
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'message': message, 'sticky': True,
            # Al cerrarse la ventana, la cotización de abajo se vuelve a leer.
            'next': {'type': 'ir.actions.act_window_close'}}}


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    construction_budget_item = fields.Char(
        string='Ítem del presupuesto', copy=True,
        help='Número de la partida en el presupuesto importado (CREVAL v1.0, 6.4).')
    construction_budget_path = fields.Json(
        string='Ruta en la hoja', copy=True,
        help='Código y nombre de cada nivel por encima de la partida en la hoja de presupuesto '
             '(paquete 1.16, M116-11): el envío crea los niveles del árbol con esta ruta.')
    construction_budget_catalog = fields.Json(
        string='Catálogo de la hoja', copy=True,
        help='Columnas «Especialidad (catálogo)» y «Sub-especialidad (catálogo)» de la fila '
             '(paquete 1.16, M116-05): la cuenta analítica compartida de los dos primeros '
             'niveles de la ruta.')
    construction_execution_mode = fields.Selection(
        EXECUTION_MODES, string='Modalidad de ejecución', copy=True,
        help='La que escribió presupuestos en el libro o en la hoja (paquete 30, CR-217). Dato '
             'interno: no sale en la impresión ni en el portal. Vacía en las líneas anteriores: '
             'la hoja muestra la de su APU o, sin APU, contrata a todo costo.')
    construction_contract_code = fields.Char(
        string='Código de la contrata', copy=True,
        help='El servicio elegido en CONTRATAS de la hoja de presupuesto (paquete 30, CR-219): la '
             'hoja lo conserva y «Asignar contrata…» lo sugiere en las cotizaciones siguientes.')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def action_construction_import_budget(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': self.env._('Importar presupuesto'),
                'res_model': 'construction.budget.import.wizard', 'view_mode': 'form',
                'target': 'new', 'context': {'default_sale_order_id': self.id}}

    def _construction_budget_groups(self):
        """[(sección, subsección, línea)] de la cotización, en su orden."""
        self.ensure_one()
        section = subsection = self.env['sale.order.line']
        result = []
        for line in self.order_line.sorted(lambda l: (l.sequence, l.id)):
            if line.display_type == 'line_section':
                section, subsection = line, self.env['sale.order.line']
            elif line.display_type == 'line_subsection':
                subsection = line
            elif not line.display_type:
                result.append((section, subsection, line))
        return result

    def _construction_partida_values(self, line, project, own_recipes):
        """Receta, metrado y línea de venta del nodo de la partida."""
        recipes = self.env['construction.execution.template']
        recipe = line.construction_execution_template_id
        if recipe and recipe.project_id != project:
            recipe = own_recipes.get(recipe.code) or (recipe if not recipe.project_id
                                                      else recipes)
        if not recipe and line.construction_budget_item:
            recipe = recipes.search([('code', '=', line.construction_budget_item),
                                     ('construction_sale_order_id', '=', False),
                                     ('project_id', 'in', (project.id, False))],
                                    order='project_id', limit=1)
        # El plan va con el metrado real; la cantidad de la cotización es
        # el ofertado, con su holgura (CREVAL v1.0, 6.5).
        values = {'construction_qty': line.construction_qty_real or line.product_uom_qty,
                  'sale_line_id': line.id}
        if recipe:
            values['construction_execution_template_id'] = recipe.id
        return values

    @api.model
    def _construction_partida_mode_values(self, line, task):
        """La modalidad de la venta para la partida de la obra (paquete 30,
        CR-217). La que la obra ya eligió, distinta de la de su receta, se
        conserva, y también la de una partida con líneas en el plan aprobado."""
        mode = line.construction_execution_mode
        if not mode:
            return {}
        current = task.construction_execution_mode
        if current and current != task.construction_execution_template_id.execution_mode \
                or current != mode and task._construction_in_approved_plan():
            mode = current
        return {'construction_execution_mode': mode}

    def _construction_line_path(self, section, subsection, line):
        """Ruta de la línea: la de la hoja o, sin ella, sección y subsección."""
        path = line.construction_budget_path
        if path:
            return [(code or False, name) for code, name in path]
        return [(False, title.name) for title in (section, subsection) if title]

    def _construction_create_levels_by_path(self, project, levels):
        """Envío con «APU en cualquier nivel» (paquete 1.16, M116-11, I-12):
        un nodo por cada elemento de la ruta de la hoja, en el nivel de la
        plantilla de su profundidad; la fila con precio queda como nodo con
        APU, con su receta, su metrado y su línea de venta. Una fila más
        profunda que la plantilla detiene el envío sin crear nada."""
        Task = self.env['project.task']
        groups = [(self._construction_line_path(section, subsection, line), line)
                  for section, subsection, line in self._construction_budget_groups()]
        too_deep = [(path, line) for path, line in groups if len(path) + 1 > len(levels)]
        if too_deep:
            path, line = too_deep[0]
            raise UserError(self.env._(
                'La fila %(row)s está en el nivel %(depth)s y la plantilla %(template)s de '
                '%(project)s tiene %(levels)s niveles (%(names)s). Use una plantilla más profunda '
                'o suba la fila.', row=line.construction_budget_item or line.name.splitlines()[0],
                depth=len(path) + 1, template=project.construction_level_template_id.name,
                project=project.display_name, levels=len(levels),
                names=' › '.join(levels.mapped('name'))))
        own_recipes = self._construction_copy_quote_recipes(project)
        # Paquete 22, CR-169: las cuentas elegidas en la hoja de planificación, que
        # no cambian la venta.
        site_catalog = self.env.context.get('construction_site_catalog') or {}
        cache = {}

        def node(code, name, level, parent, catalog=None):
            label = ' '.join(filter(None, [code, name])) if code and not (
                name or '').startswith(code) else name
            key = (parent.id, level.id, label)
            # Paquete 1.16, M116-05: la cuenta del catálogo del nivel, si la
            # fila la trae (modo Catálogo o Mixto); nunca sale del título.
            account = Task._construction_catalog_account(level, catalog) \
                if level.analytic_mode in ('catalog', 'mixed') else Task.env[
                    'account.analytic.account']
            # CR-29 b): en modo Catálogo, la cuenta cuyo nombre es el del
            # título (no se crea ninguna).
            if not account and level.analytic_mode == 'catalog':
                account = Task._construction_catalog_account(level, name)
            # CR-30 (paquete 4 de CREVAL): el nodo de un nivel con código se
            # ubica por su código dentro de la obra; el nombre lo da la fila
            # que lo define.
            if code:
                key = (parent.id, level.id, code)
            if key not in cache:
                found = Task.search([
                    ('project_id', '=', project.id), ('parent_id', '=', parent.id),
                    ('construction_level_line_id', '=', level.id), ('name', '=', label)],
                    limit=1)
                if not found and code:
                    found = Task.search([
                        ('project_id', '=', project.id), ('parent_id', '=', parent.id),
                        ('construction_level_line_id', '=', level.id),
                        '|', ('name', '=', code), ('name', '=like', code + ' %')]).filtered(
                        lambda t: _task_code(t.name) == code)[:1]
                    # El nodo creado solo con su código toma el nombre de la
                    # fila que lo define.
                    if found and found.name == code and label != code:
                        found.name = label
                cache[key] = found or Task.create({
                    'name': label, 'project_id': project.id, 'parent_id': parent.id,
                    'construction_level_line_id': level.id, 'user_ids': False,
                    'construction_analytic_account_id': account.id})
            task = cache[key]
            if account and task.construction_analytic_account_id != account and (
                    not task.construction_analytic_account_id
                    or site_catalog and catalog and not task.construction_analytic_own):
                task.construction_analytic_account_id = account
            task._construction_clear_level_sale_line()
            return task

        created = Task
        unknown = set()
        for path, line in groups:
            parent = Task
            catalog = site_catalog.get(line.construction_budget_item) \
                or line.construction_budget_catalog or []
            for depth, (code, name) in enumerate(path):
                value = catalog[depth] if depth < len(catalog) else None
                parent = node(code, name, levels[depth], parent, value)
                if value and levels[depth].analytic_plan_id \
                        and not parent.construction_analytic_account_id:
                    unknown.add((value, levels[depth].analytic_plan_id.name))
            apu_node = node(False, line.name.splitlines()[0], levels[len(path)], parent)
            values = dict(self._construction_partida_values(line, project, own_recipes),
                          construction_has_apu=True,
                          **self._construction_partida_mode_values(line, apu_node))
            if Task.search_count([('id', 'child_of', apu_node.id), ('id', '!=', apu_node.id),
                                  ('construction_has_apu', '=', True)], limit=1):
                # Dividida en subpartidas, el APU es de ellas (paquete 24, CR-186).
                values.pop('construction_execution_template_id', None)
                values['construction_has_apu'] = False
            apu_node.write(values)
            created |= apu_node
        self.message_post(body=self.env._(
            '%(count)s nodos con APU creados o actualizados en los niveles de %(project)s.',
            count=len(created), project=project.display_name))
        if unknown:
            self.message_post(body=self.env._(
                'Valores de catálogo sin cuenta en su plan analítico: %s.',
                ', '.join('%s (%s)' % item for item in sorted(unknown))))
        return {'type': 'ir.actions.act_window', 'res_model': 'project.task',
                'view_mode': 'list,form', 'domain': [('id', 'in', created.ids)],
                'name': self.env._('Partidas de %s', project.display_name)}

    def action_construction_create_levels(self):
        """De la cotización al plan: sección → nivel 1, subsección → nivel 2 y
        partida → nivel 3 de la plantilla de la obra, con su metrado y la línea
        de venta."""
        self.ensure_one()
        project = self.project_id or self.project_ids[:1]
        if not project:
            raise UserError(self.env._('Indique la obra de la cotización %s.', self.name))
        template = project.construction_level_template_id
        levels = template.line_ids.sorted(lambda l: (l.sequence, l.id)) if template else []
        if template.apu_any_level:
            return self._construction_create_levels_by_path(project, levels)
        if len(levels) < 3:
            raise UserError(self.env._(
                'La plantilla de niveles de %s necesita al menos tres niveles (sección, '
                'subsección y partida).', project.display_name))
        Task = self.env['project.task']
        # Las recetas de la cotización pasan a la obra una sola vez (CR-18, D4).
        own_recipes = self._construction_copy_quote_recipes(project)
        cache = {}

        def node(name, level, parent):
            key = (parent.id, level.id, name)
            if key not in cache:
                cache[key] = Task.search([
                    ('project_id', '=', project.id), ('parent_id', '=', parent.id),
                    ('construction_level_line_id', '=', level.id), ('name', '=', name)],
                    limit=1) or Task.create({
                        'name': name, 'project_id': project.id, 'parent_id': parent.id,
                        'construction_level_line_id': level.id, 'user_ids': False})
                cache[key]._construction_clear_level_sale_line()
            return cache[key]

        created = Task
        for section, subsection, line in self._construction_budget_groups():
            parent = Task
            if section:
                parent = node(section.name, levels[0], parent)
            if subsection:
                parent = node(subsection.name, levels[1], parent)
            partida = node(line.name.splitlines()[0], levels[2], parent)
            partida.write(dict(
                self._construction_partida_values(line, project, own_recipes),
                **self._construction_partida_mode_values(line, partida)))
            created |= partida
        self.message_post(body=self.env._(
            '%(count)s partidas creadas o actualizadas en los niveles de %(project)s.',
            count=len(created), project=project.display_name))
        return {'type': 'ir.actions.act_window', 'res_model': 'project.task',
                'view_mode': 'list,form', 'domain': [('id', 'in', created.ids)],
                'name': self.env._('Partidas de %s', project.display_name)}

