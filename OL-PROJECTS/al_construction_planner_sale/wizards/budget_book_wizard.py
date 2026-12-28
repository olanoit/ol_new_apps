# -*- coding: utf-8 -*-
"""Excel de carga de APU y presupuesto (requerimiento CREVAL v1.0, 6.6 y 6.8).

Un libro con siete hojas reemplaza al de dos (RECETAS y NIVELES) para la
carga inicial y para los presupuestos que llegan de fuera:

* OBRA: datos de la cotización (tipo de contrato, formato, porcentajes del
  pie) como pares «Campo | Valor».
* INSUMOS: los recursos con su código único, tipo, unidad y precio.
* APU y APU_DETALLE: las recetas y sus recursos (cuadrilla, % de la mano de
  obra, cantidad por unidad, precio manual).
* PRESUPUESTO: las partidas de la obra con su APU, modalidad, metrado real,
  holguras y margen.
* LISTAS: valores válidos y la tabla de equivalencias de unidades.
* INSTRUCCIONES: no se lee.

Con destino Presupuesto crea o actualiza los insumos, las recetas y la
cotización (secciones, subsecciones, partidas y las líneas de gastos
generales, imprevistos, utilidad y descuento); con destino Plan, además, los
niveles de la obra, la receta, la modalidad y el metrado real de cada
partida, y genera el plan. Volver a importar actualiza sin duplicar. La hoja
de trabajo en Hojas de cálculo (6.7) usa las mismas hojas y columnas."""
import base64
import io
import re
from collections import defaultdict
from datetime import timedelta

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.tools import file_open, float_round
from odoo.exceptions import UserError

from odoo.addons.al_construction_planner.models.common import (
    Collector, EXECUTION_MODES, budget_code_levels, budget_item_texts, norm,
)
from odoo.addons.al_construction_planner.models.construction_recipe_calc import uom_key

from .budget_import_wizard import _number, _text
from odoo.addons.al_construction_planner.models.common import PLAN_FORCE
from odoo.addons.al_construction_planner.models.construction_site_calendar import MAX_CONTRACT_DAYS

SHEETS = ('OBRA', 'INSUMOS', 'APU', 'APU_DETALLE', 'PRESUPUESTO', 'LISTAS', 'INSTRUCCIONES')
# Columnas de cada hoja: clave, encabezados aceptados (el primero es el de la
# plantilla) y si es obligatoria.
COLUMNS = {
    'INSUMOS': [
        ('code', ('Código', 'Codigo'), True),
        ('name', ('Descripción', 'Descripcion'), True),
        ('kind', ('Tipo de insumo', 'Tipo'), True),
        ('uom', ('Unidad',), True),
        ('price', ('Precio sin IGV', 'Precio', 'Costo vigente'), False),
        ('currency', ('Moneda',), False),
        ('date', ('Fecha del precio', 'Fecha'), False),
        ('source', ('Fuente del precio', 'Fuente'), False),
        ('worker_category', ('Categoría de obrero', 'Categoria de obrero'), False),
    ],
    'APU': [
        ('code', ('Código', 'Codigo'), True),
        ('name', ('Descripción', 'Descripcion'), True),
        ('uom', ('Unidad',), True),
        ('productivity', ('Rendimiento por día', 'Rendimiento por dia', 'Rendimiento'), False),
        ('hours', ('Horas por jornada',), False),
        ('mode', ('Modalidad por defecto', 'Modalidad'), False),
        ('stage', ('Etapa',), False),
        ('unit_cost', ('Costo unitario',), False),
    ],
    'APU_DETALLE': [
        ('apu', ('Código del APU', 'Codigo del APU', 'APU'), True),
        ('code', ('Código del insumo', 'Codigo del insumo', 'Insumo'), True),
        ('crew', ('Cuadrilla',), False),
        ('pct', ('% de la mano de obra', '% MO', '%MO'), False),
        ('qty', ('Cantidad por unidad', 'Cantidad'), False),
        ('price', ('Precio manual',), False),
        ('stage', ('Etapa',), False),
        # Paquete 1.16, CR-22 g: el insumo se elige por nombre en la hoja de
        # trabajo; el código se calcula de esta columna (informativa).
        ('pick', ('Insumo: escriba tipo o nombre',), False),
        # Paquete 4 de CREVAL, CR-31: lo entrega el cliente (Sí o vacío).
        ('client_supply', ('Suministro del cliente',), False),
    ],
    # Columnas A a W del libro 6.6 con «Costo unitario sin APU» (CR-18, c y
    # D1), en el orden de la hoja; las de PRESUPUESTO_FORMULAS son fórmulas.
    # Los encabezados cortos son los de la hoja de venta (CREVAL, paquete 5,
    # CR-41).
    'PRESUPUESTO': [
        ('item', ('Ítem', 'Item'), False),
        ('specialty', ('Especialidad',), False),
        ('subspecialty', ('Sub-especialidad', 'Subespecialidad'), False),
        ('name', ('Partida',), True),
        ('apu', ('Código del APU', 'Codigo del APU', 'APU', 'Código del APU (calc.)'), False),
        ('cost_no_apu', ('Costo unitario sin APU', 'Costo sin APU'), False),
        ('uom', ('Unidad', 'Und'), False),
        ('mode', ('Modalidad de ejecución', 'Modalidad'), False),
        ('qty_real', ('Metrado real', 'Metrado'), True),
        ('qty_slack_pct', ('Holgura de metrado (%)', 'Holgura de metrado %'), False),
        ('qty_slack', ('Holgura de metrado (cantidad)', 'Holgura de metrado'), False),
        ('qty_offered', ('Metrado ofertado',), False),
        ('unit_cost', ('Costo unitario',), False),
        ('cost_slack_pct', ('Holgura de costo (%)', 'Holgura de costo %'), False),
        ('cost_slack', ('Holgura de costo (monto)', 'Holgura de costo'), False),
        ('cost_offered', ('Costo unitario ofertado',), False),
        ('margin_pct', ('Margen (%)', 'Margen %'), False),
        ('margin', ('Margen (monto)', 'Margen'), False),
        ('price_unit', ('Precio unitario',), False),
        ('cost_real', ('Costo real',), False),
        ('amount_offered', ('Costo ofertado',), False),
        ('subtotal', ('Parcial de venta', 'Parcial'), False),
        ('reserve', ('Reserva por holguras',), False),
        # Paquete 1.16, M116-05: cuenta analítica compartida de los dos
        # primeros niveles (catálogo), al final para no mover las fórmulas.
        ('specialty_catalog', ('Especialidad (catálogo)', 'Especialidad (catalogo)'), False),
        ('subspecialty_catalog', ('Sub-especialidad (catálogo)', 'Sub-especialidad (catalogo)',
                                  'Subespecialidad (catálogo)'), False),
        # Paquete 10 de CREVAL, CR-84: la partida del catálogo, la descripción
        # para el cliente, su código y si se guarda como alias.
        ('partida_catalog', ('Partida (catálogo): escriba el nombre', 'Partida (catálogo)',
                             'Partida (catalogo)'), False),
        ('client_description', ('Descripción para el cliente', 'Descripcion para el cliente'),
         False),
        ('catalog_code', ('Código (catálogo)', 'Codigo (catalogo)'), False),
        ('save_alias', ('Guardar como alias',), False),
        ('match', ('Coincidencia',), False),
    ],
}
# Columnas del catálogo de partidas (no son del libro 6.6 de las hojas
# anteriores).
CATALOG_KEYS = ('partida_catalog', 'client_description', 'catalog_code', 'save_alias', 'match')
MATCH_LABELS = {'exact': 'Exacta', 'alias': 'Por alias', 'similar': 'Parecida',
                'none': 'Sin coincidencia', 'code': 'Exacta'}
# Columnas de PRESUPUESTO que son fórmulas (gris); la unidad lo es solo con APU.
PRESUPUESTO_FORMULAS = ('qty_offered', 'unit_cost', 'cost_offered', 'price_unit', 'cost_real',
                        'amount_offered', 'subtotal', 'reserve')
# Campos de la hoja OBRA (columna A) → clave.
OBRA_FIELDS = {
    'obra': 'project', 'cliente': 'customer', 'moneda': 'currency',
    'tipo de contrato': 'contract_type', 'formato de impresion': 'print_format',
    'gastos generales %': 'overhead_pct', 'gastos generales': 'overhead_pct',
    'imprevistos %': 'contingency_pct', 'imprevistos': 'contingency_pct',
    'utilidad %': 'profit_pct', 'utilidad': 'profit_pct',
    'descuento %': 'discount_pct', 'descuento': 'discount_pct',
    'igv %': 'tax_pct', 'igv': 'tax_pct', 'fecha': 'date', 'version': 'version',
    # CREVAL, paquete 5, CR-40: el margen de las partidas que no escriben el suyo.
    'margen por defecto %': 'margin_default_pct', 'margen por defecto': 'margin_default_pct',
    # Paquete 14, CR-111: el plazo de la obra.
    'inicio de la obra': 'site_start', 'fin de la obra': 'site_end',
    # Paquete 20, CR-162: el plazo que firmó el cliente y los días de la obra.
    'plazo contractual (dias calendario)': 'contract_days',
    'dias laborables de la obra': 'work_week', 'feriados': 'holiday_mode',
}
# Rango de una lista en las fórmulas y validaciones de la plantilla.
LISTS_RANGE = re.compile(r'LISTAS!\$([A-Z]+)\$2:\$[A-Z]+\$\d+')
# Bloque de OBRA con una fecha por fila: su título y los encabezados.
DAYS_OFF_TITLE = 'otros dias no laborables de la obra'
DAYS_OFF_HEADERS = ('fecha', 'motivo')
# Tipo de insumo → comportamiento del recurso («equipment_pct»: herramientas
# en % de la mano de obra).
KINDS = {
    'material': 'material', 'materiales': 'material',
    'mano de obra': 'labor', 'personal propio': 'labor',
    'equipo': 'equipment', 'equipos': 'equipment', 'equipo propio': 'equipment',
    'equipo alquilado': 'equipment',
    'subcontrato': 'contract', 'subcontratos': 'contract', 'contrata': 'contract',
    'herramienta %mo': 'equipment_pct', 'herramientas': 'equipment_pct',
    'herramientas %mo': 'equipment_pct', 'servicio': 'service', 'servicios': 'service',
}
MODES = {
    'personal propio': 'own', 'propio': 'own',
    'contrata solo de mano de obra': 'labor_contract', 'solo mano de obra': 'labor_contract',
    'contrata de mano de obra': 'labor_contract',
    'contrata a todo costo': 'full_contract', 'todo costo': 'full_contract',
}
CONTRACT_TYPES = {'suma alzada': 'lump_sum', 'precios unitarios': 'unit_price'}
PRINT_FORMATS = {'solo precios': 'prices', 'suma alzada': 'prices', 'desglosado': 'breakdown'}
YES_TEXTS = ('si', 'sí', 'x', '1', 'yes', 'true', 'verdadero')
COLUMN_LABELS = {key: aliases[0] for columns in COLUMNS.values()
                 for key, aliases, _required in columns}
FORMULA_ERRORS = ('#REF!', '#DIV/0!', '#VALUE!', '#N/A', '#NAME?', '#NUM!', '#NULL!')
# Líneas del pie que no son partidas (CR-12): nombre de la línea y signo.
FOOTER_LINES = (
    ('overhead_pct', 'Gastos generales', 1),
    ('contingency_pct', 'Imprevistos', 1),
    ('profit_pct', 'Utilidad', 1),
    ('discount_pct', 'Descuento', -1),
)


class LocatedWarning(str):
    """Un aviso de la revisión con la celda que lo causa (paquete 30, CR-220):
    ``place`` es (hoja, fila, clave de la columna). Es un texto como los demás
    avisos, para quien no usa la ubicación."""

    place = ('', 0, '')

    @classmethod
    def at(cls, message, sheet, row, column):
        warning = cls(message)
        warning.place = (sheet, row or 0, column)
        return warning


def _date(value):
    """Fecha de una celda (fecha, número de serie de la hoja o texto)."""
    from datetime import date, datetime, timedelta
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and value > 0:
        return date(1899, 12, 30) + timedelta(days=int(value))
    text = _text(value)
    for pattern in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y'):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return False



def _column_letter(index):
    """Letra de la columna ``index`` (0 → A)."""
    letters = ''
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters

class ConstructionBudgetBookWizard(models.TransientModel):
    _name = 'construction.budget.book.wizard'
    _inherit = 'construction.uom.match.mixin'
    _description = 'Importar el libro de APU y presupuesto'

    sale_order_id = fields.Many2one('sale.order', string='Cotización', required=True,
                                    readonly=True)
    company_id = fields.Many2one(related='sale_order_id.company_id')
    currency_id = fields.Many2one(related='sale_order_id.currency_id')
    project_id = fields.Many2one(
        'project.project', string='Obra', compute='_compute_project_id', store=True,
        readonly=False, domain=[('is_construction_site', '=', True)],
        help='La de la cotización. Con destino Plan es obligatoria.')
    target = fields.Selection(
        [('budget', 'Presupuesto'), ('plan', 'Presupuesto y plan')], string='Destino',
        default='budget', required=True,
        help='Presupuesto: insumos, recetas y cotización. Presupuesto y plan: además los niveles '
             'de la obra con su receta, modalidad y metrado real, y el plan.')
    # Paquete 30, CR-215: se exige al revisar; obligatorio en el modelo, no dejaba
    # descargar la plantilla sin cargar antes un archivo.
    file = fields.Binary(string='Libro (Excel)')
    filename = fields.Char(string='Nombre del archivo')
    file_missing = fields.Boolean(readonly=True, help='Se pulsó «Revisar» sin elegir el libro.')
    default_stage_id = fields.Many2one(
        'construction.stage', string='Etapa por defecto',
        help='La de los recursos y actividades sin etapa en el libro.')
    site_plan = fields.Boolean(
        string='Plan desde la hoja de planificación de obra', readonly=True,
        help='CREVAL, paquete 5, CR-45, punto 4: los APU de la hoja son los de la obra; la '
             'cotización, sus partidas y los APU vendidos no cambian.')
    replan_reason = fields.Text(
        string='Motivo de la versión',
        help='Con el plan aprobado, el envío crea una nueva versión del plan con este motivo.')
    state = fields.Selection(
        [('upload', 'Archivo'), ('preview', 'Revisión'), ('done', 'Hecho')], default='upload')
    preview_html = fields.Html(string='Revisión', readonly=True, sanitize=False)
    # Paquete 10, CR-84, punto 9: las partidas parecidas se confirman una por
    # una antes de enviar.
    similar_ids = fields.One2many('construction.budget.book.similar', 'wizard_id',
                                  string='Partidas parecidas')
    uom_line_ids = fields.One2many('construction.uom.match.line', 'book_id',
                                   string='Unidades sin equivalencia')
    accept_warnings = fields.Boolean(string='Revisé los avisos y quiero continuar')
    can_send = fields.Boolean(readonly=True, help='La revisión no encontró errores.')
    has_warnings = fields.Boolean(readonly=True)
    warnings_text = fields.Char(string='Número de avisos', readonly=True)
    warnings_html = fields.Html(string='Avisos', readonly=True, sanitize=False)

    @api.depends('sale_order_id')
    def _compute_project_id(self):
        for wizard in self:
            order = wizard.sale_order_id
            wizard.project_id = order.project_id or order.project_ids[:1] \
                if order else wizard.project_id

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------
    @api.model
    def _load_book(self, content):
        try:
            import openpyxl
        except ImportError as error:
            raise UserError(self.env._('Falta la librería openpyxl en el servidor.')) from error
        book = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
        sheets = {}
        for sheet in book.worksheets:
            name = norm(sheet.title).upper().replace(' ', '_')
            rows = [list(row) for row in sheet.iter_rows(values_only=True)]
            self._clean_items(sheet, rows)
            sheets[name] = rows
        return sheets

    @api.model
    def _clean_items(self, sheet, rows):
        """El ítem de cada fila, como se lee en el archivo (paquete 22, CR-168)."""
        names = {norm('Ítem'), 'item'}
        header = next(((number, column) for number, row in enumerate(rows[:10])
                       for column, value in enumerate(row) if norm(_text(value)) in names), None)
        if not header:
            return
        first, column = header[0] + 1, header[1]
        texts, _adjusted = budget_item_texts([
            (row[column], sheet.cell(number + 1, column + 1).number_format)
            for number, row in enumerate(rows[first:], start=first)])
        for row, text in zip(rows[first:], texts):
            if row[column] is not None:
                row[column] = text

    @api.model
    def _sheet_rows(self, rows, sheet, errors, broken=None):
        """Filas de una hoja con encabezados: [{clave: valor, '_row': n}].

        Paquete 4 de CREVAL, CR-29: una columna obligatoria que falta da un
        solo error (la hoja queda marcada en ``broken`` para no
        encadenar errores en las que la usan), y toda celda con una fórmula
        rota (#REF!…) de la fila se informa, también en las columnas de
        cálculo que el envío no lee."""
        columns = COLUMNS[sheet]
        best = (-1, None, {}, [])
        for position, row in enumerate(rows[:10]):
            names = [norm(_text(cell)) for cell in row]
            index = {}
            for key, aliases, _required in columns:
                # La clave interna de la columna también vale como encabezado:
                # la hoja de trabajo la pone al enviar (paquete 1.16, M116-09).
                for alias in (key,) + tuple(aliases):
                    if norm(alias) in names:
                        index[key] = names.index(norm(alias))
                        break
            if all(key in index for key, _aliases, required in columns if required):
                headers = list(row)
                break
            if len(index) > best[0]:
                best = (len(index), position, index, row)
        else:
            index = best[2]
            for key, aliases, required in columns:
                if required and key not in index:
                    errors.append((sheet, 1, key, self.env._(
                        'Falta la columna obligatoria «%(column)s» en %(sheet)s.',
                        column=aliases[0], sheet=sheet)))
            if broken is not None:
                broken.add(sheet)
            return []
        result = []
        for number, row in enumerate(rows[position + 1:], start=position + 2):
            values = {key: row[i] if i < len(row) else None for key, i in index.items()}
            if not any(_text(value) for value in values.values()):
                continue
            by_column = {i: key for key, i in index.items()}
            for i, value in enumerate(row):
                if isinstance(value, str) and value.strip().upper() in FORMULA_ERRORS:
                    column = by_column.get(i) or (_text(headers[i]) if i < len(headers) else '') \
                        or _column_letter(i)
                    errors.append((sheet, number, column, self.env._(
                        'La fórmula da error (%s): revise si se borró una columna o una '
                        'pestaña que usa.', value.strip())))
            values['_row'] = number
            result.append(values)
        return result

    def _uom(self, text):
        """Unidad de un texto: una equivalencia («Escrito como») o el nombre
        de una unidad de Odoo en cualquiera de los idiomas instalados (CR-18,
        b: la hoja puede traer «Hours» o «Horas»)."""
        text = _text(text)
        if not text:
            return self.env['uom.uom']
        uom = self.env['construction.uom.alias']._find(text, self.company_id)
        if uom:
            return uom
        # Los nombres en todos los idiomas, una vez por transacción.
        names = self.env.cr.cache.get('construction_uom_names')
        if names is None:
            names = {}
            UoM = self.env['uom.uom'].with_context(active_test=False)
            for lang, _name in self.env['res.lang'].get_installed():
                for record in UoM.with_context(lang=lang).search([]):
                    names.setdefault(norm(record.name), record.id)
            self.env.cr.cache['construction_uom_names'] = names
        return self.env['uom.uom'].browse(names.get(norm(text)) or names.get(uom_key(text)) or [])

    def _parse(self, content=None):
        """El libro como datos y la lista de errores y avisos:
        ``(book, errors, warnings)``; cada error es (hoja, fila, columna,
        mensaje)."""
        self.ensure_one()
        sheets = self._load_book(content or base64.b64decode(self.file))
        errors, warnings = [], []
        broken = set()
        for name in ('INSUMOS', 'APU', 'APU_DETALLE', 'PRESUPUESTO'):
            if name not in sheets:
                errors.append((name, 0, '', self.env._('Falta la hoja %s.', name)))
        if errors:
            return {}, errors, warnings
        book = {'obra': {}, 'aliases': [], 'insumos': {}, 'apus': {}, 'partidas': [],
                'titles': {}}
        # OBRA: pares «Campo | Valor».
        obra_rows, days_off = self._split_days_off(sheets.get('OBRA', []))
        for row in obra_rows:
            if row and _text(row[0]):
                key = OBRA_FIELDS.get(norm(_text(row[0])).rstrip(':'))
                if key and len(row) >= 2:
                    book['obra'][key] = row[1]
                elif key in ('contract_days', 'work_week', 'holiday_mode'):
                    # La fila está y su valor quedó vacío: se borra el dato.
                    book['obra'][key] = ''
        book['calendar'] = self._parse_calendar(book['obra'], days_off, errors)
        # LISTAS: la tabla de equivalencias («Escrito como» | «Unidad»).
        rows = sheets.get('LISTAS', [])
        for position, row in enumerate(rows):
            names = [norm(_text(cell)) for cell in row]
            if 'escrito como' in names and 'unidad' in names:
                written, unit = names.index('escrito como'), names.index('unidad')
                for number, values in enumerate(rows[position + 1:], start=position + 2):
                    text = _text(values[written]) if written < len(values) else ''
                    target = _text(values[unit]) if unit < len(values) else ''
                    if text and target:
                        book['aliases'].append((text, target, number))
                break
        alias_by_text = {norm(text): target for text, target, _row in book['aliases']}

        # Paquete 22, CR-172: (hoja, texto, partida) de cada unidad desconocida.
        unknown_uoms = self.env.context.get('construction_unknown_uoms')
        unknown_uoms = [] if unknown_uoms is None else unknown_uoms

        def uom_of(text, sheet, row, label=''):
            text = _text(text)
            target = alias_by_text.get(norm(text), text)
            uom = self._uom(target) or self._uom(text)
            if text and not uom:
                unknown_uoms.append((sheet, text, label))
                errors.append((sheet, row, 'uom', self.env._(
                    'La unidad «%s» no tiene equivalencia (hoja LISTAS).', text)))
            return uom

        for row in self._sheet_rows(sheets['INSUMOS'], 'INSUMOS', errors, broken):
            code = _text(row.get('code'))
            if code in book['insumos']:
                errors.append(('INSUMOS', row['_row'], 'code', self.env._(
                    'El código %s está repetido.', code)))
                continue
            kind = KINDS.get(norm(_text(row.get('kind'))))
            if not kind:
                errors.append(('INSUMOS', row['_row'], 'kind', self.env._(
                    'El tipo de insumo «%s» no es válido (hoja LISTAS).', _text(row.get('kind')))))
                continue
            currency_text = _text(row.get('currency'))
            currency = self.env['res.currency'].with_context(active_test=False).search(
                [('name', '=ilike', currency_text)], limit=1) if currency_text else \
                self.company_id.currency_id
            if currency_text and not currency:
                errors.append(('INSUMOS', row['_row'], 'currency', self.env._(
                    'La moneda «%s» no existe.', currency_text)))
            book['insumos'][code] = {
                'code': code, 'name': _text(row.get('name')), 'kind': kind,
                'uom': uom_of(
                    row.get('uom'), 'INSUMOS', row['_row'], _text(row.get('name'))) if kind != 'equipment_pct'
                else self.env['uom.uom'],
                'price': _number(row.get('price')) or 0.0, 'currency': currency,
                'row': row['_row']}
        apu_rows = self._sheet_rows(sheets['APU'], 'APU', errors, broken)
        # CREVAL, paquete 5, CR-42: el APU escrito solo con su nombre recibe el
        # código siguiente («R» y el siguiente número libre), como la hoja.
        numbers = [int(_text(row.get('code'))[1:]) for row in apu_rows
                   if _text(row.get('code'))[:1] == 'R' and _text(row.get('code'))[1:].isdigit()]
        next_number = max(numbers or [0])
        for row in apu_rows:
            if not _text(row.get('code')) and _text(row.get('name')):
                next_number += 1
                row['code'] = 'R%02d' % next_number
        for row in apu_rows:
            code = _text(row.get('code'))
            if code in book['apus']:
                errors.append(('APU', row['_row'], 'code', self.env._(
                    'El APU %s está repetido.', code)))
                continue
            mode_text = norm(_text(row.get('mode')))
            if mode_text and mode_text not in MODES:
                errors.append(('APU', row['_row'], 'mode', self.env._(
                    'La modalidad «%s» no es válida.', _text(row.get('mode')))))
            book['apus'][code] = {
                'code': code, 'name': _text(row.get('name')),
                'uom': uom_of(row.get('uom'), 'APU', row['_row'], _text(row.get('name'))),
                'productivity': _number(row.get('productivity')) or 0.0,
                'hours': _number(row.get('hours')) or 0.0,
                'mode': MODES.get(mode_text, 'own'), 'stage': _text(row.get('stage')),
                'unit_cost': _number(row.get('unit_cost')), 'lines': [], 'row': row['_row']}
        for row in self._sheet_rows(sheets['APU_DETALLE'], 'APU_DETALLE', errors, broken):
            apu, code = _text(row.get('apu')), _text(row.get('code'))
            if apu not in book['apus']:
                if 'APU' not in broken:
                    errors.append(('APU_DETALLE', row['_row'], 'apu', self.env._(
                        'El APU %s no existe en la hoja APU.', apu)))
                continue
            if code not in book['insumos']:
                if 'INSUMOS' not in broken:
                    errors.append(('APU_DETALLE', row['_row'], 'code', self.env._(
                        'El insumo %s no existe en la hoja INSUMOS.', code)))
                continue
            book['apus'][apu]['lines'].append({
                'insumo': code, 'crew': _number(row.get('crew')), 'pct': _number(row.get('pct')),
                'qty': _number(row.get('qty')), 'price': _number(row.get('price')),
                'stage': _text(row.get('stage')),
                'client_supply': norm(_text(row.get('client_supply'))) in YES_TEXTS,
                'row': row['_row']})
        items = defaultdict(int)
        for row in self._sheet_rows(sheets['PRESUPUESTO'], 'PRESUPUESTO', errors, broken):
            apu = _text(row.get('apu'))
            if apu and apu not in book['apus']:
                if 'APU' not in broken:
                    errors.append(('PRESUPUESTO', row['_row'], 'apu', self.env._(
                        'El APU %s no existe en la hoja APU.', apu)))
                continue
            item = _text(row.get('item'))
            cost_no_apu = _number(row.get('cost_no_apu'))
            cost_real = _number(row.get('cost_real'))
            # Fila de título (paquete 1.16, M116-11): ítem y nombre, sin APU,
            # unidad, metrado ni costo. Agrupa las filas cuyo código cuelga
            # del suyo (especialidad, sub-especialidad, partida sin APU).
            if item and not apu and not _text(row.get('uom')) and not _number(
                    row.get('qty_real')) and cost_no_apu is None and cost_real is None:
                book['titles'][item] = _text(row.get('name')) or item
                book.setdefault('title_rows', {})[item] = row['_row']
                catalog = _text(row.get('specialty_catalog')) or _text(
                    row.get('subspecialty_catalog'))
                if catalog:
                    book.setdefault('title_catalog', {})[item] = catalog
                continue
            if item:
                items[item] += 1
            mode_text = norm(_text(row.get('mode')))
            # D1: sin receta, el costo lo escribe el presupuestador; nunca se
            # envía un 0 por falta de dato.
            if not apu and cost_no_apu is None and cost_real is None:
                errors.append(('PRESUPUESTO', row['_row'], 'cost_no_apu', self.env._(
                    'Partida %s: sin código de APU ni costo unitario.',
                    item or _text(row.get('name')))))
            book['partidas'].append({
                'cost_no_apu': cost_no_apu,
                'catalog': [_text(row.get('specialty_catalog')),
                            _text(row.get('subspecialty_catalog'))],
                'item': item, 'specialty': _text(row.get('specialty')),
                'subspecialty': _text(row.get('subspecialty')), 'name': _text(row.get('name')),
                'apu': apu, 'uom': uom_of(row.get('uom'), 'PRESUPUESTO', row['_row'],
                                          ' '.join(filter(None, [item, _text(row.get('name'))]))),
                'mode': MODES.get(mode_text) if mode_text else False,
                'qty_real': _number(row.get('qty_real')) or 0.0,
                'qty_slack_pct': _number(row.get('qty_slack_pct')) or 0.0,
                'qty_slack': _number(row.get('qty_slack')) or 0.0,
                'cost_slack_pct': _number(row.get('cost_slack_pct')) or 0.0,
                'cost_slack': _number(row.get('cost_slack')) or 0.0,
                # CREVAL, paquete 5, CR-40: sin margen escrito, el margen
                # por defecto de OBRA.
                'margin_pct': _number(row.get('margin_pct')) if _number(
                    row.get('margin_pct')) is not None else (
                    _number(book['obra'].get('margin_default_pct')) or 0.0),
                'margin': _number(row.get('margin')) or 0.0,
                'partida_catalog': _text(row.get('partida_catalog')),
                'client_description': _text(row.get('client_description')),
                'catalog_code': _text(row.get('catalog_code')),
                'save_alias': norm(_text(row.get('save_alias'))) in YES_TEXTS,
                'cost_real': cost_real, 'row': row['_row']})
        for item, count in items.items():
            if count > 1:
                warnings.append(self.env._('El ítem %(item)s aparece %(count)s veces.',
                                           item=item, count=count))
        # PLAN (hoja de trabajo, 6.7): modalidad final y fechas por partida.
        book['plan'] = {}
        plan_rows = sheets.get('PLAN', [])
        if plan_rows:
            names = [norm(_text(cell)) for cell in plan_rows[0]]
            index = {key: names.index(norm(header)) for key, header in (
                ('item', 'Ítem'), ('name', 'Partida'), ('mode', 'Modalidad final'),
                ('start', 'Inicio'), ('end', 'Fin'), ('qty_site', 'Metrado de obra'),
                ('pred', 'Predecesora'), ('partner', 'Contratista'),
                # Paquete 24 de CREVAL: solo una hoja con «Confirmada».
                ('confirmed', 'Confirmada'), ('date_source', 'Origen de las fechas'),
                ('uom', 'Und'), ('unit_cost', 'Costo unitario'), ('apu', 'Código del APU'),
                ('outside', 'Fuera de la venta'))
                if norm(header) in names}
            # Paquete 14, CR-113: solo una hoja con esa columna maneja las
            # dependencias de las tareas.
            book['has_pred'] = 'pred' in index
            book['has_confirmed'] = 'confirmed' in index
            book['has_partner'] = 'partner' in index

            def cell(row, key):
                return row[index[key]] if key in index and index[key] < len(row) else None
            for number, row in enumerate(plan_rows[1:], start=2):
                item = _text(row[index['item']]) if 'item' in index and \
                    index['item'] < len(row) else ''
                if not item:
                    if book['has_confirmed'] and _text(cell(row, 'name')):
                        errors.append(('PLAN', number, 'item', self.env._(
                            'Fila sin código: «%s». Bórrela e insértela con el menú de la fila.',
                            _text(cell(row, 'name')))))
                    continue
                if book['has_confirmed'] and item in book['plan']:
                    errors.append(('PLAN', number, 'item', self.env._(
                        'Ítem repetido: %s.', item)))
                mode_text = norm(_text(row[index['mode']])) if 'mode' in index and \
                    index['mode'] < len(row) else ''
                if mode_text and mode_text not in MODES:
                    errors.append(('PLAN', number, 'mode', self.env._(
                        'La modalidad «%s» no es válida.', _text(row[index['mode']]))))
                book['plan'][item] = {
                    # Paquete 10, CR-84, punto 11: el nombre de la subpartida.
                    'name': _text(row[index['name']]) if 'name' in index and
                    index['name'] < len(row) else '',
                    'mode': MODES.get(mode_text),
                    'start': _date(row[index['start']]) if 'start' in index and
                    index['start'] < len(row) else False,
                    'end': _date(row[index['end']]) if 'end' in index and
                    index['end'] < len(row) else False,
                    # CREVAL, paquete 5, CR-45: el metrado de obra del
                    # planificador; vacío, el vendido.
                    'qty_site': _number(row[index['qty_site']]) if 'qty_site' in index and
                    index['qty_site'] < len(row) else None,
                    'pred': _text(row[index['pred']]) if 'pred' in index and
                    index['pred'] < len(row) else '',
                    'partner': _text(cell(row, 'partner')),
                    'confirmed': bool(_text(cell(row, 'confirmed'))),
                    'date_source': _text(cell(row, 'date_source')),
                    'uom': _text(cell(row, 'uom')),
                    'unit_cost': _number(cell(row, 'unit_cost')),
                    'apu': _text(cell(row, 'apu')),
                    'outside': bool(_text(cell(row, 'outside'))),
                    'row': number,
                }
                if book['plan'][item]['outside'] and book['plan'][item]['uom']:
                    uom_of(book['plan'][item]['uom'], 'PLAN', number,
                           ' '.join([item, book['plan'][item]['name']]))
        start, end = (_date(book['obra'].get(key)) for key in ('site_start', 'site_end'))
        book['site_dates'] = (start, end)
        if start and end and end < start:
            errors.append(('OBRA', 0, '', self.env._(
                'El fin de la obra es anterior a su inicio.')))
        elif bool(start) != bool(end):
            warnings.append(self.env._(
                'OBRA tiene solo una de las dos fechas del plazo: la obra no toma ninguna.'))
        days = book['calendar'].get('construction_contract_days')
        if start and end and days:
            excess = (end - (start + timedelta(days=days - 1))).days
            if excess > 0:
                warnings.append(self.env._(
                    'Fin de la obra posterior al fin contractual en %s días calendario', excess))
        book['contracts'] = self._parse_contracts(sheets.get('CONTRATAS'), errors)
        # CR-30: el nombre de cada nivel de la ruta, de la fila que lo da (el
        # título o las columnas Especialidad y Sub-especialidad de cualquier
        # partida), para que el nodo sea uno por código.
        level_names = {}
        for partida in book['partidas']:
            codes = budget_code_levels(partida['item'])[:-1]
            for depth, column in enumerate(('specialty', 'subspecialty')):
                if depth < len(codes) and partida[column]:
                    level_names.setdefault(codes[depth], partida[column])
        book['level_names'] = level_names
        # Paquete 4 de CREVAL, CR-29 y CR-30: lo que hoy solo detectaba el
        # envío.
        errors += self._check_contract_activities(book)
        found, notes = self._check_catalog_accounts(book)
        errors += found
        warnings += notes
        warnings += self._check_level_names(book)
        warnings += self._resolve_catalog(book)
        warnings += self._check_contract_category(book)
        errors += self._check_sublevels(book)
        warnings += self._check_subpartidas(book)
        warnings += self._check_plan_sold_rows(book)
        warnings += self._check_plan_title_dates(book)
        warnings += self._check_predecessors(book)
        warnings += self._check_contractors(book)
        unnumbered = [p for p in book['partidas'] if not p['item']]
        if unnumbered:
            warnings.append(self.env._('%s partidas sin número de ítem.', len(unnumbered)))
        if self.target == 'plan' and not self.project_id:
            errors.append(('OBRA', 0, '', self.env._(
                'El destino Plan necesita la obra de la cotización.')))
        # D3: con la cotización confirmada, precio y metrado ofertado van por
        # cambio de obra.
        if self.target == 'budget' and self.sale_order_id._construction_offer_locked() and \
                not self.env.context.get('construction_validate_only'):
            errors.append(('OBRA', 0, '', self.env._(
                'La cotización está confirmada: los cambios de precio o metrado ofertado van por '
                'cambio de obra.')))
        if not errors and book['partidas'] and \
                self.currency_id.is_zero(self._book_direct_cost(book)):
            errors.append(('PRESUPUESTO', 0, '', self.env._('El costo directo de la hoja es 0.')))
        if self.target == 'plan' and self.sale_order_id.construction_contract_type == \
                'unit_price' and any(p['qty_slack'] or p['qty_slack_pct']
                                     for p in book['partidas']):
            warnings.append(self.env._(
                'Contrato a precios unitarios: la holgura de metrado no se cobra.'))
        return book, errors, warnings

    @api.model
    def _parse_contracts(self, rows, errors):
        """Paquete 14 de CREVAL, CR-110, punto 5: pestaña CONTRATAS. ``{ítem:
        {code, name, uom, cost, row}}`` de las filas con «Código de la
        contrata»; ``None`` si la hoja no tiene la pestaña (una hoja anterior:
        la contrata se lee de INSUMOS)."""
        wanted = {'item': ('item',), 'code': ('codigo de la contrata',),
                  'name': ('contrata (servicio)', 'contrata'), 'uom': ('und', 'unidad'),
                  'cost': ('costo unitario',)}
        for position, header in enumerate((rows or [])[:10]):
            names = [norm(_text(cell)) for cell in header]
            index = {key: names.index(text) for key, texts in wanted.items()
                     for text in texts if text in names}
            if 'item' in index and 'code' in index:
                break
        else:
            return None
        result = {}
        for number, row in enumerate(rows[position + 1:], start=position + 2):
            values = {key: row[col] if col < len(row) else None for key, col in index.items()}
            item, code = _text(values['item']), _text(values['code'])
            if not item or not code:
                continue
            if code.upper() in FORMULA_ERRORS:
                errors.append(('CONTRATAS', number, 'Código de la contrata', self.env._(
                    'La fórmula da error (%s): elija la contrata de la partida %s.', code, item)))
                continue
            result[item] = {'code': code, 'name': _text(values.get('name')) or code,
                            'uom': _text(values.get('uom')),
                            'cost': _number(values.get('cost')) or 0.0, 'row': number}
        return result

    def _check_contract_category(self, book):
        """Paquete 30, CR-219, punto 3: la contrata elegida que quedó fuera de
        la categoría se conserva y se avisa."""
        codes = (self.company_id or self.env.company)._construction_contract_codes()
        if codes is None:
            return []
        message = lambda name: self.env._(  # noqa: E731
            '%s no está en la categoría de contratas.', name)
        warnings = [
            LocatedWarning.at(message(contract['name']), 'CONTRATAS', contract['row'],
                              'Contrata (servicio)')
            for contract in (book.get('contracts') or {}).values()
            if contract['code'] not in codes]
        for apu in book['apus'].values():
            for line in apu['lines']:
                insumo = book['insumos'].get(line['insumo']) or {}
                if insumo.get('kind') == 'contract' and line['insumo'] not in codes:
                    warnings.append(LocatedWarning.at(
                        message(insumo['name']), 'APU_DETALLE', line.get('row'), 'code'))
        return warnings

    def _contract_activity(self, partida, contract):
        """La actividad de contrata del código elegido en CONTRATAS; si solo
        existe el servicio en el maestro (o nada), se crea, como la de un
        insumo de tipo contrata. Quien no puede dar de alta productos (el
        residente) la crea con el servicio genérico de las partidas."""
        Activity = self.env['construction.labor.activity']
        activity = Activity._construction_get_by_code(
            contract['code'], self.company_id, self.project_id)
        if activity:
            return activity
        Product = self.env['product.product']
        uom = self._uom(contract['uom']) or partida['uom']
        product = Product.search([('default_code', '=', contract['code']),
                                  ('company_id', 'in', (self.company_id.id, False))], limit=1)
        name = product.name or contract['name']
        if not product and not Product.has_access('create'):
            product = self._partida_product()
        elif not product:
            product = Product.create(dict(
                {'name': contract['name'], 'default_code': contract['code'], 'type': 'service',
                 'standard_price': contract['cost'], 'purchase_ok': True, 'sale_ok': False},
                **({'uom_id': uom.id} if uom else {})))
        return Activity.create({
            'code': contract['code'], 'name': name,
            'uom_id': (uom or product.uom_id).id, 'stage': self._stage_code(False),
            'default_price': contract['cost'], 'company_id': self.company_id.id,
            'product_id': product.id})

    def _apply_contract_line(self, plan, task, activity, cost):
        """Partida por contrata sin análisis de precios unitarios: su única
        línea del plan es la contrata, con el costo de la hoja."""
        plan.line_ids.filtered(lambda l: l.task_id == task)._construction_recipe_generated() \
            .with_context(construction_plan_force=PLAN_FORCE).unlink()
        return self.env['construction.resource.plan.line'].with_context(
            construction_plan_force=PLAN_FORCE).create({
                'plan_id': plan.id, 'task_id': task.id, 'resource_type': 'contract',
                'resource_type_id': self.env['construction.resource.type']._default_for(
                    'contract').id,
                'stage': activity._construction_stage_for(plan.project_id),
                'product_id': activity.product_id.id,
                'activity_id': activity.id,
                'product_uom_id': activity.uom_id.id or activity.product_id.uom_id.id,
                'qty_planned': task.construction_qty, 'price_unit_planned': cost,
                'source': 'recipe', 'source_ref': 'CONTRATAS'})

    @api.model
    def _errors_html(self, errors):
        return Markup('<ul class="text-danger">%s</ul>') % Markup('').join(
            Markup('<li>%s</li>') % self.env._(
                '%(sheet)s fila %(row)s%(col)s: %(msg)s', sheet=sheet, row=row or '-',
                col=(' (%s)' % col) if col else '', msg=msg)
            for sheet, row, col, msg in errors[:100])

    # ------------------------------------------------------------------
    # Pasos
    # ------------------------------------------------------------------
    def action_preview(self):
        self.ensure_one()
        if not self.file:
            # CR-215: el mensaje sale en la ventana, que sigue abierta.
            self.file_missing = True
            return self._reopen()
        unknown = Collector()
        book, errors, warnings = self.with_context(construction_unknown_uoms=unknown)._parse()
        self._uom_set_lines(self._uom_partida_rows(unknown))
        self.can_send = not errors
        if errors:
            warnings = []
            body = Markup('<p class="text-danger">%s</p>') % self.env._(
                'El libro tiene %s errores: corríjalos y vuelva a cargarlo.', len(errors))
            body += self._errors_html(errors)
        else:
            body = self._counts_html(book)
            body += self._calendar_html(book)
            body += self._modes_html(book)
            body += self._changes_html(book)
            body += self._amounts_html(book)
        self.write({
            'state': 'preview', 'preview_html': body, 'has_warnings': bool(warnings),
            'accept_warnings': False, 'file_missing': False,
            'warnings_text': self._warnings_count_text(len(warnings)),
            'warnings_html': self._warnings_html(warnings)})
        return self._reopen()

    @api.model
    def _warnings_count_text(self, count):
        if not count:
            return False
        if count == 1:
            return self.env._('1 aviso. Sin marcar esta casilla, «Enviar» no se activa.')
        return self.env._('%s avisos. Sin marcar esta casilla, «Enviar» no se activa.', count)

    def _warning_place(self, warning):
        """(hoja, fila, encabezado de la columna) de un aviso, como los ve quien
        corrige, o vacíos si el aviso es del libro entero (CR-220)."""
        sheet, row, column = getattr(warning, 'place', ('', 0, ''))
        header = next((aliases[0] for key, aliases, _required in COLUMNS.get(sheet, ())
                       if key == column), column)
        return sheet, row, header

    def _warning_link(self, warning):
        """El «Ir» de un aviso: lo pone la hoja de trabajo; un libro de Excel se
        corrige en su archivo."""
        return Markup('')

    def _warnings_html(self, warnings):
        """Los avisos con su hoja, su fila y su columna (paquete 30, CR-220)."""
        if not warnings:
            return False
        links = [self._warning_link(warning) for warning in warnings]
        rows = Markup('').join(
            Markup('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td>%s</tr>') % (
                *(value or '' for value in self._warning_place(warning)), str(warning),
                Markup('<td>%s</td>') % link if any(links) else '')
            for warning, link in zip(warnings, links))
        return self._table_html(
            [self.env._('Hoja'), self.env._('Fila'), self.env._('Columna'), self.env._('Aviso')]
            + ([self.env._('Ir')] if any(links) else []), rows, 'o_construction_warnings')

    @api.model
    def _table_html(self, headers, rows, css_class, numbers=()):
        return Markup(
            '<div class="o_construction_scroll mb-3"><table class="table table-sm mb-0 %s">'
            '<thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>') % (
            css_class, Markup('').join(
                Markup('<th%s>%s</th>') % (
                    Markup(' class="text-end"') if index in numbers else '', header)
                for index, header in enumerate(headers)), rows)

    def _counts_html(self, book):
        badge = Markup('<span class="badge rounded-pill me-2 %s">%s</span>')
        return Markup('<div class="mb-3">%s</div>') % Markup('').join([
            badge % ('text-bg-light border', text) for text in (
                self.env._('%s partidas', len(book['partidas'])),
                self.env._('%s APU', len(book['apus'])),
                self.env._('%s insumos', len(book['insumos'])))] + [
            badge % ('text-bg-success', self.env._(
                'Costo directo (a costo) %s',
                self.currency_id.format(self._book_direct_cost(book))))])

    @api.model
    def _partida_shown_mode(self, book, partida):
        """La modalidad con que la partida abre en la hoja: la de la fila, la
        de su APU o, solo con un costo, contrata a todo costo (CR-217)."""
        return partida['mode'] or (
            book['apus'][partida['apu']]['mode'] if partida['apu'] else 'full_contract')

    def _modes_html(self, book):
        """Partidas y costo por modalidad; el personal propio, con y sin APU
        (paquete 30, CR-217)."""
        totals = {}
        for partida in book['partidas']:
            mode = self._partida_shown_mode(book, partida)
            key = (mode, bool(partida['apu']) if mode == 'own' else None)
            count, cost = totals.get(key, (0, 0.0))
            totals[key] = (count + 1, cost + self._partida_direct_cost(book, partida))
        rows = Markup('')
        for mode, label in EXECUTION_MODES:
            for with_apu, text in ((True, self.env._('%s con APU', label)),
                                   (False, self.env._('%s sin APU', label)), (None, label)):
                if (mode, with_apu) in totals:
                    count, cost = totals[(mode, with_apu)]
                    rows += Markup('<tr><td>%s</td><td class="text-end">%s</td>'
                                   '<td class="text-end">%s</td></tr>') % (
                        text, count, self.currency_id.format(cost))
        return self._table_html(
            [self.env._('Modalidad de ejecución'), self.env._('Partidas'), self.env._('Costo')],
            rows, 'o_construction_modes', numbers=(1, 2))

    def _book_line_amounts(self, book, partida):
        """(metrado ofertado, precio) de la partida con los redondeos de la
        línea de la cotización (CR-102 y CR-220)."""
        Precision = self.env['decimal.precision']
        digits = Precision.precision_get('Product Price')
        cost, qty, _price = self._partida_offer(book, partida)
        offered = float_round(cost, precision_digits=digits) * (
            1 + partida['cost_slack_pct'] / 100.0) + float_round(
            partida['cost_slack'], precision_digits=digits)
        price = offered * (1 + partida['margin_pct'] / 100.0) + float_round(
            partida['margin'], precision_digits=digits)
        return (float_round(qty, precision_digits=Precision.precision_get('Product Unit')),
                float_round(price, precision_digits=digits))

    def _book_amounts(self, book):
        """Los montos con que quedará la cotización: ``{partidas, footer,
        discount, total}`` (CR-220). El total, con los impuestos de sus líneas."""
        order, currency = self.sale_order_id, self.currency_id
        AccountTax = self.env['account.tax']
        lines = order.order_line.filtered(lambda l: not l.display_type and not l.is_downpayment)
        by_item = {line.construction_budget_item: line for line in lines
                   if line.construction_budget_item}
        product = self._partida_product()
        taxes = order.fiscal_position_id.map_tax(product.taxes_id.filtered(
            lambda tax: tax.company_id == order.company_id))
        base_lines = []

        def add(amount, line=False):
            # CR-102: el impuesto de la línea va sobre su parcial redondeado.
            base_lines.append(AccountTax._prepare_base_line_for_taxes_computation(
                {}, tax_ids=line.tax_ids if line else taxes, quantity=1.0, price_unit=amount,
                currency_id=currency,
                rate=order.currency_rate, partner_id=order.partner_id, product_id=product))

        partidas, kept = 0.0, self.env['sale.order.line']
        for partida in book['partidas']:
            line = by_item.get(partida['item']) if partida['item'] else False
            kept |= line or kept
            qty, price = self._book_line_amounts(book, partida)
            discount = line.discount if line else 0.0
            subtotal = currency.round(qty * price * (1 - discount / 100.0))
            partidas += subtotal
            add(subtotal, line)
        # Lo que la cotización ya tiene y el libro no trae se queda en ella.
        for line in lines - kept:
            if line.construction_line_role in ('partida', False):
                if line.construction_line_role:
                    partidas += line.price_subtotal
                base_lines.append(line._prepare_base_line_for_taxes_computation())
        footer = discount = 0.0
        for key, _label, sign in FOOTER_LINES:
            role = key[:-len('_pct')]
            line = lines.filtered(lambda l, r=role: l.construction_line_role == r)[:1]
            pct = _number(book['obra'].get(key))
            base = partidas + footer if role == 'discount' else partidas
            amount = line.price_subtotal if pct is None or (not pct and not line) \
                else currency.round(sign * base * pct / 100.0)
            if not amount:
                continue
            add(amount, line)
            if role == 'discount':
                discount = amount
            else:
                footer += amount
        AccountTax._add_tax_details_in_base_lines(base_lines, order.company_id)
        AccountTax._round_base_lines_tax_details(base_lines, order.company_id)
        totals = AccountTax._get_tax_totals_summary(
            base_lines=base_lines, currency=currency, company=order.company_id)
        return {'partidas': currency.round(partidas), 'footer': footer, 'discount': discount,
                'total': currency.round(totals['total_amount_currency'])}

    def _amounts_html(self, book):
        """Resumen al final: una cifra, un nombre (paquete 30, CR-220). La hoja
        de planificación no cambia la venta: solo dice el costo."""
        entries = [(self.env._('Costo directo (a costo)'), self._book_direct_cost(book))]
        if not self.site_plan and not self.sale_order_id._construction_offer_locked():
            amounts = self._book_amounts(book)
            entries.append((self.env._('Partidas con margen'), amounts['partidas']))
            contingency = _number(book['obra'].get('contingency_pct'))
            entries.append((
                self.env._('Gastos generales, imprevistos y utilidad') if contingency
                else self.env._('Gastos generales y utilidad'), amounts['footer']))
            if amounts['discount']:
                entries.append((self.env._('Descuento'), amounts['discount']))
            entries.append((self.env._('Total con IGV'), amounts['total']))
        return Markup('<table class="table table-sm w-auto o_construction_amounts"><tbody>%s'
                      '</tbody></table>') % Markup('').join(
            Markup('<tr><td class="pe-5">%s</td><td class="text-end">%s</td></tr>') % (
                label, self.currency_id.format(amount)) for label, amount in entries)

    @api.model
    def _uom_partida_rows(self, unknown):
        """Las partidas de cada unidad desconocida; si solo la usan recursos o
        APU, ellos."""
        order = ('PRESUPUESTO', 'PLAN', 'APU', 'INSUMOS')
        result = []
        for text in dict.fromkeys(uom_key(row[1]) for row in unknown):
            rows = [row for row in unknown if uom_key(row[1]) == text]
            first = min((row[0] for row in rows), key=order.index)
            result += [(rows[0][1], label) for sheet, _text, label in rows if sheet == first]
        return result

    def action_uom_review(self):
        """«Guardar unidades y revisar»: las equivalencias y otra lectura."""
        self._uom_remember()
        return self.action_preview()

    @api.model
    def _split_days_off(self, rows):
        """Las filas de campo y valor de OBRA y, aparte, las de su bloque de
        días no laborables (``None`` si la hoja es anterior y no lo trae): una
        fecha escrita ahí no es la etiqueta de un campo."""
        for position, row in enumerate(rows or []):
            if row and norm(_text(row[0])).rstrip(':') == DAYS_OFF_TITLE:
                return rows[:position], [
                    (number, line) for number, line in enumerate(
                        rows[position + 1:], start=position + 2)
                    if line and norm(_text(line[0])) not in DAYS_OFF_HEADERS]
        return rows or [], None

    def _parse_calendar(self, obra, days_off, errors):
        """El plazo contractual y el calendario escritos en OBRA, con los
        nombres de ``construction.site.calendar.mixin``. Solo trae los datos
        cuya fila está en la hoja: una anterior al paquete 20 no borra los de la
        obra."""
        values = {}
        if 'contract_days' in obra:
            days = _number(obra['contract_days'])
            if _text(obra['contract_days']) and (
                    days is None or days != int(days) or not 0 <= days <= MAX_CONTRACT_DAYS):
                errors.append(('OBRA', 0, '', self.env._(
                    'El plazo contractual «%s» no es un número de días calendario.',
                    _text(obra['contract_days']))))
            values['construction_contract_days'] = int(days or 0)
        fields_by_key = {'work_week': 'construction_work_week',
                         'holiday_mode': 'construction_holiday_mode'}
        for key, name in fields_by_key.items():
            if key not in obra:
                continue
            field = self.env['project.project']._fields[name]
            options = {norm(label): value for value, label in field.selection}
            text = _text(obra[key])
            if text and norm(text) not in options:
                errors.append(('OBRA', 0, '', self.env._(
                    '«%(value)s» no es un valor de «%(field)s».', value=text,
                    field=field._description_string(self.env))))
            values[name] = options.get(norm(text), False)
        if days_off is not None:
            values['days_off'] = []
            for number, row in days_off:
                if not any(_text(cell) for cell in row[:2]):
                    continue
                day = _date(row[0])
                if not day:
                    errors.append(('OBRA', number, '', self.env._(
                        'La fecha «%s» del día no laborable no es válida.', _text(row[0]))))
                elif day not in dict(values['days_off']):
                    values['days_off'].append((day, _text(row[1]) if len(row) > 1 else ''))
        return values

    def _calendar_target(self):
        """Dónde se guardan el plazo y el calendario: la hoja de planificación,
        en la obra; la de presupuesto, en la cotización."""
        return self.project_id if self.target == 'plan' and self.project_id \
            else self.sale_order_id

    def _calendar_html(self, book):
        target = self._calendar_target()
        if not target or not book.get('calendar'):
            return Markup('')
        changes, _vals = target._construction_calendar_changes(book['calendar'])
        if not changes:
            return Markup('')
        return Markup('<p class="mb-1">%s</p><ul>%s</ul>') % (
            self.env._('Calendario y plazo de la obra:'), Markup('').join(
                Markup('<li>%s: %s → %s</li>') % change for change in changes))

    def _apply_calendar(self, book, target):
        """Escribe el plazo y el calendario; devuelve los mensajes."""
        if not target or not book.get('calendar'):
            return []
        # sudo: quien planifica puede no administrar proyectos; el historial de
        # la obra conserva a quien envió la hoja.
        return ['%s: %s → %s.' % change for change in
                target.sudo()._construction_set_calendar(book['calendar'])]

    def _partida_offer(self, book, partida):
        """(costo unitario, metrado ofertado, precio unitario) de la partida
        con las fórmulas de la hoja (CR-18, c)."""
        if partida['cost_real'] is not None and partida['qty_real']:
            cost = partida['cost_real'] / partida['qty_real']
        elif partida['apu']:
            cost = self._apu_unit_cost(book, book['apus'][partida['apu']])
        else:
            cost = partida['cost_no_apu'] or 0.0
        qty = partida['qty_real'] * (1 + partida['qty_slack_pct'] / 100.0) + partida['qty_slack']
        offered = cost * (1 + partida['cost_slack_pct'] / 100.0) + partida['cost_slack']
        price = offered * (1 + partida['margin_pct'] / 100.0) + partida['margin']
        return cost, qty, price

    def _changes_html(self, book):
        """Vista previa por partida (CR-18, e): precio y metrado actuales y
        nuevos; en rojo las que bajan a 0 o cambian más del porcentaje de la
        compañía. Con la cotización confirmada, el cambio de precio o de
        metrado ofertado va por cambio de obra (D3)."""
        order = self.sale_order_id
        locked = order._construction_offer_locked()
        limit = self.company_id.construction_sheet_change_pct or 0.0
        by_item = {line.construction_budget_item: line for line in order.order_line
                   if line.construction_budget_item and not line.display_type}
        uom_digits = self.env['decimal.precision'].precision_get('Product Unit')
        modes = dict(EXECUTION_MODES)
        rows, flagged = [], 0

        def changed(old, new):
            if not old:
                return bool(new)
            return abs(new - old) / abs(old) * 100.0 > limit

        for partida in book['partidas']:
            cost, qty, price = self._partida_offer(book, partida)
            line = by_item.get(partida['item']) if partida['item'] else False
            old_qty = line.product_uom_qty if line else 0.0
            old_price = line.price_unit if line else 0.0
            notes = []
            red = self.currency_id.is_zero(price) or (line and (
                changed(old_price, price) or changed(old_qty, qty)))
            if by_item and not line:
                notes.append(self.env._('Nueva') if not locked else
                             self.env._('Nueva: va por cambio de obra'))
            elif locked and (self.currency_id.compare_amounts(old_price, price) or
                             round(old_qty - qty, uom_digits)):
                notes.append(self.env._('Va por cambio de obra'))
            if self.currency_id.is_zero(price):
                notes.append(self.env._('Precio 0'))
            flagged += bool(red)
            before = [round(old_qty, uom_digits) if line else ''] if by_item else []
            after = [self.currency_id.format(old_price) if line else '',
                     self.currency_id.format(price)] if by_item else []
            number = Markup('<td class="text-end">%s</td>')
            rows.append(Markup('<tr class="%s"><td>%s</td><td>%s</td><td>%s</td>%s<td>%s</td>'
                               '%s<td>%s</td></tr>') % (
                'text-danger fw-bold' if red else '', partida['item'] or '', partida['name'],
                partida['uom'].name if partida['uom'] else '',
                Markup('').join(number % value for value in before + [
                    round(qty if by_item else partida['qty_real'], uom_digits)]),
                modes.get(self._partida_shown_mode(book, partida), ''),
                Markup('').join(number % value for value in [
                    self.currency_id.format(cost)] + after), ', '.join(notes)))
        headers = [self.env._('Ítem'), self.env._('Partida'), self.env._('Und')]
        # Una cotización que ya tiene partidas dice además qué cambia (CR-18, e).
        headers += [self.env._('Metrado actual'), self.env._('Metrado nuevo')] if by_item \
            else [self.env._('Metrado')]
        headers += [self.env._('Modalidad'), self.env._('Costo unit.')]
        headers += [self.env._('Precio actual'), self.env._('Precio nuevo')] if by_item else []
        numbers = (3, 4, 6, 7, 8) if by_item else (3, 5)
        summary = Markup('<p class="mb-1">%s</p>') % self.env._(
            '%(count)s partidas; %(flagged)s en rojo (bajan a 0 o cambian más de %(limit)s %%).',
            count=len(rows), flagged=flagged, limit=round(limit, 2)) if by_item or flagged \
            else Markup('')
        return summary + self._table_html(
            headers + [self.env._('Nota')], Markup('').join(rows), 'o_construction_changes',
            numbers=numbers)

    def _reopen(self):
        # El título de siempre: sin nombre, la ventana dice «Odoo».
        name = self.env._('Importar libro de APU y presupuesto')
        if 'spreadsheet_id' in self._fields and self.spreadsheet_id:
            name = self.env._('Enviar al planificador') if self.target == 'plan' \
                else self.env._('Pasar a la cotización')
        if self.state == 'preview':
            name = self.env._('%s · Revisión', name)
        return {'type': 'ir.actions.act_window', 'name': name, 'res_model': self._name,
                'res_id': self.id, 'view_mode': 'form', 'views': [(False, 'form')],
                'target': 'new'}

    def _partida_mode(self, book, partida):
        """Modalidad efectiva de la partida: la de PLAN, la de la fila o la
        del APU."""
        apu = book['apus'].get(partida['apu']) or {}
        return (book.get('plan', {}).get(partida['item']) or {}).get('mode') \
            or partida['mode'] or apu.get('mode') or 'own'

    def _check_contract_activities(self, book):
        """CR-29 a): un APU de una partida en contrata (solo mano de obra o a
        todo costo) necesita la actividad de la contrata: un insumo de tipo
        contrata en su detalle o la actividad que ya tiene la receta en Odoo."""
        Template = self.env['construction.execution.template']
        modes = dict(self.env['project.task']._fields[
            'construction_execution_mode']._description_selection(self.env))
        errors, seen = [], set()
        for partida in book['partidas']:
            code = partida['apu']
            if self.target == 'plan' and partida['item'] in (book.get('contracts') or {}):
                continue
            if not code or code in seen or code not in book['apus']:
                continue
            mode = self._partida_mode(book, partida)
            if mode not in ('labor_contract', 'full_contract'):
                continue
            apu = book['apus'][code]
            if any(book['insumos'].get(line['insumo'], {}).get('kind') == 'contract'
                   for line in apu['lines']):
                continue
            existing = Template.search([
                ('code', '=', code), ('company_id', 'in', (self.company_id.id, False)),
                ('project_id', 'in', (self.project_id.id, False))], limit=1)
            if existing.contract_activity_id:
                continue
            seen.add(code)
            errors.append(('APU', apu['row'], 'mode', self.env._(
                'APU %(apu)s (modalidad «%(mode)s», partida %(item)s): falta la actividad de la '
                'contrata. Agregue en APU_DETALLE un insumo de tipo contrata.',
                apu=code, mode=modes.get(mode, mode), item=partida['item'] or partida['name'])))
        return errors

    def _catalog_levels(self):
        """Niveles en modo Catálogo con plan analítico, por profundidad (solo los
        dos primeros tienen columna de catálogo en la hoja). Sin obra, los de la
        plantilla de la compañía, la que recibirá la obra (paquete 22, CR-169)."""
        template = self.project_id.construction_level_template_id if self.project_id else \
            (self.company_id or self.env.company).construction_level_template_id
        levels = template.line_ids.sorted(lambda l: (l.sequence, l.id)) if template else []
        return {depth: level for depth, level in enumerate(levels[:2])
                if level.analytic_mode == 'catalog' and level.analytic_plan_id}

    def _catalog_titles(self, book):
        """Los títulos de los niveles en modo Catálogo, con su cuenta: la de la
        columna de catálogo o la que se llama como el título."""
        levels = self._catalog_levels()
        if not levels:
            return []
        Task = self.env['project.task']
        titles = {}
        for partida in book['partidas']:
            path = self._partida_path(book, partida)
            catalog = self._partida_catalog(book, partida) or [False, False]
            for depth, level in levels.items():
                if depth >= len(path):
                    continue
                code, name = path[depth]
                account = Task._construction_catalog_account(level, catalog[depth]) \
                    or Task._construction_catalog_account(level, name)
                title = titles.setdefault((depth, code or name), {
                    'depth': depth, 'level': level, 'code': code or '', 'name': name,
                    'account': account, 'items': [code] if code in book.get(
                        'title_rows', {}) else [],
                    'row': book.get('title_rows', {}).get(code) or partida['row']})
                # La cuenta se escribe en la fila del título; también en las
                # partidas que repiten la suya, que manda sobre la del título.
                own = (partida.get('catalog') or [None, None])[depth]
                if partida['item'] and (code not in book.get('title_rows', {}) or (
                        own and Task._construction_catalog_account(level, own)
                        in (title['account'], Task.env['account.analytic.account']))):
                    title['items'].append(partida['item'])
                if not account and title['account']:
                    title.update(account=account, row=book.get('title_rows', {}).get(
                        code) or partida['row'])
        return list(titles.values())

    def _check_catalog_accounts(self, book):
        """CR-29 b): con un nivel en modo Catálogo, cada partida necesita la
        cuenta del catálogo de ese nivel. En la hoja de venta es un aviso: se
        puede corregir antes de confirmar; en la de planificación, un error
        (paquete 22, CR-169). Devuelve (errores, avisos)."""
        columns = {0: COLUMN_LABELS['specialty_catalog'],
                   1: COLUMN_LABELS['subspecialty_catalog']}
        errors, warnings = [], []
        pending = self.env.context.get('construction_catalog_pending')
        for title in self._catalog_titles(book):
            if title['account']:
                continue
            if pending is not None and title['items']:
                pending.append(title['code'] or title['name'])
            code, name, level = title['code'], title['name'], title['level']
            message = self.env._(
                '%(level)s %(title)s: no tiene cuenta del catálogo «%(plan)s». %(how)s',
                level=level.name, title=' '.join(filter(None, [code, name])) if name != code
                # sudo: el nombre del plan, para quien no tiene Contabilidad.
                else code, plan=level.sudo().analytic_plan_id.name, how=self.env._(
                    'Elija la cuenta con «Elegir cuentas».') if self._from_worksheet()
                else self.env._('Escriba en «%s» el código o el nombre de una cuenta del plan.',
                                columns[title['depth']]))
            if self.site_plan or self.target == 'plan':
                errors.append(('PRESUPUESTO', title['row'], columns[title['depth']], message))
            else:
                warnings.append(message)
        return errors, warnings

    def _from_worksheet(self):
        """Si el libro sale de una hoja de trabajo (la reemplaza su módulo)."""
        return False

    # ------------------------------------------------------------------
    # Catálogo de partidas (paquete 10 de CREVAL, CR-84, puntos 8 y 9)
    # ------------------------------------------------------------------
    @api.model
    def _catalog_code(self, text):
        """Código al final de «nombre · und · código» de la lista."""
        parts = [part.strip() for part in (text or '').split('·')]
        return parts[-1] if len(parts) >= 3 else ''

    def _resolve_catalog(self, book):
        """Partida del catálogo de cada fila: la elegida de la lista (por su
        código) o, si no, la que coincide con el nombre (exacta, por alias del
        cliente o parecida; la partida es transversal y la sección solo
        desempata). Sin coincidencia, entra como propuesta. Avisos, nunca
        errores: una propuesta no bloquea el envío."""
        Partida = self.env['construction.partida']
        if not Partida._construction_catalog_active():
            return []
        from odoo.addons.al_construction_planner.models.construction_partida import same_unit
        partner = self.sale_order_id.partner_id.commercial_partner_id
        company = self.company_id or self.env.company
        warnings = []
        for partida in book['partidas']:
            record, match = Partida.browse(), 'none'
            code = partida.get('catalog_code') or self._catalog_code(
                partida.get('partida_catalog'))
            if code:
                record = Partida.search([('company_id', '=', company.id), ('code', '=', code),
                                         ('state', '!=', 'archived')], limit=1)
                match = 'alias' if '→' in (partida.get('partida_catalog') or '') else 'exact'
            if not record:
                text = partida.get('partida_catalog') or partida['name']
                record, match = Partida._construction_match(
                    text, partida['uom'], partner, company, section=partida['specialty'])
            if record and partida['uom'] and not same_unit(record.uom_id, partida['uom']):
                record = record._construction_variant(partida['uom'], create=False) or record
                partida['catalog_variant'] = not same_unit(record.uom_id, partida['uom'])
            partida['catalog_partida'] = record.id or False
            partida['catalog_match'] = match if record else 'none'
            label = partida['item'] or partida['name']
            if match == 'similar' and record:
                warnings.append(LocatedWarning.at(self.env._(
                    'Partida %(row)s: «%(name)s» se parece a %(partida)s; al enviar queda como '
                    'alias del cliente.', row=label, name=partida['name'],
                    partida=record.display_name), 'PRESUPUESTO', partida['row'], 'name'))
            elif not record:
                warnings.append(LocatedWarning.at(self.env._(
                    'Partida %(row)s: «%(name)s» no está en el catálogo; entra como partida '
                    'propuesta, pendiente de aprobación.', row=label,
                    name=partida.get('partida_catalog') or partida['name']),
                    'PRESUPUESTO', partida['row'], 'name'))
        self._construction_sync_similar(book)
        return warnings

    def _construction_sync_similar(self, book):
        """CR-84, punto 9: una fila por partida parecida en «Partidas
        parecidas». La primera revisión las propone aceptadas; lo que el
        presupuestador decide (otra partida o proponerla nueva) se aplica al
        enviar."""
        Similar = self.env['construction.budget.book.similar']
        existing = {(line.item or '', line.name): line for line in self.similar_ids}
        keep = Similar
        for partida in book['partidas']:
            if partida.get('catalog_match') != 'similar' or not partida.get('catalog_partida'):
                continue
            key = (partida['item'] or '', partida['name'])
            line = existing.get(key)
            if not line:
                line = Similar.create({
                    'wizard_id': self.id, 'item': partida['item'] or False,
                    'name': partida['name'],
                    'uom_name': partida['uom'].name if partida['uom'] else False,
                    'suggested_id': partida['catalog_partida'],
                    'partida_id': partida['catalog_partida']})
            keep |= line
            if line.decision == 'propose':
                partida['catalog_partida'], partida['catalog_match'] = False, 'none'
            elif line.partida_id:
                partida['catalog_partida'] = line.partida_id.id
        (self.similar_ids - keep).unlink()

    def _catalog_specialty(self, partida):
        """Especialidad principal de una propuesta: la columna del catálogo o
        la sección del cliente, si es una especialidad con prefijo."""
        from odoo.addons.al_construction_planner.models.construction_partida import \
            normalize_name
        Account = self.env['account.analytic.account']
        accounts = Account.search([('construction_prefix', '!=', False)])
        for text in ((partida.get('catalog') or [False])[0], partida['specialty']):
            key = normalize_name(text or '')
            if not key:
                continue
            found = accounts.filtered(lambda a: normalize_name(a.name) == key
                                      or (a.construction_prefix or '').lower() == key)
            if found:
                return found[:1]
        return Account

    def _apply_catalog(self, book, lines):
        """Después de crear las líneas: propuestas, variantes y alias."""
        Partida = self.env['construction.partida']
        if not Partida._construction_catalog_active():
            return
        from odoo.addons.al_construction_planner.models.construction_partida import (
            ITEM_PREFIX, same_unit)
        order = self.sale_order_id
        partner = order.partner_id.commercial_partner_id
        Alias = self.env['construction.partida.alias'].sudo()
        origin = 'sheet' if self.env.context.get('construction_from_sheet') else 'import'
        by_item = {line.construction_budget_item: line for line in lines
                   if line.construction_budget_item}
        for partida in book['partidas']:
            line = by_item.get(partida['item']) if partida['item'] else False
            if not line:
                line = lines.filtered(lambda l, p=partida: l.name.startswith(p['name']))[:1]
            if not line:
                continue
            record = Partida.browse(partida.get('catalog_partida') or [])
            match = partida.get('catalog_match') or 'none'
            uom = partida['uom'] or line.product_uom_id
            if record and uom and not same_unit(record.uom_id, uom):
                record = record._construction_variant(uom)
            if not record:
                specialty = self._catalog_specialty(partida)
                name = partida.get('partida_catalog') or ITEM_PREFIX.sub('', partida['name'])
                record = Partida._construction_propose({
                    'name': name.strip(), 'uom_id': uom.id,
                    'specialty_account_id': specialty.id or False,
                    'company_id': order.company_id.id}, origin=order)
                match = 'proposed' if record.state == 'proposed' else 'none'
            line.write({'construction_catalog_partida_id': record.id,
                        'construction_catalog_match': match if match != 'code' else 'exact'})
            aliases = []
            if match == 'similar':
                aliases.append(partida['name'])
            if partida.get('save_alias') and partida.get('client_description'):
                aliases.append(partida['client_description'])
            for alias in aliases:
                alias = ITEM_PREFIX.sub('', alias).strip()
                if alias and not Alias.search_count([
                        ('partida_id', '=', record.id), ('name', '=ilike', alias),
                        ('partner_id', '=', partner.id or False)], limit=1):
                    Alias.create({'partida_id': record.id, 'name': alias,
                                  'partner_id': partner.id or False, 'origin': origin})

    # ------------------------------------------------------------------
    # Subpartidas de la obra (paquete 10 de CREVAL, CR-84, punto 11)
    # ------------------------------------------------------------------
    @api.model
    def _plan_subpartidas(self, book):
        """{ítem de la partida: [(ítem de la subpartida, fila de PLAN)]}: las
        filas de PLAN que no están en PRESUPUESTO y cuelgan de una partida
        («02.01.01» de «02.01») o de otra subpartida (paquete 14, CR-113)."""
        # También las de una partida fuera de la venta (paquete 24, CR-188).
        inside = {p['item'] for p in book['partidas'] if p['item']} | {
            item for item, _row in self._plan_out_of_sale(book)}
        result = defaultdict(list)
        # De arriba abajo: una subpartida se conoce antes que las suyas.
        for item, row in sorted((book.get('plan') or {}).items(),
                                key=lambda entry: entry[0].count('.')):
            if item in inside or '.' not in item:
                continue
            parent = item.rsplit('.', 1)[0]
            if parent in inside:
                inside.add(item)
                result[parent].append((item, row))
        return result

    def _check_plan_sold_rows(self, book):
        """Paquete 10, CR-84, punto 11.1: en la hoja de planificación, las
        filas que bajan de la venta (especialidad, sub-especialidad y partida)
        no se cambian; el envío conserva lo vendido y avisa si su nombre se
        escribió distinto en PLAN."""
        if self.target != 'plan' or not book.get('plan'):
            return []
        by_item = {p['item']: p for p in book['partidas'] if p['item']}
        changed = []
        for item, row in book['plan'].items():
            partida = by_item.get(item)
            name = (row.get('name') or '').strip()
            if not partida or not name:
                continue
            if name.startswith(item + ' '):
                name = name[len(item):].strip()
            if norm(name) != norm(partida['name']):
                changed.append(item)
        if not changed:
            return []
        return [self.env._(
            'Partidas de la venta con otro nombre en PLAN (se conserva el de la venta; '
            'cámbielo en la cotización): %s.', ', '.join(sorted(changed)[:20]))]

    def _plan_title_frames(self, book):
        """{código del título: (inicio, fin)} de las filas de título con fechas
        (paquete 14, CR-111): el marco que pone presupuestos."""
        titles = set(book.get('titles') or {})
        for partida in book['partidas']:
            titles.update(budget_code_levels(partida['item'])[:-1])
        return {item: (row.get('start'), row.get('end'))
                for item, row in (book.get('plan') or {}).items()
                if item in titles and (row.get('start') or row.get('end'))}

    def _check_plan_title_dates(self, book):
        """Aviso: partidas con fechas fuera del marco de su título o de la obra
        (paquete 14, CR-111)."""
        frames = self._plan_title_frames(book)
        outside = []
        for item, row in (book.get('plan') or {}).items():
            for code in reversed(budget_code_levels(item)[:-1]):
                if code not in frames:
                    continue
                start, end = frames[code]
                if (start and row.get('start') and row['start'] < start) or \
                        (end and row.get('end') and row['end'] > end):
                    outside.append(self.env._('%(item)s (título %(title)s)', item=item,
                                              title=code))
                break
        if not outside:
            return []
        return [self.env._('Fecha fuera del título: %s.', ', '.join(outside[:20]))]

    def _plan_title_nodes(self, by_line):
        """{código del título: su nivel en la obra}."""
        nodes = {}
        for line, task in by_line.items():
            ancestors, node = [], task.parent_id
            while node.construction_level:
                ancestors.insert(0, node)
                node = node.parent_id
            codes = budget_code_levels(line.construction_budget_item or '')[:-1]
            nodes.update(zip(codes, ancestors))
        return nodes

    def _apply_title_frames(self, book, by_line):
        """El marco de cada título en su nivel de la obra. Un título cuyas
        fechas se borraron en la hoja vuelve a tomar el rango de sus
        partidas."""
        frames = self._plan_title_frames(book)
        nodes = self._plan_title_nodes(by_line)
        for code, node in nodes.items():
            if code not in (book.get('plan') or {}):
                continue
            start, end = frames.get(code, (False, False))
            node.with_context(construction_plan_force=PLAN_FORCE).write(
                {'construction_frame_start': start, 'construction_frame_end': end})
        return self.env['project.task'].union(*nodes.values())

    def _check_predecessors(self, book):
        """Avisos de la columna «Predecesora» (paquete 14, CR-113): no está en
        la hoja, o es la misma fila, su título o una de las suyas."""
        plan = book.get('plan') or {}
        unknown, wrong = [], []
        for item, row in plan.items():
            pred = row.get('pred')
            if not pred:
                continue
            if pred not in plan:
                unknown.append('%s ← %s' % (item, pred))
            elif pred == item or item.startswith(pred + '.') or pred.startswith(item + '.'):
                wrong.append('%s ← %s' % (item, pred))
        warnings = []
        if unknown:
            warnings.append(self.env._(
                'Predecesora que no está en la hoja: %s.', ', '.join(unknown[:20])))
        if wrong:
            warnings.append(self.env._(
                'Una fila no puede depender de sí misma, de su título ni de sus subpartidas: %s.',
                ', '.join(wrong[:20])))
        return warnings

    def _apply_predecessors(self, book, by_item):
        """La predecesora de cada fila como dependencia nativa de su tarea
        («Bloqueada por»). Entre las tareas de la hoja manda la hoja; las
        dependencias con otras tareas de la obra se conservan.

        :param by_item: ``{ítem: tarea}``
        :return: cuántas tareas quedaron con predecesora.
        """
        if not book.get('has_pred'):
            return 0
        plan = book.get('plan') or {}
        links = {}
        for item, row in plan.items():
            pred = row.get('pred')
            if item in by_item and pred in by_item and pred != item and \
                    not item.startswith(pred + '.') and not pred.startswith(item + '.'):
                links[item] = by_item[pred]
        project = self.project_id
        if links and not project.allow_task_dependencies:
            # sudo: quien planifica puede no administrar proyectos.
            project.sudo().allow_task_dependencies = True
        managed = self.env['project.task'].union(*by_item.values())
        for item in plan:
            task = by_item.get(item)
            if not task:
                continue
            wanted = (task.depend_on_ids - managed) | links.get(item, managed.browse())
            if wanted != task.depend_on_ids:
                task.with_context(construction_plan_force=PLAN_FORCE).depend_on_ids = wanted
        return len(links)

    @api.model
    def _committed_lines(self, plan, task):
        """Líneas de la tarea con pedidos o avance, en esta versión del plan o
        en la que reemplaza: no se regeneran."""
        return plan.line_ids.filtered(lambda l: l.task_id == task and any(
            one.qty_requested or one.qty_executed for one in (l | l.previous_line_id)))

    def _drop_removed_rows(self, book, plan):
        """Paquete 24 de CREVAL, CR-186 y CR-187: la subpartida o la partida
        fuera de la venta que se quitó de la hoja sale también de la obra. Una
        con pedidos, avance o líneas puestas a mano se conserva.

        :return: los nombres de las que se conservan."""
        Task = self.env['project.task'].with_context(construction_plan_force=PLAN_FORCE)
        written = set(book.get('plan') or {})
        gone = Task.search([
            ('project_id', '=', self.project_id.id), ('construction_item', '!=', False),
            ('construction_item', 'not in', list(written))]).filtered(
            lambda t: t.construction_out_of_sale or t.parent_id.construction_out_of_sale or (
                t.sale_line_id and not t._construction_is_own_partida()
                and any(t.construction_item.startswith(item + '.') for item in written)))
        kept = []
        # De abajo hacia arriba: una fila con otra adentro espera a la suya.
        for task in gone.sorted(lambda t: -len(t.construction_item)):
            lines = plan.line_ids.filtered(lambda l, t=task: l.task_id == t)
            if not self._committed_lines(plan, task):
                generated = lines._construction_recipe_generated()
                lines -= generated
                generated.with_context(construction_plan_force=PLAN_FORCE).unlink()
            if lines or task.child_ids:
                kept.append(task.display_name)
                continue
            task.write({'construction_execution_template_id': False,
                        'construction_has_apu': False, 'active': False})
        return kept

    def _check_sublevels(self, book):
        """Paquete 24, CR-186: una subpartida más abajo que el último nivel de
        la plantilla de la obra no tiene dónde crearse."""
        template = self.project_id.construction_level_template_id
        levels = list(template.line_ids.sorted(lambda l: (l.sequence, l.id)))
        top = next((index for index, line in enumerate(levels) if line.role == 'space'), None)
        if top is None:
            return []
        sold = {p['item'] for p in book['partidas'] if p['item']}
        depth, errors = {item: 0 for item in sold}, []
        children = self._plan_subpartidas(book)
        for parent in sorted(children, key=lambda item: item.count('.')):
            for item, row in children[parent]:
                depth[item] = depth.get(parent, 0) + 1
                if top + depth[item] >= len(levels):
                    errors.append(('PLAN', row.get('row') or 0, 'item', self.env._(
                        '%(item)s no tiene un nivel en la plantilla «%(template)s» de la obra: '
                        'cambie la plantilla por una con más subpartidas.', item=item,
                        template=template.name)))
        return errors

    def _check_subpartidas(self, book):
        """Aviso de CONTROL: el metrado de las subpartidas no suma el de su
        partida."""
        warnings = []
        by_item = {p['item']: p for p in book['partidas'] if p['item']}
        for parent, children in self._plan_subpartidas(book).items():
            # Una subpartida con las suyas no está en PRESUPUESTO.
            partida = by_item.get(parent) or {}
            planned = (book['plan'].get(parent) or {}).get('qty_site')
            total = planned if planned else partida.get('qty_real') or 0.0
            done = sum(row.get('qty_site') or 0.0 for _item, row in children)
            if abs(done - total) > 0.005:
                warnings.append(self.env._(
                    'Partida %(item)s: las subpartidas suman %(done).2f de %(total).2f %(uom)s.',
                    item=parent, done=done, total=total,
                    uom=partida['uom'].name if partida.get('uom') else ''))
        return warnings

    def _apply_subpartidas(self, book, plan, task, recipe, children):
        """Subpartidas de una partida: una tarea hija por fila, en el nivel
        siguiente de la plantilla, con el ítem de la fila, su metrado y el
        análisis de precios unitarios de la partida. La partida deja de
        generar sus propias líneas: su costo sale de las subpartidas."""
        Task = self.env['project.task'].with_context(construction_plan_force=PLAN_FORCE)
        template = task.project_id.construction_level_template_id
        levels = template.line_ids.sorted(lambda l: (l.sequence, l.id))
        position = list(levels).index(task.construction_level_line_id) \
            if task.construction_level_line_id in levels else -1
        if position < 0 or position + 1 >= len(levels):
            raise UserError(self.env._(
                'La plantilla %(template)s no tiene un nivel debajo de %(level)s para las '
                'subpartidas de %(task)s.', template=template.name,
                level=task.construction_level_line_id.name, task=task.display_name))
        level = levels[position + 1]
        result, dates = self.env['project.task'], {}
        # Lo que la partida había generado de su receta se reemplaza por lo
        # de sus subpartidas, y la partida ya no lleva receta propia (la
        # línea de venta conserva el análisis vendido): así ninguna
        # generación posterior duplica su costo. Va antes de crearlas: un
        # nivel con APU no admite otro con APU debajo (paquete 24, CR-186).
        plan.line_ids.filtered(lambda l: l.task_id == task)._construction_recipe_generated() \
            .with_context(construction_plan_force=PLAN_FORCE).unlink()
        if task.construction_execution_template_id:
            task.with_context(construction_plan_force=PLAN_FORCE) \
                .construction_execution_template_id = False
        if template.apu_any_level:
            # El APU baja a las subpartidas; sin esto la partida lo conserva.
            task.with_context(construction_plan_force=PLAN_FORCE).construction_has_apu = False
        for item, row in sorted(children):
            name = ' '.join(filter(None, [item, row.get('name') or task.name]))
            child = Task.search([('project_id', '=', task.project_id.id),
                                 ('parent_id', '=', task.id),
                                 ('construction_item', '=', item)], limit=1)
            nested = self._plan_subpartidas(book).get(item)
            values = {'name': name, 'construction_qty': row.get('qty_site') or 0.0,
                      'construction_execution_template_id':
                          recipe.id if recipe and not nested else False}
            if child:
                child.write(values)
            else:
                child = Task.create(dict(
                    values, project_id=task.project_id.id, parent_id=task.id,
                    construction_level_line_id=level.id, construction_item=item))
            mode = row.get('mode') or task.construction_execution_mode
            if mode:
                child.construction_execution_mode = mode
            if row.get('start') or row.get('end'):
                dates[child] = (row.get('start'), row.get('end'))
            if nested:
                # Una subpartida detallada a su vez: su costo sale de las suyas.
                tasks, inner = self._apply_subpartidas(book, plan, child, recipe, nested)
                result |= tasks
                dates.update(inner)
                continue
            result |= child
        return result, dates

    def _check_level_names(self, book):
        """CR-30: dos filas que dan nombres distintos al mismo código de
        nivel (título y columnas Especialidad o Sub-especialidad)."""
        names = defaultdict(set)
        for code, name in book.get('titles', {}).items():
            if name and name != code:
                names[code].add(name)
        for partida in book['partidas']:
            codes = budget_code_levels(partida['item'])[:-1]
            for depth, column in enumerate(('specialty', 'subspecialty')):
                text = partida[column]
                if depth < len(codes) and text:
                    # «3.90 MUROS» y «MUROS» son el mismo nombre.
                    label = text[len(codes[depth]):].strip() \
                        if text.startswith(codes[depth] + ' ') else text
                    title = book.get('titles', {}).get(codes[depth])
                    if title and title != codes[depth]:
                        title = title[len(codes[depth]):].strip() \
                            if title.startswith(codes[depth] + ' ') else title
                    if label and label != title:
                        names[codes[depth]].add(label)
        warnings = []
        for code, labels in sorted(names.items()):
            clean = {label[len(code):].strip() if label.startswith(code + ' ') else label
                     for label in labels}
            if len(clean) > 1:
                warnings.append(self.env._(
                    'El nivel %(code)s tiene nombres distintos en la hoja: %(names)s. Se usa el '
                    'de su fila de título.', code=code, names=' / '.join(sorted(clean))))
        return warnings

    def _partida_direct_cost(self, book, partida):
        """Costo real de la partida con el redondeo de la línea de la
        cotización (CR-27): el costo unitario a «Product Price» y el importe a
        la moneda."""
        Precision = self.env['decimal.precision']
        if partida['cost_real'] is not None and not partida['qty_real']:
            return self.currency_id.round(partida['cost_real'])
        cost = float_round(self._partida_offer(book, partida)[0],
                           precision_digits=Precision.precision_get('Product Price'))
        qty = float_round(partida['qty_real'] or 0.0,
                          precision_digits=Precision.precision_get('Product Unit'))
        return self.currency_id.round(qty * cost)

    def _book_direct_cost(self, book):
        """Costo directo real del libro: por partida, metrado real × costo
        unitario (del «Costo real», del APU o sin APU), con un solo redondeo
        como la línea de la cotización (CR-27)."""
        return sum(self._partida_direct_cost(book, partida) for partida in book['partidas'])

    def _direct_cost_differences(self, book, lines):
        """Partidas cuyo costo real en la cotización no es el del libro
        (CR-27, punto 3)."""
        by_item = {}
        for line in lines:
            if line.construction_budget_item:
                by_item[line.construction_budget_item] = by_item.get(
                    line.construction_budget_item, 0.0) + line.construction_amount_real
        result = []
        for partida in book['partidas']:
            expected = self._partida_direct_cost(book, partida)
            real = by_item.get(partida['item'])
            if real is None or self.currency_id.compare_amounts(real, expected):
                result.append(self.env._(
                    '%(item)s %(name)s: libro %(book)s, cotización %(real)s',
                    item=partida['item'] or '', name=partida['name'] or '',
                    book=self.currency_id.format(expected),
                    real=self.currency_id.format(real or 0.0)))
        return result

    def _apu_unit_cost(self, book, apu):
        """Costo por unidad del APU con las fórmulas de 6.6: cuadrilla ×
        horas ÷ rendimiento, % de la mano de obra y cantidad por unidad."""
        labor = 0.0
        total = 0.0
        pct_lines = []
        for line in apu['lines']:
            insumo = book['insumos'][line['insumo']]
            price = line['price'] if line['price'] is not None else insumo['price']
            if insumo['kind'] == 'equipment_pct' or line['pct']:
                pct_lines.append(line['pct'] or line['qty'] or 0.0)
                continue
            qty = self._detail_qty(apu, line)
            cost = qty * price
            total += cost
            if insumo['kind'] in ('labor', 'contract'):
                labor += cost
        return total + sum(pct / 100.0 * labor for pct in pct_lines)

    def _detail_qty(self, apu, line):
        if line['crew'] and apu['productivity']:
            hours = apu['hours'] or self.company_id.construction_workday_hours or 8.0
            return line['crew'] * hours / apu['productivity']
        return line['qty'] or 0.0

    def action_import(self):
        self.ensure_one()
        if not self.file:
            raise UserError(self.env._('Elija el libro de Excel.'))
        book, errors, warnings = self._parse()
        if errors:
            raise UserError(self.env._(
                'El libro tiene errores; revíselos con «Revisar» antes de enviar.\n%s',
                '\n'.join(message for _sheet, _row, _col, message in errors[:5])))
        if warnings and not self.accept_warnings:
            raise UserError(self.env._(
                'Marque «Revisé los avisos y quiero continuar» para enviar.'))
        result = self._apply(book)
        self.write({'state': 'done', 'preview_html': result})
        return self._reopen()

    # ------------------------------------------------------------------
    # Envío
    # ------------------------------------------------------------------
    def _apply(self, book):
        """Crea o actualiza insumos, recetas y cotización (y con destino Plan,
        niveles y plan). Si el costo directo de la cotización no es el del
        libro, todo se revierte."""
        self.ensure_one()
        order = self.sale_order_id
        company = self.company_id
        Alias = self.env['construction.uom.alias']
        for text, target, _row in book['aliases']:
            uom = self._uom(target)
            if uom and not Alias._find(text, company):
                Alias.create({'name': text, 'uom_id': uom.id, 'company_id': company.id})
        if self.site_plan:
            return self._apply_site_plan(book)
        products, activities = self._apply_insumos(book)
        recipes = self._apply_apus(book, products, activities)
        lines = self._apply_budget(book, recipes)
        self._apply_catalog(book, lines)
        real = sum(lines.mapped('construction_amount_real'))
        # El costo directo de la cotización es el de la hoja (máx. 0.01; 6.7
        # y CR-18, e).
        expected = self._book_direct_cost(book)
        compared = real
        if abs(compared - expected) > 0.011:
            differences = self._direct_cost_differences(book, lines)
            raise UserError(self.env._(
                'El costo directo de la cotización (%(real)s) no es el del libro (%(book)s): '
                'se revierte el envío. Revise los costos del APU y el «Costo real».%(detail)s',
                real=self.currency_id.format(compared), book=self.currency_id.format(expected),
                detail=('\n' + self.env._('Partidas con diferencia:') + '\n'
                        + '\n'.join(differences[:15])) if differences else ''))
        messages = [self.env._(
            'Cotización %(order)s: %(lines)s partidas, costo directo (a costo) %(amount)s.',
            order=order.name, lines=len(lines), amount=self.currency_id.format(real))]
        if self.target == 'plan':
            messages += self._apply_plan(book, recipes, lines)
        order.message_post(body=self.env._(
            'Libro de APU y presupuesto importado (%(file)s): %(summary)s',
            file=self.filename or '', summary=' '.join(messages)))
        return Markup('').join(Markup('<p>%s</p>') % message for message in messages)

    def _apply_site_plan(self, book):
        """CREVAL, paquete 5, CR-45, punto 4: el plan desde la hoja de
        planificación de obra. Los APU de la hoja se guardan como recetas de
        la obra y el plan los usa; la cotización no cambia (ni sus partidas, ni
        su costo, ni el APU vendido de cada partida, que antes se separa de la
        receta de la obra)."""
        self.ensure_one()
        if self.target != 'plan':
            raise UserError(self.env._('La hoja de planificación envía el plan.'))
        order = self.sale_order_id
        products, activities = self._apply_insumos(book)
        self._keep_sold_recipes(book)
        recipes = self._apply_apus(book, products, activities)
        lines = order.order_line.filtered(
            lambda l: not l.display_type and l.construction_line_role == 'partida')
        messages = [self.env._(
            'Cotización %(order)s sin cambios: el plan usa los APU de obra de la hoja '
            '(%(apus)s).', order=order.name, apus=len(recipes))]
        messages += self._apply_plan(book, recipes, lines)
        order.message_post(body=self.env._(
            'Plan enviado desde la hoja de planificación de obra (%(file)s): %(summary)s',
            file=self.filename or '', summary=' '.join(messages)))
        return Markup('').join(Markup('<p>%s</p>') % message for message in messages)

    def _keep_sold_recipes(self, book):
        """Antes de que la hoja de planificación cambie una receta de la obra
        que una partida vendida usa, la partida pasa a una copia de lo vendido
        (receta de la cotización, que no se elige en la obra). Una vez
        separada, los envíos siguientes ya no la tocan."""
        order = self.sale_order_id
        project = self.project_id
        Template = self.env['construction.execution.template'].with_context(active_test=False)
        kept = {}
        for line in order.order_line.filtered('construction_execution_template_id'):
            recipe = line.construction_execution_template_id
            if not project or recipe.project_id != project or recipe.code not in book['apus']:
                continue
            if recipe.code not in kept:
                copy = Template.search([
                    ('code', '=', recipe.code), ('company_id', '=', recipe.company_id.id),
                    ('project_id', '=', False), ('construction_sale_order_id', '=', order.id)],
                    limit=1)
                if copy:
                    # La copia que dejó la cotización sin obra quedó atrás:
                    # vale lo vendido de hoy, la receta de la obra.
                    copy.write({'name': recipe.name, 'uom_id': recipe.uom_id.id,
                                'construction_sold_copy': True,
                                'execution_mode': recipe.execution_mode,
                                'line_ids': [Command.clear()] + [
                                    Command.create(values) for values in
                                    recipe.line_ids.copy_data()]})
                else:
                    copy = recipe.copy({'project_id': False, 'construction_sale_order_id': order.id,
                                        'code': recipe.code, 'name': recipe.name,
                                        'construction_sold_copy': True})
                kept[recipe.code] = copy
            line.with_context(construction_keep_offer=True).construction_execution_template_id = \
                kept[recipe.code]
        return kept

    def _stage_code(self, text):
        Stage = self.env['construction.stage']
        project = self.project_id
        if text:
            code = Stage._find_by_text(text)
            if code:
                # Una etapa de otro perfil es error de la fila (1.16, M116-01).
                Stage._check_project_code(code, project, what=text)
                return code
        return self.default_stage_id.code or Stage._default_code(project)

    def _apply_insumos(self, book):
        """Productos (y actividades de mano de obra y contrata) de los
        insumos: los que existen por su código se respetan; los nuevos se
        crean con el precio del libro."""
        Product = self.env['product.product']
        Activity = self.env['construction.labor.activity']
        products, activities = {}, {}
        for code, insumo in book['insumos'].items():
            product = Product.search([('default_code', '=', code),
                                      ('company_id', 'in', (self.company_id.id, False))],
                                     limit=1)
            kind = insumo['kind']
            if not product:
                values = {
                    'name': insumo['name'], 'default_code': code,
                    'type': 'service' if kind in ('labor', 'contract', 'service', 'equipment_pct')
                    else 'consu',
                    'standard_price': insumo['price'] if insumo['currency'] ==
                    self.company_id.currency_id else 0.0,
                    'purchase_ok': kind not in ('labor', 'equipment_pct'),
                    'sale_ok': False,
                }
                if insumo['uom']:
                    values['uom_id'] = insumo['uom'].id
                product = Product.create(values)
            products[code] = product
            if kind in ('labor', 'contract'):
                # También entre las archivadas (CR-22 a): se reactiva.
                activity = Activity._construction_get_by_code(
                    code, self.company_id, self.project_id)
                if not activity:
                    activity = Activity.create({
                        'code': code, 'name': insumo['name'],
                        'uom_id': (insumo['uom'] or product.uom_id).id,
                        'stage': self._stage_code(False), 'default_price': insumo['price'],
                        'company_id': self.company_id.id, 'product_id': product.id})
                activities[code] = activity
        return products, activities

    def _apply_apus(self, book, products, activities):
        """Recetas de la obra (o de la compañía) con sus líneas, por la
        importación de recetas del planificador."""
        Type = self.env['construction.resource.type']
        recipes = {}
        for code, apu in book['apus'].items():
            lines = []
            for line in apu['lines']:
                insumo = book['insumos'][line['insumo']]
                kind = insumo['kind']
                product = products[line['insumo']]
                price = line['price'] if line['price'] is not None else insumo['price']
                stage = self._stage_code(line['stage'] or apu['stage'])
                behavior = 'equipment' if kind == 'equipment_pct' else kind
                vals = {
                    'resource_type': behavior, 'resource_type_id': Type._default_for(behavior).id,
                    'stage': stage, 'qty': self._detail_qty(apu, line),
                    'price_unit': price,
                    'product_uom_id': (insumo['uom'] or product.uom_id).id,
                    'note': insumo['name'],
                }
                if kind == 'equipment_pct' or line['pct']:
                    pct = line['pct'] or line['qty'] or 0.0
                    vals.update(calc_method='pct_labor', calc_pct=pct, qty=pct / 100.0,
                                resource_type='equipment', price_unit=0.0,
                                resource_type_id=Type._default_for('equipment').id,
                                product_uom_id=self.env.ref('uom.product_uom_unit').id)
                elif line['crew'] and apu['productivity']:
                    vals.update(crew_size=line['crew'], productivity=apu['productivity'])
                if behavior in ('labor', 'contract'):
                    activity = activities[line['insumo']]
                    vals.update(activity_id=activity.id, product_id=product.id,
                                product_uom_id=(insumo['uom'] or activity.uom_id).id)
                else:
                    vals['product_id'] = product.id
                if insumo['currency'] and insumo['currency'] != self.company_id.currency_id:
                    vals['line_currency_id'] = insumo['currency'].id
                if line.get('client_supply'):
                    vals['is_client_supply'] = True
                lines.append(vals)
            recipes[code] = {'name': apu['name'], 'uom': apu['uom'], 'lines': lines}
        # Sin obra, las recetas son de la cotización (D4), no de la biblioteca.
        importer = self.env['construction.recipe.import.wizard'].with_context(
            construction_recipe_sale_order_id=self.sale_order_id.id).create({
            'source': 'excel', 'project_id': self.project_id.id,
            'company_id': self.company_id.id})
        templates, _created, _updated = importer._upsert_recipes(
            recipes, 'excel', dict.fromkeys(recipes, self.filename or False))
        result = {template.code: template for template in templates}
        for code, apu in book['apus'].items():
            result[code].execution_mode = apu['mode']
        return result

    def _partida_product(self):
        return self.env['construction.budget.import.wizard'].new(
            {'sale_order_id': self.sale_order_id.id})._partida_product()

    def _apply_budget(self, book, recipes):
        """Secciones, subsecciones y partidas de la cotización (y el pie):
        se actualizan por el ítem o el nombre; las nuevas se crean."""
        order = self.sale_order_id
        if order.state == 'cancel':
            raise UserError(self.env._('El presupuesto no entra a una orden anulada.'))
        # D3: con la cotización confirmada (o bloqueada) solo se actualizan
        # receta, modalidad, metrado real y costos; precio, metrado ofertado y
        # el pie van por cambio de obra.
        locked = order._construction_offer_locked()
        if locked and self.target != 'plan':
            raise UserError(self.env._(
                'La cotización está confirmada: los cambios de precio o metrado ofertado van por '
                'cambio de obra.'))
        Line = self.env['sale.order.line']
        if locked:
            return self._apply_costs_only(book, recipes)
        obra = book['obra']
        header = {}
        contract_type = CONTRACT_TYPES.get(norm(_text(obra.get('contract_type'))))
        if contract_type:
            header['construction_contract_type'] = contract_type
        print_format = PRINT_FORMATS.get(norm(_text(obra.get('print_format'))))
        if print_format:
            header['construction_print_format'] = print_format
        # Paquete 14, CR-111: el plazo de la obra, con sus dos fechas.
        start, end = book.get('site_dates') or (False, False)
        if start and end:
            header.update(construction_date_start=start, construction_date_end=end)
        if header:
            order.write(header)
        self._apply_calendar(book, order)
        product = self._partida_product()
        existing = order.order_line
        by_item = {line.construction_budget_item: line for line in existing
                   if line.construction_budget_item and not line.display_type}
        by_title = {(line.display_type, norm(line.name)): line for line in existing
                    if line.display_type in ('line_section', 'line_subsection')}
        sequence = 0
        touched = Line
        section_key = subsection_key = None
        for partida in book['partidas']:
            path = self._partida_path(book, partida)
            names = [name for _code, name in path]
            specialty = partida['specialty'] or (names[0] if names else False)
            subspecialty = partida['subspecialty'] or (names[1] if len(names) > 1 else False)
            for display_type, title, key_attr in (
                    ('line_section', specialty, 'section'),
                    ('line_subsection', subspecialty, 'subsection')):
                if not title:
                    continue
                key = (display_type, norm(title))
                if (key_attr == 'section' and key == section_key) or \
                        (key_attr == 'subsection' and key == subsection_key):
                    continue
                sequence += 1
                line = by_title.get(key)
                if line:
                    line.sequence = sequence
                else:
                    line = Line.create({'order_id': order.id, 'display_type': display_type,
                                        'name': title, 'sequence': sequence})
                    by_title[key] = line
                touched |= line
                if key_attr == 'section':
                    section_key, subsection_key = key, None
                else:
                    subsection_key = key
            sequence += 1
            # El costo del libro manda (el «Costo real» de la partida, las
            # fórmulas del APU sin redondear, CR-03, o el costo sin APU, D1).
            cost_apu = self._partida_offer(book, partida)[0]
            # CR-84: la descripción para el cliente, si la fila la trae.
            label = ' '.join(filter(None, [partida['item'], partida.get('client_description')
                                           or partida['name']]))
            # La cotización tiene sección y subsección; los títulos más
            # profundos van en la descripción (M116-11, I-12).
            if len(names) > 2:
                label += '\n' + ' › '.join(names[2:])
            values = {
                'name': label, 'sequence': sequence,
                'construction_budget_item': partida['item'] or False,
                'construction_budget_path': path,
                'construction_budget_catalog': self._partida_catalog(book, partida),
                'construction_qty_real': partida['qty_real'],
                'construction_qty_slack_pct': partida['qty_slack_pct'],
                'construction_qty_slack': partida['qty_slack'],
                'construction_cost_apu': cost_apu,
                'construction_cost_slack_pct': partida['cost_slack_pct'],
                'construction_cost_slack': partida['cost_slack'],
                'construction_margin_pct': partida['margin_pct'],
                'construction_margin_amount': partida['margin'],
                'construction_line_role': 'partida',
                'construction_execution_mode': self._partida_line_mode(book, partida),
                **self._partida_contract_values(book, partida),
                'construction_execution_template_id':
                    recipes[partida['apu']].id if partida['apu'] else False,
            }
            if partida['uom']:
                values['product_uom_id'] = partida['uom'].id
            line = by_item.get(partida['item']) if partida['item'] else False
            if line:
                line.write(values)
            else:
                line = Line.create(dict(values, order_id=order.id, product_id=product.id))
            touched |= line
        partidas = touched.filtered(lambda l: not l.display_type)
        self._apply_footer(book, sequence)
        return partidas

    @api.model
    def _partida_catalog(self, book, partida):
        """Catálogo de los dos primeros niveles de la ruta (M116-05): el de
        la fila o, si no lo trae, el de la fila de título de ese nivel."""
        codes = budget_code_levels(partida['item'])[:-1]
        titles = book.get('title_catalog', {})
        catalog = []
        for depth in range(2):
            value = (partida.get('catalog') or [None, None])[depth] or (
                titles.get(codes[depth]) if depth < len(codes) else None)
            catalog.append(value or False)
        return catalog if any(catalog) else False

    @api.model
    def _partida_path(self, book, partida):
        """Ruta de la fila en la hoja, sin ella: [[código, nombre]] de cada
        ancestro. Sale del código de la fila; el nombre, de su fila de título
        o, en los dos primeros niveles, de las columnas Especialidad y
        Sub-especialidad. Sin código, esas dos columnas."""
        codes = budget_code_levels(partida['item'])[:-1]
        fallback = [partida['specialty'], partida['subspecialty']]
        if not codes:
            return [[False, name] for name in fallback if name]
        path = []
        for depth, code in enumerate(codes):
            name = book.get('titles', {}).get(code) or (
                fallback[depth] if depth < len(fallback) else False) or \
                book.get('level_names', {}).get(code) or code
            path.append([code, name])
        return path

    @api.model
    def _partida_line_mode(self, book, partida):
        """La modalidad que guarda la línea de la cotización (paquete 30,
        CR-217): la escrita en la fila o la del APU. Sin ninguna, vacía: la hoja
        aplica su regla."""
        return partida['mode'] or (
            book['apus'][partida['apu']]['mode'] if partida['apu'] else False)

    @api.model
    def _partida_contract_values(self, book, partida):
        """La contrata elegida en CONTRATAS (paquete 30, CR-219); un libro sin
        esa pestaña no toca la que ya tiene la línea."""
        if book.get('contracts') is None:
            return {}
        contract = book['contracts'].get(partida['item']) or {}
        return {'construction_contract_code': contract.get('code') or False}

    def _apply_costs_only(self, book, recipes):
        """Cotización confirmada (D3): receta, metrado real y costos de las
        partidas que ya están; ni precio, ni metrado ofertado, ni el pie."""
        order = self.sale_order_id
        by_item = {line.construction_budget_item: line for line in order.order_line
                   if line.construction_budget_item and not line.display_type}
        lines = self.env['sale.order.line']
        for partida in book['partidas']:
            line = by_item.get(partida['item']) if partida['item'] else False
            if not line:
                continue
            line.with_context(construction_keep_offer=True).write({
                'construction_qty_real': partida['qty_real'],
                'construction_cost_apu': self._partida_offer(book, partida)[0],
                'construction_execution_mode': self._partida_line_mode(book, partida),
                **self._partida_contract_values(book, partida),
                'construction_execution_template_id':
                    recipes[partida['apu']].id if partida['apu'] else False,
            })
            lines |= line
        return lines

    def _apply_footer(self, book, sequence):
        """Gastos generales, imprevistos y utilidad en % de la suma del
        «Parcial de venta» de las partidas; el descuento, en % de partidas más
        esas tres líneas (CR-18, D2). Cada monto se redondea una vez (CR-11)."""
        order = self.sale_order_id
        product = self._partida_product()
        currency = order.currency_id
        lines = order.order_line.filtered(lambda l: not l.display_type and not l.is_downpayment)
        partidas = sum(lines.filtered(
            lambda l: l.construction_line_role == 'partida').mapped('price_subtotal'))
        before_discount = partidas
        # CR-104: el pie va al final de la cotización, después de la última
        # partida (y de cualquier línea que no sea del pie).
        sequence = max([sequence] + order.order_line.filtered(
            lambda l: l.construction_line_role in (False, 'partida') or l.display_type
        ).mapped('sequence'))
        for key, label, sign in FOOTER_LINES:
            pct = _number(book['obra'].get(key))
            role = key[:-len('_pct')]
            line = lines.filtered(lambda l, r=role: l.construction_line_role == r)[:1]
            if pct is None or (not pct and not line):
                if line and role != 'discount':
                    before_discount += line.price_subtotal
                continue
            sequence += 1
            base = before_discount if role == 'discount' else partidas
            values = {'name': '%s %s %%' % (label, round(pct, 4)), 'product_uom_qty': 1.0,
                      'sequence': sequence,
                      'price_unit': currency.round(sign * base * pct / 100.0),
                      'construction_line_role': role, 'construction_footer_pct': pct}
            if line:
                line.write(values)
            else:
                line = self.env['sale.order.line'].create(dict(values, order_id=order.id,
                                                               product_id=product.id))
            if role != 'discount':
                before_discount += line.price_subtotal

    def _apply_plan(self, book, recipes, lines):
        """Niveles de la obra desde la cotización, con la receta, la modalidad
        y el metrado real de cada partida, y el plan generado. Con el plan
        aprobado, una versión nueva con el motivo."""
        order = self.sale_order_id
        project = self.project_id
        if not order.project_id:
            order.project_id = project
        # Paquete 14, CR-111: una obra sin plazo toma el de OBRA antes de que
        # nazca el plan, que lo usa de inicio y fin.
        start, end = book.get('site_dates') or (False, False)
        if start and end and not project.date_start and not project.date:
            # sudo: quien planifica puede no administrar proyectos.
            project.sudo().write({'date_start': start, 'date': end})
        # Paquete 20, CR-162: con su calendario antes de repartir fechas.
        calendar_messages = self._apply_calendar(book, project)
        order.with_context(construction_site_catalog={
            partida['item']: self._partida_catalog(book, partida)
            for partida in book['partidas'] if partida['item']} if self.site_plan else {}
        ).action_construction_create_levels()
        Task = self.env['project.task']
        by_line = Task._construction_partida_by_line(project, lines)
        partida_by_line = {}
        for line in lines:
            item = line.construction_budget_item
            partida_by_line[line] = next(
                (p for p in book['partidas'] if (p['item'] and p['item'] == item)
                 or (not p['item'] and ' '.join(filter(None, [p['item'], p['name']])) ==
                     line.name)), None)
        Plan = self.env['construction.resource.plan']
        plan = Plan.search([('project_id', '=', project.id), ('state', '=', 'draft')],
                           order='id desc', limit=1)
        messages = calendar_messages
        if not plan:
            current = project._construction_current_plan()
            if current:
                if not (self.replan_reason or '').strip():
                    raise UserError(self.env._(
                        'El plan %s está aprobado: escriba el motivo de la nueva versión.',
                        current.display_name))
                action = self.env['construction.plan.replan.wizard'].create({
                    'plan_id': current.id, 'reason': self.replan_reason}).action_create_version()
                plan = Plan.browse(action['res_id'])
                messages.append(self.env._('Versión nueva del plan: %s.', plan.display_name))
            else:
                plan = Plan.create({'project_id': project.id})
        # Paquete 24, CR-189: regenerar la contrata pierde su contratista.
        contractors = self._contractors_before(plan)
        blocked = []
        task_dates = {}
        tasks = Task
        template = project.construction_level_template_id
        subpartidas = self._plan_subpartidas(book)
        subpartida_count = 0
        services, uncontracted = {}, []
        if book.get('has_confirmed'):
            blocked += self._drop_removed_rows(book, plan)
        for line, task in by_line.items():
            partida = partida_by_line.get(line)
            recipe = recipes.get(partida['apu']) if partida else False
            children = subpartidas.get(line.construction_budget_item)
            if self._committed_lines(plan, task):
                # Con compromisos o avance no se regenera: se resuelve con un
                # cambio de obra (6.7).
                blocked.append(task.display_name)
                continue
            planned_site = (book.get('plan', {}).get(line.construction_budget_item) or {}).get(
                'qty_site')
            # CR-45: el plan toma el metrado de obra; la cotización no cambia.
            values = {'construction_qty': planned_site if planned_site else (
                line.construction_qty_real or line.product_uom_qty)}
            if recipe and not children:
                values['construction_execution_template_id'] = recipe.id
            if not children and template.apu_any_level:
                # Dejó de estar dividida: el APU vuelve a ser suyo.
                values['construction_has_apu'] = True
            task.with_context(construction_plan_force=PLAN_FORCE).write(values)
            planned = book.get('plan', {}).get(line.construction_budget_item) or {}
            mode = planned.get('mode') or (partida or {}).get('mode') or (
                recipe.execution_mode if recipe else False)
            if planned.get('start') or planned.get('end'):
                task_dates[task] = (planned.get('start'), planned.get('end'))
            if mode:
                task.with_context(construction_plan_force=PLAN_FORCE).construction_execution_mode = mode
            # Paquete 14, CR-110: la contrata de la pestaña CONTRATAS.
            contract = (book.get('contracts') or {}).get(line.construction_budget_item)
            activity = False
            if contract and partida and task.construction_execution_mode in (
                    'labor_contract', 'full_contract'):
                activity = self._contract_activity(partida, contract)
                services[task.id] = (activity.id, contract['cost'])
            if children:
                # CR-84, punto 11: la partida se detalla en subpartidas.
                own = recipe or task.construction_execution_template_id
                child_tasks, child_dates = self._apply_subpartidas(
                    book, plan, task, own, children)
                held = child_tasks.filtered(lambda t: self._committed_lines(plan, t))
                blocked += held.mapped('display_name')
                child_tasks -= held
                child_dates = {t: dates for t, dates in child_dates.items() if t not in held}
                task_dates.update(child_dates)
                if activity:
                    services.update((child.id, services[task.id]) for child in child_tasks)
                if own:
                    tasks |= child_tasks
                elif activity:
                    for child in child_tasks:
                        self._apply_contract_line(plan, child, activity, contract['cost']
                                                  or partida['cost_no_apu'] or 0.0)
                elif partida and not all([self._apply_sold_unit_cost(plan, child, task, partida)
                                          for child in child_tasks]):
                    uncontracted.append(line.construction_budget_item)
                subpartida_count += len(child_tasks)
                continue
            if recipe:
                tasks |= task
            elif activity:
                self._apply_contract_line(
                    plan, task, activity, contract['cost'] or partida['cost_no_apu'] or 0.0)
            else:
                # La partida dejó de ir por contrata: sale la línea que puso
                # la pestaña CONTRATAS.
                plan.line_ids.filtered(
                    lambda l, t=task: l.task_id == t and l.source_ref == 'CONTRATAS'
                )._construction_recipe_generated().with_context(
                    construction_plan_force=PLAN_FORCE).unlink()
                if partida and not self._apply_sold_unit_cost(plan, task, task, partida):
                    uncontracted.append(line.construction_budget_item)
        if uncontracted:
            messages.append(self.env._(
                'Sin servicio en CONTRATAS, entraron al plan como servicio, con su costo y sin '
                'contratista: %s. Elija su contrata en esa pestaña y envíe otra vez.',
                ', '.join(uncontracted)))
        # Paquete 10, CR-84, punto 11.5: partidas fuera de la venta.
        outside, outside_tasks, outside_dates, outside_warnings = self._apply_out_of_sale(
            book, plan, by_line, recipes)
        tasks |= outside_tasks
        task_dates.update(outside_dates)
        if tasks:
            # «Reemplazar lo generado» (CR-23): borra lo de la receta y sus
            # copias de la versión anterior; conserva lo manual.
            self.env['construction.plan.recipe.wizard'].with_context(
                construction_contract_services=services).create({
                'plan_id': plan.id, 'task_ids': [Command.set(tasks.ids)],
                'mode': 'replace'}).action_generate()
        # Las fechas de la pestaña PLAN, después de generar (el plan propone
        # las suyas).
        framed = self._apply_title_frames(book, by_line)
        applied = self._apply_sheet_dates(book, plan, task_dates)
        if framed:
            self.env['construction.space.stage']._rollup_task_dates(framed)
        if applied:
            messages.append(applied)
        messages.append(self.env._(
            'Plan %(plan)s: %(tasks)s partidas con su receta.', plan=plan.display_name,
            tasks=len(tasks)))
        if subpartida_count:
            messages.append(self.env._('%s subpartidas de la obra.', subpartida_count))
        if outside:
            messages.append(self.env._('%s partidas fuera de la venta.', len(outside)))
        messages.extend(outside_warnings)
        messages.extend(self._apply_contractors(book, plan, contractors))
        # Paquete 14, CR-113: la predecesora de cada fila.
        by_item = self._plan_title_nodes(by_line)
        by_item.update({line.construction_budget_item: task for line, task in by_line.items()
                        if line.construction_budget_item})
        for children in subpartidas.values():
            for task in Task.search([('project_id', '=', project.id), (
                    'construction_item', 'in', [item for item, _row in children])]):
                by_item[task.construction_item] = task
        by_item.update({task.construction_item: task for task in outside})
        linked = self._apply_predecessors(book, by_item)
        if linked:
            messages.append(self.env._('%s partidas con su predecesora.', linked))
        if blocked:
            messages.append(self.env._(
                'Con compromisos o avance, no se regeneraron (resuélvalas con un cambio de '
                'obra): %s.', ', '.join(blocked[:20])))
        return messages

    def _construction_apply_plan_dates(self, plan, task_dates):
        """CREVAL 8, CR-67 y CR-68: las fechas de la pestaña PLAN
        (``{tarea: (inicio, fin)}``) pasan a las etapas del cronograma de cada
        partida y de ahí a la partida y a sus títulos, con la hora de entrada
        y de salida del horario de obra en la zona horaria de la compañía. Una
        partida sin fechas en PLAN conserva las propuestas."""
        if not task_dates:
            return False
        Stage = self.env['construction.space.stage']
        Task = self.env['project.task']
        company = plan.company_id or self.env.company
        start_field, end_field = Stage._task_date_fields()
        fit, loose = {}, Task
        staged = set(Stage.search([('space_task_id', 'in', [t.id for t in task_dates])])
                     .space_task_id.ids)
        for task, (start, end) in task_dates.items():
            # Con una sola fecha en PLAN, la otra es la que ya tiene la partida.
            start = start or (start_field and company._construction_site_date(
                task[start_field])) or end
            end = max(end or (end_field and company._construction_site_date(
                task[end_field])) or start, start)
            if task.id in staged:
                fit[task] = (start, end)
                continue
            # Sin etapas en el cronograma (partida sin receta): las fechas van
            # en la tarea.
            values = {}
            if start_field:
                values[start_field] = start if Task._fields[start_field].type == 'date' \
                    else company._construction_site_datetime(start)
            if end_field:
                values[end_field] = end if Task._fields[end_field].type == 'date' \
                    else company._construction_site_datetime(end, end=True)
            task.with_context(construction_plan_force=PLAN_FORCE).write(values)
            loose |= task
        Stage._fit_to_dates(fit)
        spaces = Task.browse([task.id for task in fit])
        # Una sola acumulación: las partidas con etapas y, desde el título, las
        # que no las tienen.
        Stage._rollup_task_dates(spaces | loose.parent_id.filtered('construction_level'))
        titles = Task
        node = (spaces | loose).parent_id.filtered('construction_level')
        while node:
            titles |= node
            node = node.parent_id.filtered('construction_level')
        message = self.env._(
            'Fechas de la pestaña PLAN aplicadas: %(tasks)s partidas, %(titles)s títulos.',
            tasks=len(task_dates), titles=len(titles))
        plan.message_post(body=message)
        return message

    # ------------------------------------------------------------------
    # Plantilla
    # ------------------------------------------------------------------
    @api.model
    def _template_company(self):
        return self.company_id or self.env.company

    @api.model
    def _template_lists(self):
        """{columna de LISTAS: valores} con los datos de la compañía (paquete 30,
        CR-216, punto 4): equivalencias, unidades, etapas y todas las partidas
        aprobadas del catálogo. Las demás listas son las del libro modelo."""
        company = self._template_company()
        lang = 'es_PE' if 'es_PE' in dict(self.env['res.lang'].get_installed()) \
            else self.env.lang
        self = self.with_context(lang=lang)
        aliases = self.env['construction.uom.alias'].search([])
        partidas = self.env['construction.partida'].search([
            ('state', '=', 'approved'), ('company_id', '=', company.id)], order='code, name, id')
        return {
            'E': aliases.mapped('name'), 'F': [alias.uom_id.name for alias in aliases],
            'H': list(dict.fromkeys(self.env['uom.uom'].search([]).mapped('name'))),
            'P': [stage._label() for stage in
                  self.env['construction.stage']._offered_stages(self.project_id)],
            'R': [' · '.join(filter(None, [partida.name, partida.uom_id.name, partida.code]))
                  for partida in partidas],
            'S': [partida.code or '' for partida in partidas],
            'T': [partida.specialty_account_id.name or '' for partida in partidas],
            'U': [partida.group_id.name or '' for partida in partidas],
        }

    @api.model
    def _template_defaults(self):
        """{campo de OBRA: valor} con los porcentajes de la compañía. El IGV es
        el de su impuesto de venta: solo lo usa RESUMEN."""
        company = self._template_company()
        tax = company.account_sale_tax_id
        return {
            'Gastos generales %': company.construction_budget_overhead_pct,
            'Imprevistos %': company.construction_budget_contingency_pct,
            'Utilidad %': company.construction_budget_profit_pct,
            'IGV %': tax.amount if tax.amount_type == 'percent' else 0,
            'Margen por defecto %': company.construction_budget_margin_pct,
        }

    @api.model
    def _template_workbook(self):
        """La plantilla del libro (paquete 30, CR-216): el libro modelo de
        ``data/budget_book_template.xlsx``, con su formato, guías y fórmulas, y
        los datos de la compañía. Los rangos que miran LISTAS se ajustan a la
        cantidad de valores."""
        from copy import copy

        from openpyxl import load_workbook
        with file_open('al_construction_planner_sale/data/budget_book_template.xlsx', 'rb') as file:
            book = load_workbook(io.BytesIO(file.read()))
        lists, sheet = self._template_lists(), book['LISTAS']
        for letter, values in lists.items():
            model = sheet['%s2' % letter]
            for row, value in enumerate(values, start=2):
                cell = sheet['%s%s' % (letter, row)]
                cell.value = value or None
                cell._style = copy(model._style)
                if isinstance(value, str) and value.startswith('='):
                    cell.data_type = 's'
        obra = book['OBRA']
        for row in range(1, obra.max_row + 1):
            value = self._template_defaults().get(obra['A%s' % row].value)
            if value:
                obra['B%s' % row].value = value
        price_digits = self.env['decimal.precision'].precision_get('Product Price')
        hours = self._template_company().construction_workday_hours or 8.0

        def adjust(text):
            text = LISTS_RANGE.sub(lambda match: 'LISTAS!$%s$2:$%s$%s' % (
                match[1], match[1], max(len(lists[match[1]]), 1) + 1)
                if match[1] in lists else match[0], text)
            # El redondeo del precio y la jornada son los de la compañía.
            return text.replace(',4)', ',%s)' % price_digits).replace(',8)/INDEX(', ',%s)/INDEX(' % (
                '%g' % hours))
        for sheet in book:
            for validation in sheet.data_validations.dataValidation:
                if validation.type == 'list' and validation.formula1:
                    validation.formula1 = adjust(validation.formula1)
            for cells in sheet.iter_rows():
                for cell in cells:
                    if cell.data_type == 'f':
                        cell.value = adjust(cell.value)
        output = io.BytesIO()
        book.save(output)
        return output.getvalue()

    def action_download_template(self):
        self.ensure_one()
        attachment = self.env['ir.attachment'].create({
            'name': 'Libro_APU_presupuesto.xlsx', 'raw': self._template_workbook(),
            'res_model': self._name, 'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': '/web/content/%s?download=true' % attachment.id}


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def action_construction_import_book(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': self.env._(
            'Importar libro de APU y presupuesto'),
            'res_model': 'construction.budget.book.wizard', 'view_mode': 'form',
            'target': 'new', 'context': {'default_sale_order_id': self.id}}


class ConstructionBudgetBookSimilar(models.TransientModel):
    """Paquete 10, CR-84, punto 9: una partida del presupuesto del cliente que
    se parece a una del catálogo. Se acepta (el nombre del cliente queda como
    alias de la partida para ese cliente), se cambia por otra partida o se
    propone como nueva."""
    _name = 'construction.budget.book.similar'
    _description = 'Partida parecida del presupuesto'
    _order = 'item, id'

    wizard_id = fields.Many2one('construction.budget.book.wizard', required=True,
                                ondelete='cascade')
    item = fields.Char(string='Ítem', readonly=True)
    name = fields.Char(string='Nombre del cliente', readonly=True)
    uom_name = fields.Char(string='Unidad', readonly=True)
    suggested_id = fields.Many2one('construction.partida', string='Parecida a', readonly=True)
    partida_id = fields.Many2one('construction.partida', string='Partida del catálogo',
                                 domain="[('state', '=', 'approved')]")
    decision = fields.Selection(
        [('accept', 'Aceptar (guardar como alias)'), ('propose', 'Proponer partida nueva')],
        string='Decisión', default='accept', required=True)
