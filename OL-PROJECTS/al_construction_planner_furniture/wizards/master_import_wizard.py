# -*- coding: utf-8 -*-
"""W-15 «Importar maestro y ETO»: tipologías, módulos, actividades, BOM,
árbol de la obra y módulos del ETO desde un libro Excel.

El análisis (``_analyze``) no escribe nada: alimenta la vista previa y las
advertencias. «Importar» vuelve a analizar y aplica (``_apply``), de forma
idempotente. El formato del libro está en ``master_import_layout.py``.
"""
import base64
import logging
import re
from collections import defaultdict
from io import BytesIO

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError

from .master_import_layout import (
    FAMILY_VALUES, MEASURE_VALUES, ML_GROUP_VALUES, MODULE_TYPE_VALUES, SHEETS, STAGE_VALUES,
    build_workbook, norm, selection_value, sheet_key,
    UNIT_TYPE_VALUES, FURNITURE_GROUP_VALUES, OVERRIDE_KIND_VALUES,
)

_logger = logging.getLogger(__name__)

EXAMPLES_URL = '/al_construction_planner_furniture/static/examples/%s'
# Unidades por su abreviatura habitual en los maestros.
UOM_ALIASES = {
    'und': 'uom.product_uom_unit', 'unidad': 'uom.product_uom_unit',
    'unidades': 'uom.product_uom_unit', 'units': 'uom.product_uom_unit',
    'ml': 'uom.product_uom_meter', 'm': 'uom.product_uom_meter',
    'metro': 'uom.product_uom_meter', 'metros': 'uom.product_uom_meter',
}


def _number(value):
    """Número de una celda (acepta coma decimal); None si está vacía o no
    es número."""
    if value in (None, ''):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip().replace(',', '.'))
    except ValueError:
        return None


def _text(value):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _group_path(value):
    """Agrupadores de la columna «Agrupador»: «Etapa 1 / Torre A» → ('Etapa 1', 'Torre A')."""
    return tuple(part.strip() for part in _text(value).split('/') if part.strip())


def _fmt_path(path):
    """Ruta legible: agrupadores, piso, unidad y ambiente separados por «›»."""
    groups, rest = path[0], path[1:]
    return ' › '.join(list(groups) + [part for part in rest if part])


def _unit_matches_floor(floor, unit):
    """Validación de datos (M15-11): el número de la unidad empieza por el
    de su piso (D501 en el piso 5, 1203 en el piso 12). Sin números en el
    piso o con una unidad de menos de tres dígitos (D01, Ducto 2) no se
    puede comparar y se da por buena."""
    floor_digits = re.findall(r'\d+', floor or '')
    unit_digits = re.findall(r'\d+', unit or '')
    if len(floor_digits) != 1 or not unit_digits or len(unit_digits[-1]) < 3:
        return True
    number = unit_digits[-1]
    return number[:-2].lstrip('0') == floor_digits[0].lstrip('0')


def _decimals(value):
    text = ('%.10f' % value).rstrip('0')
    return len(text.split('.')[1]) if '.' in text else 0


# Paquete 1.18, M118-08: columnas que la hoja llena desde una lista «código ·
# nombre».
PICKED_KEYS = {
    'MODULOS': ('activity',), 'TARIFAS': ('activity',), 'MO PROPIA': ('activity',),
    'ACTIVIDADES': ('activity',), 'BOM': ('module',), 'PIEZAS': ('module',),
}

class ConstructionMasterImportWizard(models.TransientModel):
    _name = 'construction.master.import.wizard'
    _description = 'Importar maestro y ETO'
    _check_company_auto = True

    project_id = fields.Many2one(
        'project.project', string='Obra', required=True, check_company=True,
        domain=[('is_construction_site', '=', True)])
    company_id = fields.Many2one(related='project_id.company_id', string='Compañía')
    file = fields.Binary(string='Libro Excel', attachment=False)
    filename = fields.Char(string='Nombre del archivo')
    create_missing_products = fields.Boolean(
        string='Crear los productos que no existen',
        help='Crea los productos de la BOM que no existen con su código, nombre, unidad y '
             'costo del libro. Sin marcar, esas filas se omiten y se avisan.')
    preview_html = fields.Html(string='Se importará', compute='_compute_preview', sanitize=False)
    warning_html = fields.Html(string='Advertencias', compute='_compute_preview', sanitize=False)
    error_html = fields.Html(string='Errores', compute='_compute_preview', sanitize=False)

    # ------------------------------------------------------------------
    # Lectura del libro
    # ------------------------------------------------------------------
    def _read_workbook(self):
        """``(hojas, errores)``: ``{hoja: [dict clave → valor con _row]}``."""
        self.ensure_one()
        # El cliente web vuelve a leer el asistente con ``bin_size`` al pulsar
        # Importar: sin quitarlo, ``file`` llega como «45.3 KB» y la vista
        # previa mostraba un instante «no es un libro válido».
        content = self.with_context(bin_size=False).file
        try:
            from openpyxl import load_workbook
            workbook = load_workbook(BytesIO(base64.b64decode(content)), read_only=True,
                                     data_only=True)
        except Exception as exc:  # noqa: BLE001 - cualquier archivo que no sea un libro
            _logger.info('Libro no válido para W-15: %s', exc)
            return {}, [self.env._('El archivo no es un libro Excel (.xlsx) válido.')]
        sheets, errors = {}, []
        for worksheet in workbook.worksheets:
            name = sheet_key(worksheet.title)
            if not name:
                continue
            columns = SHEETS[name][1]
            by_header = {}
            for key, header, _required, _help in columns:
                by_header[norm(header)] = key
                by_header[norm(key)] = key
            rows = worksheet.iter_rows(values_only=True)
            header_row = next(rows, None) or ()
            positions = {}
            for index, header in enumerate(header_row):
                key = by_header.get(norm(header))
                if key and key not in positions:
                    positions[key] = index
            missing = [header for key, header, required, _help in columns
                       if required and key not in positions]
            if missing:
                errors.append(self.env._(
                    'La hoja %(sheet)s no tiene las columnas obligatorias: %(columns)s.',
                    sheet=name, columns=', '.join(missing)))
                continue
            data = []
            for row_number, values in enumerate(rows, start=2):
                row = {key: values[index] if index < len(values) else None
                       for key, index in positions.items()}
                if all(value in (None, '') for value in row.values()):
                    continue
                # Paquete 1.18, M118-08: Módulo y Actividad se eligen como
                # «código · nombre»; vale el código solo o el texto completo.
                for key in PICKED_KEYS.get(name, ()):
                    if isinstance(row.get(key), str) and ' · ' in row[key]:
                        row[key] = row[key].split(' · ', 1)[0].strip()
                row['_row'] = row_number
                data.append(row)
            sheets[name] = data
        workbook.close()
        if not sheets and not errors:
            errors.append(self.env._(
                'El libro no tiene ninguna hoja del maestro (%s).', ', '.join(SHEETS)))
        return sheets, errors

    # ------------------------------------------------------------------
    # Análisis (sin escribir)
    # ------------------------------------------------------------------
    def _company(self):
        return self.project_id.company_id or self.env.company

    def _uom(self, text):
        key = norm(text)
        if not key:
            return self.env['uom.uom']
        if key in UOM_ALIASES:
            return self.env.ref(UOM_ALIASES[key], raise_if_not_found=False) or self.env['uom.uom']
        return self.env['uom.uom'].search([('name', '=ilike', _text(text))], limit=1)

    def _analyze(self):
        """Lo que haría la importación y sus advertencias, sin escribir."""
        self.ensure_one()
        result = {'errors': [], 'warnings': defaultdict(list), 'stats': {},
                  'catalog': [], 'typologies': {}, 'modules': {}, 'activities': {}, 'bom': {},
                  'products_to_create': {}, 'tree': [], 'eto': defaultdict(list),
                  'furniture': {}, 'overrides': [],
                  # Paquete 1.16, M113-01: (hoja, fila, columna, mensaje, tipo)
                  # para la pestaña ERRORES de la hoja de trabajo; tipo es
                  # «error» (bloquea el envío desde la hoja) o «warning».
                  'issues': []}
        if not self.file or not self.project_id:
            return result
        sheets, errors = self._read_workbook()
        result['errors'] = errors
        if errors and not sheets:
            return result
        warn = result['warnings']
        stats = result['stats']
        project = self.project_id
        company = self._company()
        Activity = self.env['construction.labor.activity'].with_context(active_test=False)
        is_manager = self.env.user.has_group('al_construction_planner.group_planner_manager')
        # Etapas hoja por su número y nombre, su nombre y sus otros nombres
        # («Producción» es 1.1 Producción de piezas: v1.8, M18-14).
        stage_values = {}
        # Solo las etapas del perfil de la obra: una de otro perfil es error de
        # la fila (paquete 1.16, M116-01).
        for stage in self.env['construction.stage']._offered_stages(project):
            aliases = [alias.strip() for alias in (stage.alias_names or '').split(',')
                       if alias.strip()]
            stage_values[stage.code] = (stage._label(), stage.name, *aliases,
                                        *STAGE_VALUES.get(stage.code, ()))

        def invalid(sheet, row, column, value):
            warn['invalid_value'].append(self.env._(
                '%(sheet)s fila %(row)s: %(column)s «%(value)s»',
                sheet=sheet, row=row['_row'], column=column, value=_text(value)))
            result['issues'].append((sheet, row['_row'], column, self.env._(
                'Valor no reconocido «%s»: la fila no se importa.', _text(value)), 'warning'))

        # Actividades: las del catálogo de la compañía (o compartidas) y las de
        # la hoja CATALOGO.
        activity_domain = [('company_id', 'in', [company.id, False])]
        existing_activities = {}
        for activity in Activity.search(activity_domain, order='company_id'):
            existing_activities.setdefault(activity.code, activity)
        catalog_codes = set()
        rows = sheets.get('CATALOGO', [])
        new = updated = 0
        if rows and not is_manager:
            warn['catalog_no_rights'] = [_text(r['code']) for r in rows]
        for row in rows if is_manager else []:
            code = _text(row['code'])
            stage = selection_value(stage_values, row['stage'])
            uom = self._uom(row['uom'])
            measure = selection_value(MEASURE_VALUES, row.get('measure')) or 'space'
            ml_group = selection_value(ML_GROUP_VALUES, row.get('ml_group')) or 'none'
            if not code or not _text(row['name']):
                invalid('CATALOGO', row, self.env._('Código'), code)
                continue
            if not stage:
                invalid('CATALOGO', row, self.env._('Etapa'), row['stage'])
                continue
            if not uom:
                invalid('CATALOGO', row, self.env._('Unidad'), row['uom'])
                continue
            vals = {
                'code': code, 'name': _text(row['name']), 'stage': stage, 'uom_id': uom.id,
                'module_level': measure == 'module', 'ml_based': measure == 'ml',
                'ml_group': ml_group if measure == 'ml' else 'none',
            }
            price = _number(row.get('price'))
            if price is not None:
                vals['default_price'] = price
            record = existing_activities.get(code)
            result['catalog'].append((vals, record))
            catalog_codes.add(code)
            if record:
                updated += 1
            else:
                new += 1
        stats['CATALOGO'] = (len(rows), new, updated)
        activity_codes = set(existing_activities) | catalog_codes
        module_activity_codes = {code for code, activity in existing_activities.items()
                                 if activity.module_level}
        module_activity_codes |= {vals['code'] for vals, _record in result['catalog']
                                  if vals['module_level']}
        module_activity_codes -= {vals['code'] for vals, _record in result['catalog']
                                  if not vals['module_level']}

        # Tipologías: las de la obra y las de la hoja TIPOLOGIAS.
        existing_typologies = {}
        for typology in self.env['construction.typology'].with_context(active_test=False).search(
                [('project_id', '=', project.id)]):
            existing_typologies.setdefault(typology.code, typology)
        rows = sheets.get('TIPOLOGIAS', [])
        new = updated = 0
        for row in rows:
            code = _text(row['code'])
            family = selection_value(FAMILY_VALUES, row.get('family')) or (
                'kitchen' if not _text(row.get('family')) else None)
            if not code or not _text(row['name']):
                invalid('TIPOLOGIAS', row, self.env._('Código'), code)
                continue
            if not family:
                invalid('TIPOLOGIAS', row, self.env._('Familia'), row.get('family'))
                continue
            if code in result['typologies']:
                # Validaciones de datos (M15-11): el código repetido gana la
                # última fila, como antes, pero se avisa.
                warn['typology_duplicate'].append(self.env._(
                    'TIPOLOGIAS fila %(row)s: %(code)s', row=row['_row'], code=code))
            record = existing_typologies.get(code)
            result['typologies'][code] = {
                'record': record,
                'vals': {'code': code, 'name': _text(row['name']), 'family': family},
                'product': _text(row.get('product')),
                'ml_low': _number(row.get('ml_low')),
                'ml_high': _number(row.get('ml_high')),
                'variant_of': _text(row.get('variant_of')),
                'aliases': [a.strip() for a in _text(row.get('aliases')).split(';') if a.strip()],
            }
            if record:
                updated += 1
            else:
                new += 1
        stats['TIPOLOGIAS'] = (len(rows), new, updated)
        typology_codes = set(existing_typologies) | set(result['typologies'])
        # Otros nombres (M15-04): «VK-01», «V-K-01» y «COCINA 05» son la misma.
        Typology = self.env['construction.typology']
        alias_codes = {}
        for code, typology in existing_typologies.items():
            for name in [typology.name] + typology.alias_ids.mapped('name'):
                alias_codes.setdefault(Typology._name_key(name), code)
        for code, info in result['typologies'].items():
            for name in [info['vals']['name']] + info['aliases']:
                alias_codes[Typology._name_key(name)] = code
        for code in typology_codes:
            alias_codes[Typology._name_key(code)] = code
        for code, info in result['typologies'].items():
            base = info['variant_of']
            if base and alias_codes.get(Typology._name_key(base)) not in typology_codes:
                warn['unknown_typology'].append('TIPOLOGIAS · %s' % base)
                info['variant_of'] = ''
            elif base:
                info['variant_of'] = alias_codes[Typology._name_key(base)]

        def resolve_typology(text):
            text = _text(text)
            if text in typology_codes:
                return text
            return alias_codes.get(Typology._name_key(text))

        def typology_ok(sheet, row):
            code = resolve_typology(row['typology'])
            if code:
                return code
            warn['unknown_typology'].append('%s · %s' % (sheet, _text(row['typology']) or '—'))
            return None

        # Muebles de cada tipología (M15-03).
        rows = sheets.get('MUEBLES', [])
        count = 0
        for row in rows:
            typology = typology_ok('MUEBLES', row)
            if not typology:
                continue
            name = _text(row['name'])
            group = selection_value(FURNITURE_GROUP_VALUES, row.get('ml_group')) or (
                'low' if not _text(row.get('ml_group')) else None)
            ml = _number(row.get('ml'))
            if not name or not group or (ml is not None and ml < 0):
                invalid('MUEBLES', row, self.env._('Mueble, grupo y ML'), name)
                continue
            furniture = result['furniture'].setdefault(typology, {})
            furniture[name] = {'name': name, 'ml_group': group, 'ml': ml or 0.0,
                               'sequence': (len(furniture) + 1) * 10}
            count += 1
        stats['MUEBLES'] = (len(rows), count, 0)

        # Plantilla de módulos.
        rows = sheets.get('MODULOS', [])
        count = 0
        for row in rows:
            typology = typology_ok('MODULOS', row)
            if not typology:
                continue
            code = _text(row['code'])
            # M117-24: el tipo del catálogo; lo que delata su nombre o lo escrito.
            furniture_type = self.env['construction.furniture.type']._resolve(
                row['type'], _text(row.get('name')) or _text(row['code']))
            module_type = furniture_type.code if furniture_type else False
            activity = _text(row['activity'])
            width = _number(row.get('width'))
            ml_group = selection_value(ML_GROUP_VALUES, row.get('ml_group')) or 'none'
            if not code:
                invalid('MODULOS', row, self.env._('Código del módulo'), code)
                continue
            if not module_type:
                invalid('MODULOS', row, self.env._('Tipo'), row['type'])
                continue
            # Sin actividad: la del catálogo por el método de unión o el tipo
            # de módulo (v1.8, M18-19).
            if activity and activity not in activity_codes:
                warn['unknown_activity'].append('MODULOS · %s' % (activity or '—'))
                continue
            if activity and activity not in module_activity_codes:
                warn['activity_not_module'].append('%s · %s' % (code, activity))
                continue
            if width is not None and width < 0:
                invalid('MODULOS', row, self.env._('Ancho (mm)'), row.get('width'))
                continue
            sequence = _number(row.get('sequence'))
            modules = result['modules'].setdefault(typology, {})
            modules[code] = {
                'sequence': int(sequence) if sequence is not None else (len(modules) + 1) * 10,
                'code': code, 'type_id': furniture_type.id, 'width_mm': int(round(width or 0)),
                'ml_group': ml_group, '_activity': activity,
                '_furniture': _text(row.get('furniture')),
            }
            modules[code].update(self._module_extra_values(row))
            count += 1
        stats['MODULOS'] = (len(rows), count, 0)

        # Actividades por ambiente.
        rows = sheets.get('ACTIVIDADES', [])
        count = 0
        for row in rows:
            typology = typology_ok('ACTIVIDADES', row)
            if not typology:
                continue
            activity = _text(row['activity'])
            qty = _number(row['qty'])
            if activity not in activity_codes:
                warn['unknown_activity'].append('ACTIVIDADES · %s' % (activity or '—'))
                continue
            if qty is None or qty < 0:
                invalid('ACTIVIDADES', row, self.env._('Cantidad por ambiente'), row['qty'])
                continue
            lines = result['activities'].setdefault(typology, {})
            lines[activity] = lines.get(activity, 0.0) + qty
            count += 1
        stats['ACTIVIDADES'] = (len(rows), count, 0)

        # Árbol: se lee antes de la BOM para saber cuántos ambientes tiene
        # cada tipología (monto de la BOM sin etapa en la obra).
        Task = self.env['project.task']
        spaces_in_tree = set()
        rows = sheets.get('ARBOL', [])
        group_depth = len(project._construction_level_lines().get('group', []))
        for row in rows:
            path = (_group_path(row.get('group')), _text(row['floor']), _text(row['apartment']),
                    _text(row['space']))
            if not all(path[1:]):
                invalid('ARBOL', row, self.env._('Piso, departamento y ambiente'), _fmt_path(path))
                continue
            if path[0] and not group_depth:
                # M113-01, caso 4: la plantilla de niveles no tiene agrupador.
                # En el asistente es un aviso (se importa como hoy); desde la
                # hoja de trabajo bloquea el envío.
                warn['group_without_levels'].append(self.env._(
                    'ARBOL fila %(row)s: %(group)s', row=row['_row'],
                    group=_text(row.get('group'))))
                result['issues'].append(('ARBOL', row['_row'], self.env._('Agrupador'), self.env._(
                    'La plantilla de niveles de la obra no tiene Torre o Etapa: agregue el nivel '
                    'en Configuración de la obra o deje vacío el Agrupador.'), 'error'))
            if path[0] and group_depth and len(path[0]) != group_depth:
                invalid('ARBOL', row, self.env._('Agrupador (%s niveles)', group_depth),
                        _text(row.get('group')))
                continue
            typology = _text(row.get('typology'))
            if typology and not resolve_typology(typology):
                warn['tree_unknown_typology'].append('%s (%s)' % (_fmt_path(path), typology))
                typology = ''
            elif typology:
                typology = resolve_typology(typology)
            unit_type = selection_value(UNIT_TYPE_VALUES, row.get('unit_type')) \
                if _text(row.get('unit_type')) else False
            if _text(row.get('unit_type')) and not unit_type:
                invalid('ARBOL', row, self.env._('Tipo de unidad'), row.get('unit_type'))
                continue
            if path in spaces_in_tree:
                warn['tree_duplicate'].append(self.env._(
                    'ARBOL fila %(row)s: %(path)s', row=row['_row'], path=_fmt_path(path)))
                continue
            if not _unit_matches_floor(path[1], path[2]):
                warn['unit_floor_mismatch'].append(self.env._(
                    'ARBOL fila %(row)s: %(unit)s en %(floor)s', row=row['_row'], unit=path[2],
                    floor=path[1]))
            result['tree'].append(path + (typology, unit_type))
            spaces_in_tree.add(path)
        existing_spaces = {}
        for space in Task.search([('project_id', '=', project.id),
                                  ('construction_level', '=', 'space')]):
            floor = space.construction_floor_task_id
            existing_spaces[(floor._construction_group_names(), floor.name,
                             space.construction_apartment_task_id.name, space.name)] = space
        tree_new = len(spaces_in_tree - set(existing_spaces))
        stats['ARBOL'] = (len(rows), tree_new, len(spaces_in_tree & set(existing_spaces)))
        space_count = defaultdict(int)
        typology_of_path = {path: space.construction_typology_id.code
                            for path, space in existing_spaces.items()}
        typology_of_path.update({row[:4]: row[4] for row in result['tree']})
        for code in typology_of_path.values():
            if code:
                space_count[code] += 1

        # BOM.
        rows = sheets.get('BOM', [])
        Product = self.env['product.product'].with_context(active_test=False)
        codes = {_text(row['product_code']) for row in rows} - {''}
        products = {}
        for product in Product.search([('default_code', 'in', list(codes)),
                                       ('company_id', 'in', [company.id, False])]):
            products.setdefault(product.default_code, product)
        # M123-03: lo que el libro declara como producto nuevo se crea aunque la
        # casilla esté desmarcada (ver ``_construction_declared_codes``).
        declared = self._construction_declared_codes(sheets)
        digits = self.env['decimal.precision'].precision_get('Product Unit')
        seen = defaultdict(int)
        count = 0
        for row in rows:
            typology = typology_ok('BOM', row)
            if not typology:
                continue
            code = _text(row['product_code'])
            qty = _number(row['qty'])
            cost = _number(row.get('cost'))
            stage_text = _text(row.get('stage'))
            stage = selection_value(stage_values, stage_text) if stage_text else False
            if not code:
                invalid('BOM', row, self.env._('Código del producto'), code)
                continue
            if qty is None or qty <= 0:
                invalid('BOM', row, self.env._('Cantidad'), row['qty'])
                continue
            if stage is None:
                invalid('BOM', row, self.env._('Etapa de consumo'), stage_text)
                continue
            product = products.get(code)
            uom = self._uom(row.get('uom')) if _text(row.get('uom')) else self.env['uom.uom']
            if _text(row.get('uom')) and not uom:
                invalid('BOM', row, self.env._('Unidad'), row.get('uom'))
                continue
            if not product:
                if not self.create_missing_products and code not in declared:
                    warn['product_not_found'].append(code)
                    continue
                if not _text(row.get('product_name')):
                    warn['product_without_name'].append(code)
                    continue
                result['products_to_create'].setdefault(code, {
                    'default_code': code, 'name': _text(row['product_name']),
                    'uom_id': (uom or self.env.ref('uom.product_uom_unit')).id,
                    'standard_price': cost or 0.0,
                })
                product_uom = uom or self.env.ref('uom.product_uom_unit')
                product_cost = cost or 0.0
            else:
                product_uom = product.uom_id
                product_cost = product.standard_price
                # M117-02, punto 7: sin etapa, la de la categoría del producto.
                if not stage and product.categ_id:
                    stage = product.categ_id._construction_default_stage().code or False
                if uom and uom != product.uom_id:
                    # Unidades de distinto tipo no se convierten.
                    if uom._has_common_reference(product.uom_id):
                        product_uom = uom
                    else:
                        warn['uom_mismatch'].append('%s (%s ≠ %s)' % (
                            code, uom.name, product.uom_id.name))
            if not (product_cost or cost):
                warn['product_no_cost'].append(code)
            if _decimals(qty) > digits:
                warn['qty_precision'].append('%s · %s %s' % (typology, code, qty))
            # Un producto en dos etapas queda en dos líneas, como lo trae
            # Oficina Técnica (paquete 1.10, M110-02).
            # M118-15, punto 5: repetir un producto en módulos distintos es
            # normal; la clave lleva el módulo.
            key = (typology, _text(row.get('module')), code, stage or False)
            seen[key] += 1
            lines = result['bom'].setdefault(typology, {})
            line_key = (code, stage or False)
            if line_key in lines:
                lines[line_key]['qty'] += qty
            else:
                lines[line_key] = {'qty': qty, 'stage': stage or False, 'uom': product_uom,
                                   'cost': cost if cost is not None else product_cost}
            count += 1
        for (typology, module, code, _stage), times in seen.items():
            if times > 1:
                warn['bom_duplicate'].append(self.env._(
                    '%(typology)s · %(code)s (%(times)s filas)',
                    typology=' · '.join(filter(None, [typology, module])), code=code,
                    times=times))
        unstaged_amount = 0.0
        for typology, lines in result['bom'].items():
            for (code, _stage), line in lines.items():
                if not line['stage']:
                    warn['bom_no_stage'].append('%s · %s' % (typology, code))
                    unstaged_amount += line['qty'] * (line['cost'] or 0.0) * space_count[typology]
        result['unstaged_amount'] = unstaged_amount
        stats['BOM'] = (len(rows), count, 0)
        stats['PRODUCTOS'] = (0, len(result['products_to_create']), 0)

        # Variantes de una unidad o ambiente (M15-04).
        rows = sheets.get('VARIANTES', [])
        count = 0
        known_units = {path[:3] for path in set(existing_spaces) | spaces_in_tree}
        known_spaces = set(existing_spaces) | spaces_in_tree
        product_codes = {_text(row.get(key)) for row in rows
                         for key in ('product_code', 'new_product_code') if _text(row.get(key))}
        found_codes = set(self.env['product.product'].with_context(active_test=False).search(
            [('default_code', 'in', list(product_codes))]).mapped('default_code')) \
            if product_codes else set()
        for row in rows:
            unit = (_group_path(row.get('group')), _text(row['floor']), _text(row['apartment']))
            space = _text(row.get('space'))
            kind = selection_value(OVERRIDE_KIND_VALUES, row.get('kind'))
            product_code = _text(row.get('product_code'))
            new_code = _text(row.get('new_product_code'))
            qty = _number(row.get('qty'))
            if not kind:
                invalid('VARIANTES', row, self.env._('Tipo'), row.get('kind'))
                continue
            if unit not in known_units or (space and unit + (space,) not in known_spaces):
                warn['override_unknown_unit'].append(_fmt_path(unit + (space,)))
                continue
            missing = [code for code in (product_code, new_code if kind == 'color' else '')
                       if code and code not in found_codes]
            if not product_code or (kind == 'color' and not new_code) or missing:
                warn['override_unknown_product'].append(
                    '%s · %s' % (_fmt_path(unit + (space,)), ', '.join(missing) or '—'))
                continue
            if kind == 'qty' and (qty is None or qty < 0):
                invalid('VARIANTES', row, self.env._('Cantidad por ambiente'), row.get('qty'))
                continue
            result['overrides'].append({
                'unit': unit, 'space': space, 'kind': kind, 'product_code': product_code,
                'new_product_code': new_code if kind == 'color' else '',
                'qty': qty or 0.0, 'note': _text(row.get('note'))})
            count += 1
        stats['VARIANTES'] = (len(rows), count, 0)

        # ETO: módulos reales de cada ambiente (del árbol del libro o de la obra).
        rows = sheets.get('ETO', [])
        count = 0
        known_paths = set(existing_spaces) | spaces_in_tree
        for row in rows:
            path = (_group_path(row.get('group')), _text(row['floor']), _text(row['apartment']),
                    _text(row['space']))
            code = _text(row['code'])
            width = _number(row['width'])
            # M117-24: el ETO acepta el catálogo; sin lo equivalente a un tipo
            # anterior, el módulo queda «Otro» para el plan.
            eto_type = self.env['construction.furniture.type']._resolve(row.get('type')) \
                if _text(row.get('type')) else False
            module_type = False if eto_type is False else (
                eto_type.code if eto_type.code in MODULE_TYPE_VALUES else 'other' if eto_type
                else None)
            ml_group = selection_value(ML_GROUP_VALUES, row.get('ml_group')) \
                if _text(row.get('ml_group')) else False
            if path not in known_paths:
                warn['eto_unknown_space'].append(_fmt_path(path))
                continue
            if not code:
                invalid('ETO', row, self.env._('Código del módulo'), code)
                continue
            if width is None or width < 0:
                invalid('ETO', row, self.env._('Ancho (mm)'), row['width'])
                continue
            if module_type is None:
                invalid('ETO', row, self.env._('Tipo'), row.get('type'))
                continue
            if ml_group is None:
                invalid('ETO', row, self.env._('Grupo ML'), row.get('ml_group'))
                continue
            result['eto'][path].append({
                'code': code, 'width_mm': int(round(width)), 'module_type': module_type,
                'ml_group': ml_group, 'eto_label': _text(row.get('eto_label'))})
            count += 1
        stats['ETO'] = (len(rows), count, 0)
        return result

    # ------------------------------------------------------------------
    # Vista previa
    # ------------------------------------------------------------------
    def _warning_messages(self):
        return {
            'bom_no_stage': self.env._(
                'Filas de BOM sin etapa de consumo: se importan, pero impiden aprobar el plan '
                'hasta indicar su etapa'),
            'product_not_found': self.env._(
                'Productos que no existen (filas omitidas; marque «Crear los productos que no '
                'existen» o créelos antes)'),
            'product_without_name': self.env._(
                'Productos que no existen y no tienen nombre en el libro (filas omitidas)'),
            'product_no_cost': self.env._(
                'Productos sin costo (el planificador lo escribe con «Aplicar costo»)'),
            'bom_duplicate': self.env._(
                'Productos repetidos en la misma etapa de la BOM de una tipología (se suman sus '
                'cantidades)'),
            'qty_precision': self.env._(
                'Cantidades con más decimales que la precisión de la unidad (se redondean al '
                'guardar la BOM)'),
            'uom_mismatch': self.env._(
                'Unidades que no corresponden al producto (se usa la del producto)'),
            'unknown_activity': self.env._(
                'Actividades que no existen en el catálogo (filas omitidas)'),
            'activity_not_module': self.env._(
                'Módulos con una actividad de armado que no se mide por módulo (filas omitidas)'),
            'catalog_no_rights': self.env._(
                'La hoja CATALOGO la aplica un administrador del planificador (se omite)'),
            'override_unknown_unit': self.env._(
                'Variantes de una unidad o ambiente que no existe en la obra ni en ÁRBOL (omitidas)'),
            'override_unknown_product': self.env._(
                'Variantes con un producto que no existe o sin el material que reemplaza (omitidas)'),
            'unknown_typology': self.env._(
                'Filas de una tipología que no existe en la obra ni en la hoja TIPOLOGIAS '
                '(omitidas)'),
            'tree_unknown_typology': self.env._(
                'Ambientes con una tipología que no existe (se crean sin tipología)'),
            'eto_unknown_space': self.env._(
                'Ambientes del ETO que no existen en la obra ni en el árbol del libro (filas '
                'omitidas)'),
            'typology_duplicate': self.env._(
                'Códigos de tipología repetidos en TIPOLOGIAS (vale la última fila)'),
            'tree_duplicate': self.env._('Ambientes repetidos en ÁRBOL (filas omitidas)'),
            'unit_floor_mismatch': self.env._(
                'Unidades cuyo número no corresponde a su piso (revise el árbol)'),
            'invalid_value': self.env._('Valores no reconocidos (filas omitidas)'),
            'group_without_levels': self.env._(
                'Ambientes con Agrupador en una obra cuya plantilla de niveles no tiene Torre ni '
                'Etapa (agregue el nivel o deje vacío el Agrupador)'),
        }

    def _construction_declared_codes(self, sheets):
        """Códigos que el libro declara como productos nuevos: se crean sin la
        casilla «Crear los productos que no existen». El libro base no
        declara ninguno; el maestro v18 tiene PRODUCTOS NUEVOS."""
        return set()

    @api.depends('file', 'project_id', 'create_missing_products')
    def _compute_preview(self):
        labels = {
            'CATALOGO': self.env._('Actividades de obra'),
            'TIPOLOGIAS': self.env._('Tipologías'),
            'MUEBLES': self.env._('Muebles de las tipologías'),
            'MODULOS': self.env._('Módulos de la plantilla'),
            'VARIANTES': self.env._('Variantes de unidades'),
            'ACTIVIDADES': self.env._('Actividades por ambiente'),
            'BOM': self.env._('Filas de BOM'),
            'PIEZAS': self.env._('Piezas de los módulos'),
            'PRODUCTOS': self.env._('Productos por crear'),
            'ARBOL': self.env._('Ambientes del árbol'),
            'ETO': self.env._('Módulos del ETO'),
        }
        for wizard in self:
            data = wizard._analyze()
            wizard.error_html = data['errors'] and Markup('<ul class="mb-0">%s</ul>') % Markup(
                '').join(Markup('<li>%s</li>') % error for error in data['errors'])
            if not data['stats']:
                wizard.preview_html = wizard.warning_html = False
                continue
            rows = Markup('').join(
                Markup('<tr><td>%s</td><td class="text-end">%s</td><td class="text-end">%s</td>'
                       '<td class="text-end">%s</td></tr>') % (
                    labels.get(key, key), read or '—', new, updated)
                for key, (read, new, updated) in data['stats'].items()
                if read or new or updated)
            wizard.preview_html = Markup(
                '<table class="table table-sm o_main_table"><thead><tr><th>%s</th>'
                '<th class="text-end">%s</th><th class="text-end">%s</th>'
                '<th class="text-end">%s</th></tr></thead><tbody>%s</tbody></table>') % (
                self.env._('Hoja'), self.env._('Filas'), self.env._('Nuevos o importados'),
                self.env._('Actualizados'), rows)
            # M123-03, punto 3: con la casilla marcada, los nombres que se crean.
            if wizard.create_missing_products and data['products_to_create']:
                names = ['%s · %s' % (vals['default_code'], vals['name'])
                         for vals in data['products_to_create'].values()]
                wizard.preview_html += Markup('<p class="mb-1">%s</p><ul class="mb-0">%s</ul>') % (
                    wizard.env._('Productos que se crearán (%s):', len(names)),
                    Markup('').join(Markup('<li>%s</li>') % name for name in names))
            wizard.warning_html = wizard._warnings_html(data)

    def _warnings_html(self, data):
        items = []
        currency = self._company().currency_id
        for key, message in self._warning_messages().items():
            values = data['warnings'].get(key)
            if not values:
                continue
            names = list(dict.fromkeys(values))
            text = '%s: %s' % (message, ', '.join(names[:8]) + (' …' if len(names) > 8 else ''))
            if key == 'bom_no_stage' and data.get('unstaged_amount'):
                text += self.env._(' (monto en la obra al costo del libro: %(amount)s)',
                                   amount='{:,.2f}'.format(currency.round(data['unstaged_amount'])))
            items.append(text)
        if not items:
            return False
        return Markup('<ul class="mb-0">%s</ul>') % Markup('').join(
            Markup('<li>%s</li>') % escape(item) for item in items)

    # ------------------------------------------------------------------
    # Importación
    # ------------------------------------------------------------------
    def action_import(self):
        self.ensure_one()
        if not self.file:
            raise UserError(self.env._('Suba el libro del maestro.'))
        data = self._analyze()
        if data['errors']:
            raise UserError('\n'.join(data['errors']))
        summary = self._apply(data)
        # sudo: el planificador puede no tener escritura en la obra; la
        # importación queda en su historial con él como autor.
        project_sudo = self.project_id.sudo()
        project_sudo.message_post(author_id=self.env.user.partner_id.id,
                                  body=self._construction_import_message(summary))
        # M118-03, punto 3: el contrato sin plantilla de hitos.
        for warning in summary.get('contract_warnings') or []:
            project_sudo.message_post(author_id=self.env.user.partner_id.id, body=warning)
        return self.project_id.action_view_construction_typologies()

    def _construction_import_message(self, summary):
        """Mensaje de la importación en la obra (el puente de la hoja nombra
        la hoja y su versión, M118-15)."""
        return self.env._(
            'Maestro importado (%(file)s): %(typologies)s tipologías, %(modules)s módulos de '
            'plantilla, %(spaces)s ambientes nuevos y %(eto)s módulos del ETO.',
            file=self.filename or '—', typologies=summary['typologies'],
            modules=summary['modules'], spaces=summary['spaces'], eto=summary['eto'])

    def _module_extra_values(self, row):
        """Columnas del módulo que agrega la v1.8 (las lee el puente)."""
        return {}

    def _apply(self, data):
        project = self.project_id
        company = self._company()
        summary = defaultdict(int)

        # Catálogo de actividades (solo administradores: el análisis ya lo filtró).
        Activity = self.env['construction.labor.activity']
        for vals, record in data['catalog']:
            if record:
                record.write(vals)
            else:
                Activity.create(dict(vals, company_id=company.id))
        activities = {}
        for activity in Activity.with_context(active_test=False).search(
                [('company_id', 'in', [company.id, False])], order='company_id'):
            activities.setdefault(activity.code, activity)

        # Productos: sudo porque el planificador no administra el maestro de
        # productos (como «Crear producto desde el plan», W-11); se crean con
        # la compañía de la obra y quedan registrados en el historial.
        Product_sudo = self.env['product.product'].sudo().with_context(active_test=False)
        products = {}
        if data['products_to_create']:
            created = Product_sudo.create([dict(
                vals, type='consu', is_storable=True, company_id=company.id,
                uom_id=vals['uom_id']) for vals in data['products_to_create'].values()])
            products.update({product.default_code: product for product in created})
        codes = {code for lines in data['bom'].values() for code, _stage in lines}
        for product in Product_sudo.search([('default_code', 'in', list(codes)),
                                            ('company_id', 'in', [company.id, False])]):
            products.setdefault(product.default_code, product)

        # Tipologías.
        Typology = self.env['construction.typology'].with_context(active_test=False)
        typologies = {t.code: t for t in Typology.search([('project_id', '=', project.id)])}
        for code, info in data['typologies'].items():
            vals = dict(info['vals'])
            record = typologies.get(code)
            if record:
                record.write(vals)
            else:
                record = Typology.create(dict(vals, project_id=project.id))
                typologies[code] = record
            summary['typologies'] += 1
            info['record'] = record

        # Tipología base y otros nombres (M15-04).
        Alias = self.env['construction.typology.alias']
        for code, info in data['typologies'].items():
            typology = typologies[code]
            base = typologies.get(info.get('variant_of')) if info.get('variant_of') else False
            if base and typology.variant_of_id != base:
                typology.variant_of_id = base
            current = set(typology.alias_ids.mapped('name'))
            Alias.create([{'typology_id': typology.id, 'name': name, 'source': 'quote'}
                          for name in info.get('aliases', []) if name not in current])

        # Muebles de la tipología: los del libro reemplazan a los de la tipología.
        Furniture = self.env['construction.typology.furniture']
        furniture_by_typology = {}
        for code, items in data['furniture'].items():
            typology = typologies[code]
            current = {f.name: f for f in typology.furniture_line_ids}
            for name, vals in items.items():
                if name in current:
                    record = current.pop(name)
                    record.write(vals)
                else:
                    record = Furniture.create(dict(vals, typology_id=typology.id))
                furniture_by_typology.setdefault(code, {})[name] = record
            if current:
                Furniture.browse([f.id for f in current.values()]).unlink()

        # Plantilla de módulos: la del libro reemplaza a la de la tipología.
        Module = self.env['construction.typology.module']
        for code, modules in data['modules'].items():
            typology = typologies[code]
            current = {m.code: m for m in typology.module_line_ids}
            furniture_names = furniture_by_typology.get(code) or {
                f.name: f for f in typology.furniture_line_ids}
            for module_code, vals in modules.items():
                furniture = furniture_names.get(vals.pop('_furniture', ''))
                activity = activities.get(vals.pop('_activity'))
                vals = dict(vals, assembly_activity_id=activity.id if activity else False,
                            furniture_id=furniture.id if furniture else False)
                if module_code in current:
                    current.pop(module_code).write(vals)
                else:
                    Module.create(dict(vals, typology_id=typology.id))
                summary['modules'] += 1
            if current:
                Module.browse([m.id for m in current.values()]).unlink()

        # ML escritos a mano (tipologías sin anchos en sus módulos).
        for code, info in data['typologies'].items():
            typology = typologies[code]
            if any(typology.module_line_ids.mapped('width_mm')):
                continue
            vals = {key: info[key] for key in ('ml_low', 'ml_high') if info[key] is not None}
            if vals:
                typology.write(vals)

        # Actividades por ambiente.
        TypologyActivity = self.env['construction.typology.activity']
        for code, lines in data['activities'].items():
            typology = typologies[code]
            current = {line.activity_id.code: line for line in typology.activity_line_ids}
            for sequence, (activity_code, qty) in enumerate(lines.items(), start=1):
                vals = {'qty': qty, 'sequence': sequence}
                if activity_code in current:
                    current.pop(activity_code).write(vals)
                else:
                    TypologyActivity.create(dict(vals, typology_id=typology.id,
                                                 activity_id=activities[activity_code].id))
            if current:
                TypologyActivity.browse([line.id for line in current.values()]).unlink()

        # BOM de la tipología: sudo porque el planificador lee las listas de
        # materiales pero no las administra (grupo de usuario de fabricación);
        # la BOM de la tipología es parte del catálogo de la obra que importa.
        for code, lines in data['bom'].items():
            typology = typologies[code]
            info = data['typologies'].get(code, {})
            self._sync_bom(typology, lines, products, info.get('product'), company)

        # Árbol de la obra (con los niveles de la plantilla de la obra).
        Task = self.env['project.task']
        nodes = {}
        for task in Task.search([('project_id', '=', project.id),
                                 ('construction_level', 'in', ('group', 'floor', 'apartment', 'space'))]):
            nodes[(task.construction_level, task.parent_id.id, task.name)] = task

        def node(name, level, parent, depth=0, extra=None):
            key = (level, parent.id if parent else False, name)
            if key not in nodes:
                nodes[key] = Task.create(dict(
                    project._construction_level_vals(level, depth), name=name,
                    project_id=project.id, parent_id=parent.id if parent else False,
                    user_ids=False, **(extra or {})))
                if level == 'space':
                    summary['spaces'] += 1
            elif extra:
                nodes[key].write({k: v for k, v in extra.items() if nodes[key][k] != v})
            return nodes[key]

        def floor_node(groups, floor):
            parent = None
            for depth, group in enumerate(groups):
                parent = node(group, 'group', parent, depth)
            return node(floor, 'floor', parent)

        for groups, floor, apartment, space, typology_code, unit_type in data['tree']:
            unit_extra = {'construction_unit_type': unit_type} if unit_type else None
            space_task = node(space, 'space', node(apartment, 'apartment',
                                                   floor_node(groups, floor), extra=unit_extra))
            typology = typologies.get(typology_code) if typology_code else False
            if typology and space_task.construction_typology_id != typology:
                space_task.construction_typology_id = typology

        # ETO: módulos reales de cada ambiente, por código.
        module_vals = project._construction_level_vals('module')
        for (groups, floor, apartment, space), modules in data['eto'].items():
            parent = False
            for group in groups:
                parent = nodes.get(('group', parent.id if parent else False, group))
                if not parent:
                    break
            if groups and not parent:
                continue
            floor_task = nodes.get(('floor', parent.id if parent else False, floor))
            apartment_task = floor_task and nodes.get(('apartment', floor_task.id, apartment))
            space_task = apartment_task and nodes.get(('space', apartment_task.id, space))
            if not space_task:
                continue
            current = {m.construction_module_code: m for m in Task.search([
                ('construction_space_task_id', '=', space_task.id),
                ('construction_level', '=', 'module')])}
            has_furniture = bool(project._construction_level_lines().get('furniture'))
            templates = {m.code: m for m in space_task.construction_typology_id.module_line_ids}
            for vals in modules:
                template = templates.get(vals['code'])
                task_vals = {
                    'construction_width_mm': vals['width_mm'],
                    'construction_module_type': vals['module_type'] or (
                        template.module_type if template else 'other'),
                    'construction_ml_group': vals['ml_group'] or (
                        template.ml_group if template else 'none'),
                }
                # M118-09: el rótulo del ETO o el de la plantilla.
                label = vals.get('eto_label') or (template.eto_label if template else False)
                if label:
                    task_vals['construction_eto_label'] = label
                task = current.get(vals['code'])
                if task:
                    task.write(task_vals)
                else:
                    Task.with_context(mail_create_nolog=True, tracking_disable=True).create(dict(
                        task_vals, **module_vals, name=vals['code'], project_id=project.id,
                        parent_id=(space_task._construction_furniture_for(
                            task_vals['construction_ml_group'], task_vals['construction_module_type'])
                            if has_furniture else space_task).id,
                        construction_module_code=vals['code'],
                        construction_unit_state='planned', user_ids=False))
                summary['eto'] += 1

        # Variantes de unidades y ambientes (M15-04).
        Override = self.env['construction.unit.override']
        Product = self.env['product.product'].with_context(active_test=False)
        codes = {item[key] for item in data['overrides'] for key in ('product_code', 'new_product_code')
                 if item[key]}
        products_by_code = {}
        for product in Product.search([('default_code', 'in', list(codes))]):
            products_by_code.setdefault(product.default_code, product)
        for item in data['overrides']:
            groups, floor, apartment = item['unit']
            parent = False
            for group in groups:
                parent = nodes.get(('group', parent.id if parent else False, group))
            floor_task = nodes.get(('floor', parent.id if parent else False, floor))
            target = floor_task and nodes.get(('apartment', floor_task.id, apartment))
            if target and item['space']:
                target = nodes.get(('space', target.id, item['space']))
            product = products_by_code.get(item['product_code'])
            if not target or not product:
                continue
            vals = {'task_id': target.id, 'kind': item['kind'], 'product_id': product.id,
                    'new_product_id': products_by_code.get(item['new_product_code'], Product).id
                    or False, 'qty': item['qty'], 'note': item['note'] or False}
            existing = target.construction_override_ids.filtered(
                lambda o: o.kind == item['kind'] and o.product_id == product)
            if existing:
                existing[:1].write(vals)
            else:
                Override.create(vals)
        return summary

    def _sync_bom(self, typology, lines, products, product_name, company):
        """Deja la BOM de la tipología exactamente con ``lines``
        ({(código, etapa): línea}). Es la receta completa, con todas las
        etapas: de ella sale el plan. Con cadena de plantas (paquete 1.10,
        M110-02) queda detrás de las listas de fabricación."""
        typology_sudo = typology.sudo()
        bom_sudo = typology_sudo.bom_id
        if not bom_sudo:
            template_sudo = typology_sudo.product_tmpl_id
            if not template_sudo:
                name = product_name or '%s · %s' % (typology.name, typology.project_id.name)
                Template_sudo = self.env['product.template'].sudo()
                template_sudo = Template_sudo.search([
                    ('name', '=', name), ('company_id', 'in', [company.id, False])], limit=1) \
                    or Template_sudo.create({'name': name, 'type': 'consu', 'is_storable': True,
                                             'company_id': company.id})
            bom_sudo = self.env['mrp.bom'].sudo().create({
                'product_tmpl_id': template_sudo.id, 'product_qty': 1.0,
                'company_id': company.id})
            typology.write({'product_tmpl_id': template_sudo.id, 'bom_id': bom_sudo.id})
        current = {}
        for line in bom_sudo.bom_line_ids:
            current.setdefault((line.product_id.default_code,
                                line.construction_consumption_stage or False), line)
        commands = []
        for (code, stage), line in lines.items():
            product = products.get(code)
            if not product:
                continue
            vals = {'product_qty': line['qty'], 'product_uom_id': line['uom'].id,
                    'construction_consumption_stage': stage or False}
            if (code, stage) in current:
                commands.append((1, current.pop((code, stage)).id, vals))
            else:
                commands.append((0, 0, dict(vals, product_id=product.id)))
        commands += [(2, line.id) for line in current.values()]
        if commands:
            bom_sudo.write({'bom_line_ids': commands})
        if self.env['construction.stage']._production_chain(company):
            # La receta queda detrás de las listas de fabricación (secuencia 1):
            # Odoo elige la lista por secuencia.
            bom_sudo.write({'sequence': 1000, 'code': self.env._('Receta (presupuesto)')})

    # ------------------------------------------------------------------
    # Descargas
    # ------------------------------------------------------------------
    def action_download_template(self):
        """Plantilla vacía con todas las hojas y la hoja LEEME."""
        attachment = self.env['ir.attachment'].create({
            'name': self.env._('Plantilla del maestro de planificación.xlsx'),
            'datas': base64.b64encode(build_workbook()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }

    def action_download_example(self):
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': EXAMPLES_URL % 'maestro_planificacion_ejemplo.xlsx'}

    def action_download_eto_example(self):
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': EXAMPLES_URL % 'eto_ejemplo.xlsx'}
