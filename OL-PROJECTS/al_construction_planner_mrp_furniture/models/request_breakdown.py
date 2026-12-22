# -*- coding: utf-8 -*-
"""Despiece del requerimiento (paquete 1.26, M126-12 y M126-13): lectura del
Excel, emparejamiento de sus materiales, piezas por mueble y lo que cambia al
aplicarlo. Nada se guarda hasta «Aplicar despiece»: lo leído vive en un
registro temporal."""
import base64
import io
import re
import unicodedata
from collections import defaultdict

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang

AREA_WARNING_RATIO = 0.02
SHEET_TOLERANCE_MM = 10
SHEETS = [('pieces', 'PIEZAS'), ('materials', 'MATERIALES')]
REQUIRED = {
    'pieces': ('apartment', 'furniture', 'piece_ref', 'qty', 'piece_type', 'length', 'width',
               'thickness', 'material'),
    'materials': ('type', 'code', 'qty', 'unit'),
}


def norm(value):
    """Sin tildes, mayúsculas ni espacios de más."""
    text = unicodedata.normalize('NFKD', str(value if value is not None else ''))
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).lower().split())


def header_key(value):
    return norm(value).replace(' ', '_')


def level_key(value):
    """«DPTO-0201», «Dpto 201» y «201» son lo mismo."""
    text = re.sub(r'\b(dpto|dto|departamento|depto)\b[\s.\-_]*', '', norm(value))
    text = re.sub(r'(?<!\d)0+(?=\d)', '', text)
    return re.sub(r'[^a-z0-9]', '', text)


def number(value):
    if value in (None, ''):
        return None
    try:
        return float(str(value).replace(',', '.'))
    except ValueError:
        return None


def words(text):
    return {w for w in re.findall(r'[a-z]+', norm(text)) if len(w) > 1 and w not in (
        'de', 'con', 'mm', 'mdp', 'mdf', 'para', 'tapacanto', 'canto', 'melamina', 'tablero', 'x')}


def decimals_in(text):
    return [float(n.replace(',', '.')) for n in re.findall(r'\d+(?:[.,]\d+)?', str(text or ''))]


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_use_breakdown = fields.Boolean(
        string='Usar despiece en los requerimientos de fabricación')
    construction_breakdown_required = fields.Boolean(string='Exigir despiece para pedir corte')
    construction_breakdown_suggest = fields.Float(
        string='Umbral de «Sugerido» (%)', default=90.0)
    construction_breakdown_min = fields.Float(string='Mínimo de coincidencia (%)', default=50.0)
    construction_breakdown_categ_id = fields.Many2one(
        'product.category', string='Categoría de los productos-pieza')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_use_breakdown = fields.Boolean(
        related='company_id.construction_use_breakdown', readonly=False)
    construction_breakdown_required = fields.Boolean(
        related='company_id.construction_breakdown_required', readonly=False)
    construction_breakdown_suggest = fields.Float(
        related='company_id.construction_breakdown_suggest', readonly=False)
    construction_breakdown_min = fields.Float(
        related='company_id.construction_breakdown_min', readonly=False)
    construction_breakdown_categ_id = fields.Many2one(
        related='company_id.construction_breakdown_categ_id', readonly=False)


class ConstructionBreakdownColumn(models.Model):
    _name = 'construction.breakdown.column'
    _description = 'Formato de carga del despiece'
    _order = 'sheet, sequence, id'

    sequence = fields.Integer(string='Secuencia', default=10)
    sheet = fields.Selection(SHEETS, string='Hoja', required=True)
    field_key = fields.Char(string='Campo', required=True, readonly=True)
    name = fields.Char(string='Columna del archivo', required=True)

    _field_unique = models.Constraint('UNIQUE(sheet, field_key)', 'El campo ya tiene columna.')


class ConstructionBreakdownEquivalence(models.Model):
    _name = 'construction.breakdown.equivalence'
    _description = 'Equivalencia de material por obra'
    _order = 'project_id, code'

    project_id = fields.Many2one('project.project', string='Obra', required=True, index=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, default=lambda self: self.env.company)
    code = fields.Char(string='Código del archivo', required=True)
    product_id = fields.Many2one('product.product', string='Producto', required=True)
    user_id = fields.Many2one('res.users', string='Usuario', default=lambda self: self.env.user)
    date = fields.Datetime(string='Fecha', default=fields.Datetime.now)

    _code_unique = models.Constraint(
        'UNIQUE(project_id, company_id, code)', 'El código ya tiene producto en la obra.')


class ConstructionBreakdownAssignment(models.Model):
    _name = 'construction.breakdown.assignment'
    _description = 'Mueble del archivo asignado por obra'

    project_id = fields.Many2one('project.project', string='Obra', required=True, index=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, default=lambda self: self.env.company)
    key = fields.Char(string='Mueble del archivo', required=True)
    task_id = fields.Many2one(
        'project.task', string='Mueble', help='Vacío: se descarta.', ondelete='cascade')

    _key_unique = models.Constraint(
        'UNIQUE(project_id, company_id, key)', 'El mueble ya está asignado en la obra.')


class ConstructionBreakdownPiece(models.Model):
    _name = 'construction.breakdown.piece'
    _description = 'Pieza del despiece'
    _order = 'request_id, task_id, area_m2 desc, id'

    request_id = fields.Many2one(
        'construction.manufacturing.request', string='Requerimiento', required=True,
        ondelete='cascade', index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    # Paquete 1.27, M127-04: vacío, la pieza es de un mueble del archivo que no
    # calza con el árbol; su costo se reparte en proporción al plan.
    task_id = fields.Many2one('project.task', string='Mueble', index=True)
    piece_ref = fields.Char(string='Pieza', required=True)
    piece_type = fields.Char(string='Tipo')
    module = fields.Char(string='Módulo')
    length_mm = fields.Float(string='Largo (mm)')
    width_mm = fields.Float(string='Ancho (mm)')
    thickness_mm = fields.Float(string='Espesor (mm)')
    material_code = fields.Char(string='Material del archivo')
    product_id = fields.Many2one('product.product', string='Material')
    edge_l1_id = fields.Many2one('product.product', string='Canto largo 1')
    edge_l2_id = fields.Many2one('product.product', string='Canto largo 2')
    edge_a1_id = fields.Many2one('product.product', string='Canto ancho 1')
    edge_a2_id = fields.Many2one('product.product', string='Canto ancho 2')
    groove = fields.Char(string='Ranura')
    drilling = fields.Char(string='Perforaciones')
    qty = fields.Float(string='Cantidad', default=1.0)
    area_m2 = fields.Float(string='Área (m²)', digits=(16, 4))
    edge_m = fields.Float(string='Canto (m)', digits=(16, 3))
    piece_product_id = fields.Many2one('product.product', string='Producto-pieza')

    def _edge_meters(self):
        """{canto: metros} de la fila, sin sobrante."""
        self.ensure_one()
        result = defaultdict(float)
        for edge, side in ((self.edge_l1_id, self.length_mm), (self.edge_l2_id, self.length_mm),
                           (self.edge_a1_id, self.width_mm), (self.edge_a2_id, self.width_mm)):
            if edge:
                result[edge] += side / 1000 * self.qty
        return result


class ConstructionBreakdownLoad(models.TransientModel):
    """Lo leído del archivo, mientras se empareja y se revisa."""
    _name = 'construction.breakdown.load'
    _description = 'Carga del despiece'

    request_id = fields.Many2one('construction.manufacturing.request', required=True)
    filename = fields.Char()
    file = fields.Binary(attachment=False)
    data = fields.Json()


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    piece_ids = fields.One2many(
        'construction.breakdown.piece', 'request_id', string='Piezas', readonly=True)
    breakdown_date = fields.Datetime(string='Despiece cargado', readonly=True)
    breakdown_remnants = fields.Integer(string='Retazos de la optimización', readonly=True)
    breakdown_waste_pct = fields.Float(string='Merma de la optimización (%)', readonly=True)

    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {
            'piece_ids', 'breakdown_date', 'breakdown_remnants', 'breakdown_waste_pct'}

    def _check_cut_ready(self):
        # Lo registrado a mano desde la orden impresa (M127-03) también vale.
        if self.company_id.construction_use_breakdown \
                and self.company_id.construction_breakdown_required and not self.breakdown_date \
                and self.real_source != 'manual':
            raise UserError(self.env._('Falta cargar el despiece'))
        return super()._check_cut_ready()

    def _check_breakdown(self):
        self._check_stage_manager('cut')
        self._check_global()
        if not self.company_id.construction_use_breakdown:
            raise UserError(self.env._('La compañía no usa despiece en sus requerimientos.'))

    # ------------------------------------------------------------------
    # Paso 1 · Archivo
    # ------------------------------------------------------------------
    def breakdown_read(self, filename, content):
        self._check_breakdown()
        if not (filename or '').lower().endswith('.xlsx'):
            raise UserError(self.env._(
                'El archivo debe ser Excel (.xlsx) con las hojas PIEZAS y MATERIALES.'))
        sheets = self._breakdown_sheets(content)
        pieces, errors, warnings = self._breakdown_pieces(sheets['pieces'])
        materials, summary, more = self._breakdown_materials(sheets['materials'])
        errors += more
        known = {row['code'] for row in materials}
        for code in sorted({row['material'] for row in pieces} - known):
            errors.append(self._issue(self.env._(
                'El material «%s» de PIEZAS no está en MATERIALES.', code),
                [r['row'] for r in pieces if r['material'] == code]))
        assigned = {a.key: a for a in self.env['construction.breakdown.assignment'].sudo().search([
            ('project_id', '=', self.project_id.id), ('company_id', '=', self.company_id.id)])}
        spaces = self._breakdown_space_keys()
        assignments = {}
        for row in pieces:
            key = row['key']
            if key in assignments:
                continue
            saved = assigned.get(key)
            if saved and (not saved.task_id or saved.task_id in self.space_task_ids):
                assignments[key] = saved.task_id.id or -1
            else:
                assignments[key] = spaces.get(key, False)
        load = self.env['construction.breakdown.load'].sudo().create({
            'request_id': self.id, 'filename': filename, 'file': content,
            'data': {'pieces': pieces, 'materials': materials, 'summary': summary,
                     'errors': errors, 'warnings': warnings, 'assignments': assignments,
                     'matches': {}}})
        return dict(self._breakdown_step1(load), load_id=load.id)

    def breakdown_template(self):
        """La plantilla vacía, con las columnas configuradas."""
        self._check_breakdown()
        import openpyxl

        book = openpyxl.Workbook()
        book.remove(book.active)
        for key, title in SHEETS:
            book.create_sheet(title).append(self.env['construction.breakdown.column'].sudo().search(
                [('sheet', '=', key)]).mapped('name'))
        stream = io.BytesIO()
        book.save(stream)
        return base64.b64encode(stream.getvalue()).decode()

    def _issue(self, text, rows=()):
        return {'text': text, 'rows': list(rows)[:200]}

    def _breakdown_sheets(self, content):
        import openpyxl

        try:
            book = openpyxl.load_workbook(
                io.BytesIO(base64.b64decode(content)), read_only=True, data_only=True)
        except Exception as error:
            raise UserError(self.env._(
                'El archivo debe ser Excel (.xlsx) con las hojas PIEZAS y MATERIALES.'
            )) from error
        by_name = {norm(sheet.title): sheet for sheet in book.worksheets}
        columns = defaultdict(dict)
        for column in self.env['construction.breakdown.column'].sudo().search([]):
            columns[column.sheet][column.field_key] = column.name
        result = {}
        for key, title in SHEETS:
            sheet = by_name.get(norm(title))
            if sheet is None:
                raise UserError(self.env._('Falta la hoja %s.', title))
            rows = sheet.iter_rows(values_only=True)
            header = [header_key(cell) for cell in next(rows, ())]
            positions = {}
            for field_key, name in columns[key].items():
                if header_key(name) in header:
                    positions[field_key] = header.index(header_key(name))
            for field_key in REQUIRED[key]:
                if field_key not in positions:
                    raise UserError(self.env._(
                        'Falta la columna «%(column)s» en la hoja %(sheet)s.',
                        column=columns[key].get(field_key, field_key), sheet=title))
            result[key] = [
                (line, {f: row[i] if i < len(row) else None for f, i in positions.items()})
                for line, row in enumerate(rows, start=2)
                if any(value not in (None, '') for value in row)]
        return result

    def _breakdown_pieces(self, rows):
        names = {c.field_key: c.name for c in self.env['construction.breakdown.column'].sudo()
                 .search([('sheet', '=', 'pieces')])}
        result, errors, warnings, seen = [], [], [], {}
        area_rows, site_rows = [], set()
        # La obra puede venir con su código, con su nombre o con los dos.
        site, label = norm(self.sudo().project_id.name), norm(self._site_label())
        for line, row in rows:
            missing = [f for f in ('material', 'piece_ref') if row.get(f) in (None, '')]
            values = {}
            for field_key in ('length', 'width', 'thickness', 'qty'):
                values[field_key] = number(row.get(field_key))
                if not values[field_key] or values[field_key] <= 0:
                    missing.append(field_key)
            if missing:
                errors.append(self._issue(self.env._(
                    'Fila %(row)s: falta %(column)s', row=line,
                    column=', '.join(names.get(f, f) for f in missing)), [line]))
                continue
            if values['qty'] < 1:
                errors.append(self._issue(self.env._(
                    'Fila %s: la cantidad mínima es 1.', line), [line]))
                continue
            ref = str(row['piece_ref']).strip()
            if ref in seen:
                errors.append(self._issue(self.env._(
                    'Fila %(row)s: la pieza «%(ref)s» ya está en la fila %(other)s.', row=line,
                    ref=ref, other=seen[ref]), [line, seen[ref]]))
                continue
            seen[ref] = line
            area = number(row.get('area'))
            computed = values['length'] * values['width'] / 1e6
            if area and abs(area - computed) / computed > AREA_WARNING_RATIO:
                area_rows.append(line)
            if row.get('site') and label not in norm(row['site']) \
                    and norm(row['site']) not in site:
                site_rows.add(str(row['site']))
            apartment, furniture = str(row.get('apartment') or ''), str(row.get('furniture') or '')
            result.append({
                'row': line, 'ref': ref, 'apartment': apartment, 'furniture': furniture,
                'key': '%s|%s' % (level_key(apartment), level_key(furniture)),
                'type': str(row.get('piece_type') or ''), 'module': str(row.get('module') or ''),
                'length': values['length'], 'width': values['width'],
                'thickness': values['thickness'], 'qty': values['qty'],
                'material': str(row['material']).strip(),
                'edges': [str(row.get(f) or '').strip() for f in (
                    'edge_l1', 'edge_l2', 'edge_a1', 'edge_a2')],
                'groove': str(row.get('groove') or ''),
                'drilling': str(row.get('drilling') or '')})
        if area_rows:
            warnings.append(self._issue(
                self.env._('1 fila tiene área distinta de largo × ancho en más de 2 %; se usa '
                           'largo × ancho.') if len(area_rows) == 1 else self.env._(
                    '%s filas tienen área distinta de largo × ancho en más de 2 %%; se usa '
                    'largo × ancho.', len(area_rows)), area_rows))
        for text in sorted(site_rows):
            warnings.append(self._issue(self.env._(
                'La obra del archivo dice «%s»; se toma la del requerimiento.', text)))
        if not rows:
            errors.append(self._issue(self.env._('La hoja PIEZAS no tiene filas.')))
        return result, errors, warnings

    def _breakdown_materials(self, rows):
        result, errors = {}, []
        summary = {'remnants': 0, 'waste': 0.0, 'rows': len(rows)}
        for line, row in rows:
            kind = norm(row.get('type'))
            kind = 'board' if kind.startswith('tabl') else 'edge' if 'canto' in kind \
                else 'remnant' if kind.startswith('retaz') else False
            code, qty = str(row.get('code') or '').strip(), number(row.get('qty'))
            if not kind or not code or qty is None or qty <= 0:
                errors.append(self._issue(self.env._(
                    'Fila %s de MATERIALES: falta el tipo, el código o la cantidad.', line),
                    [line]))
                continue
            summary['waste'] = max(summary['waste'], number(row.get('waste_pct')) or 0.0)
            if kind == 'remnant':
                summary['remnants'] += int(qty)
                continue
            item = result.setdefault(code, {
                'code': code, 'kind': kind, 'qty': 0.0,
                'description': str(row.get('description') or ''),
                'thickness': number(row.get('thickness')), 'length': number(row.get('length')),
                'width': number(row.get('width'))})
            item['qty'] += qty
            if norm(row.get('unit')) in ('m2', 'm²') and kind == 'board':
                item['square'] = True
        return list(result.values()), summary, errors

    def _breakdown_space_keys(self):
        """{departamento|mueble: ambiente}, por el nombre y por la tipología.
        Lo que sirve a dos muebles no casa solo."""
        found = defaultdict(set)
        for space in self.sudo().space_task_ids:
            apartment = level_key(space.construction_apartment_task_id.name
                                  or space.construction_floor_task_id.name)
            typology = space.construction_typology_id
            for name in {space.name, typology.code, typology.name} - {False, None, ''}:
                found['%s|%s' % (apartment, level_key(name))].add(space.id)
        return {key: ids.pop() for key, ids in found.items() if len(ids) == 1}

    def _breakdown_load(self, load_id):
        self._check_breakdown()
        load = self.env['construction.breakdown.load'].sudo().browse(load_id).exists()
        if not load or load.request_id != self or load.create_uid != self.env.user:
            raise UserError(self.env._('La carga venció: vuelve a elegir el archivo.'))
        return load

    def breakdown_assign(self, load_id, key, task_id):
        """``task_id`` -1: descartar."""
        load = self._breakdown_load(load_id)
        if task_id and task_id != -1 and task_id not in self.space_task_ids.ids:
            raise UserError(self.env._('El mueble no es de este requerimiento.'))
        data = dict(load.data)
        data['assignments'] = dict(data['assignments'], **{key: task_id or False})
        load.data = data
        return dict(self._breakdown_step1(load), load_id=load.id)

    def _breakdown_kept(self, data):
        return [row for row in data['pieces'] if (data['assignments'].get(row['key']) or 0) > 0]

    def _breakdown_unassigned(self, data):
        """M127-04: filas de muebles del archivo sin asignar (no descartados)."""
        return [row for row in data['pieces'] if not data['assignments'].get(row['key'])]

    def _breakdown_step1(self, load):
        data = load.data
        pieces = data['pieces']
        unmatched = {}
        for row in pieces:
            if not data['assignments'].get(row['key']):
                unmatched.setdefault(row['key'], {
                    'key': row['key'], 'name': '%s %s' % (row['apartment'], row['furniture']),
                    'rows': 0})['rows'] += 1
        matched = {t for t in data['assignments'].values() if t and t > 0}
        warnings = list(data['warnings'])
        spaces = self.sudo().space_task_ids
        if 'construction_measured' in spaces._fields:
            unmeasured = spaces.filtered(lambda s: s.id in matched and not s.construction_measured)
            if unmeasured:
                warnings.append(self._issue(self.env._(
                    'Sin marcar como medidos: %s.', ', '.join(
                        self._space_path(s) for s in unmeasured))))
        absent = spaces.filtered(lambda s: s.id not in matched)
        if absent and not unmatched:
            warnings.append(self._issue(self.env._(
                'No traen piezas en el archivo: %s.', ', '.join(
                    self._space_path(s) for s in absent))))
        boards = [m for m in data['materials'] if m['kind'] == 'board']
        edges = [m for m in data['materials'] if m['kind'] == 'edge']
        return {
            'filename': load.filename, 'read': self._moment_label(load.create_date),
            'piece_rows': len(pieces), 'material_rows': data['summary']['rows'],
            'pieces': int(sum(r['qty'] for r in pieces)),
            'spaces': len(matched), 'spaces_total': len(spaces),
            'boards': round(sum(m['qty'] for m in boards), 2),
            'edges': round(sum(m['qty'] for m in edges)), 'edge_codes': len(edges),
            'remnants': data['summary']['remnants'], 'waste': data['summary']['waste'],
            'errors': data['errors'], 'warnings': warnings,
            'unmatched': list(unmatched.values()),
            'options': [{'id': s.id, 'name': self._space_path(s)} for s in spaces.sorted(
                lambda s: (s.construction_apartment_task_id.name or '', s.name or ''))],
            # M127-04: los muebles sin asignar no detienen la carga.
            'can_next': not data['errors'] and bool(matched),
        }

    def _space_path(self, space):
        return ' · '.join(filter(None, [space.name, space.construction_apartment_task_id.name]))

    # ------------------------------------------------------------------
    # Paso 2 · Emparejar
    # ------------------------------------------------------------------
    def breakdown_match(self, load_id):
        load = self._breakdown_load(load_id)
        data = load.data
        if data['errors']:
            raise UserError(self.env._('Corrige los errores del archivo.'))
        Family_sudo = self.env['construction.material.family'].sudo()
        products = self.env['product.product'].with_company(self.company_id).search([
            ('type', '=', 'consu'), '|', ('company_id', '=', False),
            ('company_id', '=', self.company_id.id)]).filtered(
                lambda p: not p.construction_is_remnant)
        families = Family_sudo._by_product(products)
        by_kind = defaultdict(list)
        for product in products:
            by_kind[families[product].kind].append((product, self._match_facts(product)))
        saved = {e.code: e.product_id for e in self.env['construction.breakdown.equivalence']
                 .sudo().search([('project_id', '=', self.project_id.id),
                                 ('company_id', '=', self.company_id.id)])}
        company = self.company_id
        rows = []
        for material in data['materials']:
            options = sorted((
                (self._match_score(material, facts) + (product,))
                for product, facts in by_kind[material['kind']]), key=lambda o: -o[0])[:3]
            options = [o for o in options if o[0] >= company.construction_breakdown_min]
            chosen = data['matches'].get(material['code'])
            product = self.env['product.product'].browse(chosen) if chosen else \
                saved.get(material['code'], self.env['product.product'])
            state = 'confirmed' if product else 'none'
            if not product and options:
                close = len(options) > 1 and options[0][0] - options[1][0] < 5
                state = 'suggested' if options[0][0] >= company.construction_breakdown_suggest \
                    and not close else 'review'
                if state == 'suggested':
                    product = options[0][2]
            score = options[0][0] if options else 0.0
            why = options[0][1] if options else self.env._('ningún producto parecido')
            if state == 'confirmed':
                score, why = 100.0, self.env._('emparejado en esta obra')
            size = ' × '.join('%g' % v for v in (material.get('length'), material.get('width'))
                              if v)
            rows.append({
                'code': material['code'], 'kind': material['kind'],
                'description': ' · '.join(filter(None, [material['description'], size])),
                'qty': '%s %s' % (
                    formatLang(self.env, material['qty'],
                               digits=2 if material['kind'] == 'board' else 0),
                    self.env._('pl.') if material['kind'] == 'board' else 'm'),
                'product': self._match_option(product, families) if product else False,
                'options': [dict(self._match_option(o[2], families), score=round(o[0]))
                            for o in options],
                'score': round(score), 'why': why, 'state': state})
        order = {'none': 0, 'review': 1, 'suggested': 2, 'confirmed': 3}
        rows.sort(key=lambda r: order[r['state']])
        return {'rows': rows}

    def _match_option(self, product, families):
        family = families.get(product) or self.env['construction.material.family']
        return {'id': product.id, 'color': product.construction_swatch_color or '#eceef1',
                'name': product.construction_plant_name or product.name,
                'detail': product.construction_plant_detail or family.name or ''}

    def _match_facts(self, product):
        template = product.product_tmpl_id
        text = ' '.join(filter(None, [
            template.name, template.construction_plant_name, template.construction_plant_detail,
            ' '.join(product.product_template_attribute_value_ids.mapped('name'))]))
        return {'words': words(text), 'numbers': decimals_in(text),
                'codes': {norm(c) for c in [product.default_code, *template.seller_ids.mapped(
                    'product_code')] if c}}

    def _match_score(self, material, facts):
        """(porcentaje, motivo): código, palabras, espesor y medida. Lo que el
        archivo no trae no cuenta."""
        if norm(material['code']) in facts['codes']:
            return 100.0, self.env._('mismo código')
        parts, why = [], []
        wanted = words(material['description'] or material['code'])
        if wanted:
            hit = {w for w in wanted if any(
                w == f or len(w) > 3 and len(f) > 3 and (w.startswith(f) or f.startswith(w))
                for f in facts['words'])}
            parts.append((60.0, len(hit) / len(wanted)))
            if hit:
                why.append('«%s»' % ' '.join(sorted(hit)))
        if material.get('thickness'):
            same = any(abs(n - material['thickness']) < 0.06 for n in facts['numbers'])
            parts.append((25.0, 1.0 if same else 0.0))
            if same:
                why.append(self.env._('espesor'))
        if material['kind'] == 'board' and material.get('length') and material.get('width'):
            same = all(any(abs(n - v) <= SHEET_TOLERANCE_MM for n in facts['numbers'])
                       for v in (material['length'], material['width']))
            parts.append((15.0, 1.0 if same else 0.0))
            if same:
                why.append(self.env._('medida'))
        total = sum(weight for weight, _value in parts)
        # Solo el espesor no identifica un producto.
        if not total or not wanted or not parts[0][1]:
            return 0.0, ''
        return sum(w * v for w, v in parts) / total * 100, ', '.join(why)

    def breakdown_confirm(self, load_id, matches):
        """``matches``: {código: producto}."""
        load = self._breakdown_load(load_id)
        data = dict(load.data)
        codes = {m['code'] for m in data['materials']}
        chosen = dict(data['matches'])
        for code, product_id in (matches or {}).items():
            product = self.env['product.product'].browse(product_id).exists()
            if code not in codes or not product:
                raise UserError(self.env._('Elige un producto para «%s».', code))
            chosen[code] = product.id
        data['matches'] = chosen
        load.data = data
        return self.breakdown_match(load_id)

    def breakdown_search(self, load_id, kind, term):
        self._breakdown_load(load_id)
        families = self.env['construction.material.family'].sudo()
        found = self.env['product.product'].search(
            ['&', ('type', '=', 'consu'), '|', '|', ('construction_plant_name', 'ilike', term),
             ('name', 'ilike', term), ('default_code', 'ilike', term)], limit=40)
        kinds = families._by_product(found)
        return [self._match_option(p, kinds) for p in found
                if kinds[p].kind == kind and not p.construction_is_remnant][:6]

    # ------------------------------------------------------------------
    # Paso 3 · Revisar y aplicar
    # ------------------------------------------------------------------
    def _breakdown_products(self, load):
        """{código: producto} con lo confirmado aquí o antes en la obra."""
        result = {e.code: e.product_id for e in self.env['construction.breakdown.equivalence']
                  .sudo().search([('project_id', '=', self.project_id.id),
                                  ('company_id', '=', self.company_id.id)])}
        for code, product_id in load.data['matches'].items():
            result[code] = self.env['product.product'].browse(product_id)
        missing = [m['code'] for m in load.data['materials'] if not result.get(m['code'])]
        if missing:
            raise UserError(self.env._('Falta emparejar: %s.', ', '.join(missing)))
        return result

    def _breakdown_totals(self, load):
        products = self._breakdown_products(load)
        totals = defaultdict(float)
        meter = self.env.ref('uom.product_uom_meter')
        for material in load.data['materials']:
            product, qty = products[material['code']], material['qty']
            if material['kind'] == 'board':
                area = product.construction_sheet_area_m2 or (
                    (material.get('length') or 0) * (material.get('width') or 0) / 1e6)
                square = self.env.ref('uom.product_uom_square_meter', raise_if_not_found=False)
                # Una plancha también se define en m²: solo cuenta la unidad m².
                in_square = product.uom_id == square
                if material.get('square') and not in_square and area:
                    qty /= area
                elif not material.get('square') and in_square and area:
                    qty *= area
            elif product.uom_id._has_common_reference(meter):
                qty = meter._compute_quantity(qty, product.uom_id, round=False)
            totals[product] += qty
        return totals

    def breakdown_review(self, load_id):
        load = self._breakdown_load(load_id)
        totals = self._breakdown_totals(load)
        plan = defaultdict(float)
        for by_product in self._plan_qty('cut').values():
            for product, qty in by_product.items():
                plan[product] += qty
        families = self.env['construction.material.family'].sudo()._by_product(
            set(totals) | set(plan))
        rows = []
        for product in set(totals) | set(plan):
            data = self._product_data(product, families[product])
            data.update(qty=totals.get(product, 0.0), plan=plan.get(product, 0.0),
                        unit=self._unit_label(product, data['kind'], 2))
            rows.append(data)
        rows.sort(key=lambda r: (r['kind'] != 'board', -r['qty']))
        kept = self._breakdown_kept(load.data)
        rule = 'piece' if self._piece_switch() else 'area'
        picking_type = self._cut_picking_type()
        return {
            'rows': rows, 'tolerance': self.sudo().plan_id.exceed_tolerance,
            'boards': sum(r['qty'] for r in rows if r['kind'] == 'board'),
            'edges': sum(r['qty'] for r in rows if r['kind'] == 'edge'),
            'plan_boards': sum(r['plan'] for r in rows if r['kind'] == 'board'),
            'plan_edges': sum(r['plan'] for r in rows if r['kind'] == 'edge'),
            'pieces': int(sum(r['qty'] for r in kept)),
            'spaces': len({load.data['assignments'][r['key']] for r in kept}),
            'noun': self._noun(2), 'rule': self._rule_text(rule),
            'costing': self.env._('encendido') if rule == 'piece' else self.env._('apagado'),
            'picking_type': '%s · %s' % (
                picking_type.name, self._warehouse_name(picking_type.warehouse_id)),
            'requested': bool(self.cut_requested_date),
        }

    def _rule_text(self, rule):
        return {
            'plan': self.env._('Cada mueble toma el costo de su partida del plan; la diferencia '
                               'queda en el requerimiento.'),
            'equal': self.env._('En partes iguales entre los muebles del nivel donde se cargó.'),
            'area': self.env._('Se reparte por el área y el canto de las piezas de cada mueble.'),
            'piece': self.env._('Cada pieza lleva su costo y el mueble suma sus piezas.'),
        }[rule]

    def breakdown_apply(self, load_id):
        """Devuelve {'extra': [...], 'less': [...]} si ya se había pedido."""
        load = self._breakdown_load(load_id)
        step = self._breakdown_step1(load)
        if not step['can_next']:
            raise UserError(self.env._('El archivo tiene errores o muebles sin asignar.'))
        self.lock_for_update()
        request = self.sudo()
        totals = self._breakdown_totals(load)
        products = self._breakdown_products(load)
        request._breakdown_remember(load, products)
        request._breakdown_store_pieces(load, products)
        summary = load.data['summary']
        request.write({
            'breakdown_date': fields.Datetime.now(), 'breakdown_remnants': summary['remnants'],
            'breakdown_waste_pct': summary['waste']})
        attachment = self.env['ir.attachment'].sudo().create({
            'name': load.filename, 'datas': load.file, 'res_model': self._name, 'res_id': self.id})
        text = self.env._(
            'Despiece cargado: %(pieces)s piezas en %(spaces)s %(noun)s',
            pieces=int(sum(request.piece_ids.mapped('qty'))),
            spaces=len(request.piece_ids.task_id), noun=self._noun(2))
        self._add_event(text, role=self.env._('Jefe de planta de producción'))
        self.message_post(body='%s: %s' % (self.env.user.name, text),
                          attachment_ids=attachment.ids)
        request.activity_feedback(['al_construction_planner_mrp_furniture.mail_activity_load_breakdown'])
        if self.cut_requested_date:
            result = request._breakdown_difference(totals)
        else:
            request._breakdown_set_material(totals)
            result = {'extra': [], 'less': []}
        load.unlink()
        return result

    def _breakdown_remember(self, load, products):
        Equivalence = self.env['construction.breakdown.equivalence']
        own = {e.code: e for e in Equivalence.search([
            ('project_id', '=', self.project_id.id), ('company_id', '=', self.company_id.id)])}
        for material in load.data['materials']:
            code, product = material['code'], products[material['code']]
            if code not in own:
                Equivalence.create({'project_id': self.project_id.id, 'code': code,
                                    'company_id': self.company_id.id, 'product_id': product.id,
                                    'user_id': self.env.user.id})
            elif own[code].product_id != product:
                own[code].write({'product_id': product.id, 'user_id': self.env.user.id,
                                 'date': fields.Datetime.now()})
        Assignment = self.env['construction.breakdown.assignment']
        automatic = self._breakdown_space_keys()
        saved = {a.key: a for a in Assignment.search([
            ('project_id', '=', self.project_id.id), ('company_id', '=', self.company_id.id)])}
        for key, task_id in load.data['assignments'].items():
            if automatic.get(key) == task_id or not task_id:
                # Sin asignar (M127-04) no se recuerda: el archivo siguiente pregunta.
                continue
            task = task_id if task_id > 0 else False
            if key in saved:
                saved[key].task_id = task
            else:
                Assignment.create({'project_id': self.project_id.id, 'key': key,
                                   'company_id': self.company_id.id, 'task_id': task})

    def _breakdown_piece_values(self, load, row, products):
        """Los datos de una pieza; el tipo del catálogo lo suma M134-01."""
        empty = self.env['product.product']
        edges = [products.get(code, empty) if code else empty for code in row['edges']]
        sides = (row['length'], row['length'], row['width'], row['width'])
        return {
            'request_id': self.id,
            'task_id': (load.data['assignments'].get(row['key']) or 0) > 0
            and load.data['assignments'][row['key']] or False,
            'piece_ref': row['ref'], 'piece_type': row['type'], 'module': row['module'],
            'length_mm': row['length'], 'width_mm': row['width'],
            'thickness_mm': row['thickness'], 'material_code': row['material'],
            'product_id': products[row['material']].id,
            'edge_l1_id': edges[0].id, 'edge_l2_id': edges[1].id,
            'edge_a1_id': edges[2].id, 'edge_a2_id': edges[3].id,
            'groove': row['groove'], 'drilling': row['drilling'], 'qty': row['qty'],
            'area_m2': row['length'] * row['width'] / 1e6 * row['qty'],
            'edge_m': sum(side / 1000 * row['qty']
                          for edge, side in zip(edges, sides) if edge),
        }

    def _breakdown_store_pieces(self, load, products):
        values = [self._breakdown_piece_values(load, row, products) for row in
                  self._breakdown_kept(load.data) + self._breakdown_unassigned(load.data)]
        if self.cut_by_piece:
            # Ya cortándose por pieza: las piezas pedidas no se cambian.
            return
        self.piece_ids.unlink()
        self.env['construction.breakdown.piece'].create(values)
        if self._piece_switch():
            self._breakdown_piece_products()

    def _breakdown_piece_products(self):
        """Productos-pieza, con la lógica del importador del costeo."""
        if 'mrp.piece.import.wizard' not in self.env:
            return
        categ = self.company_id.construction_breakdown_categ_id
        if not categ:
            raise UserError(self.env._(
                'Configura la categoría de los productos-pieza en Ajustes › Manufactura.'))
        project = getattr(self.project_id, 'construction_code', False) or self.project_id.name
        # El tablero del corte debe estar en la orden para costear por medida.
        rows = [{
            'project': project, 'piece': piece.piece_ref, 'material': piece.product_id.id,
            'length': piece.length_mm, 'width': piece.width_mm,
            'area': piece.length_mm * piece.width_mm / 1e6,
            'edge_ml': piece.edge_m / piece.qty} for piece in self.piece_ids.filtered('task_id')]
        created = self.env['mrp.piece.import.wizard']._create_piece_products(
            rows, {row['material']: self.env['product.product'].browse(row['material'])
                   for row in rows}, categ)
        for piece in self.piece_ids.filtered('task_id'):
            piece.piece_product_id = created[(project, piece.piece_ref)]
        # La pieza viaja como el paquete que reemplaza: con sus rutas.
        packages = self._assembly_orders().move_raw_ids.filtered(
            'bom_line_id.construction_intermediate').product_id
        routes = packages.route_ids | packages.categ_id.total_route_ids
        if routes and not categ.total_route_ids:
            self.piece_ids.piece_product_id.product_tmpl_id.route_ids = routes
        self.piece_ids.mapped(lambda p: p.edge_l1_id | p.edge_l2_id | p.edge_a1_id | p.edge_a2_id
                              ).product_tmpl_id.piece_is_edge_banding = True

    def _breakdown_set_material(self, totals):
        """El bloque toma las cantidades del despiece; lo que no viene queda
        en cero y lo cargado por nivel se reemplaza."""
        Material = self.env['construction.manufacturing.request.material']
        lines = self._stage_lines('cut')
        lines.filtered('task_id').unlink()
        lines = self._stage_lines('cut')
        by_product = {line.product_id: line for line in lines}
        for line in lines:
            line.qty = totals.get(line.product_id, 0.0)
        Material.create([{
            'request_id': self.id, 'stage': 'cut', 'product_id': product.id, 'qty': qty}
            for product, qty in totals.items() if product not in by_product])

    def _breakdown_difference(self, totals):
        """Después de pedir: lo de más va a un complementario; lo de menos se
        descuenta de lo que el almacén no ha entregado."""
        ordered = self._stage_totals('cut')
        for order in self.complement_ids.filtered(lambda p: p.state != 'cancel'):
            for move in order.move_raw_ids.filtered('construction_supply_stage'):
                ordered[move.product_id] = ordered.get(move.product_id, 0.0) + (
                    move.construction_need_qty or move.product_uom_qty)
        families = self.env['construction.material.family'].sudo()._by_product(
            set(totals) | set(ordered))
        extra, less = [], []
        for product in set(totals) | set(ordered):
            delta = totals.get(product, 0.0) - ordered.get(product, 0.0)
            if product.uom_id.is_zero(delta):
                continue
            data = self._product_data(product, families[product])
            data.update(qty=abs(delta), unit=self._unit_label(product, data['kind'], 2))
            if delta > 0:
                extra.append(data)
            else:
                data['returned'] = not self._reduce_cut(product, -delta)
                less.append(data)
        if less:
            self._log_event(self.env._('El despiece nuevo pide menos material'), ', '.join(
                '%s %s %s%s' % (row['name'], formatLang(self.env, row['qty'], digits=2),
                                row['unit'], self.env._(' (ya entregado: devolver al almacén)')
                                if row['returned'] else '') for row in less))
        return {'extra': extra, 'less': less}

    def _reduce_cut(self, product, qty):
        """Descuenta de la entrega pendiente. Falso si ya se entregó."""
        cut = self.global_cut_id
        moves = cut.move_raw_ids.filtered(
            lambda m: m.product_id == product and m.state not in ('done', 'cancel')
            and not m._construction_is_remnant())
        dispatch = moves.move_orig_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        if not moves or moves.move_orig_ids and not dispatch:
            return False
        move = moves[:1]
        need = (move.construction_need_qty or move.product_uom_qty) - qty
        if move.construction_need_qty:
            move.construction_need_qty = max(need, 0.0)
            cut.with_context(no_procurement=True)._construction_round_whole_sheets()
        else:
            move.with_context(no_procurement=True).product_uom_qty = max(need, 0.0)
        if dispatch:
            dispatch[:1].product_uom_qty = move.product_uom_qty
        line = self._stage_lines('cut').filtered(
            lambda l: l.product_id == product and not l.task_id)
        line.qty = max(line.qty - qty, 0.0)
        return True

    def _check_measured_spaces(self):
        """Todos los ambientes medidos: avisa que falta cargar el despiece."""
        for request_sudo in self.sudo().filtered(
                lambda r: r.is_global and not r.breakdown_date and not r.cut_requested_date
                and r.company_id.construction_use_breakdown):
            if all(request_sudo.space_task_ids.mapped('construction_measured')) \
                    and not request_sudo.activity_search(
                        ['al_construction_planner_mrp_furniture.mail_activity_load_breakdown']):
                request_sudo._schedule('load_breakdown', request_sudo._plant_managers())
