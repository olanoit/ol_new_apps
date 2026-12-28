# -*- coding: utf-8 -*-
"""Hojas de construcción por partidas desde la plantilla 6 (paquete 14 de
CREVAL): la de presupuesto de venta por niveles, con el APU armado por bloques,
los insumos y las contratas calculados (CR-112), y la de planificación con
CRONOGRAMA (CR-113).

Las pestañas del libro de carga (INSUMOS, APU y APU_DETALLE) siguen existiendo,
ocultas: primero la biblioteca de la compañía, como dato; después, lo que se
arma en ARMAR APU, con una fórmula por columna que se extiende hacia abajo. El
envío las lee como siempre, por las claves de ``_CLAVES``."""
import math
from datetime import date, timedelta

from odoo import api, fields, models

from odoo.addons.al_construction_planner.models.common import budget_code_levels, norm
from odoo.addons.al_construction_planner.models.construction_site_calendar import WORK_WEEKS

from .project_project import (
    BUDGET_HIDDEN_SHEETS, CALC_STYLE, DATE_FORMAT, DAYS_OFF_FIRST, DAYS_OFF_LAST, HEADER_STYLE,
    LISTS, OBRA_LABELS,
    PRODUCT_LIST_ROWS, ROW_KEYS, SHEET_LAYOUT, TITLE_STYLE, YES_NO, _col, sheet_digits,
)
from .sheet_keys import col_letter, keys_sheet, sheet_ref
from .sheet_tab import Tab, in_range

WEEK_STYLE = 6
OWN, LABOR, FULL = LISTS['Modalidad']
CONTRACT_KIND = 'Subcontrato'
# Paquete 30, CR-220: una cifra, un nombre. Lo que cuesta y lo que se vende.
DIRECT_COST = 'Costo directo (a costo)'
MONEY, QTY = '#,##0.00', '#,##0.0000'
YELLOW, GREY = {'fillColor': '#FFF2CC'}, {'fillColor': '#EFEFEF'}
LEVEL1 = {'fillColor': '#1F3864', 'textColor': '#FFFFFF', 'bold': True}
LEVEL2 = {'fillColor': '#C9D7EB', 'bold': True}
LEVEL3 = {'fillColor': '#E6EDF7', 'bold': True}
GOOD = {'textColor': '#1E7B34', 'bold': True}
WARN = {'fillColor': '#FCE5CD', 'textColor': '#8A4B08'}
# Estados de CRONOGRAMA (paquete 24): listo, por completar y fuera de la venta.
DONE = {'fillColor': '#D9EAD3', 'textColor': '#1E7B34'}
MISSING = {'fillColor': '#F8D7DA', 'textColor': '#9C2B2B'}
OUTSIDE = {'fillColor': '#E4DCF7', 'textColor': '#4A3B7C'}
UNCONFIRMED = {'textColor': '#8A8A8A', 'italic': True}
OUT_OF_SALE = 'Fuera de la venta'
# De dónde salen las fechas de una partida (columna «Origen de las fechas»).
FROM_BUDGET, FROM_PLANNER = 'Presupuesto', 'Planificador'
# Paquete 30, CR-222: en la obra con un solo cronograma, la partida que ya está
# en Odoo tiene ahí sus fechas; la hoja las muestra.
FROM_SCHEDULE = 'Cronograma'
# Barras del cronograma por tipo de fila (el texto, del color del fondo).
BARS = {1: '#1F3864', 2: '#7F9DC9', 3: '#4F9D5D', 4: '#C8501E'}
BAR_LABELS = {1: 'Especialidad (nivel 1)', 2: 'Sub-especialidad (nivel 2)',
              3: 'Partida con personal propio', 4: 'Partida en contrata'}

PRESUPUESTO = [
    ('level', 'Nivel', 'calc', 48), ('item', 'Ítem', 'data', 76),
    # Paquete 30, CR-221: lo que falta, junto a la descripción.
    ('name', 'Partida', 'data', 300), ('state', 'Estado', 'calc', 150),
    ('uom', 'Und', 'data', 72),
    ('qty_real', 'Metrado', 'data', 84), ('mode', 'Modalidad', 'data', 200),
    ('apu_pick', 'APU', 'data', 120), ('unit_cost', 'Costo unitario', 'data', 100),
    ('price_unit', 'Precio', 'calc', 90), ('partial', 'Parcial', 'calc', 110),
    ('start', 'Inicio', 'data', 90), ('end', 'Fin', 'data', 90),
    # Grupo plegado «Holguras y margen» y los datos del catálogo.
    ('qty_slack_pct', 'Holgura de metrado (%)', 'data', 110),
    ('qty_slack', 'Holgura de metrado (cantidad)', 'data', 110),
    ('qty_offered', 'Metrado ofertado', 'calc', 110),
    ('cost_slack_pct', 'Holgura de costo (%)', 'data', 110),
    ('cost_slack', 'Holgura de costo (monto)', 'data', 110),
    ('cost_offered', 'Costo unitario ofertado', 'calc', 110),
    ('margin_pct', 'Margen (%)', 'data', 90), ('margin', 'Margen (monto)', 'data', 90),
    ('amount_offered', 'Costo ofertado', 'calc', 110), ('cost_real', 'Costo real', 'calc', 110),
    ('reserve', 'Reserva por holguras', 'calc', 110),
    ('client_description', 'Descripción para el cliente', 'data', 300),
    ('save_alias', 'Guardar como alias', 'data', 90),
    ('specialty_catalog', 'Especialidad (catálogo)', 'data', 160),
    ('subspecialty_catalog', 'Sub-especialidad (catálogo)', 'data', 160),
    ('partida_catalog', 'Partida (catálogo)', 'data', 280),
    # Auxiliares ocultas.
    ('catalog_code', 'Código (catálogo)', 'hidden', 0),
    ('specialty', 'Especialidad', 'hidden', 0),
    ('subspecialty', 'Sub-especialidad', 'hidden', 0),
    ('cost_no_apu', 'Costo sin APU', 'hidden', 0), ('apu', 'Código del APU (calc.)', 'hidden', 0),
    ('subtotal', 'Parcial de venta', 'hidden', 0), ('mode_eff', 'Modalidad (calc.)', 'hidden', 0),
    ('contract_pick', 'Contrata elegida', 'hidden_data', 0),
    ('contract', 'Va por contrata', 'hidden', 0), ('pick', 'Para ARMAR APU', 'hidden', 0),
    ('issue', 'Por corregir', 'hidden', 0), ('unarmed', 'APU por armar', 'hidden', 0),
    # Paquete 30, CR-221: las actividades de Project que son esta partida.
    ('project', 'Actividades de Project', 'hidden_data', 0),
]
GROUP_START, GROUP_END = 'qty_slack_pct', 'partida_catalog'
CATALOG_COLUMNS = ('client_description', 'save_alias', 'specialty_catalog',
                   'subspecialty_catalog', 'partida_catalog')
# Columnas de PRESUPUESTO que el envío no lee.
PRESUPUESTO_UNKEYED = ('level', 'partial', 'state', 'apu_pick', 'mode_eff', 'contract', 'pick',
                       'issue', 'unarmed')
ARMAR = [
    ('title', 'Partida (se elige una vez)', 'data', 240),
    ('pick', 'Recurso (escriba tipo o nombre)', 'data', 340), ('kind', 'Tipo', 'calc', 120),
    ('uom', 'Und', 'calc', 70), ('crew', 'Cuadrilla', 'data', 80),
    ('qty', 'Cantidad', 'data', 90), ('pct', '% MO', 'data', 60), ('price', 'Precio', 'calc', 90),
    ('partial', 'Parcial', 'calc', 90), ('stage', 'Etapa', 'data', 130),
    ('client_supply', 'Suministro del cliente', 'data', 150),
    ('blue', 'Cabecera', 'hidden', 0), ('block', 'Bloque', 'hidden', 0),
    ('caption', 'Título del bloque', 'hidden', 0), ('code', 'Código del APU', 'hidden_data', 0),
    ('apu', 'APU del bloque', 'hidden', 0), ('apu_name', 'Nombre del APU', 'hidden_data', 0),
    ('apu_uom', 'Unidad del APU', 'hidden_data', 0), ('item', 'Ítem', 'hidden', 0),
    ('insumo', 'Código del recurso', 'hidden', 0), ('output', 'Rendimiento', 'hidden', 0),
    ('hours', 'Jornada', 'hidden', 0), ('quantity', 'Cantidad por unidad', 'hidden', 0),
    ('labor', 'Parcial MO', 'hidden', 0), ('labor_total', 'MO del bloque', 'hidden', 0),
    ('amount', 'Parcial del recurso', 'hidden', 0), ('manual', 'Precio manual', 'hidden', 0),
    ('sold', 'Metrado del APU', 'hidden', 0),
    # Lo que pasa a APU y APU_DETALLE: una fórmula por fila, porque «&» y
    # XLOOKUP no se extienden sobre un rango.
    ('full_name', 'APU: descripción', 'hidden', 0), ('full_uom', 'APU: unidad', 'hidden', 0),
    ('mode', 'APU: modalidad', 'hidden', 0), ('choice', 'APU: para elegir', 'hidden', 0),
    ('contract', 'APU: contrata', 'hidden', 0), ('contract_cost', 'APU: costo de la contrata',
                                                 'hidden', 0),
    ('line_apu', 'Detalle: APU', 'hidden', 0), ('key', 'Detalle: APU y tipo', 'hidden', 0),
    ('total', 'Detalle: cantidad en la obra', 'hidden', 0),
    ('cost', 'Detalle: costo en la obra', 'hidden', 0), ('items', 'Usado en', 'hidden', 0),
]
INSUMOS = [
    ('kind', 'Tipo de insumo', 'data', 110), ('name', 'Descripción', 'data', 280),
    ('uom', 'Unidad', 'data', 70), ('price', 'Precio sin IGV', 'calc', 100),
    ('currency', 'Moneda', 'data', 70), ('date', 'Fecha del precio', 'data', 100),
    ('source', 'Fuente del precio', 'data', 150), ('worker_category', 'Categoría de obrero', 'data', 120),
    ('code', 'Código', 'data', 120), ('current', 'Precio vigente', 'data', 100),
    ('quote', 'Precio cotizado', 'data', 100),
]
APU = [
    ('name', 'Descripción', 'data', 280), ('uom', 'Unidad', 'data', 70),
    ('productivity', 'Rendimiento por día', 'data', 110), ('hours', 'Horas por jornada', 'data', 110),
    ('mode', 'Modalidad por defecto', 'data', 200), ('stage', 'Etapa', 'data', 120),
    ('code', 'Código', 'data', 100), ('unit', 'Costo unitario', 'calc', 110),
    ('pick', 'Para elegir', 'calc', 300), ('sold', 'Metrado', 'calc', 100),
    ('items', 'Usado en', 'calc', 160), ('contract', 'Contrata', 'calc', 120),
    ('contract_cost', 'Costo de la contrata', 'calc', 110),
]
APU_DETALLE = [
    ('apu', 'Código del APU', 'data', 110), ('code', 'Código del insumo', 'data', 120),
    ('crew', 'Cuadrilla', 'data', 90), ('pct', '% de la mano de obra', 'data', 110),
    ('qty', 'Cantidad por unidad', 'data', 120), ('price', 'Precio manual', 'data', 100),
    ('stage', 'Etapa', 'data', 120), ('client_supply', 'Suministro del cliente', 'data', 120),
    ('kind', 'Tipo (calc.)', 'calc', 120), ('quantity', 'Cantidad (calc.)', 'calc', 100),
    ('unit', 'Precio (calc.)', 'calc', 100), ('partial', 'Parcial (calc.)', 'calc', 100),
    ('total', 'Cantidad en la obra', 'calc', 120), ('amount', 'Costo en la obra', 'calc', 120),
    ('key', 'APU y tipo', 'calc', 150), ('items', 'Usado en', 'calc', 160),
]
INSUMOS_OBRA = [
    ('kind', 'Tipo', 'calc', 110), ('name', 'Insumo', 'calc', 380), ('uom', 'Und', 'calc', 80),
    ('qty', 'Cantidad total', 'calc', 110), ('current', 'Precio vigente', 'calc', 100),
    ('quote', 'Precio cotizado', 'data', 110), ('cost', 'Costo total', 'calc', 110),
    ('used', 'Usado en', 'calc', 220), ('state', 'Estado', 'calc', 180),
    ('code', 'Código', 'hidden', 0), ('issue', 'Por corregir', 'hidden', 0),
]
CONTRATAS = [
    ('item', 'Ítem', 'calc', 76), ('name', 'Partida', 'calc', 260), ('uom', 'Und', 'calc', 72),
    ('qty', 'Metrado', 'calc', 90), ('mode', 'Modalidad', 'calc', 200),
    ('apu', 'Código del APU', 'calc', 110), ('service', 'Contrata (servicio)', 'data', 340),
    ('code', 'Código de la contrata', 'calc', 150), ('cost', 'Costo unitario', 'calc', 110),
    ('amount', 'Monto por adjudicar', 'calc', 140), ('state', 'Estado', 'calc', 170),
    ('issue', 'Por corregir', 'hidden', 0),
]
# Paquete 22, CR-171: en la planificación, el contratista de CRONOGRAMA.
CONTRATAS_PLAN = CONTRATAS[:5] + [('partner', 'Contratista', 'data', 240)] + CONTRATAS[5:] + [
    ('split', 'Con subpartidas (calc.)', 'hidden', 0)]
CRONOGRAMA = [
    ('item', 'Ítem', 'data', 76), ('level', 'Nivel', 'calc', 46),
    ('name', 'Descripción', 'data', 260), ('state', 'Estado', 'calc', 170),
    ('mode', 'Modalidad final', 'data', 200),
    ('partner', 'Contratista', 'data', 160), ('fixed', 'Inicio fijo', 'data', 90),
    ('days', 'Días', 'data', 50), ('pred', 'Predecesora', 'data', 96),
    ('start', 'Inicio', 'calc', 90), ('end', 'Fin', 'calc', 90),
    # Paquete 24: la casilla de fechas confirmadas (CR-189), el origen a la
    # vista y el costo unitario (CR-186 y CR-188). La hoja con la columna
    # «Confirmada» inserta y elimina filas con schedule_rows.js.
    ('confirmed', 'Confirmada', 'data', 80),
    ('origin', 'Origen', 'calc', 120), ('uom', 'Und', 'calc', 72),
    ('sold_qty', 'Metrado vendido', 'calc', 110), ('site_qty', 'Metrado de obra', 'data', 110),
    ('unit_cost', 'Costo unitario', 'calc', 100),
]
CRONOGRAMA_HIDDEN = [
    ('title', 'Título (calc.)', 'hidden', 0), ('kids', 'Con subpartidas (calc.)', 'hidden', 0),
    ('mother', 'Partida madre (calc.)', 'hidden', 0),
    ('root', 'Partida de arriba (calc.)', 'hidden', 0),
    ('date_source', 'Origen de las fechas', 'hidden_data', 0),
    ('apu', 'Código del APU (calc.)', 'hidden_data', 0), ('qty', 'Metrado (calc.)', 'hidden', 0),
    ('sub_qty', 'Suma de sus subpartidas', 'hidden', 0),
    ('picks', 'Partidas para ARMAR APU', 'hidden', 0),
    ('apu_used', 'APU que usa', 'hidden', 0), ('gaps', 'Materiales sin dato', 'hidden', 0),
    ('frame_start', 'Marco: inicio', 'hidden', 0), ('frame_end', 'Marco: fin', 'hidden', 0),
    ('limit_start', 'Título: inicio', 'hidden', 0), ('limit_end', 'Título: fin', 'hidden', 0),
    ('pred_end', 'Fin de la predecesora', 'hidden', 0), ('own_start', 'Inicio propio', 'hidden', 0),
    ('own_end', 'Fin propio', 'hidden', 0), ('contract', 'Va por contrata', 'hidden', 0),
    ('bar', 'Barra', 'hidden', 0), ('issue', 'Fecha por corregir', 'hidden', 0),
    ('who', 'Modalidad o contratista por definir', 'hidden', 0),
]
CONTROL = [
    ('item', 'Ítem', 'calc', 76), ('name', 'Partida', 'calc', 320),
    ('sold', 'Costo vendido (sin margen)', 'calc', 160), ('planned', 'Costo planificado', 'calc', 140),
    ('diff', 'Diferencia', 'calc', 110), ('pct', '%', 'calc', 70), ('state', 'Estado', 'calc', 220),
    ('odoo', 'Costo en el plan de Odoo', 'data', 160),
    ('odoo_diff', 'Hoja menos plan de Odoo', 'calc', 160),
    ('title', 'Título', 'hidden', 0), ('mother', 'Partida madre', 'hidden', 0),
    ('qty', 'Metrado', 'hidden', 0), ('uom', 'Und', 'hidden', 0),
    ('issue', 'Por revisar', 'hidden', 0),
    # Paquete 24, CR-187: el costo de cada fila y el de las que no se dividen.
    ('kids', 'Tiene subpartidas', 'hidden', 0), ('unit', 'Costo unitario', 'hidden', 0),
    ('sub_qty', 'Suma de sus subpartidas', 'hidden', 0), ('origin', 'Origen', 'hidden', 0),
    ('rounded', 'Metrado por costo unitario', 'hidden', 0), ('share', 'Costo que le toca', 'hidden', 0),
    ('leaf', 'Costo sin subpartidas', 'hidden', 0), ('sold_cost', 'Costo vendido (calc.)', 'hidden', 0),
    # CR-188: los tres totales, dos filas debajo de la última.
    ('pos', 'Fila con ítem', 'hidden', 0), ('total', 'Fila de total', 'hidden', 0),
]
# Listas de LISTAS desde la plantilla 6, después de las equivalencias.
RESOURCE_LIST = [('pick', 'Recurso (tipo · nombre · und · código)'), ('kind', 'Tipo'),
                 ('name', 'Nombre'), ('uom', 'Unidad'), ('code', 'Código'),
                 ('price', 'Precio vigente'), ('currency', 'Moneda'),
                 ('date', 'Fecha del precio'), ('source', 'Fuente del precio')]
PARTIDA_PICK_LIST = [('partida_catalog', 'Partida (nombre · und · código)'),
                     ('specialty_catalog', 'Especialidad del catálogo'),
                     ('subspecialty_catalog', 'Sub-especialidad del catálogo'),
                     ('uom', 'Und del catálogo'), ('client_description', 'Descripción sugerida'),
                     ('state', 'Estado del catálogo'), ('apu_pick', 'APU base'),
                     ('name', 'Partida (escriba el nombre)')]
# Estado de una propuesta en LISTAS y lo que dice la fila ya completa.
PROPOSED = 'Propuesta'
IN_APPROVAL = 'En aprobación'
SERVICE_HEADER = 'Contrata (servicio · código)'
HOLIDAY_HEADER = 'Días no laborables de la obra'
SALE_ORDER = ('INICIO', 'OBRA', 'CRONOGRAMA DE PROJECT', 'PRESUPUESTO', 'ARMAR APU',
              'INSUMOS DEL PROYECTO', 'CONTRATAS', 'PIE DE PRESUPUESTO', 'ERRORES')
PLAN_ORDER = ('INICIO', 'OBRA', 'CRONOGRAMA', 'CONTRATAS', 'ARMAR APU', 'INSUMOS DEL PROYECTO',
              'CONTROL', 'ERRORES', 'PRESUPUESTO', 'PIE DE PRESUPUESTO')
HIDDEN = BUDGET_HIDDEN_SHEETS + ('INSUMOS', 'APU', 'APU_DETALLE')
DOUBLE_CHARGE = 'La partida lleva margen y el pie lleva utilidad: el precio se recarga dos veces. ' \
    'Deje uno de los dos en OBRA.'


def number(text):
    """Valor numérico de una celda que puede estar vacía o ser texto."""
    return 'IFERROR(VALUE(%s&""),0)' % text


def obra(label):
    return 'OBRA!$B$%s' % (OBRA_LABELS.index(label) + 1)


# Código del nivel de arriba: lo que va antes del último punto.
PARENT = ('IFERROR(LEFT([item]&"",FIND("§",SUBSTITUTE([item]&"",".","§",'
          'LEN([item]&"")-LEN(SUBSTITUTE([item]&"",".",""))))-1),"")')
# Nivel: los puntos del ítem; en el estilo compacto («01.0102»), además los
# pares de dígitos de cada tramo de 4 o de 6. TEXTAFTER no sirve: la hoja
# convierte «0201» en 201 y pierde el cero (paquete 22, CR-168).
LEVEL = '=IF([item]="","",LEN([item]&"")-LEN(SUBSTITUTE([item]&"",".",""))+1' + ''.join(
    '+SUMPRODUCT((MID([item]&"",SEQUENCE(20),1)=".")*(LEN(SUBSTITUTE('
    'MID([item]&"",SEQUENCE(20)+1,%s),".",""))=%s))' % (size, size) for size in (4, 6)) + ')'


def text_of(value):
    # Un 0 es un dato (CREVAL 8, CR-72); en Python ``0 == False``.
    return '' if value is None or value is False else str(value).strip()


def join_found(key, empty='""'):
    """Lo que falta en una pestaña: los cinco primeros textos de su columna."""
    return 'IFERROR(TEXTJOIN(", ",TRUE,ARRAY.CONSTRAIN(FILTER([%s],[%s]<>""),5,1)),%s)' % (
        key, key, empty)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # ------------------------------------------------------------------
    # Datos: de Odoo o de una hoja anterior a la plantilla 6
    # ------------------------------------------------------------------
    @api.model
    def _construction_sheet_values(self, values):
        """Las filas de ``_construction_budget_rows`` (o las de una hoja que se
        actualiza) como {clave: valor}, con los APU que usan las partidas
        aparte de los de la biblioteca."""
        rows = {name: [dict(row) if isinstance(row, dict) else dict(zip(ROW_KEYS[name], row))
                       for row in values.get(name) or []]
                for name in ('INSUMOS', 'APU', 'APU_DETALLE')}
        insumos = {}
        for row in rows['INSUMOS']:
            if text_of(row.get('code')):
                insumos.setdefault(text_of(row['code']), row)
        partidas = [dict(row) for row in values.get('PRESUPUESTO') or []]
        details = {}
        for row in rows['APU_DETALLE']:
            details.setdefault(text_of(row.get('apu')), []).append(row)
        modes = {text_of(row.get('code')): text_of(row.get('mode')) for row in rows['APU']}
        users = {}
        for row in partidas:
            code = text_of(row.get('apu')) or text_of(row.get('apu_pick')).split(' · ')[-1]
            row['mode'] = text_of(row.get('mode')) or modes.get(code, '')
            if code and row['mode'] == FULL and not details.get(code):
                # A todo costo no se arma un APU: la fila lleva su costo.
                cost = next((row[key] for key in ('cost_no_apu', 'cost_apu', 'unit_cost')
                             if text_of(row.get(key)) not in ('', '0', '0.0')), '')
                contract = values.get('CONTRACT_COSTS') or {}
                row['cost_no_apu'] = cost or contract.get(text_of(row.get('item')), '')
                row['apu'] = row['apu_pick'] = code = ''
            if code:
                row['apu'] = code
                users.setdefault(code, []).append(row)
        blocks, library = [], []
        for row in rows['APU']:
            code = text_of(row.get('code'))
            if not code:
                continue
            entry = dict(row, code=code, lines=details.get(code, []))
            (blocks if code in users or row.get('block') else library).append(entry)
        order = {text_of(row.get('item')): index for index, row in enumerate(partidas)}
        for entry in blocks:
            first = (users.get(entry['code']) or [{}])[0]
            entry['item'] = text_of(first.get('item'))
            entry['partida'] = text_of(first.get('name'))
            first['own_block'] = bool(entry['item'])
        blocks.sort(key=lambda entry: order.get(entry['item'], len(order)))
        return {'OBRA': values.get('OBRA') or [], 'DAYS_OFF': values.get('DAYS_OFF') or [],
                'insumos': insumos, 'partidas': partidas,
                'blocks': blocks, 'library': library, 'plan': values.get('PLAN') or [],
                'contracts': values.get('CONTRATAS') or {}, 'frames': values.get('FRAMES') or {},
                'schedule': values.get('CRONOGRAMA') or {}, 'project': values.get('PROJECT') or []}

    @api.model
    def _construction_insumo_label(self, code, insumo, pick=''):
        """«Tipo · nombre · und · código», como la lista de ARMAR APU."""
        if not insumo:
            return text_of(pick) or code
        return ' · '.join([text_of(insumo.get('kind')) or 'Material',
                           text_of(insumo.get('name')) or code,
                           text_of(insumo.get('uom')), code])

    @api.model
    def _construction_service_rows(self, company, resources):
        """«Contrata (servicio)»: los servicios de la categoría de las contratas
        o, sin ella, todos los servicios y contratas (paquete 30, CR-219)."""
        products = company._construction_contract_products()
        if products is None:
            return [['%s · %s' % (row[2], row[4])] for row in resources
                    if row[1] in (CONTRACT_KIND, 'Servicio')]
        codes = {}
        for product in products.filtered('default_code'):
            codes.setdefault(product.default_code, product.name)
        for activity in self.env['construction.labor.activity'].search([
                ('product_id', 'in', products.ids),
                ('company_id', 'in', (company.id, False))], order='name, id'):
            codes.setdefault(activity.code, activity.name)
        return [['%s · %s' % (name, code)] for code, name in sorted(
            codes.items(), key=lambda entry: norm(entry[1]))][:PRODUCT_LIST_ROWS - 1]

    @api.model
    def _construction_resource_rows(self, company, insumos):
        """Recursos para elegir en ARMAR APU (orden de ``RESOURCE_LIST``): los
        insumos de la hoja, los productos del maestro con código y las
        actividades de mano de obra y contrata."""
        currency = company.currency_id.name
        result, seen = [], set()
        # Paquete 30, CR-219: con categoría, solo sus servicios son contratas.
        contracts = company._construction_contract_codes()

        def add(kind, name, uom, code, price, money=currency, day='', source='', written=False):
            if code and code not in seen:
                seen.add(code)
                if contracts is not None:
                    if code in contracts:
                        # El tipo que ya tiene en la hoja no cambia.
                        kind = kind if written else CONTRACT_KIND
                    elif kind == CONTRACT_KIND:
                        return
                result.append([' · '.join([kind, name, uom, code]), kind, name, uom, code, price,
                               money, day, source])
        for code, row in insumos.items():
            add(text_of(row.get('kind')) or 'Material', text_of(row.get('name')) or code,
                text_of(row.get('uom')), code, row.get('price') or '',
                text_of(row.get('currency')) or currency, written=True)
        Line = self.env['construction.execution.template.line']
        kinds = {}
        for line in Line.search([('activity_id', '!=', False)], order='id desc'):
            kinds.setdefault(line.activity_id.id, line.resource_type)
        activities = self.env['construction.labor.activity'].search(
            [('company_id', 'in', (company.id, False))], order='name, id')
        for activity in activities:
            contract = kinds.get(activity.id) == 'contract'
            add(CONTRACT_KIND if contract else 'Mano de obra', activity.name or '',
                activity.uom_id.name or '', activity.code, activity.default_price)
        for _pick, name, code, kind, uom, price, money, day, source in \
                self._construction_product_rows(company):
            add(kind, name, uom, code, price, money, day, source)
        return result[:PRODUCT_LIST_ROWS - 1]

    @api.model
    def _construction_site_calendar(self, company, start=None, end=None):
        """(máscara de WORKDAY.INTL, días no laborables): el calendario de la
        obra. La máscara marca con 1 los días de la semana sin horario (de
        lunes a domingo); la lista, los feriados de la compañía: LISTAS los usa
        con fórmulas que leen OBRA (paquete 20, CR-162)."""
        weekdays = company._construction_site_weekdays()
        mask = ''.join('0' if day in weekdays else '1' for day in range(7))
        today = fields.Date.context_today(self)
        first = min(start or today, today) - timedelta(days=60)
        last = max(end or today, today) + timedelta(days=540)
        holidays, day = [], first
        while day <= last:
            if company._construction_is_holiday(day):
                holidays.append(day)
            day += timedelta(days=1)
        return mask, holidays

    # ------------------------------------------------------------------
    # La hoja
    # ------------------------------------------------------------------
    @api.model
    def _construction_budget_sheet_data(self, order, project, role='sale', values=None):
        """Datos de la hoja de presupuesto de venta o de planificación de obra
        con la plantilla vigente.

        :param role: ``sale`` o ``plan``.
        :param values: las filas de una hoja anterior que se actualiza; sin
            ellas, lo que ya hay en Odoo.
        """
        if values is None:
            values = self.with_context(construction_with_library=True)._construction_budget_rows(
                order, project, sold=role == 'sale')
            if role == 'plan' and project:
                values['CRONOGRAMA'] = project._construction_schedule_from_plan(order)
        values = self._construction_sheet_values(values)
        company = (project.company_id if project else False) or \
            (order.company_id if order else False) or self.env.company
        default = max((project.construction_spreadsheet_rows if project else 0) or
                      company._construction_sheet_default_rows(), 10)
        given = {text_of(row[0]): row[1] for row in values['OBRA'] if len(row) > 1}
        start, end = (_sheet_date(given.get(label))
                      for label in ('Inicio de la obra', 'Fin de la obra'))
        values.update(site=project or order or company, company=company)
        lists, lists_sheet = self._construction_lists_sheet(
            company, values, order.partner_id if order else (
                project.partner_id if project else False), start, end)
        block_rows = sum(len(entry['lines']) + 2 for entry in values['blocks'])
        library_rows = len(values['library'])
        library_lines = sum(len(entry['lines']) for entry in values['library'])
        armar_rows = max(default, block_rows + 100)
        tabs = {
            'P': Tab('PRESUPUESTO', 'sheet_presupuesto', PRESUPUESTO, 2,
                     max(default, len(values['partidas']) + 100)),
            'A': Tab('ARMAR APU', 'sheet_armar', ARMAR, 2, armar_rows),
            'N': Tab('INSUMOS', 'sheet_insumos', INSUMOS, 1, len(values['insumos']) + 200),
            # Con sitio para que ARMAR APU crezca.
            'U': Tab('APU', 'sheet_apu', APU, 1, library_rows + armar_rows + 500),
            'D': Tab('APU_DETALLE', 'sheet_apu_detalle', APU_DETALLE, 1,
                     library_lines + armar_rows + 500),
            'I': Tab('INSUMOS DEL PROYECTO', 'sheet_insumos_obra', INSUMOS_OBRA, 2,
                     len(values['insumos']) + 100),
            'C': Tab('CONTRATAS', 'sheet_contratas',
                     CONTRATAS_PLAN if role == 'plan' else CONTRATAS, 1, default),
        }
        if role == 'plan':
            tabs['K'] = self._construction_schedule_tab(
                start, end, default, len(values['partidas']) + len(values['plan']) +
                len(values['schedule']))
        sheets = [
            self._construction_obra_sheet(values['OBRA'], values.get('DAYS_OFF') or (), role),
            self._construction_levels_sheet(tabs, values, lists, role),
            self._construction_armar_sheet(tabs, values, lists, project, company),
            self._construction_insumos_sheet(tabs, values),
            self._construction_apu_sheet(tabs, values),
            self._construction_apu_detail_sheet(tabs, values),
            self._construction_site_insumos_sheet(tabs, company),
            self._construction_contracts_sheet(tabs, values, lists, role),
            lists_sheet,
            self._construction_errors_sheet(),
        ]
        sheets.append(self.with_context(
            construction_presupuesto_letters=tabs['P'].letters,
            construction_presupuesto_first=tabs['P'].first)._construction_budget_footer_sheet(
                tabs['P'].last))
        marks = []
        if role == 'plan':
            self._construction_outside_quantities(tabs, tabs['A'].cells, tabs['U'].cells)
            sheets += [self._construction_schedule_sheet(tabs, values, lists),
                       self._construction_schedule_control_sheet(tabs, company),
                       self._construction_schedule_start_sheet(tabs)]
        else:
            sheets.append(self._construction_sale_start_sheet(tabs))
            # Paquete 20, CR-163: la cotización ya tiene su cronograma.
            if order and order.construction_schedule_data:
                sheet, own = order.with_context(construction_partida_range=lists.get(
                    'partidas'))._construction_schedule_sheet(values['project'], {
                        'letter': tabs['P'].letters['item'], 'rows': {
                            text_of(row.get('item')): at for at, row in enumerate(
                                values['partidas'], start=tabs['P'].first)}})
                sheets.append(sheet)
                marks += own
        references, odoo_lists = self._construction_references_sheet(project, company)
        sheets.append(references)
        sheets.append(keys_sheet({}, header_style=HEADER_STYLE,
                                 marks=self._construction_layout_marks(tabs) + marks))
        return self._construction_finish_sheets(
            sheets, PLAN_ORDER if role == 'plan' else SALE_ORDER,
            # El pie es de la venta: en la planificación solo lo leen las fórmulas.
            HIDDEN + (('PIE DE PRESUPUESTO',) if role == 'plan' else ()), odoo_lists)

    @api.model
    def _construction_layout_marks(self, tabs):
        """Filas de _CLAVES: la columna de cada clave y la fila de los
        encabezados; las columnas que el envío no lee, marcadas con «x:»; la
        fila plantilla de cada pestaña, y la fila de APU y de APU_DETALLE donde
        empieza lo armado en ARMAR APU."""
        marks = []
        for tab in tabs.values():
            ref = sheet_ref(tab.name)
            for key in tab.keys():
                if key.startswith('week'):
                    continue
                unread = tab.name == 'PRESUPUESTO' and key in PRESUPUESTO_UNKEYED
                cell = '%s!%s%s' % (ref, tab.letters[key], tab.header_row)
                marks.append((tab.name, ('x:%s' if unread else '%s') % key, '=COLUMN(%s)' % cell,
                              '=ROW(%s)' % cell))
            marks += [(tab.name, 'template:' + variant, '=ROW(%s!A%s)' % (ref, row))
                      for variant, row in tab.templates().items()]
            if tab.name in ('APU', 'APU_DETALLE'):
                marks.append((tab.name, 'first:block', '=ROW(%s!A%s)' % (tab.name, tab.block_row)))
        return marks

    @api.model
    def _construction_week_count(self, start, end):
        if not start or not end or end < start:
            return 52
        return min(max(math.ceil((end - start).days / 7) + 9, 20), 130)

    @api.model
    def _construction_finish_sheets(self, sheets, order, hidden, odoo_lists):
        """El libro: las pestañas en su orden, las internas ocultas y los
        formatos por su número, como los lee la hoja de cálculo."""
        position = {name: index for index, name in enumerate(order)}
        sheets.sort(key=lambda sheet: position.get(sheet['name'], len(position)))
        formats = {}
        for sheet in sheets:
            if sheet['name'] in hidden:
                sheet['isVisible'] = False
            if sheet.get('formats'):
                sheet['formats'] = {ref: formats.setdefault(text, len(formats) + 1)
                                    for ref, text in sheet['formats'].items()}
        settings = self.env['documents.document']._empty_spreadsheet_data().get('settings', {})
        return {
            'version': self._construction_sheet_version(), 'sheets': sheets,
            'styles': self._construction_sheet_styles(),
            'formats': {str(format_id): text for text, format_id in formats.items()},
            'settings': settings, 'lists': odoo_lists, 'listNextId': len(odoo_lists) + 1,
            'pivots': {}, 'pivotNextId': 1, 'revisionId': 'START_REVISION',
        }

    # ------------------------------------------------------------------
    # LISTAS
    # ------------------------------------------------------------------
    @api.model
    def _construction_lists_sheet(self, company, values, partner, start, end):
        """({nombre: rango}, pestaña LISTAS): valores válidos, equivalencias de
        unidades, recursos, contratas, partidas del catálogo y días no
        laborables."""
        cells = self._construction_list_cells()
        col = len(LISTS) * 2 + 3
        ranges = {}

        def block(name, headers, rows, pick=0):
            nonlocal col
            for offset, header in enumerate(headers):
                cells['%s1' % _col(col + offset)] = header
            for index, row in enumerate(rows, start=2):
                for offset, value in enumerate(row):
                    if value not in (None, '', False):
                        cells['%s%s' % (_col(col + offset), index)] = str(value)
            letter = _col(col + pick)
            ranges[name] = 'LISTAS!$%s$2:$%s$%s' % (letter, letter, PRODUCT_LIST_ROWS)
            col += len(headers) + 1
        resources = self._construction_resource_rows(company, values['insumos'])
        block('resources', [header for _key, header in RESOURCE_LIST], resources)
        block('services', [SERVICE_HEADER],
              self._construction_service_rows(company, resources))
        if self.env['construction.partida']._construction_catalog_active():
            rows = self._construction_partida_rows(company, partner)
            block('partidas', [header for _key, header in PARTIDA_PICK_LIST],
                  self._construction_partida_pick_rows(rows), len(PARTIDA_PICK_LIST) - 1)
            # Paquete 30, CR-226: el nombre y el estado de cada una.
            first = col - len(PARTIDA_PICK_LIST) - 1
            keys = [key for key, _header in PARTIDA_PICK_LIST]
            for name, key in (('partida_names', 'client_description'),
                              ('partida_states', 'state')):
                letter = _col(first + keys.index(key))
                ranges[name] = 'LISTAS!$%s$2:$%s$%s' % (letter, letter, PRODUCT_LIST_ROWS)
        mask, holidays = self._construction_site_calendar(company, start, end)
        week = obra('Días laborables de la obra')
        cells['%s2' % _col(col + 1)] = '=%s"%s"%s&" días"' % (
            ''.join('IF(%s="%s","%s",' % (week, label, ''.join(
                '0' if day in WORK_WEEKS[value] else '1' for day in range(7)))
                for value, label in self._fields['construction_work_week'].selection),
            mask, ')' * len(WORK_WEEKS))
        cells['%s1' % _col(col + 1)] = 'Semana (1: no se trabaja)'
        ranges['mask'] = 'LEFT(LISTAS!$%s$2,7)' % _col(col + 1)
        # Primero los otros días de OBRA; después, los feriados de la compañía,
        # que no cuentan si la obra los trabaja. Un 0 no es ningún día.
        dates = [['=IF(ISNUMBER(OBRA!$A${0}),OBRA!$A${0},0)'.format(row)]
                 for row in range(DAYS_OFF_FIRST, DAYS_OFF_LAST + 1)]
        dates += [['=IF(%s="Se trabaja",0,DATE(%s,%s,%s))' % (
            obra('Feriados'), day.year, day.month, day.day)] for day in holidays]
        block('holidays', [HOLIDAY_HEADER], dates)
        # Cada cálculo de fecha recorre esta lista: solo las filas con sitio.
        ranges['holidays'] = self._construction_holiday_range(_col(col - 2), len(dates))
        return ranges, {
            'id': 'sheet_listas', 'name': 'LISTAS', 'colNumber': col + 3,
            'rowNumber': PRODUCT_LIST_ROWS, 'cells': cells, 'styles': {},
            'formats': {'%s2:%s%s' % (_col(col - 2), _col(col - 2), PRODUCT_LIST_ROWS): DATE_FORMAT}}

    @api.model
    def _construction_holiday_range(self, letter, days):
        return 'LISTAS!$%s$2:$%s$%s' % (letter, letter, max(days, 20) + 20)

    @api.model
    def _construction_partida_pick_rows(self, rows):
        """Las partidas del catálogo con el texto que se elige en «Partida»: el
        nombre (o el alias) y, si se repite, también su unidad y su código."""
        names = {}
        for row in rows:
            names[norm(row[4])] = names.get(norm(row[4]), 0) + 1
        return [list(row) + [row[4] if names[norm(row[4])] == 1 else row[0]] for row in rows]

    # ------------------------------------------------------------------
    # PRESUPUESTO
    # ------------------------------------------------------------------
    @api.model
    def _construction_direct_cost(self, tabs):
        """Lo que cuestan las partidas: la suma de su costo real, redondeado
        como la línea de la cotización (paquete 30, CR-220)."""
        return tabs['P'].formula('=SUM([P.cost_real])', 1, tabs)

    @api.model
    def _construction_done_state(self, lists):
        """Lo que dice «Estado» con la fila completa: «En aprobación» si su
        partida es una propuesta de LISTAS (paquete 30, CR-226)."""
        if 'partida_states' not in lists:
            return '"OK"'
        return 'IF(IFERROR(XLOOKUP([name]&"",%s,%s,""),"")="%s","%s","OK")' % (
            lists['partida_names'], lists['partida_states'], PROPOSED, IN_APPROVAL)

    @api.model
    def _construction_levels_sheet(self, tabs, values, lists, role):
        """PRESUPUESTO por niveles: los títulos con su subtotal y su marco de
        fechas, las partidas del catálogo con su modalidad y, en «Holguras y
        margen», lo que se abre con el signo + de la cabecera."""
        tab, digits = tabs['P'], sheet_digits(self.env, values['company'])
        price_digits, money_digits = digits
        qty_digits = self.env['decimal.precision'].precision_get('Product Unit')
        plan_frames = values['frames']
        for row, partida in enumerate(values['partidas'], start=tab.first):
            for key in ('item', 'name', 'uom', 'qty_real', 'mode', 'qty_slack_pct', 'qty_slack',
                        'cost_slack_pct', 'cost_slack', 'margin_pct', 'margin',
                        'client_description', 'save_alias', 'specialty_catalog',
                        'subspecialty_catalog', 'partida_catalog', 'contract_pick', 'project'):
                tab.put(key, row, text_of(partida.get(key)))
            item = text_of(partida.get('item'))
            tab.put('contract_pick', row, values['contracts'].get(item))
            code = partida.get('apu')
            if code:
                if not partida.get('own_block'):
                    name = next((entry['name'] for entry in values['blocks'] + values['library']
                                 if entry['code'] == code), '')
                    tab.put('apu_pick', row, '%s · %s' % (name, code) if name else code)
            else:
                cost = partida.get('cost_no_apu')
                if text_of(cost) not in ('', '0', '0.0') or (
                        text_of(cost) and text_of(partida.get('qty_real'))):
                    tab.put('unit_cost', row, cost)
            frame = plan_frames.get(item) or (partida.get('start'), partida.get('end'))
            for key, value in zip(('start', 'end'), frame):
                tab.put(key, row, text_of(value))
            level = len(budget_code_levels(item))
            if level > 1:
                tab.formats['C%s' % row] = '"%s"@' % ('   ' * (level - 1))
        formulas = {
            'level': LEVEL,
            'apu_pick': '=IF([item]="","",IFERROR(XLOOKUP([item]&"",[A.item],[A.apu],""),""))',
            'apu': '=IF([apu_pick]="","",TEXTAFTER(" · "&[apu_pick]," · ",-1))',
            'unit_cost': '=IF([apu]="","",IFERROR(XLOOKUP([apu],[U.code],[U.unit]),0))',
            'cost_no_apu': '=IF([apu]="",[unit_cost]&"","")',
            'qty_offered': '=IF([qty_real]="","",[qty_real]*(1+{qty_slack_pct}/100)+{qty_slack})',
            # Paquete 30, CR-220: el costo, el precio y el parcial se redondean
            # donde los redondea la línea de la cotización; «Costo unitario»
            # conserva sus decimales.
            'cost_offered': '=IF([unit_cost]="","",ROUND([unit_cost],%s)*(1+{cost_slack_pct}/100)'
                            '+{cost_slack})' % price_digits,
            'price_unit': '=IF([cost_offered]="","",ROUND([cost_offered]*(1+IF([margin_pct]="",%s,'
                          '{margin_pct})/100)+{margin},%s))' % (
                              number(obra('Margen por defecto %')), price_digits),
            'cost_real': '=IF(OR([qty_real]="",[unit_cost]=""),"",ROUND([qty_real]*ROUND('
                         '[unit_cost],%s),%s))' % digits,
            'amount_offered': '=IF(OR([qty_offered]="",[cost_offered]=""),"",'
                              '[qty_offered]*[cost_offered])',
            'subtotal': '=IF(OR([qty_offered]="",[price_unit]=""),"",ROUND(ROUND([qty_offered],%s)'
                        '*[price_unit],%s))' % (qty_digits, money_digits),
            'reserve': '=IF(OR([amount_offered]="",[cost_real]=""),"",ROUND([amount_offered]-'
                       '[cost_real],2)+0)',
            'mode_eff': '=IF([mode]<>"",[mode]&"",IF([apu]="","",IFERROR(XLOOKUP([apu],[U.code],'
                        '[U.mode])&"","")))',
            # El subtotal del título suma la columna auxiliar: sumar la suya
            # sería una referencia circular.
            'partial': '=IF([state]="Título",IF(COUNTIF([$item],[item]&".*")>0,SUMIF([$item],'
                       '[item]&".*",[$subtotal]),SUMIF([$item],[item]&"??*",[$subtotal])),'
                       '[subtotal])',
            'state': '=IF(AND([item]="",[name]=""),"",IF(AND([qty_real]="",[unit_cost]="",'
                     '[uom]=""),"Título",IF([item]="","Falta el ítem",IF(COUNTIF([$item],[item]&"")>1,'
                     '"Ítem repetido",IF([uom]="","Falta unidad",IF(%s=0,"Falta metrado",'
                     'IF(AND([apu]="",[unit_cost]=""),IF([mode]="%s","Falta costo","Falta APU"),'
                     'IF(AND([apu]<>"",COUNTIF([U.code],[apu])=0),"APU no existe",IF(%s=0,'
                     'IF([apu]="","Falta costo","APU sin costo"),%s)))))))))' % (
                         number('[qty_real]'), FULL, number('[unit_cost]'),
                         self._construction_done_state(lists)),
            'catalog_code': '=IF([partida_catalog]="","",TEXTAFTER(" · "&[partida_catalog]," · ",'
                            '-1))',
            'contract': '=IF(OR([mode_eff]="%s",[mode_eff]="%s"),1,0)' % (LABOR, FULL),
            'pick': '=IF(OR([item]="",[state]="Título"),"",[item]&" · "&[name])',
            'unarmed': '=IF(OR([state]="Falta APU",[state]="APU sin costo"),[item]&" "&[name],"")',
            'issue': '=IF(OR([state]="",[state]="OK",[state]="Título",[unarmed]<>""),"",'
                     '[item]&": "&[state])',
        }
        level1 = 'IFERROR(LEFT([item],FIND(".",[item])-1),[item])'
        segment = 'IFERROR(LEFT(MID([item],LEN({1})+2,99),FIND(".",MID([item],LEN({1})+2,99))-1),' \
            'MID([item],LEN({1})+2,99))'.replace('{1}', level1)
        level2 = '%s&"."&IF(AND(LEN(%s)>2,MOD(LEN(%s),2)=0),LEFT(%s,2),%s)' % (
            level1, segment, segment, segment, segment)
        for key, code in (('specialty', level1), ('subspecialty', level2)):
            guard = ',ISERROR(FIND(".",[item]))' if key == 'subspecialty' else ''
            formulas[key] = '=IF(OR([item]=""%s,%s=[item]&""),"",IFERROR(XLOOKUP(%s,[$item],' \
                '[$name]),""))' % (guard, code, code)
        for key, text in formulas.items():
            for other in ('qty_slack_pct', 'qty_slack', 'cost_slack_pct', 'cost_slack',
                          'margin_pct', 'margin'):
                text = text.replace('{%s}' % other, number('[%s]' % other))
            tab.fill(key, text, tabs)
        tab.cells.update({'A1': DIRECT_COST,
                          '%s1' % tab.letters['partial']: self._construction_direct_cost(tabs)})
        tab.styles.update({'A1': TITLE_STYLE, '%s1' % tab.letters['partial']: CALC_STYLE})
        tab.format('@', 'item')
        tab.format(DATE_FORMAT, 'start', 'end')
        tab.format('0" %"', 'qty_slack_pct', 'cost_slack_pct', 'margin_pct')
        tab.format(MONEY, 'qty_real', 'unit_cost', 'price_unit', 'partial', 'qty_offered',
                   'cost_offered', 'amount_offered', 'cost_real', 'reserve')
        tab.formats['%s1' % tab.letters['partial']] = MONEY
        shown = [key for key, _h, kind, _w in tab.columns[:13]]
        title = '[state]="Título"'
        frame_keys = ('start', 'end')
        conditional = [
            tab.rule('level1', shown, 'AND(%s,[level]=1)' % title, LEVEL1),
            tab.rule('level2', [k for k in shown if k not in frame_keys],
                     'AND(%s,[level]=2)' % title, LEVEL2),
            tab.rule('level3', shown, 'AND(%s,[level]>2)' % title, LEVEL3),
            tab.rule('frame', frame_keys, 'AND(%s,[level]=2)' % title,
                     dict(YELLOW if role == 'sale' else GREY, bold=True)),
            # Las fechas que trajo el cronograma de Project son de consulta.
            tab.rule('project', frame_keys, 'AND([project]<>"",[state]<>"Título")', GREY),
            tab.rule('data', ['name', 'qty_real', 'mode'],
                     'AND([item]<>"",[state]<>"Título")', YELLOW if role == 'sale' else GREY),
            # A todo costo, el costo se escribe; con APU, lo calcula la hoja.
            tab.rule('cost', ['unit_cost'],
                     'AND([item]<>"",[state]<>"Título",[mode]="%s",[apu]="")' % FULL, YELLOW),
            tab.rule('calc', ['uom', 'apu_pick', 'unit_cost', 'price_unit', 'partial'],
                     'AND([item]<>"",[state]<>"Título")', GREY),
            tab.rule('ok', ['state'], '[state]="OK"', GOOD),
            tab.rule('warn', ['state'], 'AND([state]<>"",[state]<>"OK",[state]<>"Título")', WARN),
        ]
        rules = [in_range('PRESUPUESTO_mode', tab.zone('mode'), LISTS['Modalidad'], True),
                 in_range('PRESUPUESTO_apu_pick', tab.zone('apu_pick'), tabs['U'].ref('pick'))]
        extra = {}
        keys = tab.keys()
        if 'partidas' in lists:
            rules += [in_range('PRESUPUESTO_partida', tab.zone('name'), lists['partidas']),
                      in_range('PRESUPUESTO_save_alias', tab.zone('save_alias'), ['Sí'])]
        data = tab.data(
            panes={'xSplit': keys.index('name') + 1, 'ySplit': 2},
            headerGroups={'ROW': [], 'COL': [{'start': keys.index(GROUP_START),
                                              'end': keys.index(GROUP_END), 'isFolded': True}]},
            conditionalFormats=conditional, dataValidationRules=rules, **extra)
        if 'partidas' not in lists:
            # Sin la función «Catálogo de partidas», sus columnas no se ven.
            for key in CATALOG_COLUMNS:
                data['cols'][str(keys.index(key))]['isHidden'] = True
        return data

    # ------------------------------------------------------------------
    # ARMAR APU y las pestañas que lee el envío
    # ------------------------------------------------------------------
    @api.model
    def _construction_armar_sheet(self, tabs, values, lists, project, company):
        """ARMAR APU: la fila azul elige la partida, el rendimiento y la
        jornada y muestra el costo unitario; debajo, sus recursos."""
        tab = tabs['A']
        hours = company.construction_workday_hours or 8.0
        block_sum = lambda kind: 'SUMIFS([$amount],[$block],[block],[$kind],"%s")' % kind  # noqa
        summary = '=TEXTJOIN(" · ",TRUE,%s)' % ','.join(
            'IF({0}>0,"{1} "&TEXT({0},"#,##0.00"),"")'.format(block_sum(kind), label)
            for kind, label in (('Material', 'Materiales'), ('Mano de obra', 'Mano de obra'),
                                ('Equipo', 'Equipo'), (CONTRACT_KIND, 'Contrata')))
        row = tab.first
        blue_rows = []
        for entry in values['blocks']:
            blue_rows.append(row)
            title = ' · '.join(filter(None, [entry['item'], entry['partida']])) or entry['name']
            tab.put('title', row, title)
            tab.put('code', row, entry['code'])
            if text_of(entry.get('name')) != entry['partida']:
                tab.put('apu_name', row, text_of(entry.get('name')))
            if not entry['item']:
                tab.put('apu_uom', row, text_of(entry.get('uom')))
            tab.put('crew', row, text_of(entry.get('productivity')))
            tab.put('qty', row, text_of(entry.get('hours')))
            tab.put('stage', row, text_of(entry.get('stage')))
            row += 1
            for line in entry['lines']:
                code = text_of(line.get('code'))
                tab.put('pick', row, self._construction_insumo_label(
                    code, values['insumos'].get(code), line.get('pick')))
                for key in ('crew', 'qty', 'pct', 'stage', 'client_supply'):
                    tab.put(key, row, text_of(line.get(key)))
                price = text_of(line.get('price'))
                insumo = values['insumos'].get(code) or {}
                if price and price != text_of(insumo.get('price')):
                    tab.put('price', row, price)
                row += 1
            row += 1
        partida = lambda key: 'IFERROR(XLOOKUP([item],[P.item],[P.%s])&"","")' % key  # noqa: E731
        # Las búsquedas sobre toda la pestaña van solo en la cabecera de cada
        # bloque; los recursos leen la fila de arriba. Y ninguna celda de la
        # cabecera lee su columna de recurso, donde va el resumen: sería una
        # referencia circular.
        for key, text in {
            'pick': summary, 'kind': '="Rend. por día"', 'uom': '=""', 'price': '="C. unit."',
            'partial': '=SUMIF([$block],[block],[$amount])', 'blue': '=1',
            'block': '=ROW([title])', 'caption': '=[title]&""',
            'item': '=TRIM(TEXTBEFORE([title]&" · "," · ",1))',
            'apu': '=IF([code]<>"",[code]&"","APU-"&[item])', 'insumo': '=""',
            'output': '=' + number('[crew]'),
            'hours': '=IF([qty]="",$%s$1,%s)' % (tab.letters['hours'], number('[qty]')),
            'quantity': '=0', 'labor': '=0', 'amount': '=0', 'manual': '=""',
            'labor_total': '=SUMIF([$block],[block],[$labor])',
            'sold': '=SUMIFS([P.qty_real],[P.apu],[apu],[P.mode_eff],"<>%s")' % FULL,
            'full_name': '=IF([apu_name]<>"",[apu_name],IF({0}<>"",{0},[title]&""))'.replace(
                '{0}', partida('name')),
            'full_uom': '=IF([apu_uom]<>"",[apu_uom],%s)' % partida('uom'),
            'mode': '=' + partida('mode'),
            'choice': '=IF([apu_name]<>"",[apu_name],TEXTAFTER(" · "&[title]," · ",-1))&" · "&'
                      '[apu]',
            'contract': '=IFERROR(XLOOKUP([apu]&"|%s",[$key],[$insumo])&"","")' % CONTRACT_KIND,
            'contract_cost': '=' + block_sum(CONTRACT_KIND),
            'line_apu': '=""', 'key': '=""', 'total': '=0', 'cost': '=0',
            'items': '=IFERROR(TEXTJOIN(", ",TRUE,FILTER([P.item],([P.apu]=[apu])*'
                     '([P.mode_eff]<>"%s")=1)),"")' % FULL,
        }.items():
            tab.fill(key, text, tabs, blue_rows, 'blue')
        above = lambda key: '=[%s-]' % key  # noqa: E731
        for key, text in {
            'title': '=IF([pick]="","",[caption-]&"")',
            'kind': '=IF([pick]="","",TEXTBEFORE([pick]&" · "," · ",1))',
            'uom': '=IF([pick]="","",IFERROR(TEXTBEFORE(TEXTAFTER([pick]," · ",-2)," · "),""))',
            'price': '=IF([pick]="","",IFERROR(XLOOKUP([insumo],[N.code],[N.price]),0))',
            'partial': '=IF([pick]="","",[amount])', 'blue': '=0', 'block': above('block'),
            'caption': above('caption'), 'item': '=""', 'apu': above('apu'),
            'insumo': '=IF([pick]="","",TEXTAFTER(" · "&[pick]," · ",-1))',
            'output': above('output'), 'hours': above('hours'),
            'quantity': '=IF([pick]="",0,IF(AND([crew]<>"",[output]>0),%s*[hours]/[output],%s))' % (
                number('[crew]'), number('[qty]')),
            'labor': '=IF(OR([kind]="Mano de obra",[kind]="%s"),[quantity]*%s,0)' % (
                CONTRACT_KIND, number('[price]')),
            'labor_total': above('labor_total'),
            'amount': '=IF([pick]="",0,IF(OR([pct]<>"",[kind]="Herramienta %%MO"),%s/100*'
                      '[labor_total],[quantity]*%s))' % (number('[pct]'), number('[price]')),
            'manual': '=IF(OR([pick]="",ISFORMULA([price])),"",[price])',
            'sold': above('sold'), 'full_name': '=""', 'full_uom': '=""', 'mode': '=""',
            'choice': '=""', 'contract': '=""', 'contract_cost': '=0',
            'line_apu': '=IF([insumo]="","",[apu])',
            'key': '=IF([insumo]="","",[apu]&"|"&[kind])',
            'total': '=[quantity]*[sold]', 'cost': '=[amount]*[sold]', 'items': above('items'),
        }.items():
            tab.fill(key, text, tabs)
        pending = join_found('P.unarmed', '"ninguna"')
        # El texto va después de la columna fija: ahí no se corta.
        tab.cells['A1'] = 'APU por armar'
        tab.cells['B1'] = tab.formula('=' + pending, 1, tabs)
        tab.styles['B1'] = TITLE_STYLE
        tab.cells['%s1' % tab.letters['hours']] = text_of(hours)
        tab.styles['A1'] = TITLE_STYLE
        # Los títulos de las auxiliares van en la fila 1: la fila 2 es la de
        # arriba de la primera y sus valores se arrastran.
        for key in ('block', 'caption', 'apu', 'output', 'hours', 'labor_total', 'sold',
                    'items'):
            tab.cells.pop('%s2' % tab.letters[key])
        tab.format(QTY, 'qty')
        tab.format('#,##0.000', 'price')
        tab.format(MONEY, 'partial')
        jornada = '"Jornada "0' if hours == int(hours) else '"Jornada "0.0'
        for blue in blue_rows:
            tab.formats['%s%s' % (tab.letters['qty'], blue)] = jornada
        shown = [key for key, _h, kind, _w in tab.columns if not kind.startswith('hidden')]
        conditional = [
            tab.rule('blue_data', ['crew'], '[blue]=1', dict(YELLOW, bold=True)),
            tab.rule('blue', shown, '[blue]=1', LEVEL1),
            tab.rule('data', ['pick', 'crew', 'qty', 'pct', 'stage', 'client_supply'],
                     '[pick]<>""', YELLOW),
            tab.rule('material', ['kind'], '[kind]="Material"', {'fillColor': '#E3F4EC'}),
            tab.rule('contract', ['kind'], '[kind]="%s"' % CONTRACT_KIND,
                     {'fillColor': '#FBE4DC', 'textColor': '#B23C17'}),
            tab.rule('calc', ['kind', 'uom', 'price', 'partial'], '[pick]<>""', GREY),
            tab.rule('partida', ['title'], '[pick]<>""', {'textColor': '#7A7A7A'}),
        ]
        stages = len(self.env['construction.stage']._offered_stages(project))
        rules = [in_range('ARMAR_title', tab.zone('title'), tabs['K'].ref('picks')
                          if 'K' in tabs else tabs['P'].ref('pick')),
                 in_range('ARMAR_pick', tab.zone('pick'), lists['resources']),
                 in_range('ARMAR_client_supply', tab.zone('client_supply'), YES_NO)]
        if stages:
            rules.append(in_range('ARMAR_stage', tab.zone('stage'),
                                  'REFERENCIAS!$P$3:$P$%s' % (stages + 2)))
        return tab.data(panes={'xSplit': 1, 'ySplit': 2}, conditionalFormats=conditional,
                        dataValidationRules=rules)

    @api.model
    def _construction_insumos_sheet(self, tabs, values):
        """INSUMOS (oculta): los datos de cada recurso, con el precio que usa
        el APU: el cotizado o, si no hay, el vigente."""
        tab = tabs['N']
        for row, (code, insumo) in enumerate(values['insumos'].items(), start=tab.first):
            for key in ('kind', 'name', 'uom', 'currency', 'date', 'source', 'worker_category',
                        'code'):
                tab.put(key, row, text_of(insumo.get(key)))
            tab.put('current', row, text_of(insumo.get('current', insumo.get('price'))))
            tab.put('quote', row, text_of(insumo.get('quote')))
        tab.fill('price', '=IF([code]="","",IF([quote]<>"",[quote],[current]))', tabs)
        tab.format(DATE_FORMAT, 'date')
        tab.format('@', 'code')
        return tab.data(panes={'xSplit': 0, 'ySplit': 1})

    @api.model
    def _construction_apu_sheet(self, tabs, values):
        """APU (oculta): la biblioteca y, debajo, los bloques de ARMAR APU."""
        tab = tabs['U']
        for row, entry in enumerate(values['library'], start=tab.first):
            for key in ('name', 'uom', 'productivity', 'hours', 'mode', 'stage', 'code'):
                tab.put(key, row, text_of(entry.get(key)))
        library = range(tab.first, tab.first + len(values['library']))
        tab.fill('unit', '=SUMIF([D.apu],[code],[D.partial])', tabs, library)
        tab.fill('pick', '=[name]&" · "&[code]', tabs, library)
        tab.fill('sold', '=SUMIFS([P.qty_real],[P.apu],[code],[P.mode_eff],"<>%s")' % FULL, tabs,
                 library)
        tab.fill('items', '=IFERROR(TEXTJOIN(", ",TRUE,FILTER([P.item],([P.apu]=[code])*'
                 '([P.mode_eff]<>"%s")=1)),"")' % FULL, tabs, library)
        # Solo los de la biblioteca con contrata la buscan en su detalle.
        for at, entry in enumerate(values['library'], start=tab.first):
            if any(text_of((values['insumos'].get(text_of(line.get('code'))) or {}).get('kind'))
                   == CONTRACT_KIND for line in entry['lines']):
                tab.fill('contract', '=IFERROR(XLOOKUP([code]&"|%s",[D.key],[D.code])&"","")'
                         % CONTRACT_KIND, tabs, [at], '')
                tab.fill('contract_cost', '=SUMIF([D.key],[code]&"|%s",[D.partial])'
                         % CONTRACT_KIND, tabs, [at], '')
        row = tab.block_row = tab.first + len(values['library'])
        spilled = {
            'name': '=[A.full_name]', 'uom': '=[A.full_uom]',
            'productivity': '=IF([A.blue]*([A.crew]<>"")=1,[A.crew],"")',
            'hours': '=IF([A.blue]*([A.crew]<>"")=1,[A.hours],"")',
            'mode': '=[A.mode]', 'stage': '=IF([A.blue]*([A.stage]<>"")=1,[A.stage],"")',
            'code': '=IF([A.blue]=1,[A.apu],"")', 'unit': '=IF([A.blue]=1,[A.partial],"")',
            'pick': '=[A.choice]', 'items': '=[A.items]', 'contract': '=[A.contract]',
            'contract_cost': '=[A.contract_cost]',
        }
        for key, text in spilled.items():
            tab.cells['%s%s' % (tab.letters[key], row)] = tab.formula(text, row, tabs)
        tab.format('@', 'code')
        return tab.data(panes={'xSplit': 1, 'ySplit': 1})

    @api.model
    def _construction_apu_detail_sheet(self, tabs, values):
        """APU_DETALLE (oculta): los recursos de la biblioteca y, debajo, los de
        ARMAR APU, con la cantidad y el costo que suman en la obra."""
        tab, row = tabs['D'], tabs['D'].first
        for entry in values['library']:
            for line in entry['lines']:
                code = text_of(line.get('code'))
                tab.put('apu', row, entry['code'])
                tab.put('code', row, code)
                for key in ('crew', 'pct', 'qty', 'price', 'stage', 'client_supply'):
                    tab.put(key, row, text_of(line.get(key)))
                insumo = values['insumos'].get(code) or {}
                tab.put('kind', row, text_of(insumo.get('kind')) or 'Material')
                productivity = float(text_of(entry.get('productivity')) or 0)
                if text_of(line.get('crew')) and productivity:
                    tab.put('quantity', row, float(line['crew']) * float(
                        entry.get('hours') or 8) / productivity)
                else:
                    tab.put('quantity', row, text_of(line.get('qty')) or '0')
                row += 1
        library = range(tab.first, row)
        tab.fill('unit', '=IF([price]<>"",[price],IFERROR(XLOOKUP([code],[N.code],[N.price]),0))',
                 tabs, library)
        at = tab.first
        for entry in values['library']:
            plain = '=%s*%s' % (number('[quantity]'), number('[unit]'))
            rows = range(at, at + len(entry['lines']))
            base = ','.join(
                'N(%s{r})*N(%s{r})'.replace('{r}', str(index)) % (
                    tab.letters['quantity'], tab.letters['unit'])
                for index, line in zip(rows, entry['lines'])
                if text_of((values['insumos'].get(text_of(line.get('code'))) or {}).get('kind'))
                in ('Mano de obra', CONTRACT_KIND)) or '0'
            for index, line in zip(rows, entry['lines']):
                tab.fill('partial', '=%s/100*SUM(%s)' % (number('[pct]'), base)
                         if text_of(line.get('pct')) else plain, tabs, [index], '')
            at += len(entry['lines'])
        tab.fill('total', '=%s*IFERROR(XLOOKUP([apu],[U.code],[U.sold]),0)' % number('[quantity]'),
                 tabs, library)
        tab.fill('amount', '=%s*IFERROR(XLOOKUP([apu],[U.code],[U.sold]),0)' % number('[partial]'),
                 tabs, library)
        tab.fill('key', '=[apu]&"|"&[kind]', tabs, library)
        tab.fill('items', '=IFERROR(XLOOKUP([apu],[U.code],[U.items])&"","")', tabs, library)
        tab.block_row = row
        given = lambda key: '=IF(([A.insumo]<>"")*([A.%s]<>"")=1,[A.%s],"")' % (  # noqa: E731
            key, key)
        spilled = {
            'apu': '=[A.line_apu]', 'code': '=[A.insumo]', 'crew': given('crew'),
            'pct': given('pct'), 'qty': given('qty'), 'price': given('manual'),
            'stage': given('stage'), 'client_supply': given('client_supply'),
            'kind': '=IF([A.insumo]="","",[A.kind])', 'quantity': '=[A.quantity]',
            'unit': '=IF([A.insumo]="","",[A.price])', 'partial': '=[A.amount]',
            'total': '=[A.total]', 'amount': '=[A.cost]', 'key': '=[A.key]',
            'items': '=[A.items]',
        }
        for key, text in spilled.items():
            tab.cells['%s%s' % (tab.letters[key], row)] = tab.formula(text, row, tabs)
        tab.format('@', 'apu', 'code')
        return tab.data(panes={'xSplit': 2, 'ySplit': 1})

    @api.model
    def _construction_site_insumos_sheet(self, tabs, company):
        """INSUMOS DEL PROYECTO: lo que suman los APU por el metrado de las
        partidas. Una contrata a todo costo no aporta, y lo contratado se ve en
        CONTRATAS."""
        tab = tabs['I']
        days = company.construction_budget_price_days or 90
        row = tab.first
        tab.cells['%s%s' % (tab.letters['code'], row)] = tab.formula(
            '=IFERROR(UNIQUE(FILTER([D.code],([D.code]<>"")*([D.kind]<>"%s")*([D.total]>0))),"")'
            % CONTRACT_KIND, row, tabs)
        insumo = lambda key: 'XLOOKUP([code],[N.code],[N.%s])' % key  # noqa: E731
        for key, text in {
            'kind': '=IF([code]="","",IFERROR(%s&"",""))' % insumo('kind'),
            'name': '=IF([code]="","","["&[code]&"] "&IFERROR(%s&"",""))' % insumo('name'),
            'uom': '=IF([code]="","",IFERROR(%s&"",""))' % insumo('uom'),
            'qty': '=IF([code]="","",SUMIF([D.code],[code],[D.total]))',
            'current': '=IF([code]="","",IFERROR(%s+0,0))' % insumo('current'),
            'quote': '=IF([code]="","",IFERROR(IF(%s="","",%s),""))' % (
                insumo('quote'), insumo('quote')),
            'cost': '=IF([code]="","",SUMIF([D.code],[code],[D.amount]))',
            'used': '=IF([code]="","",IFERROR(TEXTJOIN(", ",TRUE,UNIQUE(FILTER([D.items],'
                    '([D.code]=[code])*([D.items]<>"")=1))),""))',
            'state': '=IF([code]="","",IF([kind]="Herramienta %%MO","OK",IF(IF([quote]="",[current],'
                     '%s)=0,"Sin precio",IF(AND([quote]="",%s>0,TODAY()-%s>%s),'
                     '"Precio de más de %s días","OK"))))' % (
                         number('[quote]'), 'IFERROR(%s+0,0)' % insumo('date'),
                         'IFERROR(%s+0,0)' % insumo('date'), days, days),
            'issue': '=IF([state]="Sin precio",[name]&": sin precio","")',
        }.items():
            tab.fill(key, text, tabs)
        cost = tab.letters['cost']
        others = ','.join(
            'IF(SUMIF({k},"{name}",{c})>0,"{name} "&TEXT(SUMIF({k},"{name}",{c}),"#,##0.00"),"")'
            .format(k=tab.rng('kind'), c=tab.rng('cost'), name=name)
            for name in ('Mano de obra', 'Equipo', 'Herramienta %MO', 'Servicio'))
        tab.cells.update({
            'A1': 'Materiales', '%s1' % cost: '=SUMIF(%s,"Material",%s)' % (
                tab.rng('kind'), tab.rng('cost')),
            '%s1' % tab.letters['used']: '=TEXTJOIN(" · ",TRUE,%s)' % others})
        tab.styles.update({'A1': TITLE_STYLE, '%s1' % cost: HEADER_STYLE})
        tab.format(MONEY, 'qty', 'cost')
        tab.format('#,##0.000', 'current', 'quote')
        tab.formats['%s1' % cost] = MONEY
        shown = [key for key, _h, kind, _w in tab.columns if kind != 'hidden']
        return tab.data(panes={'xSplit': 2, 'ySplit': 2}, conditionalFormats=[
            tab.rule('quote', ['quote'], '[code]<>""', YELLOW),
            tab.rule('calc', [key for key in shown if key not in ('quote', 'state')],
                     '[code]<>""', GREY),
            tab.rule('ok', ['state'], '[state]="OK"', GOOD),
            tab.rule('warn', ['state'], 'AND([state]<>"",[state]<>"OK")', WARN)])

    @api.model
    def _construction_contracts_sheet(self, tabs, values, lists, role):
        """CONTRATAS: las partidas por contrata con su servicio y lo que hay
        por adjudicar. En la planificación manda la modalidad del CRONOGRAMA."""
        tab = tabs['C']
        source = 'K' if role == 'plan' else 'P'
        tab.cells['A2'] = tab.formula('=IFERROR(FILTER([%s.item],[%s.contract]=1),"")' % (
            source, source), 2, tabs)
        sold = lambda key: 'XLOOKUP([item]&"",[P.item],[P.%s])' % key  # noqa: E731
        site = lambda key: 'XLOOKUP([item]&"",[K.item],[K.%s])' % key  # noqa: E731
        qty = 'IFERROR(IF(%s="",%s,%s),0)' % (site('site_qty'), sold('qty_real'),
                                              site('site_qty')) if role == 'plan' else \
            'IFERROR(%s+0,0)' % sold('qty_real')
        recipe = lambda key: 'XLOOKUP([apu],[U.code],[U.%s])' % key  # noqa: E731
        for key, text in {
            'name': '=IF([item]="","",IFERROR(%s&"",""))' % sold('name'),
            'uom': '=IF([item]="","",IFERROR(%s&"",""))' % sold('uom'),
            'qty': '=IF([item]="","",%s)' % qty,
            'mode': '=IF([item]="","",IFERROR(%s&"",""))' % (
                site('mode') if role == 'plan' else sold('mode_eff')),
            'apu': '=IF([item]="","",IFERROR(%s&"",""))' % sold('apu'),
            'service': '=IF([item]="","",IF(IFERROR(%s&"","")<>"",%s&"",IF([apu]="","",IFERROR('
                       'XLOOKUP({0},[N.code],[N.name])&" · "&{0},""))))'.replace(
                           '{0}', recipe('contract')) % (
                               sold('contract_pick'), sold('contract_pick')),
            'code': '=IF([service]="","",TEXTAFTER(" · "&[service]," · ",-1))',
            # A todo costo, el de la partida; solo mano de obra, la contrata
            # que lleva su APU.
            'cost': '=IF([item]="","",IF([mode]="%s",IFERROR(%s+0,0),IF([apu]="",0,IFERROR(%s+0,0))))' % (
                FULL, sold('unit_cost'), recipe('contract_cost')),
            'amount': '=IF([item]="","",ROUND([qty]*[cost],2))',
            'state': '=IF([item]="","",IF([code]="","Falta contrata",IF([cost]=0,'
                     '"Falta costo de la contrata","OK")))',
            'issue': '=IF(OR([state]="",[state]="OK"),"",[item]&": "&[state])',
        }.items():
            tab.fill(key, text, tabs)
        if role == 'plan':
            under = '(LEFT([K.item],LEN([item])+1)=[item]&".")*([K.kids]=0)*([K.partner]<>"")=1'
            tab.fill('split', '=IF([item]="",0,IFERROR(%s+0,0))' % site('kids'), tabs)
            # Con tramos, el contratista común o «Varios».
            tab.fill('partner', '=IF([item]="","",IF([split]=0,IFERROR(%s&"",""),IFERROR(IF(ROWS('
                                'UNIQUE(FILTER([K.partner],{u})))>1,"Varios",INDEX(FILTER('
                                '[K.partner],{u}),1)&""),"")))'.replace('{u}', under) % site(
                                    'partner'), tabs)
        total = [col_letter(len(tab.columns) + index) for index in (0, 1)]
        tab.cells.update({total[0] + '1': 'Total por adjudicar',
                          total[1] + '1': '=SUM(%s)' % tab.rng('amount')})
        tab.styles.update({letter + '1': HEADER_STYLE for letter in total})
        tab.format('@', 'item')
        tab.format(MONEY, 'qty', 'cost', 'amount')
        tab.formats[total[1] + '1'] = MONEY
        data = tab.data(
            panes={'xSplit': 2, 'ySplit': 1},
            conditionalFormats=[
                tab.rule('data', ['service'], '[item]<>""', YELLOW),
                *([tab.rule('partner', ['partner'], 'AND([item]<>"",[split]=0)', YELLOW),
                   tab.rule('split', ['partner'], '[split]=1', GREY)] if role == 'plan' else []),
                tab.rule('ok', ['state'], '[state]="OK"', GOOD),
                tab.rule('warn', ['state'], 'AND([state]<>"",[state]<>"OK")', WARN)],
            dataValidationRules=[in_range('CONTRATAS_service', tab.zone('service'),
                                          lists['services'])] + ([in_range(
                                              'CONTRATAS_partner', tab.zone('partner'),
                                              self._construction_partner_range())]
                                              if role == 'plan' else []))
        data['cols'].update({str(len(tab.columns)): {'size': 150},
                             str(len(tab.columns) + 1): {'size': 110}})
        data['colNumber'] = len(tab.columns) + 4
        if not any(text_of(row.get('apu') or row.get('apu_pick')) for row in values['partidas']):
            data['cols'][str(tab.keys().index('apu'))]['isHidden'] = True
        return data

    # ------------------------------------------------------------------
    # INICIO
    # ------------------------------------------------------------------
    @api.model
    def _construction_route_sheet(self, title, steps, indicators, warning='', **extra):
        """INICIO: cabecera, aviso, ruta con su estado y enlaces, e
        indicadores. Cada paso es ``(nombre, qué se hace, pestaña, su id,
        estado, qué falta)``; el estado y lo que falta son fórmulas, y
        ``{before}`` vale verdadero si los pasos anteriores están listos."""
        first, last = 9, 8 + len(steps)
        cells = {
            'A1': title, 'A3': 'Obra', 'B3': '=%s&""' % obra('Obra'),
            'A4': 'Cliente', 'B4': '=%s&""' % obra('Cliente'),
            'A5': 'Última validación', 'B5': '=IF(ERRORES!$A$1="","Sin validar",ERRORES!$A$1)',
            'A7': 'Ruta', 'A8': 'Paso', 'B8': 'Qué se hace', 'C8': 'Ir', 'D8': 'Estado',
            'E8': 'Qué falta',
        }
        if warning:
            cells['A6'] = warning
        for index, (name, what, sheet, sheet_id, state, missing) in enumerate(steps):
            row = first + index
            # Un paso opcional no detiene a los siguientes.
            before = 'COUNTIF($D${0}:$D${1},"Falta")+COUNTIF($D${0}:$D${1},"Pendiente")=0'.format(
                first, row - 1) if index else 'TRUE'
            cells.update({
                'A%s' % row: '%s · %s' % (index + 1, name), 'B%s' % row: what,
                'C%s' % row: '[%s](o-spreadsheet://%s)' % (sheet, sheet_id),
                'D%s' % row: '=IFERROR(%s,"Falta")' % state.replace('{before}', before),
                'E%s' % row: '=IF(D{r}="Listo","",IF({b},"◀ Siguiente","")&IF(IFERROR({m},"")="",'
                             '"",IF({b}," · ","")&IFERROR({m},"")))'.format(
                                 r=row, b=before, m=missing),
            })
            if name.endswith('· Opcional'):
                cells['E%s' % row] = '=%s' % missing
        row = last + 2
        cells['A%s' % row] = 'Indicadores'
        styles = {ref: HEADER_STYLE for ref in ('A3', 'A4', 'A5', 'A8', 'B8', 'C8', 'D8', 'E8')}
        styles.update({'A1': TITLE_STYLE, 'A7': TITLE_STYLE, 'A%s' % row: TITLE_STYLE})
        formats = {}
        for label, formula, style in indicators:
            row += 1
            cells['A%s' % row], cells['B%s' % row] = label, formula
            styles['A%s' % row] = HEADER_STYLE
            if style:
                formats['B%s' % row] = style
        zone = 'D%s:D%s' % (first, last)
        colors = (('Listo', {'fillColor': '#D9EAD3'}), ('Falta', {'fillColor': '#FCE5CD'}),
                  ('Pendiente', {'fillColor': '#EFEFEF'}),
                  ('Por revisar', {'fillColor': '#FCE5CD'}), ('Por pasar', {'fillColor': '#FCE5CD'}))
        return dict({
            'id': 'sheet_inicio', 'name': 'INICIO', 'colNumber': 8, 'rowNumber': 40,
            'cells': cells, 'styles': styles, 'formats': formats,
            'cols': {'0': {'size': 220}, '1': {'size': 330}, '2': {'size': 190},
                     '3': {'size': 90}, '4': {'size': 460}},
            'conditionalFormats': [
                {'id': 'inicio_%s' % text.lower().replace(' ', '_'), 'ranges': [zone], 'stopIfTrue': False,
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': ['=$D%s="%s"' % (first, text)], 'style': style}}
                for text, style in colors] + [
                {'id': 'inicio_warning', 'ranges': ['A6:E6'], 'stopIfTrue': False,
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': ['=$A$6<>""'], 'style': dict(WARN, bold=True)}}],
        }, **extra)

    @api.model
    def _construction_route_parts(self, tabs):
        """Fórmulas que comparten los dos INICIO."""
        any_tab = tabs['P']
        compiled = lambda text: any_tab.formula(text, 1, tabs)  # noqa: E731
        partidas = compiled('COUNTIF([P.pick],"?*")')
        validated = 'AND(LEFT(ERRORES!$A$1,7)="Validad",ISNUMBER(SEARCH("· 0 errores",' \
            'ERRORES!$A$1)))'
        return compiled, partidas, validated

    @api.model
    def _construction_project_counters(self):
        from .project_schedule_sheet import COLUMNS
        keys = [column[0] for column in COLUMNS]
        return [col_letter(keys.index(key)) for key in ('proposed', 'key', 'passed')]

    @api.model
    def _construction_sale_start_sheet(self, tabs):
        compiled, partidas, validated = self._construction_route_parts(tabs)
        needed = ('Moneda', 'Tipo de contrato', 'Inicio de la obra', 'Fin de la obra')
        gaps = 'TEXTJOIN(", ",TRUE,%s)' % ','.join(
            'IF(%s="","%s","")' % (obra(label), label) for label in needed)
        count = lambda key: compiled('COUNTIF([%s],"?*")' % key)  # noqa: E731
        found = lambda key: compiled(join_found(key))  # noqa: E731
        wrong, unarmed = count('P.issue'), count('P.unarmed')
        unpriced, loose = count('I.issue'), count('C.issue')
        step = lambda ready: 'IF(%s=0,"Pendiente",IF(%s,"Listo","Falta"))' % (  # noqa: E731
            partidas, ready)
        # Paquete 30, CR-221: por revisar, por pasar y cuándo se pasó.
        review, waiting, done = ('IFERROR(\'CRONOGRAMA DE PROJECT\'!$%s$1,"")' % letter
                                 for letter in self._construction_project_counters())
        schedule_state = 'IF(%s&""="","Opcional",IF(%s>0,"Por revisar",IF(%s>0,"Por pasar",' \
            'IF(%s&""="","Opcional","Listo"))))' % (review, review, waiting, done)
        schedule_gap = 'IF(%s&""="","Sin cronograma de Project",IF(%s>0,%s&" filas por revisar",' \
            'IF(%s>0,"Use «Pasar a PRESUPUESTO»",%s&"")))' % (review, review, review, waiting, done)
        steps = [
            ('OBRA', 'Moneda, contrato, porcentajes y plazo', 'OBRA', 'sheet_obra',
             'IF(%s="","Listo","Falta")' % gaps, gaps),
            # Paquete 20, CR-163, y paquete 30, CR-221.
            ('CRONOGRAMA DE PROJECT · Opcional', 'Qué partida es cada actividad de Project',
             'CRONOGRAMA DE PROJECT', 'sheet_cronograma_project', schedule_state, schedule_gap),
            ('PRESUPUESTO', 'Títulos, partidas, unidad, metrado y modalidad', 'PRESUPUESTO',
             'sheet_presupuesto', 'IF(AND(%s>0,%s=0),"Listo","Falta")' % (partidas, wrong),
             'IF(%s=0,"Escriba las partidas",%s)' % (partidas, found('P.issue'))),
            ('ARMAR APU', 'Un bloque por partida con APU', 'ARMAR APU', 'sheet_armar',
             step('%s=0' % unarmed), found('P.unarmed')),
            ('INSUMOS DEL PROYECTO', 'Precio de cada insumo', 'INSUMOS DEL PROYECTO',
             'sheet_insumos_obra', step('%s=0' % unpriced), found('I.issue')),
            ('CONTRATAS', 'Servicio de cada partida por contrata', 'CONTRATAS',
             'sheet_contratas', step('%s=0' % loose), found('C.issue')),
            ('PIE DE PRESUPUESTO', 'Gastos generales, utilidad y total', 'PIE DE PRESUPUESTO',
             'sheet_pie', "IF(AND({before},'PIE DE PRESUPUESTO'!$B$11>0),\"Listo\",\"Pendiente\")",
             '""'),
            ('Validar', '«Validar» y «Pasar a la cotización»', 'ERRORES', 'sheet_errores',
             'IF({before},IF(%s,"Listo","Falta"),"Pendiente")' % validated,
             'IF(ERRORES!$A$1="","Menú Planificación de obra › Validar",ERRORES!$A$1)'),
        ]
        margin = compiled('OR(%s<>0,COUNTIF([P.margin_pct],">0")+COUNTIF([P.margin],">0")>0)'
                          % number(obra('Margen por defecto %')))
        footer = 'OR(%s>0,%s>0)' % (number(obra('Utilidad %')), number(obra('Gastos generales %')))
        return self._construction_route_sheet(
            'Hoja de presupuesto', steps, [
                ('Partidas', '=%s' % partidas, ''),
                ('Por corregir', '=%s+%s+%s+%s' % (wrong, unarmed, unpriced, loose), ''),
                (DIRECT_COST, self._construction_direct_cost(tabs), MONEY),
                ('Total con IGV', "='PIE DE PRESUPUESTO'!$B$11", MONEY),
                ('Títulos', compiled('=COUNTIF([P.state],"Título")'), ''),
            ], '=IF(AND(%s,%s),"%s","")' % (margin, footer, DOUBLE_CHARGE))

    # ------------------------------------------------------------------
    # CRONOGRAMA
    # ------------------------------------------------------------------
    @api.model
    def _construction_schedule_start_sheet(self, tabs):
        compiled, _partidas, validated = self._construction_route_parts(tabs)
        rows = compiled('COUNTIFS([K.item],"?*",[K.title],0)')
        dated = compiled('COUNTIFS([K.title],0,[K.start],">0",[K.end],">0")')
        count = lambda key: compiled('COUNTIF([%s],"?*")' % key)  # noqa: E731
        found = lambda key: compiled(join_found(key))  # noqa: E731
        dates, who, over = count('K.issue'), count('K.who'), count('T.issue')
        step = lambda ready: 'IF(%s=0,"Pendiente",IF(%s,"Listo","Falta"))' % (rows, ready)  # noqa
        texts = 'Las fechas vienen del Cronograma de la obra; confírmelas aquí' \
            if self[:1].construction_single_schedule \
            else 'Días, predecesora o inicio fijo de cada partida'
        steps = [
            ('Traer la venta', 'Títulos, partidas y APU de lo vendido', 'PRESUPUESTO',
             'sheet_presupuesto', 'IF(%s>0,"Listo","Falta")' % rows,
             '"Menú Planificación de obra › Traer la venta…"'),
            ('CRONOGRAMA', texts, 'CRONOGRAMA',
             'sheet_cronograma', step('AND(%s=%s,%s=0)' % (dated, rows, dates)),
             'IF(%s>0,%s,(%s-%s)&" filas sin fechas")' % (dates, found('K.issue'), rows, dated)),
            ('Modalidad y contratista', 'De cada partida', 'CRONOGRAMA', 'sheet_cronograma',
             step('%s=0' % who), found('K.who')),
            ('ARMAR APU', 'Solo si cambia la cuadrilla o el rendimiento', 'ARMAR APU',
             'sheet_armar', step('TRUE'), '""'),
            ('CONTROL', 'Planificado frente a lo vendido', 'CONTROL', 'sheet_control_budget',
             step('%s=0' % over), found('T.issue')),
            ('Validar', 'Menú Planificación de obra › Validar', 'ERRORES', 'sheet_errores',
             'IF(%s,"Listo","Pendiente")' % validated, 'ERRORES!$A$1&""'),
            ('Enviar al planificador: plan', 'Menú Planificación de obra', 'ERRORES',
             'sheet_errores', '"Pendiente"', 'IF({0},"Ya puede enviar el plan","")'.format(
                 validated)),
        ]
        return self._construction_route_sheet('Hoja de planificación de obra', steps, [
            # La misma cuenta que las tarjetas y el envío: sin subpartidas.
            ('Partidas', '=%s-%s' % (rows, count('K.mother')), ''),
            ('Por corregir', '=%s+%s' % (dates, who), ''),
            ('Costo vendido', compiled('=SUM([T.sold_cost])'), MONEY),
            ('Costo planificado', compiled('=SUM([T.leaf])'), MONEY),
            ('Títulos', compiled('=SUM([K.title])'), ''),
            ('Plazo', '=IF(OR({s}="",{e}=""),"OBRA sin plazo",TEXT({s},"dd/mm/yyyy")&" a "&'
                      'TEXT({e},"dd/mm/yyyy")&" · "&NETWORKDAYS.INTL({s},{e},{m},{h})&'
                      '" días hábiles"&IF({d}="",""," · contrato: "&{d}&" días calendario, fin "&'
                      'TEXT({c},"dd/mm/yyyy")))'.format(
                          s=obra('Inicio de la obra'), e=obra('Fin de la obra'),
                          d=obra('Plazo contractual (días calendario)'), c=obra('Fin contractual'),
                          m=tabs['K'].mask, h=tabs['K'].holidays), '')])

    @api.model
    def _construction_schedule_tab(self, start, end, default, rows):
        weeks = [('week%s' % index, '', 'calc', 38)
                 for index in range(self._construction_week_count(start, end))]
        # Las filas en blanco también se calculan: bastan 100 para crecer, y
        # «Insertar fila» lleva las fórmulas a las demás.
        return Tab('CRONOGRAMA', 'sheet_cronograma', CRONOGRAMA + weeks + CRONOGRAMA_HIDDEN, 1,
                   min(default, rows + 100) if default else rows + 100)

    @api.model
    def _construction_schedule_rows(self, values, tabs):
        """Filas de CRONOGRAMA: los títulos y las partidas de PRESUPUESTO en su
        orden; después, donde corresponde, las subpartidas y las partidas
        fuera de la venta que ya tenía la hoja."""
        planned = {item: dict(row) for item, row in values['schedule'].items()}
        calendar = self._construction_sheet_work_days(values)
        for row in values['plan']:
            item = text_of(row[0]) if row else ''
            if item and item not in planned:
                planned[item] = {
                    'name': text_of(row[1]) if len(row) > 1 else '',
                    'mode': text_of(row[2]) if len(row) > 2 else '',
                    'partner': text_of(row[3]) if len(row) > 3 else '',
                    'start': text_of(row[4]) if len(row) > 4 else '',
                    'end': text_of(row[5]) if len(row) > 5 else '',
                    'site_qty': text_of(row[10]) if len(row) > 10 else ''}
        apus = {entry['code']: entry for entry in values['blocks'] + values['library']}
        result, order = [], []
        for partida in values['partidas']:
            item = text_of(partida.get('item'))
            if not item:
                continue
            row = dict(planned.pop(item, {}), item=item)
            row['name'] = row.get('name') or text_of(partida.get('name'))
            row['is_title'] = not (partida.get('apu') or text_of(partida.get('qty_real'))
                                   or text_of(partida.get('uom')))
            if not row['is_title']:
                row['mode'] = row.get('mode') or text_of(partida.get('mode')) or text_of(
                    (apus.get(partida.get('apu')) or {}).get('mode'))
                if not any(text_of(row.get(key)) for key in ('fixed', 'days', 'pred', 'start')) \
                        and not any(code.startswith(item + '.') for code in planned):
                    # Paquete 24, CR-189: las de presupuestos, por confirmar.
                    row.update(self._construction_budget_dates(partida, calendar))
            result.append(row)
            order.append(item)
        for item, row in planned.items():
            position = len(result)
            for parent in reversed(budget_code_levels(item)[:-1]):
                inside = [index for index, code in enumerate(order)
                          if code == parent or code.startswith(parent + '.')]
                if inside:
                    position = inside[-1] + 1
                    break
            result.insert(position, dict(row, item=item))
            order.insert(position, item)
        return result

    @api.model
    def _construction_dates_confirmed(self, entry):
        """¿Van confirmadas las fechas de la fila? Una hoja sin la casilla
        (anterior al paquete 24) solo tenía las que escribió quien planifica."""
        if 'confirmed' in entry:
            return norm(text_of(entry['confirmed'])) in ('true', 'verdadero', '1', 'si')
        return bool(any(text_of(entry.get(key)) for key in ('fixed', 'days', 'pred', 'start')))

    @api.model
    def _construction_schedule_state(self, out_of_site, out_of_title, lists):
        """Fórmula de «Estado» de CRONOGRAMA: el primer caso que se cumple."""
        dated = [(out_of_site, '"Fecha fuera de la obra"'),
                 (out_of_title, '"Fecha fuera del título"')]

        def first(cases, last):
            return ''.join('IF(%s,%s,' % case for case in cases) + last + ')' * len(cases)
        return '=' + first([
            ('AND([item]="",[name]<>"")', '"Fila sin código"'),
            ('[item]=""', '""'),
            ('COUNTIF([$item],[item]&"")>1', '"Ítem repetido"'),
            ('[title]=1', first(dated[:1], '""')),
            ('AND([kids]=1,ABS([sub_qty]-[qty])>0.005)',
             '"Suman "&TEXT([sub_qty],"#,##0.00")&" de "&TEXT([qty],"#,##0.00")'),
            ('[kids]=1', first(dated, '"OK"')),
            ('AND([pred]<>"",COUNTIF([^item],[pred]&"")=0)', '"Predecesora no está arriba"'),
            ('[uom]=""', '"Falta unidad"'),
            ('[qty]<=0', '"Falta metrado"'),
            ('OR([start]="",[end]="")', '"Falta fecha"'),
            ('%s<=0' % number('[unit_cost]'), '"Falta costo"'),
            ('[gaps]>0', '"Falta cantidad o precio en "&[gaps]&" material(es)"'),
            ('[mode]=""', '"Falta modalidad"'),
            ('AND([mode]<>"%s",[partner]="")' % OWN, '"Falta contratista"'),
            ('[confirmed]<>TRUE', '"Fechas por confirmar"'),
        ] + dated, self._construction_done_state(lists))

    @api.model
    def _construction_schedule_sheet(self, tabs, values, lists):
        """CRONOGRAMA: días hábiles y predecesora de cada partida; la hoja
        calcula inicio y fin con el calendario de la obra y dibuja una barra
        por semana. La predecesora es siempre una fila de arriba."""
        tab = tabs['K']
        mask, holidays = tab.mask, tab.holidays = lists['mask'], lists['holidays']
        rows = self._construction_schedule_rows(values, tabs)
        site = values.get('site') or self.env.company
        for row, entry in enumerate(rows, start=tab.first):
            for key in ('item', 'name', 'partner', 'pred', 'site_qty', 'days'):
                tab.put(key, row, text_of(entry.get(key)))
            fixed = text_of(entry.get('fixed'))
            # En un título, lo elegido para sus partidas (paquete 22, CR-171).
            tab.put('mode', row, text_of(entry.get('mode')))
            if not entry.get('is_title'):
                start, end = (_sheet_date(entry.get(key)) for key in ('start', 'end'))
                if start and not fixed and not entry.get('pred'):
                    # Una hoja con PLAN traía inicio y fin escritos.
                    fixed = fields.Date.to_string(start)
                    if end and end >= start and not entry.get('days'):
                        tab.put('days', row, site._construction_count_site_days(start, end))
                tab.put('fixed', row, fixed)
                if text_of(entry.get('origin')) == OUT_OF_SALE and not text_of(
                        entry.get('mother')):
                    known = not text_of(entry.get('apu')) or any(
                        text_of(apu.get('code')) == text_of(entry['apu'])
                        for apu in values['blocks'] + values['library'])
                    tab.put('uom', row, text_of(entry.get('uom')))
                    if text_of(entry.get('apu')) and known:
                        tab.put('apu', row, text_of(entry['apu']))
                    elif text_of(entry.get('unit_cost')) not in ('', '0', '0.0'):
                        tab.put('unit_cost', row, text_of(entry['unit_cost']))
                if self._construction_dates_confirmed(entry):
                    tab.put('confirmed', row, 'TRUE')
                    tab.put('date_source', row, text_of(entry.get('date_source')) or FROM_PLANNER)
                else:
                    tab.put('date_source', row, text_of(entry.get('date_source')))
            level = len(budget_code_levels(entry['item']))
            if level > 1:
                tab.formats['%s%s' % (tab.letters['name'], row)] = '"%s"@' % ('   ' * (level - 1))
        sold = lambda key: 'XLOOKUP([item]&"",[P.item],[P.%s])' % key  # noqa: E731
        day = lambda text: 'IF(IFERROR(%s+0,0)=0,"",%s)' % (text, text)  # noqa: E731
        children = lambda key: '%sIFS([$%s],[$item],[item]&".*")' % (  # noqa: E731
            'MIN' if key == 'own_start' else 'MAX', key)
        s, e = obra('Inicio de la obra'), obra('Fin de la obra')
        outside = lambda low, high: ('OR(AND([start]<>"",{l}<>"",[start]<{l}),'  # noqa: E731
                                     'AND([end]<>"",{h}<>"",[end]>{h}))').format(l=low, h=high)
        formulas = {
            'level': LEVEL,
            'title': '=IF([item]="",0,IF(IFERROR(%s,"")="Título",1,0))' % sold('state'),
            'kids': '=IF([item]="",0,IF(COUNTIF([$item],[item]&".*")>0,1,0))',
            # La fila de la que cuelga una subpartida, en cualquier nivel, y la
            # partida de arriba de todas: de la venta o fuera de ella.
            'mother': '=IF(OR([item]="",[title]=1,COUNTIF([P.item],[item]&"")>0),"",'
                      'IF(COUNTIFS([^item],{p},[^title],0)>0,{p},""))'.replace('{p}', PARENT),
            'root': '=IF([item]="","",IF([mother]="",[item]&"",XLOOKUP([mother],[^item],[^root],'
                    '[item]&"")))',
            'origin': '=IF([item]="","",IF(COUNTIF([P.item],[item]&"")>0,"Venta",IF(COUNTIF('
                      '[P.item],[root])>0,"Obra","%s")))' % OUT_OF_SALE,
            'confirmed': '=IF(AND([item]<>"",[title]=0,[kids]=0),FALSE,"")',
            'apu': '=IF(AND([origin]="%s",[mother]=""),IFERROR(XLOOKUP([item]&"",[A.item],[A.apu],'
                   '""),""),"")' % OUT_OF_SALE,
            'qty': '=IF(OR([item]="",[title]=1),0,IF([site_qty]="",%s,%s))' % (
                number('[sold_qty]'), number('[site_qty]')),
            'apu_used': '=IF(OR([item]="",[title]=1,[kids]=1),"",IF([origin]="%s",IFERROR(XLOOKUP('
                        '[root],[$item],[$apu])&"",""),IFERROR(XLOOKUP([root],[P.item],[P.apu])&'
                        '"","")))' % OUT_OF_SALE,
            'gaps': '=IF(OR([apu_used]="",[mode]="%s"),0,COUNTIFS([D.apu],[apu_used],[D.kind],'
                    '"Material",[D.partial],0))' % FULL,
            'sub_qty': '=IF(OR([kids]=0,[title]=1),0,SUMIF([$mother],[item]&"",[$qty]))',
            'frame_start': '=IF([title]=1,IFERROR(%s,""),"")' % day(sold('start')),
            'frame_end': '=IF([title]=1,IFERROR(%s,""),"")' % day(sold('end')),
            # El marco que vale para la fila: el suyo o el del título de arriba.
            'limit_start': '=IF([item]="","",IF([frame_start]<>"",[frame_start],IFERROR(XLOOKUP('
                           '%s,[^item],[^limit_start],""),"")))' % PARENT,
            'limit_end': '=IF([item]="","",IF([frame_end]<>"",[frame_end],IFERROR(XLOOKUP('
                         '%s,[^item],[^limit_end],""),"")))' % PARENT,
            # La predecesora puede ser una partida con subpartidas o un título.
            'pred_end': '=IF([pred]="","",MAX(MAXIFS([^own_end],[^item],[pred]&""),MAXIFS('
                        '[^own_end],[^item],[pred]&".*")))',
            'own_start': '=IF(OR([item]="",[title]=1,[kids]=1),"",IF([pred]<>"",IF(%s=0,"",'
                         'WORKDAY.INTL([pred_end],1,{m},{h})),IF([fixed]="","",WORKDAY.INTL('
                         '[fixed]-1,1,{m},{h}))))' % number('[pred_end]'),
            'own_end': '=IF(OR([own_start]="",%s<=0),"",WORKDAY.INTL([own_start]-1,[days],{m},'
                       '{h}))' % number('[days]'),
            'start': '=IF([item]="","",IF([frame_start]<>"",[frame_start],IF(OR([title]=1,'
                     '[kids]=1),%s,[own_start])))' % day(children('own_start')),
            'end': '=IF([item]="","",IF([frame_end]<>"",[frame_end],IF(OR([title]=1,[kids]=1),%s,'
                   '[own_end])))' % day(children('own_end')),
            'contract': '=IF(AND([origin]="Venta",[title]=0,OR([mode]="%s",[mode]="%s")),1,0)' % (
                LABOR, FULL),
            # Lo primero que falta, en el orden en que se completa la fila.
            'state': self._construction_schedule_state(outside(s, e), outside(
                '[limit_start]', '[limit_end]'), lists),
            'uom': '=IF([item]="","",IF([mother]<>"",IFERROR(XLOOKUP([mother],[^item],[^uom])&"",'
                   '""),IF([origin]="Venta",IFERROR(%s&"",""),IF([apu]="","",IFERROR(XLOOKUP('
                   '[apu],[U.code],[U.uom])&"","")))))' % sold('uom'),
            'unit_cost': '=IF(OR([item]="",[title]=1),"",IF([mother]<>"",IFERROR(XLOOKUP([mother],'
                         '[^item],[^unit_cost]),""),IF([origin]="Venta",IFERROR(%s,""),IF([apu]="",'
                         '"",IFERROR(XLOOKUP([apu],[U.code],[U.unit]),"")))))' % sold('unit_cost'),
            'sold_qty': '=IF(OR([item]="",[title]=1),"",IFERROR(IF(%s="","",%s),""))' % (
                sold('qty_real'), sold('qty_real')),
            'bar': '=IF(OR([item]="",[start]="",[end]=""),0,IF([title]=1,IF([level]=1,1,2),'
                   'IF([mode]="%s",3,4)))' % OWN,
            'who': '=IF(OR([state]="Falta modalidad",[state]="Falta contratista"),[item]&": "&'
                   '[state],"")',
            'issue': '=IF(OR([state]="",[state]="OK",[state]="Fechas por confirmar",[who]<>""),"",'
                     '[item]&": "&[state])',
        }
        for key, text in formulas.items():
            tab.fill(key, text.replace('{m}', mask).replace('{h}', holidays), tabs)
        # Lo que puede tener un bloque en ARMAR APU: lo vendido y, después, lo
        # que está fuera de la venta.
        tab.cells['%s%s' % (tab.letters['picks'], tab.first)] = tab.formula(
            '=IFERROR(VSTACK(FILTER([P.pick],[P.pick]<>""),IFERROR(FILTER([$item]&" · "&[$name],'
            '([$origin]="%s")*([$mother]="")*([$title]=0)=1),"")),"")' % OUT_OF_SALE,
            tab.first, tabs)
        weeks = [key for key in tab.letters if key.startswith('week')]
        begin = tab.formula('IF(%s<>"",%s,IF(COUNT([$own_start])=0,"",MIN([$own_start])))' % (s, s),
                            1)
        finish = tab.formula('IF(%s<>"",%s,MAX([$own_end]))' % (e, e), 1)
        previous = None
        drawn = range(tab.first, min(tab.first + len(rows) + 60, tab.last + 1))
        for key in weeks:
            letter = tab.letters[key]
            tab.cells['%s1' % letter] = '=IF({b}="","",{b}-WEEKDAY({b},3))'.format(b=begin) \
                if previous is None else '=IF({p}1="","",IF({p}1+7>{f},"",{p}1+7))'.format(
                    p=previous, f=finish)
            tab.fill(key, '=IF(OR({w}$1="",[bar]=0),"",IF(AND([start]<={w}$1+6,[end]>={w}$1),'
                          '[bar],""))'.replace('{w}', letter), tabs, drawn)
            tab.formats['%s1' % letter] = 'dd/mm'
            previous = letter
        for key in weeks:
            tab.styles['%s1' % tab.letters[key]] = WEEK_STYLE
        # La leyenda, en una línea debajo de la tabla.
        legend = tab.last + 2
        legend_rules = []
        for index, (code, label) in enumerate(BAR_LABELS.items()):
            ref = '%s%s' % (tab.letters[('name', 'mode', 'partner', 'start')[index]], legend)
            tab.cells[ref] = label
            legend_rules.append({
                'id': 'cronograma_legend%s' % code, 'ranges': [ref], 'stopIfTrue': False,
                'rule': {'type': 'CellIsRule', 'operator': 'customFormula', 'values': ['=TRUE'],
                         'style': {'fillColor': BARS[code], 'textColor': '#FFFFFF'}}})
        tab.format('@', 'item', 'pred')
        tab.format(DATE_FORMAT, 'fixed', 'start', 'end', 'frame_start', 'frame_end', 'limit_start',
                   'limit_end', 'pred_end', 'own_start', 'own_end')
        tab.format(MONEY, 'sold_qty', 'site_qty', 'unit_cost')
        shown = [column[0] for column in CRONOGRAMA]
        bars_zone = '%s%s:%s%s' % (tab.letters[weeks[0]], tab.first, tab.letters[weeks[-1]],
                                   tab.last)
        first_bar = '%s%s' % (tab.letters[weeks[0]], tab.first)
        conditional = [
            tab.rule('level1', shown, 'AND([title]=1,[level]=1)', LEVEL1),
            tab.rule('level2', shown, 'AND([title]=1,[level]=2)', LEVEL2),
            tab.rule('level3', shown, 'AND([title]=1,[level]>2)', LEVEL3),
            tab.rule('scheduled', ['fixed', 'days', 'pred'],
                     '[date_source]="%s"' % FROM_SCHEDULE, GREY),
            tab.rule('data', ['mode', 'partner', 'fixed', 'days', 'pred', 'confirmed', 'site_qty'],
                     'AND([item]<>"",[title]=0)', YELLOW),
            # Lo que nadie vendió se describe aquí: su unidad y su costo.
            tab.rule('own', ['uom', 'unit_cost'],
                     'AND([origin]="%s",[mother]="",[title]=0)' % OUT_OF_SALE, YELLOW),
            tab.rule('calc', ['start', 'end', 'uom', 'sold_qty', 'unit_cost'], '[item]<>""', GREY),
            tab.rule('unconfirmed', ['fixed', 'days'],
                     'AND([item]<>"",[title]=0,[confirmed]<>TRUE)', UNCONFIRMED),
            tab.rule('outside', ['origin'], '[origin]="%s"' % OUT_OF_SALE, OUTSIDE),
            tab.rule('sold', ['item', 'name'], '[origin]="Venta"',
                     {'fillColor': '#F5F5F5', 'textColor': '#555555'}),
            tab.rule('ok', ['state'], '[state]="OK"', DONE),
            tab.rule('warn', ['state'], 'OR(LEFT([state],5)="Fecha",'
                     'LEFT([state],5)="Prede",[state]="%s")' % IN_APPROVAL, WARN),
            tab.rule('missing', ['state'], '[state]<>""', MISSING),
        ] + [{'id': 'cronograma_bar%s' % code, 'ranges': [bars_zone], 'stopIfTrue': True,
              'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                       'values': ['=%s=%s' % (first_bar, code)],
                       'style': {'fillColor': color, 'textColor': color}}}
             for code, color in BARS.items()] + legend_rules
        return tab.data(
            panes={'xSplit': 3, 'ySplit': 1}, conditionalFormats=conditional,
            dataValidationRules=([in_range(
                'CRONOGRAMA_partida', tab.zone('name'), lists['partidas'])]
                if 'partidas' in lists else []) + [
                in_range('CRONOGRAMA_uom', tab.zone('uom'), self._construction_uom_names()),
                in_range('CRONOGRAMA_mode', tab.zone('mode'), LISTS['Modalidad'], True),
                {'id': 'CRONOGRAMA_confirmed', 'isBlocking': False, 'ranges': tab.zone('confirmed'),
                 'criterion': {'type': 'isBoolean', 'values': []}},
                in_range('CRONOGRAMA_partner', tab.zone('partner'),
                         self._construction_partner_range())])

    @api.model
    def _construction_partner_range(self):
        """Los contratistas que ofrecen CRONOGRAMA y CONTRATAS."""
        return 'REFERENCIAS!$J$3:$J$%s' % (self._construction_supplier_rows() + 2)

    @api.model
    def _construction_outside_quantities(self, tabs, *cells):
        """El metrado de las partidas fuera de la venta también suma en los APU
        de ARMAR APU y de la biblioteca, y de ahí en INSUMOS DEL PROYECTO."""
        for prefix, sheet in zip('AU', cells):
            for ref, text in sheet.items():
                letter = ref.rstrip('0123456789')
                key = 'sold' if letter == tabs[prefix].letters['sold'] else \
                    'items' if letter == tabs[prefix].letters['items'] else None
                if not key or not isinstance(text, str):
                    continue
                code = '$%s%s' % (tabs[prefix].letters['apu' if prefix == 'A' else 'code'],
                                  ref[len(letter):])
                if key == 'sold' and text.startswith('=SUMIFS('):
                    more = '+SUMIFS([K.qty],[K.apu],{c},[K.mode],"<>{f}")'
                elif key == 'items' and text.startswith('=IFERROR(TEXTJOIN('):
                    more = '&IFERROR(" "&TEXTJOIN(", ",TRUE,FILTER([K.item],([K.apu]={c})*' \
                           '([K.mode]<>"{f}")=1)),"")'
                else:
                    continue
                sheet[ref] = text + tabs['K'].formula(
                    more.replace('{c}', code).replace('{f}', FULL), 1, tabs)

    @api.model
    def _construction_uom_names(self):
        """Las unidades que se eligen en una partida fuera de la venta."""
        return list(dict.fromkeys(
            self.env['uom.uom'].search([], order='sequence, id').mapped('name')))

    @api.model
    def _construction_schedule_control_sheet(self, tabs, company):
        """CONTROL: vendido frente a planificado, fila por fila de CRONOGRAMA
        (paquete 5, CR-46). Las columnas de la izquierda siguen solas a
        CRONOGRAMA cuando se insertan filas."""
        tab = tabs['T'] = Tab('CONTROL', 'sheet_control_budget', CONTROL, 2,
                              tabs['K'].last + 200)
        threshold = (company.construction_budget_control_pct or 5.0) / 100.0
        row = tab.first
        for key, text in {
            'item': '=IF([K.item]="","",[K.item])',
            'title': '=[K.title]', 'mother': '=[K.mother]',
            'qty': '=[K.qty]', 'uom': '=[K.uom]', 'kids': '=[K.kids]', 'unit': '=[K.unit_cost]',
            'sub_qty': '=[K.sub_qty]', 'origin': '=[K.origin]',
        }.items():
            tab.cells['%s%s' % (tab.letters[key], row)] = tab.formula(text, row, tabs)
        sold = lambda key: number('XLOOKUP([item],[P.item],[P.%s])' % key)  # noqa: E731
        threshold_label = '%s2' % col_letter(len(CONTROL))
        threshold_ref = '$%s$2' % col_letter(len(CONTROL) + 1)
        last_label, last_ref = '%s1' % col_letter(len(CONTROL)), '$%s$1' % col_letter(
            len(CONTROL) + 1)
        outside = 'SUMIF([$origin],"%s",[$leaf])' % OUT_OF_SALE
        totals = lambda sale, extra, both, other: (  # noqa: E731
            'IF([total]=1,%s,IF([total]=2,%s,IF([total]=3,%s,%s)))' % (sale, extra, both, other))
        for key, text in {
            'pos': '=IF([item]="",0,ROW([item]))',
            'total': '=IF({l}=0,0,IF(AND(ROW([item])>{l}+1,ROW([item])<{l}+5),ROW([item])-{l}-1,'
                     '0))'.replace('{l}', last_ref),
            # No sigue a CRONOGRAMA con una sola fórmula: aquí van los rótulos.
            'name': '=' + totals('"De la venta"', '"%s"' % OUT_OF_SALE, '"Total de la obra"',
                                 'IF([item]="","",INDEX([K.name],ROW([item])-%s)&"")' % (
                                     tab.first - 1)),
            'sold_cost': '=IF(OR([item]="",[title]=1,[mother]<>""),0,%s)' % sold('cost_real'),
            'sold': '=' + totals('SUM([$sold_cost])', '0', 'SUM([$sold_cost])',
                                 'IF(OR([item]="",[title]=1,[mother]<>""),"",[sold_cost])'),
            'rounded': '=IF(OR([item]="",[title]=1),0,ROUND([qty]*%s,2))' % number('[unit]'),
            # La última subpartida toma la diferencia de redondeo cuando los
            # metrados suman el de su partida.
            'share': '=IF([mother]="",[rounded],IF(AND(COUNTIF([$mother],[mother]&"")='
                     'COUNTIF([^mother],[mother]&"")+1,ABS(IFERROR(XLOOKUP([mother],[^item],[^sub_qty])'
                     '-XLOOKUP([mother],[^item],[^qty]),1))<=0.005),ROUND(XLOOKUP([mother],[^item],'
                     '[^share])-SUMIF([^mother],[mother]&"",[^rounded]),2),[rounded]))',
            'leaf': '=IF(OR([item]="",[title]=1,[kids]=1),0,[share])',
            'planned': '=' + totals(
                'SUM([$leaf])-' + outside, outside, 'SUM([$leaf])',
                'IF(OR([item]="",[title]=1),"",IF([kids]=1,SUMIF([$item],[item]&".*",[$leaf]),'
                '[share]))'),
            'diff': '=IF([sold]="","",[planned]-[sold])',
            'pct': '=IF(OR([item]="",%s=0),"",[diff]/[sold])' % number('[sold]'),
            'state': '=IF([item]="","",IF([title]=1,"Título",IF(AND([kids]=1,'
                     'ABS([sub_qty]-[qty])>0.005),"Las subpartidas suman "&TEXT([sub_qty],'
                     '"#,##0.00")&" de "&TEXT([qty],"#,##0.00")&" "&[uom],IF([mother]<>"",'
                     '"Subpartida",IF([origin]="{o}","{o}",IF(ABS({p})<0.005,"Igual",'
                     'IF({p}<={u},"Más de lo vendido","Supera el umbral")))))))'.replace('{u}', threshold_ref).replace(
                         '{p}', number('[pct]')).replace('{o}', OUT_OF_SALE),
            'odoo_diff': '=IF(OR([item]="",[odoo]=""),"",[planned]-[odoo])',
            'issue': '=IF(OR([state]="Supera el umbral",LEFT([state],15)="Las subpartidas"),'
                     '[item]&": "&[state],"")',
        }.items():
            tab.fill(key, text, tabs)
        tab.cells.update({'A1': 'Vendido frente a planificado',
                          '%s1' % tab.letters['odoo']: 'Plan de Odoo',
                          last_label: 'Última fila',
                          last_ref.replace('$', ''): '=MAX(%s)' % tab.rng('pos'),
                          threshold_label: 'Umbral', threshold_ref.replace('$', ''): str(threshold)})
        tab.styles.update({'A1': TITLE_STYLE, '%s1' % tab.letters['odoo']: TITLE_STYLE,
                           threshold_label: HEADER_STYLE})
        tab.format('@', 'item')
        tab.format(MONEY, 'sold', 'planned', 'diff', 'odoo', 'odoo_diff')
        tab.format('0.0%', 'pct')
        tab.formats[threshold_ref.replace('$', '')] = '0%'
        shown = [key for key, _h, kind, _w in tab.columns if kind != 'hidden']
        return tab.data(panes={'xSplit': 2, 'ySplit': 2}, conditionalFormats=[
            tab.rule('works', shown, '[total]=3', LEVEL1),
            tab.rule('sale', shown, '[total]=1', {'bold': True}),
            tab.rule('level1', shown, 'AND([title]=1,ISERROR(FIND(".",[item])))', LEVEL1),
            tab.rule('title', shown, '[title]=1', LEVEL2),
            tab.rule('outside', shown, 'OR([total]=2,AND([item]<>"",[origin]="%s"))' % OUT_OF_SALE,
                     OUTSIDE),
            tab.rule('over', ['state'], 'OR([state]="Supera el umbral",LEFT([state],15)='
                                        '"Las subpartidas")', {'fillColor': '#F6E1E4'})])


def _sheet_date(value):
    """Fecha de una celda: texto ISO, dd/mm/aaaa o número de serie."""
    if isinstance(value, date):
        return value
    text = text_of(value)
    try:
        if text[4:5] == '-':
            return fields.Date.to_date(text[:10])
        if text[2:3] == '/':
            return date(int(text[6:10]), int(text[3:5]), int(text[:2]))
        return date(1899, 12, 30) + timedelta(days=int(float(text))) if text else None
    except ValueError:
        return None
