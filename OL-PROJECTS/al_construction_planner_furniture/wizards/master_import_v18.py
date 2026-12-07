# -*- coding: utf-8 -*-
"""Maestro de planificación de la hoja de trabajo (v1.8, M18-22).

La oficina técnica arma el presupuesto y la carga de la obra en la hoja de
cálculo de Odoo; «Enviar al planificador» la trae con este importador, que
además de las hojas de la 1.5 lee:

* MODULOS con el nombre, el tipo de módulo y el método de unión;
* PIEZAS (despiece de cada módulo) y BOM por módulo y sub etapa: la receta de
  cada módulo, de la que salen sus materiales y sus contratas;
* PRODUCTOS NUEVOS: se crean con su nombre, unidad, categoría y costo, con
  el código de la regla del maestro (familia más correlativo, P-17) en lugar
  del provisional, que se reemplaza en BOM y PIEZAS; se avisan los parecidos;
* TARIFAS de la obra (lista de tarifas de la obra), OBRA (fechas, cliente,
  condiciones), MO PROPIA (roles de cuadrilla con su jornal) y, con Ventas,
  CONTRATOS, HITOS y VENTA.

Un segundo envío no duplica nada: todo se busca por su código o su nombre.
"""
import logging
import re
from collections import defaultdict
from datetime import date, datetime, timedelta

from odoo import Command, models

from odoo.addons.al_construction_planner.models.common import norm

from ..models.construction_furniture_model import (
    JOIN_METHODS, MODULE_CLASSES,
)
from .master_import_wizard import _number, _text

_logger = logging.getLogger(__name__)


# Día cero de los números de serie de fecha de una hoja de cálculo.
SERIAL_EPOCH = date(1899, 12, 30)


def obra_date(value):
    """Fecha de un valor de OBRA (M113-01, caso 3): fecha, número de serie de
    la hoja (días desde el 30-dic-1899), «AAAA-MM-DD» o «DD-MM-AAAA».
    ``None`` si no se puede leer; ``False`` si está vacío."""
    if value in (None, '', False):
        return False
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 1 <= value < 2958466:
            return SERIAL_EPOCH + timedelta(days=int(value))
        return None
    text = str(value).strip()[:10]
    for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%Y/%m/%d'):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    try:
        number = float(text)
    except ValueError:
        return None
    return obra_date(number)


def _choice(selection, text):
    """Clave de una lista por su etiqueta o su clave (o False)."""
    key = norm(text)
    for value, label in selection:
        if key in (norm(value), norm(label)):
            return value
    return False


class ConstructionMasterImportWizard(models.TransientModel):
    _inherit = 'construction.master.import.wizard'

    # ------------------------------------------------------------------
    # Lectura: productos nuevos con su código definitivo
    # ------------------------------------------------------------------
    def _new_product_codes(self, rows):
        """{código provisional: (código definitivo, valores)} de PRODUCTOS
        NUEVOS. Un producto que ya existe con ese nombre en la compañía (un
        envío anterior) conserva su código."""
        company = self._company()
        # sudo: el producto de un envío anterior puede estar archivado o ser de
        # otra regla de acceso; solo se busca por nombre en la compañía de la
        # obra para no duplicarlo, no se muestra ni se modifica.
        products_sudo = self.env['product.product'].sudo().with_context(active_test=False)
        Category = self.env['product.category']
        creator = self.env.get('construction.product.create.wizard')
        reserved = defaultdict(int)
        result = {}
        for row in rows:
            provisional = _text(row.get('code'))
            name = _text(row.get('name'))
            if not provisional or not name:
                continue
            existing = products_sudo.search([('name', '=', name),
                                       ('company_id', 'in', (company.id, False))], limit=1)
            categ = Category.search([('name', '=ilike', _text(row.get('categ')))], limit=1) \
                if _text(row.get('categ')) else Category
            uom = self._uom(row.get('uom')) if _text(row.get('uom')) else self.env['uom.uom']
            values = {'name': name, 'categ_id': categ.id or False,
                      'uom_id': (uom or self.env.ref('uom.product_uom_unit')).id,
                      'standard_price': _number(row.get('cost')) or 0.0}
            if existing:
                result[provisional] = (existing.default_code or provisional, values, existing)
                continue
            code = provisional
            if creator is not None and categ and 'construction_family_code' in categ._fields \
                    and categ.construction_family_code:
                base = creator._next_code(categ)
                if base:
                    prefix = categ.construction_family_code
                    number = int(base[len(prefix):]) + reserved[prefix]
                    reserved[prefix] += 1
                    code = '%s%0*d' % (prefix, len(base) - len(prefix), number)
            result[provisional] = (code, values, products_sudo.browse())
        return result

    def _construction_declared_codes(self, sheets):
        # M123-03: los códigos finales de PRODUCTOS NUEVOS.
        codes = super()._construction_declared_codes(sheets)
        new_rows = sheets.get('PRODUCTOS NUEVOS') or []
        if new_rows:
            codes |= {code for code, _values, _existing in
                      self._new_product_codes(new_rows).values()}
        return codes

    def _read_workbook(self):
        sheets, errors = super()._read_workbook()
        new_rows = sheets.get('PRODUCTOS NUEVOS') or []
        if not new_rows:
            return sheets, errors
        mapping = self._new_product_codes(new_rows)
        for sheet in ('BOM', 'PIEZAS'):
            for row in sheets.get(sheet, []):
                code = _text(row.get('product_code'))
                if code in mapping:
                    final, values, _existing = mapping[code]
                    row['product_code'] = final
                    # El nombre sale de PRODUCTOS NUEVOS, no de la columna
                    # Producto de BOM (que trae el código entre corchetes).
                    row['product_name'] = values['name']
                    if not _number(row.get('cost')):
                        row['cost'] = values['standard_price']
        return sheets, errors

    # ------------------------------------------------------------------
    # Análisis
    # ------------------------------------------------------------------
    def _boards_from_pieces(self, pieces, module_bom, warn):
        company = self._company()
        codes = {piece['_code'] for rows in pieces.values() for piece in rows if piece['_code']}
        products = {product.default_code: product for product in self.env[
            'product.product'].with_context(active_test=False).search([
                ('default_code', 'in', list(codes)),
                ('company_id', 'in', (company.id, False))])}
        for key, rows in pieces.items():
            area = defaultdict(float)
            for piece in rows:
                if piece['_code']:
                    area[piece['_code']] += piece['qty'] * piece['length_mm'] \
                        * piece['width_mm'] / 1000000.0
            written = {line['code'] for line in module_bom.get(key, [])}
            for code, m2 in area.items():
                product = products.get(code)
                if code in written:
                    # La fila escrita manda; se avisa para no contar dos veces.
                    warn['board_written'].append('%s · %s · %s' % (key[0], key[1], code))
                    continue
                if not product or not product.construction_board_m2:
                    warn['board_no_m2'].append(code)
                    continue
                stage = product.categ_id._construction_default_stage().code \
                    if product.categ_id else False
                module_bom[key].append({
                    'code': code, 'qty': round(m2 / product.construction_board_m2, 4),
                    'stage': stage or False, 'from_pieces': True})
        # Punto 3: un tablero escrito en BOM sin piezas de ese tablero.
        for key, lines in module_bom.items():
            piece_codes = {piece['_code'] for piece in pieces.get(key, [])}
            for line in lines:
                product = products.get(line['code'])
                if not line.get('from_pieces') and product and product.construction_board_m2 \
                        and line['code'] not in piece_codes:
                    warn['board_without_pieces'].append('%s · %s · %s' % (
                        key[0], key[1], line['code']))

    def _module_extra_values(self, row):
        values = super()._module_extra_values(row)
        if _text(row.get('name')):
            values['name'] = _text(row['name'])
        # M118-09: vacío, el módulo conserva su rótulo.
        if _text(row.get('eto_label')):
            values['eto_label'] = _text(row['eto_label'])
        module_class = _choice(MODULE_CLASSES, row.get('module_class'))
        if module_class:
            values['module_class'] = module_class
            # Con «Tipo de módulo» escrito no se calcula el tipo especial: se
            # deduce del nombre (paquete 1.16, M113-01), o la actividad de
            # armado del catálogo para especiales no lo encuentra.
            if module_class == 'special':
                kind = self.env['construction.furniture.type']._from_name(
                    _text(row.get('name')) or _text(row.get('code')))
                if kind.module_class == 'special':
                    values['special_kind'] = kind.code
        join_method = _choice(JOIN_METHODS, row.get('join_method'))
        if join_method:
            values['join_method'] = join_method
        return values

    def _analyze(self):
        result = super()._analyze()
        if not self.file or not self.project_id or not result['stats']:
            return result
        sheets, _errors = self._read_workbook()
        warn = result['warnings']
        # M118-09, punto 3: dos módulos de la misma tipología con el mismo
        # rótulo del plano.
        seen = defaultdict(set)
        for row in sheets.get('MODULOS', []):
            label = _text(row.get('eto_label'))
            key = (_text(row.get('typology')), label.upper())
            if label and key in seen:
                warn['eto_label_repeated'].append('%s · %s' % (key[0], label))
            seen[key].add(row.get('_row'))
        typologies = set(result['typologies']) | set(
            self.env['construction.typology'].search(
                [('project_id', '=', self.project_id.id)]).mapped('code'))
        stage_codes = {}
        for stage in self.env['construction.stage'].search([('is_group', '=', False)]):
            for text in [stage.code, stage.name, stage._label()] + [
                    alias.strip() for alias in (stage.alias_names or '').split(',')]:
                if text:
                    stage_codes[norm(text)] = stage.code

        # Módulos de cada tipología: los del libro (MODULOS reemplaza la
        # plantilla) o, si el libro no trae la tipología, los de la obra.
        issues = result['issues']
        records = {t.code: t for t in self.env['construction.typology'].with_context(
            active_test=False).search([('project_id', '=', self.project_id.id)])}
        known_modules = {}
        with_recipe = set()
        for code in typologies:
            if code in result['modules']:
                known_modules[code] = set(result['modules'][code])
            elif code in records:
                known_modules[code] = set(records[code].module_line_ids.mapped('code'))
                if records[code].module_line_ids.material_ids:
                    with_recipe.add(code)
            else:
                known_modules[code] = set()

        def module_unknown(sheet, row, typology, module):
            warn['module_unknown'].append(self.env._(
                '%(sheet)s fila %(row)s: %(typology)s · %(module)s', sheet=sheet,
                row=row['_row'], typology=typology, module=module))
            issues.append((sheet, row['_row'], self.env._('Módulo'), self.env._(
                'El módulo %(module)s no está en MODULOS de la tipología %(typology)s: la fila no '
                'se importa.', module=module, typology=typology), 'error'))

        # Receta por módulo: BOM con módulo y PIEZAS (M113-01: un módulo que
        # no existe ya no se pierde en silencio).
        module_bom = defaultdict(list)
        unknown_count = 0
        bom_without_module = []
        for row in sheets.get('BOM', []):
            module = _text(row.get('module'))
            typology = _text(row.get('typology'))
            if typology not in typologies:
                continue
            if not module:
                bom_without_module.append((typology, row))
                continue
            if module not in known_modules[typology]:
                module_unknown('BOM', row, typology, module)
                unknown_count += 1
                continue
            module_bom[(typology, module)].append({
                'code': _text(row.get('product_code')), 'qty': _number(row.get('qty')) or 0.0,
                'stage': stage_codes.get(norm(row.get('stage'))) or False,
            })
        with_recipe |= {typology for typology, _module in module_bom}
        # Caso 5: en una tipología con receta por módulo, el plan no usa la
        # BOM de la tipología; la fila sin módulo se perdería.
        for typology, row in bom_without_module:
            if typology in with_recipe:
                warn['bom_without_module'].append(self.env._(
                    'BOM fila %(row)s: %(typology)s · %(code)s', row=row['_row'],
                    typology=typology, code=_text(row.get('product_code'))))
                issues.append(('BOM', row['_row'], self.env._('Módulo'), self.env._(
                    'La tipología %s tiene recetas por módulo: una línea sin módulo no llega al '
                    'plan. Indique el módulo.', typology), 'error'))
        # Tableros de las piezas: los del maestro y los de PRODUCTOS NUEVOS.
        new_rows = sheets.get('PRODUCTOS NUEVOS') or []
        result['new_products'] = self._new_product_codes(new_rows) if new_rows else {}
        new_codes = {code for code, _values, _existing in result['new_products'].values()}
        piece_codes = {_text(row.get('product_code')) for row in sheets.get('PIEZAS', [])} - {''}
        company = self._company()
        # M123-03, punto 2: una línea de BOM con un producto que no existe ni
        # está en PRODUCTOS NUEVOS es error, como en PIEZAS.
        bom_codes = {_text(row.get('product_code')) for row in sheets.get('BOM', [])} - {''}
        known_bom = set(self.env['product.product'].with_context(active_test=False).search([
            ('default_code', 'in', list(bom_codes - new_codes)),
            ('company_id', 'in', (company.id, False))]).mapped('default_code'))
        for row in sheets.get('BOM', []):
            code = _text(row.get('product_code'))
            if code and code not in known_bom and code not in new_codes:
                issues.append(('BOM', row['_row'], self.env._('Producto'), self.env._(
                    'El producto %s no existe ni está en PRODUCTOS NUEVOS.', code), 'error'))
        existing_codes = set(self.env['product.product'].with_context(active_test=False).search([
            ('default_code', 'in', list(piece_codes)),
            ('company_id', 'in', (company.id, False))]).mapped('default_code'))
        pieces = defaultdict(list)
        piece_count = 0
        for row in sheets.get('PIEZAS', []):
            typology = _text(row.get('typology'))
            if typology not in typologies:
                warn['unknown_typology'].append('PIEZAS · %s' % (typology or '—'))
                continue
            module = _text(row.get('module'))
            if module not in known_modules[typology]:
                module_unknown('PIEZAS', row, typology, module)
                unknown_count += 1
                continue
            code = _text(row.get('product_code'))
            if code and code not in existing_codes and code not in new_codes:
                warn['piece_product_unknown'].append(self.env._(
                    'PIEZAS fila %(row)s: %(code)s', row=row['_row'], code=code))
                issues.append(('PIEZAS', row['_row'], self.env._('Código del producto'),
                               self.env._('El tablero %s no existe ni está en PRODUCTOS NUEVOS: '
                                          'la pieza quedaría sin tablero.', code), 'error'))
            piece_count += 1
            pieces[(typology, module)].append({
                'qty': _number(row.get('qty')) or 0.0,
                'length_mm': _number(row.get('length')) or 0.0,
                'width_mm': _number(row.get('width')) or 0.0,
                'piece_type': _text(row.get('piece_type')), 'color': _text(row.get('color')),
                'edges': _text(row.get('edges')), '_code': _text(row.get('product_code')),
            })
        # M118-11: el tablero de cada módulo sale de sus piezas (m² de las
        # piezas ÷ m² útiles por unidad del producto, D3); la persona escribe
        # en BOM solo herrajes, accesorios y consumibles.
        self._boards_from_pieces(pieces, module_bom, warn)
        result['module_bom'] = dict(module_bom)
        result['pieces'] = dict(pieces)
        rows = sheets.get('PIEZAS', [])
        if rows:
            result['stats']['PIEZAS'] = (len(rows), piece_count, 0)
        result['unknown_module_rows'] = unknown_count
        # Fechas de OBRA (M113-01, caso 3).
        for row in sheets.get('OBRA', []):
            key = norm(_text(row.get('key')))
            if key in ('inicio', 'fin') and obra_date(row.get('value')) is None:
                warn['obra_date_invalid'].append('%s «%s»' % (_text(row.get('key')),
                                                              _text(row.get('value'))))
                issues.append(('OBRA', row['_row'], self.env._('Valor'), self.env._(
                    'La fecha «%s» no se puede leer: use AAAA-MM-DD.', _text(row.get('value'))),
                    'warning'))
        # Parecidos de los productos nuevos (lógica de P-17).
        creator = self.env.get('construction.product.create.wizard')
        # M118-15, punto 8: el código provisional y el producto con que se
        # asoció, para no leer en los avisos solo el código del otro.
        for provisional, (code, values, existing) in result['new_products'].items():
            if existing and code != provisional:
                warn['new_product_linked'].append('%s → %s (%s)' % (
                    provisional, code, existing.name))
        if creator is not None:
            for _provisional, (code, values, existing) in result['new_products'].items():
                if existing:
                    continue
                try:
                    wizard = creator.new({'name': values['name'],
                                          'company_id': self._company().id})
                    similar = wizard._find_similar()
                except Exception:  # noqa: BLE001 - solo es un aviso
                    _logger.debug('Sin parecidos para %s', values['name'], exc_info=True)
                    similar = []
                if similar:
                    warn['new_product_similar'].append('%s ≈ %s' % (
                        values['name'], ', '.join(p.display_name for p, _s, _l in similar[:3])))
        result['rates'] = sheets.get('TARIFAS', [])
        result['obra'] = {norm(_text(row.get('key'))): row.get('value')
                          for row in sheets.get('OBRA', [])}
        result['roles'] = sheets.get('MO PROPIA', [])
        result['contracts'] = sheets.get('CONTRATOS', [])
        result['milestones'] = sheets.get('HITOS', [])
        result['prices'] = sheets.get('VENTA', [])
        if (result['contracts'] or result['prices']) and 'construction.contract' not in self.env:
            warn['no_sale_bridge'].append('CONTRATOS, HITOS, VENTA')
        elif 'construction.contract' in self.env:
            for row in result['contracts']:
                if _text(row.get('name')) and not self._contract_partner(row):
                    warn['contract_no_partner'].append(_text(row.get('name')))
                # M118-03, punto 3: sin plantilla, sin hitos ni ingreso del
                # contrato (la obra toma el de la orden de venta).
                if _text(row.get('name')) and not _text(row.get('milestone_template')):
                    warn['contract_no_milestones'].append(_text(row.get('name')))
        # Aviso: el presupuesto de la obra aún no está aprobado (propuesta).
        project = self.project_id
        if 'construction_sale_order_id' in project._fields:
            # sudo: la oficina técnica puede no tener acceso a Ventas; solo se
            # lee el estado y el nombre de la venta de la obra para el aviso.
            order_sudo = project.sudo().construction_sale_order_id
            if not order_sudo or order_sudo.state != 'sale':
                warn['budget_not_approved'].append(
                    order_sudo.name if order_sudo else project.display_name)
        return result

    def _warning_messages(self):
        messages = super()._warning_messages()
        messages.update({
            'new_product_similar': self.env._(
                'Productos nuevos parecidos a otros del maestro (revise antes de crearlos)'),
            'no_sale_bridge': self.env._(
                'Hojas de contratos y venta sin el puente de Ventas instalado (se omiten)'),
            'contract_no_partner': self.env._(
                'Contratos sin cliente (ni en la hoja ni en la obra): no se crean'),
            'board_no_m2': self.env._(
                'Tableros de PIEZAS sin «m² útiles por unidad» en el producto: no entran a la BOM'),
            'board_written': self.env._(
                'Tableros escritos en BOM que también salen de PIEZAS: vale el escrito'),
            'board_without_pieces': self.env._('Tableros escritos en BOM sin piezas del módulo'),
            'new_product_linked': self.env._(
                'Productos nuevos que ya existían en el maestro (código provisional → producto)'),
            'eto_label_repeated': self.env._(
                'Rótulos del ETO repetidos en una tipología (MODULOS)'),
            'contract_no_milestones': self.env._(
                'Contrato sin plantilla de hitos: el ingreso contratado se toma de la orden de '
                'venta (elija la plantilla en CONTRATOS)'),
            'budget_not_approved': self.env._(
                'El presupuesto de la obra no está aprobado por el cliente'),
            'module_unknown': self.env._(
                'Filas de BOM o PIEZAS con un módulo que no está en MODULOS de su tipología '
                '(no se importan)'),
            'piece_product_unknown': self.env._(
                'Piezas con un tablero que no existe ni está en PRODUCTOS NUEVOS (quedan sin '
                'tablero)'),
            'bom_without_module': self.env._(
                'Filas de BOM sin módulo en una tipología con recetas por módulo (el plan no las '
                'usa)'),
            'obra_date_invalid': self.env._(
                'Fechas de OBRA que no se pueden leer (no se escriben)'),
        })
        return messages

    # Avisos que ya van fila por fila en ``issues``.
    ISSUE_WARNINGS = ('invalid_value', 'group_without_levels', 'module_unknown',
                      'piece_product_unknown', 'bom_without_module', 'obra_date_invalid')

    def _construction_issues(self, data):
        """Errores y avisos del análisis para la pestaña ERRORES de la hoja
        de trabajo (paquete 1.13, M113-03): ``[(hoja, fila, columna,
        mensaje, tipo)]``. Son errores los del análisis y los casos 1, 2, 4 y
        5 de M113-01; lo demás, avisos."""
        issues = [('', '', '', error, 'error') for error in data['errors']]
        issues += list(data.get('issues', []))
        messages = self._warning_messages()
        for key, values in data['warnings'].items():
            if key in self.ISSUE_WARNINGS or not values:
                continue
            names = list(dict.fromkeys(values))
            issues.append(('', '', '', '%s: %s' % (
                messages.get(key, key), ', '.join(names[:20]) + (' …' if len(names) > 20 else '')),
                'warning'))
        return issues

    # ------------------------------------------------------------------
    # Escritura
    # ------------------------------------------------------------------
    def _apply(self, data):
        summary = super()._apply(data)
        company = self._company()
        # sudo: como el importador base, que crea los productos nuevos con
        # sudo; aquí solo se buscan por código en la compañía de la obra (también
        # archivados) y se les pone la categoría del libro.
        products_sudo = self.env['product.product'].sudo().with_context(active_test=False)
        # Productos nuevos: categoría (el importador base los crea con código,
        # nombre, unidad y costo).
        for _provisional, (code, values, _existing) in data.get('new_products', {}).items():
            product = products_sudo.search([('default_code', '=', code),
                                            ('company_id', 'in', (company.id, False))], limit=1)
            if product and values.get('categ_id') and product.categ_id.id != values['categ_id']:
                product.categ_id = values['categ_id']
        typologies = {t.code: t for t in self.env['construction.typology'].search(
            [('project_id', '=', self.project_id.id)])}
        products = {}

        def product_for(code):
            if code not in products:
                products[code] = products_sudo.search(
                    [('default_code', '=', code), ('company_id', 'in', (company.id, False))],
                    limit=1)
            return products[code]

        # Receta por módulo y despiece: lo del libro reemplaza lo del módulo.
        for (typology_code, module_code), lines in data.get('module_bom', {}).items():
            module = typologies.get(typology_code) and typologies[typology_code] \
                .module_line_ids.filtered(lambda m, c=module_code: m.code == c)[:1]
            if not module:
                continue
            totals = defaultdict(float)
            for line in lines:
                product = product_for(line['code'])
                if product:
                    totals[(product, line['stage'])] += line['qty']
            module.material_ids = [Command.clear()] + [Command.create({
                'product_id': product.id, 'qty': qty, 'stage': stage,
                'source_code': product.default_code})
                for (product, stage), qty in totals.items()]
        for (typology_code, module_code), rows in data.get('pieces', {}).items():
            module = typologies.get(typology_code) and typologies[typology_code] \
                .module_line_ids.filtered(lambda m, c=module_code: m.code == c)[:1]
            if not module:
                continue
            module.piece_ids = [Command.clear()] + [Command.create(dict(
                {k: v for k, v in row.items() if not k.startswith('_')},
                sequence=index, product_id=product_for(row['_code']).id or False))
                for index, row in enumerate(rows, start=1)]
        self._apply_rates(data.get('rates', []))
        self._apply_obra(data.get('obra', {}))
        self._apply_roles(data.get('roles', []))
        if 'construction.contract' in self.env:
            summary['contract_warnings'] = self._apply_contracts(data) or []
        return summary

    def _apply_rates(self, rows):
        if not rows:
            return
        Activity = self.env['construction.labor.activity']
        company = self._company()
        lists = {}
        # sudo (M123-08): quien envía la hoja (planificador o superior, por el
        # acceso al asistente) crea o actualiza la lista de tarifas de ESTA
        # obra; editar las listas desde su menú sigue siendo de administración.
        self.project_id.check_access('read')
        RateList = self.env['construction.rate.list'].sudo()
        for row in rows:
            activity = Activity.search([('code', '=', _text(row.get('activity'))),
                                        ('company_id', 'in', (company.id, False))], limit=1)
            if not activity:
                continue
            family = 'closet_drawer' if 'closet' in norm(row.get('family')) else 'kitchen_bath'
            if family not in lists:
                rate_list = RateList.search([('project_id', '=', self.project_id.id),
                                             ('family', '=', family)], limit=1)
                lists[family] = rate_list or RateList.create({
                    'name': self.env._('Tarifas de %s', self.project_id.name), 'family': family,
                    'project_id': self.project_id.id, 'company_id': company.id})
            rate_list = lists[family]
            line = rate_list.line_ids.filtered(lambda l, a=activity: l.activity_id == a)
            values = {'price': _number(row.get('price')) or 0.0,
                      'retention_pct': _number(row.get('retention')) or 0.0}
            if line:
                line.write(values)
            else:
                rate_list.line_ids = [Command.create(dict(values, activity_id=activity.id))]

    def _apply_obra(self, values):
        if not values:
            return
        project = self.project_id
        vals = {}
        for key, field in (('inicio', 'date_start'), ('fin', 'date')):
            # M113-01, caso 3: la hoja manda las fechas como número de serie.
            value = obra_date(values.get(key))
            if value:
                vals[field] = value
        client = _text(values.get('cliente'))
        if client:
            partner = self.env['res.partner'].search(
                ['|', ('name', '=ilike', client), ('vat', '=', client)], limit=1)
            if partner:
                vals['partner_id'] = partner.id
        if vals:
            project.sudo().write(vals)
        for key, field in (('adelanto %', 'construction_advance_pct'),
                           ('fondo de garantia %', 'construction_guarantee_pct')):
            if key in values and field in project._fields:
                project.sudo()[field] = _number(values[key]) or 0.0

    def _construction_price_sale_line(self, contract, typology):
        """M117-22, punto 4: la línea de la orden de la partida de la tipología.
        Una tipología nueva de un adicional va a la línea de ese adicional. Una
        tipología que ya existía conserva su línea (ver DISENO_v1.17, D2)."""
        order = contract.sale_order_id
        line_model = self.env['sale.order.line']
        if not order or 'construction_partida' not in line_model._fields:
            return {}
        label = dict(typology._fields['family']._description_selection(self.env)).get(
            typology.family, typology.family)
        lines = order.order_line.filtered(lambda line: line.construction_partida == label)
        return {'sale_line_id': lines.sorted('id')[-1:].id} if lines else {}

    def _apply_roles(self, rows):
        if not rows or 'planning.role' not in self.env:
            return
        Role = self.env['planning.role'].sudo()
        for row in rows:
            name = _text(row.get('role'))
            if not name:
                continue
            role = Role.search([('name', '=ilike', name)], limit=1) or Role.create({'name': name})
            vals = {}
            if 'construction_daily_cost' in role._fields and _number(row.get('daily_cost')):
                vals['construction_daily_cost'] = _number(row['daily_cost'])
            category = _text(row.get('category'))
            if category and 'construction_category_id' in role._fields:
                found = self.env['l10n_pe.hr.construction.category'].search(
                    [('name', '=ilike', category)], limit=1)
                if found:
                    vals['construction_category_id'] = found.id
            if vals:
                role.write(vals)

    def _contract_partner(self, row):
        """Cliente del contrato: la columna «Cliente», si no el de la obra o
        el de su venta."""
        name = _text(row.get('partner'))
        if name:
            partner = self.env['res.partner'].search([('name', '=ilike', name)], limit=1)
            if partner:
                return partner
        project = self.project_id
        if project.partner_id:
            return project.partner_id
        if 'construction_sale_order_id' in project._fields:
            # sudo: solo se lee el cliente de la venta de la obra; la oficina
            # técnica puede no tener acceso a Ventas.
            return project.sudo().construction_sale_order_id.partner_id.sudo(False)
        return self.env['res.partner']

    def _apply_contracts(self, data):
        """Contratos, hitos y precios de venta (con el puente de Ventas)."""
        Template = self.env['construction.milestone.template']
        Stage = self.env['construction.stage']
        rows_by_template = defaultdict(list)
        for row in data.get('milestones', []):
            name = _text(row.get('template'))
            if name and _text(row.get('name')):
                rows_by_template[name].append(row)
        templates = {}
        # M123-08: las plantillas de hitos son un catálogo de toda la base.
        # Quien envía sin «administración» crea la que falta (sudo, solo ese
        # registro) y usa la existente tal como está, con aviso.
        is_manager = self.env.user.has_group('al_construction_planner.group_planner_manager')
        template_warnings = []
        for name, rows in rows_by_template.items():
            template = Template.search([('name', '=', name)], limit=1)
            if template and not is_manager:
                template_warnings.append(self.env._(
                    'La plantilla de hitos %s ya existe y no se cambió: sus hitos los edita '
                    'administración.', name))
                templates[name] = template
                continue
            # Todos los hitos en una sola escritura: la plantilla exige que
            # sumen 100 % al guardar. Sin etapa, el hito es manual.
            commands = []
            for row in rows:
                stage = Stage._find_by_text(row.get('stage')) if _text(row.get('stage')) else None
                vals = {'name': _text(row.get('name')), 'pct': _number(row.get('pct')) or 0.0,
                        'trigger': 'stage_done' if stage else 'manual', 'stage': stage or False}
                line = template.line_ids.filtered(lambda l, n=vals['name']: l.name == n)[:1]
                commands.append(Command.update(line.id, vals) if line else Command.create(vals))
            if template:
                template.line_ids = commands
            else:
                template = Template.sudo().create({'name': name, 'line_ids': commands}).sudo(False)
            templates[name] = template
        Contract = self.env['construction.contract']
        contracts = {}
        for row in data.get('contracts', []):
            name = _text(row.get('name'))
            if not name:
                continue
            contract = Contract.search([('project_id', '=', self.project_id.id),
                                        ('name', '=', name)], limit=1)
            vals = {'name': name, 'project_id': self.project_id.id}
            # M118-03, punto 1: el contrato lleva la orden de la obra; uno
            # existente sin orden la recibe en el siguiente envío.
            order = self.project_id.construction_sale_order_id \
                if 'construction_sale_order_id' in self.project_id._fields else False
            if order and not contract.sale_order_id:
                vals['sale_order_id'] = order.id
            # M117-22, punto 5: vacío, un contrato existente conserva su valor.
            for key, field in (('advance', 'advance_pct'), ('guarantee', 'guarantee_pct')):
                number = _number(row.get(key))
                if number is not None:
                    vals[field] = number
                elif not contract:
                    vals[field] = 0.0
            factor = _number(row.get('discount_factor'))
            if factor:
                vals['discount_factor'] = factor
            # M117-25: vacías, el contrato conserva lo suyo.
            form = {'por partida': 'by_partida', 'una linea por valorizacion': 'single'}.get(
                norm(row.get('invoice_form')))
            if form:
                vals['invoice_form'] = form
            if _text(row.get('client_order_ref')):
                vals['client_order_ref'] = _text(row['client_order_ref'])
            partner = self._contract_partner(row)
            if partner:
                vals['partner_id'] = partner.id
            elif not contract:
                continue  # sin cliente: avisado en el análisis
            template = templates.get(_text(row.get('milestone_template')))
            if template:
                vals['milestone_template_id'] = template.id
            if contract:
                contract.write(vals)
            else:
                contract = Contract.create(vals)
            contracts[name] = contract
        typologies = {t.code: t for t in self.env['construction.typology'].search(
            [('project_id', '=', self.project_id.id)])}
        for row in data.get('prices', []):
            contract = contracts.get(_text(row.get('contract'))) or Contract.search(
                [('project_id', '=', self.project_id.id),
                 ('name', '=', _text(row.get('contract')))], limit=1)
            typology = typologies.get(_text(row.get('typology')))
            if not contract or not typology:
                continue
            line = contract.price_line_ids.filtered(lambda l, t=typology: l.typology_id == t)
            vals = {'unit_price': _number(row.get('price')) or 0.0}
            if line:
                # M118-03, punto 1: el precio sin línea de venta la recibe.
                if not line.sale_line_id:
                    vals.update(self._construction_price_sale_line(contract, typology))
                line.write(vals)
            else:
                contract.price_line_ids = [Command.create(dict(
                    vals, typology_id=typology.id,
                    **self._construction_price_sale_line(contract, typology)))]
        # M118-03, puntos 2 y 3: con plantilla, los hitos se generan al enviar
        # (los ya facturados se conservan); sin ella, el ingreso contratado de
        # la obra sale de la orden de venta y el envío lo avisa.
        warnings = template_warnings
        for contract in contracts.values():
            if not contract.price_line_ids:
                continue
            if contract.milestone_template_id or contract.price_line_ids.milestone_template_id:
                contract.action_generate_milestones()
            else:
                warnings.append(self.env._(
                    'Contrato %s sin plantilla de hitos: el ingreso contratado se toma de la orden '
                    'de venta. Elija la plantilla en CONTRATOS y vuelva a enviar.',
                    contract.display_name))
        return warnings
