# -*- coding: utf-8 -*-
"""Plantilla de la hoja de trabajo de presupuesto y plan (requerimiento CREVAL
v1.0, 6.7): las pestañas del libro de carga (6.6) con sus columnas, fórmulas
grises para los costos y listas vivas de Odoo en REFERENCIAS. Se abre desde
la cotización (carpeta Presupuestos › cotización de Documentos) o desde la
obra; la obra que viene de una cotización con hoja usa la misma."""
import base64
import json

from odoo import api, fields, models

from odoo.addons.al_construction_planner.models.common import budget_code_levels

from odoo.addons.al_construction_planner_sale.wizards.budget_book_wizard import (
    FOOTER_LINES,
    CATALOG_KEYS, COLUMNS, PRESUPUESTO_FORMULAS,
)

from .sheet_keys import keys_sheet
from .sheet_migration import last_part

SPREADSHEET_VERSION = '18.5.10'
HEADER_STYLE, TITLE_STYLE, CALC_STYLE, DATA_STYLE, WRAP_STYLE = 1, 2, 3, 4, 5
DATE_FORMAT = 'dd/mm/yyyy'
# Sin el parámetro de la compañía «Filas de la hoja de trabajo» (paquete 13
# de CREVAL, CR-108).
DEFAULT_ROWS = 600
INSTRUCTIONS = [
    'Hoja de trabajo de presupuesto y plan (Planificación de obra)',
    '',
    'Encabezados amarillos: datos. Encabezados grises: fórmulas (no los escriba).',
    '1. OBRA: campo y valor (tipo de contrato, formato de impresión, gastos generales, '
    'imprevistos, utilidad y descuento en %).',
    '2. INSUMOS: un recurso por fila con código único, tipo de insumo, unidad y precio sin IGV. '
    '«Actualizar insumos» trae el costo vigente del maestro.',
    '3. APU y APU_DETALLE: la receta de cada partida tipo (cuadrilla ÷ rendimiento, % de la mano '
    'de obra o cantidad por unidad).',
    '4. PRESUPUESTO: las partidas de la obra con su APU, modalidad, metrado real, holguras y '
    'margen.',
    '5. PLAN: por partida, la modalidad final y las fechas (la oficina técnica).',
    '6. LISTAS: tipos de insumo, modalidades y la tabla de equivalencias de unidades.',
    '7. Menú Planificación de obra: Validar plantilla (errores en ERRORES), Enviar al '
    'planificador (presupuesto o presupuesto y plan), Actualizar insumos, Traer de Odoo y Nueva '
    'versión.',
]
# Columnas calculadas (gris) de cada pestaña: (encabezado, fórmula con {r} =
# fila, {n} = última fila, {c:clave} = letra de la columna de la pestaña y
# {i:clave}, {a:clave}, {d:clave} = letra de la columna en INSUMOS, APU y
# APU_DETALLE). Las claves pueden ser de una columna calculada
# (CALCULATED_KEYS). Desde el paquete 1.16 (CR-22 g) el código va al final,
# así que las fórmulas buscan con XLOOKUP por la letra de cada columna.
CALCULATED = {
    'INSUMOS': [
        # CR-22 g: para elegir el insumo por nombre en APU_DETALLE.
        ('Para elegir', '=IF({c:code}{r}="","",{c:kind}{r}&" · "&{c:name}{r}&" · "&{c:uom}{r}'
                        '&" · "&{c:code}{r})'),
        # CREVAL, paquete 5, CR-43: en cuántos APU se usa y el aviso del precio
        # ({pd} = días de un precio antiguo de la compañía).
        ('Usado en (calc.)', '=IF({c:code}{r}="","",COUNTIF(APU_DETALLE!{d:code}$2:{d:code}${n},'
                             '{c:code}{r}))'),
        ('Estado (calc.)', '=IF({c:code}{r}="","",IF(IFERROR(VALUE({c:price}{r}),0)=0,'
                           '"Producto nuevo sin precio",IF(AND({c:date}{r}<>"",IFERROR(TODAY()-'
                           'DATEVALUE({c:date}{r}&""),IFERROR(TODAY()-{c:date}{r},0))>{pd}),'
                           '"Precio de más de {pd} días","OK")))'),
    ],
    'APU': [
        ('Costo unitario', '=IF({c:code}{r}="","",SUMIF(APU_DETALLE!{d:apu}$2:{d:apu}${n},'
                           '{c:code}{r},APU_DETALLE!{d:parcial}$2:{d:parcial}${n}))'),
        # CR-22 g: la receta se elige por nombre en APU_DETALLE.
        ('Para elegir', '=IF({c:code}{r}="","",{c:name}{r}&" · "&{c:code}{r})'),
        # CREVAL, paquete 5, CR-42: en cuántas partidas se usa ({pa} = letra
        # del APU en PRESUPUESTO), su estado y el código siguiente.
        ('Usado en (calc.)', '=IF({c:code}{r}="","",COUNTIF(PRESUPUESTO!${pa}$2:${pa}${n},'
                             '{c:code}{r}))'),
        ('Estado (calc.)', '=IF({c:code}{r}="",IF({c:name}{r}<>"","Sin código",""),IF(COUNTIF('
                           'APU_DETALLE!{d:apu}$2:{d:apu}${n},{c:code}{r})=0,"Sin detalle",'
                           'IF({x:Usado en (calc.)}{r}=0,"Sin uso","OK")))'),
        ('Código propuesto (calc.)', '=IF(OR({c:name}{r}="",{c:code}{r}<>""),"","R"&TEXT(MAX('
                                     'IFERROR(VALUE(SUBSTITUTE({c:code}$2:{c:code}${n},"R","")),'
                                     '0))+COUNTIFS({c:name}$2:{c:name}{r},"<>",{c:code}$2:'
                                     '{c:code}{r},""),"00"))'),
    ],
    'APU_DETALLE': [
        # CR-22 g: los códigos salen de «nombre · código» de la receta y de
        # «tipo · nombre · unidad · código» del insumo elegidos.
        ('Código de la receta', '=IF({c:apu_pick}{r}="","",IFERROR(%s,{c:apu_pick}{r}))'
         % last_part('{c:apu_pick}{r}', '" · "')),
        ('Código del insumo', '=IF({c:pick}{r}="","",IFERROR(%s,{c:pick}{r}))'
         % last_part('{c:pick}{r}', '" · "')),
        ('Tipo (calc.)', '=IF({c:code}{r}="","",IFERROR(XLOOKUP({c:code}{r},INSUMOS!{i:code}$2:'
                         '{i:code}${n},INSUMOS!{i:kind}$2:{i:kind}${n}),""))'),
        ('Cantidad (calc.)', '=IF({c:apu}{r}="","",IF(AND({c:crew}{r}<>"",IFERROR(XLOOKUP('
                             '{c:apu}{r},APU!{a:code}$2:{a:code}${n},APU!{a:productivity}$2:'
                             '{a:productivity}${n}),0)<>0),{c:crew}{r}*IF(IFERROR(XLOOKUP('
                             '{c:apu}{r},APU!{a:code}$2:{a:code}${n},APU!{a:hours}$2:{a:hours}${n}'
                             '),"")="",8,XLOOKUP({c:apu}{r},APU!{a:code}$2:{a:code}${n},'
                             'APU!{a:hours}$2:{a:hours}${n}))/XLOOKUP({c:apu}{r},APU!{a:code}$2:'
                             '{a:code}${n},APU!{a:productivity}$2:{a:productivity}${n}),'
                             'IFERROR(VALUE({c:qty}{r}),0)))'),
        ('Precio (calc.)', '=IF({c:code}{r}="","",IF({c:price}{r}<>"",{c:price}{r},IFERROR('
                           'XLOOKUP({c:code}{r},INSUMOS!{i:code}$2:{i:code}${n},INSUMOS!'
                           '{i:price}$2:{i:price}${n}),0)))'),
        ('Parcial MO (calc.)', '=IF(OR({x:Tipo (calc.)}{r}="Mano de obra",{x:Tipo (calc.)}{r}='
                               '"Subcontrato"),{x:Cantidad (calc.)}{r}*{x:Precio (calc.)}{r},0)'),
        ('Parcial (calc.)', '=IF({c:apu}{r}="","",IF(OR({c:pct}{r}<>"",{x:Tipo (calc.)}{r}='
                            '"Herramienta %MO"),IFERROR(VALUE({c:pct}{r}),0)/100*SUMIF({c:apu}$2:'
                            '{c:apu}${n},{c:apu}{r},{x:Parcial MO (calc.)}$2:{x:Parcial MO (calc.)}'
                            '${n}),{x:Cantidad (calc.)}{r}*{x:Precio (calc.)}{r}))'),
        # CR-22 g: banda de color al cambiar de receta (formato condicional
        # sobre el número de la receta en APU).
        ('Receta n.º (calc.)', '=IF({c:apu}{r}="","",IFERROR(MATCH({c:apu}{r},APU!{a:code}$2:'
                               '{a:code}${n},0),""))'),
        # CREVAL, paquete 5, CR-42: el total del APU en su primera fila.
        ('Total del APU (calc.)', '=IF({c:apu}{r}="","",IF(COUNTIF({c:apu}$2:{c:apu}{r},'
                                  '{c:apu}{r})=1,IFERROR(XLOOKUP({c:apu}{r},APU!{a:code}$2:'
                                  '{a:code}${n},APU!{a:Costo unitario}$2:{a:Costo unitario}${n}),'
                                  '""),""))'),
    ],
}
BAND_FILL = '#EAF1FB'
# PRESUPUESTO (CR-18, c): columnas A a W en el orden del libro 6.6; las
# fórmulas usan la letra de cada clave ({clave}) y los porcentajes van en %.
PRESUPUESTO_KEYS = [key for key, _aliases, _required in COLUMNS['PRESUPUESTO']
                    if key not in CATALOG_KEYS]
PRESUPUESTO_HEADERS = [aliases[0] for key, aliases, _required in COLUMNS['PRESUPUESTO']
                       if key not in CATALOG_KEYS]
# Fila de OBRA del margen por defecto (CREVAL, paquete 5, CR-40): la lee el
# precio de PRESUPUESTO.
OBRA_MARGIN_ROW = 13
PRESUPUESTO_FORMULA_TEXT = {
    'qty_offered': '=IF({qty_real}{r}="","",{qty_real}{r}*(1+IFERROR(VALUE({qty_slack_pct}{r}),0)/100)'
                   '+IFERROR(VALUE({qty_slack}{r}),0))',
    'unit_cost': '=IF({apu}{r}="",IF({cost_no_apu}{r}="","",{cost_no_apu}{r}),'
                 'IFERROR(XLOOKUP({apu}{r},APU!${apu_code}:${apu_code},APU!${apu_unit}:'
                 '${apu_unit}),0))',
    'cost_offered': '=IF({unit_cost}{r}="","",{unit_cost}{r}*(1+IFERROR(VALUE({cost_slack_pct}{r}),0)/100)'
                    '+IFERROR(VALUE({cost_slack}{r}),0))',
    'price_unit': '=IF({cost_offered}{r}="","",{cost_offered}{r}*(1+IF({margin_pct}{r}="",'
                  'IFERROR(VALUE(OBRA!$B$%s),0),IFERROR(VALUE({margin_pct}{r}),0))/100)'
                  '+IFERROR(VALUE({margin}{r}),0))' % OBRA_MARGIN_ROW,
    # CR-27 (paquete 4 de CREVAL): un solo redondeo, como la línea de la
    # cotización: el costo unitario a la precisión «Product Price» y el
    # importe a la moneda.
    'cost_real': '=IF(OR({qty_real}{r}="",{unit_cost}{r}=""),"",'
                 'ROUND({qty_real}{r}*ROUND({unit_cost}{r},{pp}),{cd}))',
    'amount_offered': '=IF(OR({qty_offered}{r}="",{cost_offered}{r}=""),"",'
                      '{qty_offered}{r}*{cost_offered}{r})',
    'subtotal': '=IF(OR({qty_offered}{r}="",{price_unit}{r}=""),"",'
                '{qty_offered}{r}*{price_unit}{r})',
    'reserve': '=IF(OR({amount_offered}{r}="",{cost_real}{r}=""),"",'
               '{amount_offered}{r}-{cost_real}{r})',
}
# Unidad de la partida con APU: la del APU.
PRESUPUESTO_UOM_FORMULA = '=IFERROR(XLOOKUP({apu}{r},APU!${apu_code}:${apu_code},APU!${apu_uom}:' \
                          '${apu_uom}),"")'
# Orden de las columnas de la plantilla (paquete 1.16, CR-22 g). Las hojas
# creadas antes tienen el código en la columna A (``construction_sheet_layout``
# 0 o 1); «Traer de Odoo» les escribe las fórmulas de su orden.
# 3: CREVAL, paquete 5, CR-41: PRESUPUESTO en el orden del presupuestador, el
#    APU elegido por nombre, Especialidad y Sub-especialidad calculadas del
#    título de encima y el grupo plegable «Holguras y margen».
# 4: CREVAL, paquete 5, CR-43: INSUMOS elige el producto del maestro por su
#    nombre («Producto (escriba el nombre)», lista en LISTAS).
# 5: paquete 10 de CREVAL, CR-84: columnas del catálogo de partidas al final
#    de PRESUPUESTO, fuera del grupo plegable (no mueven ninguna fórmula).
BUDGET_LAYOUT = 5
# Las hojas de venta y de planificación (paquete 14, CR-112 y CR-113): por
# niveles, con ARMAR APU y CRONOGRAMA (budget_sheet.py).
# Desde la 6, hojas por niveles con las filas plantilla y _CLAVES; la 7
# (paquete 24 de CREVAL) agrega a CRONOGRAMA «Confirmada», «Origen» y «Costo
# unitario»; la 8 (paquete 22, CR-168) corrige la columna «Nivel»; la 9
# (paquete 30, CR-221) pone «Estado» junto a la descripción; la 10 (paquete 32,
# CR-233) arma los APU por fichas, con dos rendimientos y simulador.
LEVELS_LAYOUT = 6
SHEET_LAYOUT = 10
# Primera plantilla que se carga desde Excel (paquete 24, CR-190).
EXCEL_LAYOUT = 7
# Primera plantilla con las columnas del catálogo de partidas.
CATALOG_LAYOUT = 5
# Primera plantilla con el producto del maestro por nombre en INSUMOS.
PRODUCT_PICK_LAYOUT = 4
# CREVAL, paquete 5, CR-46, punto 3: columnas de CONTROL con el plan de Odoo.
CONTROL_PLAN_TITLE = 'Plan de Odoo'
CONTROL_PLAN_HEADER = 'Costo en el plan de Odoo'
# Primera plantilla con la receta por nombre en APU_DETALLE (CR-22 g).
RECIPE_PICK_LAYOUT = 2
# CREVAL, paquete 5, CR-41: columnas de PRESUPUESTO desde la plantilla 3,
# (clave, encabezado, tipo). «data» la escribe el presupuestador; «formula»,
# las de PRESUPUESTO_FORMULA_TEXT; «calc», las de PRESUPUESTO_CALC. Desde
# «subspecialty» van en el grupo plegable «Holguras y margen». «state» y
# «apu_pick» no tienen clave en _CLAVES: el envío no las lee (lee el código
# del APU de su columna calculada).
PRESUPUESTO_GROUP_START = 'subspecialty'
PRESUPUESTO_COLUMNS_V3 = [
    ('item', 'Ítem', 'data'),
    ('name', 'Partida', 'data'),
    ('uom', 'Und', 'data'),
    ('qty_real', 'Metrado', 'data'),
    ('apu_pick', 'APU (escriba el nombre)', 'data'),
    ('cost_no_apu', 'Costo sin APU', 'data'),
    ('unit_cost', 'Costo unitario', 'formula'),
    ('price_unit', 'Precio unitario', 'formula'),
    ('subtotal', 'Parcial', 'formula'),
    ('state', 'Estado', 'calc'),
    ('specialty', 'Especialidad', 'calc'),
    ('subspecialty', 'Sub-especialidad', 'calc'),
    ('mode', 'Modalidad de ejecución', 'data'),
    ('qty_slack_pct', 'Holgura de metrado (%)', 'data'),
    ('qty_slack', 'Holgura de metrado (cantidad)', 'data'),
    ('qty_offered', 'Metrado ofertado', 'formula'),
    ('cost_slack_pct', 'Holgura de costo (%)', 'data'),
    ('cost_slack', 'Holgura de costo (monto)', 'data'),
    ('cost_offered', 'Costo unitario ofertado', 'formula'),
    ('margin_pct', 'Margen (%)', 'data'),
    ('margin', 'Margen (monto)', 'data'),
    ('amount_offered', 'Costo ofertado', 'formula'),
    ('cost_real', 'Costo real', 'formula'),
    ('reserve', 'Reserva por holguras', 'formula'),
    ('specialty_catalog', 'Especialidad (catálogo)', 'data'),
    ('subspecialty_catalog', 'Sub-especialidad (catálogo)', 'data'),
    ('apu', 'Código del APU (calc.)', 'calc'),
]
# Paquete 10 de CREVAL, CR-84, punto 8: la partida del catálogo se elige por
# nombre (lista de LISTAS, sin rechazar lo que no está), su código se calcula y
# la descripción para el cliente y «Guardar como alias» los escribe el
# presupuestador.
PRESUPUESTO_CATALOG_COLUMNS = [
    ('partida_catalog', 'Partida (catálogo): escriba el nombre', 'data'),
    ('client_description', 'Descripción para el cliente', 'data'),
    ('catalog_code', 'Código (catálogo)', 'calc'),
    ('save_alias', 'Guardar como alias', 'data'),
]
PRESUPUESTO_COLUMNS_V5 = PRESUPUESTO_COLUMNS_V3 + PRESUPUESTO_CATALOG_COLUMNS
PRESUPUESTO_UNKEYED = ('state', 'apu_pick')
# Lista de partidas del catálogo en LISTAS (CR-84, punto 8.1): una fila por
# partida y una por alias («alias → partida · und · código»).
PARTIDA_LIST = [('partida_catalog', 'Partida (nombre · und · código)'),
                ('specialty_catalog', 'Especialidad del catálogo'),
                ('subspecialty_catalog', 'Sub-especialidad del catálogo'),
                ('uom', 'Und del catálogo'), ('client_description', 'Descripción sugerida'),
                ('state', 'Estado del catálogo'), ('apu_pick', 'APU base')]
# Código de los dos primeros niveles del ítem, con la regla de
# ``budget_code_levels`` (con puntos o compacto, dos dígitos por nivel).
_LEVEL1 = 'IFERROR(LEFT({item}{r},FIND(".",{item}{r})-1),{item}{r})'
_SEGMENT = 'IFERROR(LEFT(MID({item}{r},LEN(%s)+2,99),FIND(".",MID({item}{r},LEN(%s)+2,99))-1),' \
    'MID({item}{r},LEN(%s)+2,99))' % (_LEVEL1, _LEVEL1, _LEVEL1)
_LEVEL2 = '%s&"."&IF(AND(LEN(%s)>2,MOD(LEN(%s),2)=0),LEFT(%s,2),%s)' % (
    _LEVEL1, _SEGMENT, _SEGMENT, _SEGMENT, _SEGMENT)
PRESUPUESTO_CALC = {
    'state': (
        '=IF(AND({item}{r}="",{name}{r}=""),"",IF(AND({qty_real}{r}="",{apu}{r}="",'
        '{cost_no_apu}{r}=""),"Título",IF(AND({apu}{r}="",{cost_no_apu}{r}=""),'
        '"Falta APU o costo",IF(AND({apu}{r}<>"",COUNTIF(APU!${apu_code}:${apu_code},{apu}{r})=0),'
        '"APU no existe",IF(AND({apu}{r}<>"",IFERROR(VALUE({unit_cost}{r}),0)=0),"APU sin costo",'
        'IF({uom}{r}="","Falta unidad","OK"))))))'),
    # Del título de primer y segundo nivel que tiene encima (por el ítem).
    'specialty': ('=IF(OR({item}{r}="",%s={item}{r}&""),"",IFERROR(XLOOKUP(%s,{item}:{item},'
                  '{name}:{name}),""))' % (_LEVEL1, _LEVEL1)),
    'subspecialty': ('=IF(OR({item}{r}="",ISERROR(FIND(".",{item}{r})),%s={item}{r}&""),"",'
                     'IFERROR(XLOOKUP(%s,{item}:{item},{name}:{name}),""))' % (_LEVEL2, _LEVEL2)),
    # El código del APU elegido por nombre («nombre · código»).
    'apu': '=IF({apu_pick}{r}="","",IFERROR(%s,{apu_pick}{r}))' % last_part(
        '{apu_pick}{r}', '" · "'),
    # CR-84: el código de la partida elegida («nombre · und · código»).
    'catalog_code': '=IF({partida_catalog}{r}="","",IFERROR(%s,""))' % last_part(
        '{partida_catalog}{r}', '" · "'),
}


def presupuesto_columns(layout=BUDGET_LAYOUT):
    """[(clave, encabezado, tipo)] de PRESUPUESTO en la plantilla ``layout``;
    antes de la 3, las columnas A a Y del libro y «Estado» al final."""
    if layout >= CATALOG_LAYOUT:
        return PRESUPUESTO_COLUMNS_V5
    if layout >= 3:
        return PRESUPUESTO_COLUMNS_V3
    return [(key, header, 'formula' if key in PRESUPUESTO_FORMULAS else 'data')
            for key, header in zip(PRESUPUESTO_KEYS, PRESUPUESTO_HEADERS)] + [
        ('state', 'Estado', 'calc')]


def presupuesto_letters(layout=BUDGET_LAYOUT):
    """{clave: letra} de PRESUPUESTO (con «state», la columna Estado)."""
    return {key: _col(i) for i, (key, _header, _kind) in enumerate(presupuesto_columns(layout))}


def presupuesto_headers(layout=BUDGET_LAYOUT):
    """Encabezados que escribe «Traer de Odoo» (sin «Estado» antes de la 3)."""
    columns = presupuesto_columns(layout)
    if layout < 3:
        columns = columns[:-1]
    return [header for _key, header, _kind in columns]
# Hoja de planificación: desde el 2, BOM y PIEZAS en el orden del paquete 1.17
# (M117-02) y _LISTAS con los módulos por tipología.
# 4: M117-24, MODULOS calcula la clase desde el catálogo de tipos (REFERENCIAS AB:AD).
# 5: M119-04, actividades en matriz por etapa (ACT …), ACTIVIDADES oculta y
#    MODULOS con la actividad efectiva; REFERENCIAS con la lista 9 (AG:AI).
# 6: M119-01, «Rendimientos» y banda en PARAMETROS, _MO y el presupuesto de mano
#    de obra en PROGRAMA.
# 7: M118-01/02, venta neta en VENTA y TIPOLOGIAS (factor del contrato); INICIO
#    con venta antes y después del descuento, «Lo que falta» con nombres y
#    «Rendimientos» antes de «Programa por piso».
# 8: M118-12, «Clase (calc.)» de MODULOS detrás de «Método de unión».
FURNITURE_LAYOUT = 8
# Porcentajes de OBRA desde la cotización (CR-18, d): rol de la línea → fila.
FOOTER_ROLES = [('overhead', 'Gastos generales %'), ('contingency', 'Imprevistos %'),
                ('profit', 'Utilidad %'), ('discount', 'Descuento %')]
PLAN_COLUMNS = ['Ítem', 'Partida', 'Modalidad final', 'Contratista sugerido', 'Inicio', 'Fin',
                'Frente o ambiente']
# Paquete 10, CR-84, punto 11: columnas calculadas de PLAN para las
# subpartidas de la obra (las lee el complemento «Insertar subpartida»).
PLAN_MOTHER_HEADER = 'Partida madre (calc.)'
PLAN_ORIGIN_HEADER = 'Origen (calc.)'
PLAN_CATALOG_HEADER = 'Partida del catálogo (calc.)'
LISTS = {
    'Tipo de insumo': ['Material', 'Mano de obra', 'Equipo', 'Subcontrato', 'Herramienta %MO',
                       'Servicio'],
    'Modalidad': ['Personal propio', 'Contrata solo de mano de obra', 'Contrata a todo costo'],
    'Tipo de contrato': ['Suma alzada', 'Precios unitarios'],
    'Formato de impresión': ['Solo precios', 'Desglosado'],
}
# Columnas de sí o no (CR-31: suministro del cliente).
YES_NO = ['Sí', 'No']
# CREVAL, paquete 5, CR-39: orden de las pestañas de la hoja de presupuesto y
# las que van ocultas.
BUDGET_SHEET_ORDER = ('INICIO', 'OBRA', 'PRESUPUESTO', 'APU', 'APU_DETALLE', 'INSUMOS',
                      'PIE DE PRESUPUESTO', 'PLAN', 'CONTROL', 'ERRORES', 'LISTAS', 'REFERENCIAS', '_CLAVES', 'INSTRUCCIONES')
BUDGET_HIDDEN_SHEETS = ('LISTAS', 'REFERENCIAS', '_CLAVES', 'INSTRUCCIONES')
OBRA_LABELS = ['Obra', 'Cliente', 'Moneda', 'Tipo de contrato', 'Formato de impresión',
               'Gastos generales %', 'Imprevistos %', 'Utilidad %', 'Descuento %', 'IGV %',
               'Fecha', 'Versión',
               # CREVAL, paquete 5, CR-40: margen de las partidas sin el suyo.
               'Margen por defecto %',
               # CR-45: el plazo de la obra, para avisar en PLAN de una fecha
               # fuera de él (el envío no los lee).
               'Inicio de la obra', 'Fin de la obra',
               # Paquete 20, CR-162: el plazo que firmó el cliente y los días
               # que trabaja la obra.
               'Plazo contractual (días calendario)', 'Fin contractual',
               'Días laborables de la obra', 'Feriados']
# Lo que calcula la hoja: no se lee ni se rellena.
OBRA_FORMULAS = {'Fin contractual': '=IF(OR(B14="",B16=""),"",B14+B16-1)'}
# Bloque «una fecha por fila»: título, encabezados y filas para escribir.
DAYS_OFF_LABEL = 'Otros días no laborables de la obra'
DAYS_OFF_ROW = 21
DAYS_OFF_FIRST, DAYS_OFF_LAST = 23, 52
OBRA_NOTES = {
    'Plazo contractual (días calendario)': 'Los días que firmó el cliente, contando el primero',
    'Fin contractual': 'Inicio de la obra más el plazo, menos un día',
    'Días laborables de la obra': 'Vacío: los días de la compañía',
    'Feriados': 'Vacío: no se trabaja',
}
assert OBRA_LABELS.index('Margen por defecto %') + 1 == OBRA_MARGIN_ROW
# Los porcentajes que «Pasar a la cotización» convierte en líneas del pie.
FOOTER_LABELS = {'%s %%' % label: key[:-len('_pct')] for key, label, _sign in FOOTER_LINES}
FOOTER_NOTE = 'Se definen en la hoja de presupuesto de la venta.'


def _col(index):
    letters = ''
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def cell_text(value):
    """Contenido de una celda como lo guarda o-spreadsheet: siempre texto
    (CR-18, a: un número guardado como número no abre la hoja)."""
    if value is None or value is False:
        return ''
    return value if isinstance(value, str) else str(value)


# Decimales del costo unitario («Product Price») y de la moneda (CR-27).
DEFAULT_DIGITS = (4, 2)


def sheet_digits(env, company=None):
    """(decimales del costo unitario, decimales de la moneda) con los que
    redondea la línea de la cotización."""
    company = company or env.company
    return (env['decimal.precision'].precision_get('Product Price'),
            company.currency_id.decimal_places)


def presupuesto_formula(key, row, layout=BUDGET_LAYOUT, digits=DEFAULT_DIGITS):
    """Fórmula de la columna ``key`` de PRESUPUESTO en la fila ``row``.
    ``layout`` < 2: hoja anterior, con el código del APU en la columna A."""
    letters = presupuesto_letters(layout)
    if key in PRESUPUESTO_CALC:
        text = PRESUPUESTO_CALC[key]
    else:
        text = PRESUPUESTO_FORMULA_TEXT[key] if key != 'uom' else PRESUPUESTO_UOM_FORMULA
    text = text.replace('{pp}', str(digits[0])).replace('{cd}', str(digits[1]))
    if layout < RECIPE_PICK_LAYOUT:
        apu = template_letters('APU', layout=layout)
        text = text.replace(
            'IFERROR(XLOOKUP({apu}{r},APU!${apu_code}:${apu_code},APU!${apu_unit}:${apu_unit}),0)',
            'IFERROR(VLOOKUP({apu}{r},APU!$A:$%s,%s,0),0)' % (
                apu['Costo unitario'], _letter_number(apu['Costo unitario']))).replace(
            'IFERROR(XLOOKUP({apu}{r},APU!${apu_code}:${apu_code},APU!${apu_uom}:${apu_uom}),"")',
            'IFERROR(VLOOKUP({apu}{r},APU!$A:$C,3,0),"")')
    else:
        apu = template_letters('APU')
        text = text.replace('{apu_code}', apu['code']).replace(
            '{apu_unit}', apu['Costo unitario']).replace('{apu_uom}', apu['uom'])
    text = text.replace('{r}', str(row))
    for name, letter in letters.items():
        text = text.replace('{%s}' % name, letter)
    return text


def presupuesto_row(values, row, layout=BUDGET_LAYOUT, digits=DEFAULT_DIGITS):
    """Fila completa de PRESUPUESTO: los datos de ``values`` y las fórmulas
    grises; la unidad, con fórmula si hay APU."""
    result = []
    columns = presupuesto_columns(layout)
    if layout < 3:
        columns = columns[:-1]  # «Estado» no se reescribe en las anteriores
    for key, _header, kind in columns:
        if kind != 'data':
            result.append(presupuesto_formula(key, row, layout, digits))
        elif key == 'uom' and values.get('apu'):
            result.append(presupuesto_formula('uom', row, layout, digits))
        elif key == 'apu_pick' and not values.get('apu_pick') and values.get('apu'):
            result.append(cell_text(values['apu']))
        else:
            result.append(cell_text(values.get(key)))
    return result


# Columnas de datos de la plantilla, en su orden, cuando no es el del libro
# (paquete 1.16, CR-22 g): nombre primero y código al final. En APU_DETALLE la
# receta y el insumo se eligen por nombre y sus códigos son fórmulas.
TEMPLATE_KEYS = {
    'INSUMOS': ['product_pick', 'kind', 'name', 'uom', 'price', 'currency', 'date', 'source', 'worker_category',
                'code'],
    'APU': ['name', 'uom', 'productivity', 'hours', 'mode', 'stage', 'code'],
    'APU_DETALLE': ['apu_pick', 'pick', 'crew', 'pct', 'qty', 'price', 'stage',
                    'client_supply'],
}
# Orden de las hojas anteriores (código en la columna A).
LEGACY_TEMPLATE_KEYS = {
    'APU_DETALLE': ['apu', 'pick', 'crew', 'pct', 'qty', 'price', 'stage'],
}
# Encabezados de las columnas que no son del libro.
TEMPLATE_LABELS = {'apu_pick': 'Receta (nombre · código)',
                   'product_pick': 'Producto (escriba el nombre)'}
# CREVAL, paquete 5, CR-43: productos del maestro en LISTAS, para elegir el
# insumo por nombre; (clave de INSUMOS, encabezado). La hoja llena la fila de
# INSUMOS al elegir (product_pick.js) y «Traer de Odoo» renueva la lista.
PRODUCT_LIST = [('product_pick', 'Producto (nombre · código)'), ('name', 'Nombre'),
                ('code', 'Código'), ('kind', 'Tipo'), ('uom', 'Unidad del producto'),
                ('price', 'Precio vigente'), ('currency', 'Moneda'),
                ('date', 'Fecha del precio'), ('source', 'Fuente del precio')]
PRODUCT_LIST_ROWS = 5000
# Filas de «Contratistas» en REFERENCIAS: mínimo, holgura y tope de la pestaña.
SUPPLIER_LIST_ROWS = (300, 200, 2000)
# Columnas calculadas que el envío lee con una clave.
CALCULATED_KEYS = {('APU_DETALLE', 'Código de la receta'): 'apu',
                   ('APU_DETALLE', 'Código del insumo'): 'code'}

# Lo que solo tiene la ficha de la plantilla 10 (paquete 32, CR-233).
CARD_KEYS = ('equipment_productivity', 'base', 'equip_crew', 'note')
# Orden de los valores de cada fila de ``_construction_budget_rows``.
ROW_KEYS = {
    'INSUMOS': ['code', 'name', 'kind', 'uom', 'price', 'currency', 'product_pick'],
    'APU': ['code', 'name', 'uom', 'productivity', 'hours', 'mode', 'equipment_productivity',
            'base'],
    'APU_DETALLE': ['apu', 'pick', 'crew', 'pct', 'qty', 'price', 'stage', 'code', 'apu_pick',
                    'client_supply', 'note', 'equip_crew'],
}


def data_keys(name, layout=BUDGET_LAYOUT):
    """Claves de las columnas de datos de la plantilla, en su orden."""
    if layout < RECIPE_PICK_LAYOUT and name in LEGACY_TEMPLATE_KEYS:
        return list(LEGACY_TEMPLATE_KEYS[name])
    if layout >= RECIPE_PICK_LAYOUT and name in TEMPLATE_KEYS:
        return [key for key in TEMPLATE_KEYS[name]
                if key != 'product_pick' or layout >= PRODUCT_PICK_LAYOUT]
    return [key for key, _aliases, _required in COLUMNS[name]
            if (name, key) not in (('APU', 'unit_cost'), ('PRESUPUESTO', 'cost_real'))
            and key not in ('pick',) + CARD_KEYS]


def calculated(name, layout=BUDGET_LAYOUT):
    """Columnas calculadas de la pestaña (las hojas anteriores no tienen las
    de la receta por nombre)."""
    items = CALCULATED.get(name, [])
    if layout < RECIPE_PICK_LAYOUT:
        items = [(header, formula) for header, formula in items if header not in (
            'Código de la receta', 'Receta n.º (calc.)') and not (
            name == 'APU' and header == 'Para elegir')]
    return items


def sheet_headers(name, layout=BUDGET_LAYOUT):
    """Encabezados de datos y calculados de una pestaña del libro."""
    labels = {key: aliases[0] for key, aliases, _required in COLUMNS[name]}
    labels.update(TEMPLATE_LABELS)
    data = [labels[key] for key in data_keys(name, layout)]
    return data, [header for header, _formula in calculated(name, layout)]


def template_letters(name, layout=BUDGET_LAYOUT):
    """{clave o encabezado calculado: letra} de una pestaña de la plantilla."""
    data_headers, calc_headers = sheet_headers(name, layout)
    letters = {key: _col(i) for i, key in enumerate(data_keys(name, layout))}
    for index, header in enumerate(calc_headers):
        letter = _col(len(data_headers) + index)
        letters[header] = letter
        key = CALCULATED_KEYS.get((name, header))
        if key:
            letters[key] = letter
    return letters


def _letter_number(letters):
    """Número de la columna (A → 1)."""
    number = 0
    for char in letters:
        number = number * 26 + ord(char) - 64
    return number


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # Paquete 1.13, M113-05: 0 = automático (la hoja nace con 300 filas y
    # «Importar Excel a la hoja» la amplía a las del archivo más un 10 %).
    construction_spreadsheet_rows = fields.Integer(
        string='Filas de la hoja de trabajo', default=0,
        help='Filas con listas y columnas calculadas por pestaña. 0 (automático): la hoja nace '
             'con 300 filas y la importación de un Excel la amplía. Con un número, la hoja nace '
             'con esas filas; la importación también la amplía si no alcanzan.')

    # Paquete 1.13, M113-12: la hoja vigente y su estado, en la ficha.
    construction_sheet_document_id = fields.Many2one(
        'documents.document', string='Hoja de trabajo vigente',
        compute='_compute_construction_sheet_document_id',
        search='_search_construction_sheet_document_id')
    construction_sheet_state = fields.Selection(
        related='construction_sheet_document_id.construction_sheet_state')
    construction_sheet_version = fields.Integer(
        related='construction_sheet_document_id.construction_version')
    construction_sheet_import_filename = fields.Char(
        related='construction_sheet_document_id.construction_import_filename')
    construction_sheet_import_date = fields.Datetime(
        related='construction_sheet_document_id.construction_import_date')
    construction_sheet_import_errors = fields.Integer(
        related='construction_sheet_document_id.construction_import_errors')
    construction_sheet_send_version = fields.Integer(
        related='construction_sheet_document_id.construction_send_version')
    construction_sheet_send_date = fields.Datetime(
        related='construction_sheet_document_id.construction_send_date')
    construction_sheet_send_message_id = fields.Many2one(
        related='construction_sheet_document_id.construction_send_message_id')
    construction_sheet_control_state = fields.Selection(
        related='construction_sheet_document_id.construction_control_state')
    construction_sheet_control_date = fields.Datetime(
        related='construction_sheet_document_id.construction_control_date')

    def _compute_construction_sheet_document_id(self):
        # sudo: la ficha muestra el estado de la hoja aunque el usuario no
        # tenga acceso a la carpeta del documento; solo se lee el vínculo.
        documents_sudo = self.env['documents.document'].sudo().search([
            ('construction_project_id', 'in', self.ids),
            ('construction_source_id', '=', False),
            ('handler', '=', 'spreadsheet')], order='id')
        by_project = {}
        for document_sudo in documents_sudo:
            by_project.setdefault(document_sudo.construction_project_id.id, document_sudo)
        for project in self:
            project.construction_sheet_document_id = by_project.get(project.id, False)

    def _search_construction_sheet_document_id(self, operator, value):
        # Búsqueda del campo calculado: Odoo la usa para saber qué proyectos
        # recalcular cuando cambia el estado de la hoja (campos relacionados).
        if operator not in ('in', 'not in'):
            return NotImplemented
        ids = {v for v in value if v}
        # sudo: solo el vínculo de la hoja con su obra, como en el cálculo.
        documents_sudo = self.env['documents.document'].sudo().browse(ids).exists().filtered(
            lambda d: d.construction_project_id and not d.construction_source_id
            and d.handler == 'spreadsheet')
        projects = documents_sudo.construction_project_id
        current = projects.filtered(
            lambda p: p.construction_sheet_document_id in documents_sudo).ids
        if False in value:
            # Sin hoja vigente: las obras sin documento de hoja.
            with_sheet = self.env['documents.document'].sudo().search([
                ('construction_project_id', '!=', False), ('construction_source_id', '=', False),
                ('handler', '=', 'spreadsheet')]).construction_project_id.ids
            domain = ['|', ('id', 'in', current), ('id', 'not in', with_sheet)]
        else:
            domain = [('id', 'in', current)]
        return domain if operator == 'in' else ['!', *domain]

    def action_construction_open_sheet_message(self):
        """Abre el registro con el mensaje del último envío de la hoja."""
        self.ensure_one()
        message = self.construction_sheet_send_message_id
        if not message:
            return False
        return {'type': 'ir.actions.act_window', 'res_model': message.model,
                'res_id': message.res_id, 'view_mode': 'form', 'views': [(False, 'form')]}

    def _construction_spreadsheet_kind(self):
        """La hoja del perfil de la obra; sin ella, presupuesto y plan."""
        self.ensure_one()
        return self.construction_profile_id.construction_spreadsheet_kind or 'budget'

    def _construction_spreadsheet_template(self, kind):
        """(datos, nombre) de la hoja nueva de la obra."""
        self.ensure_one()
        order = self.construction_sale_order_id
        data = self._construction_budget_spreadsheet_data(order, self)
        return data, self.env._('Presupuesto y plan · %s', self.name)

    def _construction_home_extra(self):
        """M117-09: estado de la hoja de la obra y su acción en Inicio."""
        result = super()._construction_home_extra()
        document = self.construction_sheet_document_id
        selection = dict(document._fields['construction_sheet_state']._description_selection(
            self.env))
        result['sheet_state'] = selection.get(document.construction_sheet_state, '') \
            if document else self.env._('Sin hoja')
        result['actions'] = result['actions'] + [{
            'label': self.env._('Abrir hoja') if document else self.env._('Crear hoja'),
            'method': 'action_construction_open_spreadsheet'}]
        return result

    construction_budget_site = fields.Boolean(
        string='Obra por partidas', compute='_compute_construction_budget_site',
        help='Su hoja es la de presupuesto (construcción por partidas), no el maestro de '
             'mobiliario.')

    def _compute_construction_budget_site(self):
        for project in self:
            project.construction_budget_site = bool(project.id) and \
                project._construction_spreadsheet_kind() == 'budget'

    def action_construction_open_plan_sheet(self):
        """CREVAL, paquete 5, CR-38 y CR-47: «Hoja de planificación» de la
        obra (construcción por partidas): una hoja aparte de la de venta, con
        lo vendido de la cotización de la obra; sin venta, vacía con la
        biblioteca. Pulsar dos veces abre la misma."""
        self.ensure_one()
        Document = self.env['documents.document']
        document = Document.search([('construction_project_id', '=', self.id),
                                    ('construction_budget_role', '=', 'plan'),
                                    ('construction_source_id', '=', False),
                                    ('handler', '=', 'spreadsheet')], limit=1)
        if not document:
            order = self.construction_sale_order_id
            # Paquete 14, CR-110: con hoja de presupuesto, la hoja nace como
            # su copia; sin ella, de la cotización y los APU.
            source_sudo = self._construction_plan_source_sheet(order)
            by_levels = bool(source_sudo) and source_sudo._construction_by_levels()
            # La plantilla 6 toma los valores calculados de la hoja: la arma
            # siempre el navegador, al abrirla (CR-113).
            pending = bool(source_sudo.spreadsheet_revision_ids) or by_levels
            if pending:
                # Los cambios de la hoja viven en sus revisiones, que solo el
                # navegador sabe aplicar: se copian y la hoja se termina de
                # armar al abrirla (construction_plan_setup).
                data = json.loads(source_sudo._get_spreadsheet_serialized_snapshot())
            elif source_sudo:
                data = self._construction_plan_sheet_data(
                    json.loads(source_sudo._get_spreadsheet_serialized_snapshot()), self)
            else:
                data = self._construction_budget_sheet_data(order, self, 'plan')
            vals = {
                'name': self.env._('Planificación de obra · %s', self.name),
                'mimetype': 'application/o-spreadsheet', 'handler': 'spreadsheet',
                'datas': base64.b64encode(json.dumps(data).encode()),
                'construction_plan_setup': pending,
                'construction_project_id': self.id,
                'construction_sale_order_id': order.id or False,
                'construction_sheet_kind': 'budget',
                'construction_budget_role': 'plan',
                'construction_sheet_layout': SHEET_LAYOUT,
            }
            folder = self['documents_folder_id'] if 'documents_folder_id' in self._fields \
                else False
            if folder:
                vals['folder_id'] = folder.id
            elif order:
                vals['folder_id'] = order._construction_spreadsheet_folder().id
            if source_sudo:
                # Por niveles, CRONOGRAMA se arma siempre con la plantilla de hoy.
                vals['construction_sheet_layout'] = SHEET_LAYOUT if by_levels else \
                    source_sudo.construction_sheet_layout
            document = Document.create(vals)
            if pending:
                source_sudo._copy_revisions_to(document.sudo())
            # Paquete 22, CR-167: recién creada, abre donde se planifica.
            action = document.action_open_spreadsheet()
            action['params'] = dict(action.get('params') or {}, construction_sheet='CRONOGRAMA')
            return action
        return document.action_open_spreadsheet()

    def action_construction_open_spreadsheet(self):
        """Abre la hoja de trabajo de la obra; la crea la primera vez. Si la
        obra viene de una cotización con hoja, es la misma."""
        self.ensure_one()
        kind = self._construction_spreadsheet_kind()
        Document = self.env['documents.document']
        document = Document.search([('construction_project_id', '=', self.id),
                                    ('construction_source_id', '=', False),
                                    ('handler', '=', 'spreadsheet')], limit=1)
        if not document and kind == 'budget' and self.construction_sale_order_id:
            document = Document.search([
                ('construction_sale_order_id', '=', self.construction_sale_order_id.id),
                ('construction_source_id', '=', False),
                ('handler', '=', 'spreadsheet')], limit=1)
            if document:
                document.construction_project_id = self
        if not document:
            data, name = self._construction_spreadsheet_template(kind)
            vals = {
                'name': name, 'mimetype': 'application/o-spreadsheet', 'handler': 'spreadsheet',
                'datas': base64.b64encode(json.dumps(data).encode()),
                'construction_project_id': self.id, 'construction_sheet_kind': kind,
                'construction_sheet_rows': max(
                    self.construction_spreadsheet_rows or
                    (self.company_id or self.env.company)._construction_sheet_default_rows(), 10),
                'construction_sale_order_id': self.construction_sale_order_id.id
                if kind == 'budget' else False,
                'construction_sheet_layout': BUDGET_LAYOUT if kind == 'budget' else FURNITURE_LAYOUT,
            }
            folder = self['documents_folder_id'] if 'documents_folder_id' in self._fields \
                else False
            if folder:
                vals['folder_id'] = folder.id
            document = Document.create(vals)
        return document.action_open_spreadsheet()

    # ------------------------------------------------------------------
    # Plantilla de presupuesto y plan
    # ------------------------------------------------------------------
    @api.model
    def _construction_budget_obra_defaults(self, order, project, obra_rows):
        """CREVAL, paquete 5, CR-40 (M2): OBRA llega completa al crear la
        hoja: el nombre de la obra (o el proyecto de la cotización), los
        porcentajes de la compañía que la cotización no trae, el IGV de venta
        de la compañía, la fecha, la versión y el margen por defecto."""
        company = order.company_id
        given = {label: value for label, value in obra_rows}
        if not given.get('Obra'):
            given['Obra'] = order._construction_code_for_site() or order.construction_site_name \
                or order.name
        defaults = {
            'Gastos generales %': company.construction_budget_overhead_pct,
            'Imprevistos %': company.construction_budget_contingency_pct,
            'Utilidad %': company.construction_budget_profit_pct,
            'Margen por defecto %': company.construction_budget_margin_pct,
        }
        for label, value in defaults.items():
            if given.get(label) in (None, '', 0, 0.0) and value:
                given[label] = value
        tax = company.account_sale_tax_id
        if given.get('IGV %') in (None, '') and tax:
            given['IGV %'] = tax.amount
        given.setdefault('Fecha', fields.Date.to_string(fields.Date.context_today(self)))
        given.setdefault('Versión', '1')
        # Paquete 14, CR-111: el plazo de la obra o el de la cotización.
        start, end = (project.date_start, project.date) if project and project.date_start else (
            order.construction_date_start, order.construction_date_end)
        given.setdefault('Inicio de la obra', fields.Date.to_string(start) or '')
        given.setdefault('Fin de la obra', fields.Date.to_string(end) or '')
        # Paquete 20, CR-162: el plazo contractual y el calendario que ya tiene
        # la obra o, sin ella, la cotización.
        site = project if project and (project._construction_has_calendar()
                                       or project.construction_contract_days) else order
        for label, name in (('Plazo contractual (días calendario)', 'construction_contract_days'),
                            ('Días laborables de la obra', 'construction_work_week'),
                            ('Feriados', 'construction_holiday_mode')):
            value = site[name]
            if value and site._fields[name].type == 'selection':
                value = dict(site._fields[name].selection)[value]
            given.setdefault(label, value or '')
        return [[label, given[label]] for label in OBRA_LABELS if given.get(label) not in (
            None, '')]

    def _construction_budget_rows(self, order, project, sold=True):
        """Filas de datos de cada pestaña con lo que hay en Odoo: la
        cotización (OBRA y PRESUPUESTO) y las recetas de la obra (INSUMOS, APU
        y APU_DETALLE). CREVAL, paquete 5, CR-45, punto 4: con ``sold``, el
        APU vendido de cada partida manda sobre la receta de la obra del
        mismo código (la hoja de venta); sin él, la de la obra (la hoja de
        planificación)."""
        rows = {name: [] for name in ('OBRA', 'INSUMOS', 'APU', 'APU_DETALLE', 'PRESUPUESTO',
                                      'PLAN')}
        kinds = {'material': 'Material', 'labor': 'Mano de obra', 'equipment': 'Equipo',
                 'contract': 'Subcontrato', 'service': 'Servicio', 'production': 'Material'}
        modes = dict(zip(('own', 'labor_contract', 'full_contract'), LISTS['Modalidad']))
        if order:
            rows['OBRA'] = [
                ['Obra', (project or order.project_id).display_name or ''],
                ['Cliente', order.partner_id.display_name or ''],
                ['Moneda', order.currency_id.name],
                ['Tipo de contrato', dict(order._fields['construction_contract_type'].selection)
                 .get(order.construction_contract_type, '')],
                ['Formato de impresión', dict(order._fields['construction_print_format']
                                              .selection).get(order.construction_print_format,
                                                              '')],
            ]
        if order:
            rows['OBRA'] += self._construction_footer_pcts(order)
            rows['OBRA'] = self._construction_budget_obra_defaults(order, project, rows['OBRA'])
            site = project if project and project._construction_has_calendar() else order
            rows['DAYS_OFF'] = [[fields.Date.to_string(day), reason] for day, reason in
                                sorted(site._construction_days_off().items())]
        Template = self.env['construction.execution.template']
        if project:
            recipes = Template.search([('project_id', '=', project.id)])
        else:
            # Cotización sin obra (D4): la biblioteca de la compañía y las
            # recetas que ya guardó la cotización (las de la cotización mandan).
            company = order.company_id if order else self.env.company
            own = order.construction_recipe_ids if order else Template
            recipes = own | Template.search([
                ('project_id', '=', False), ('construction_sale_order_id', '=', False),
                ('company_id', '=', company.id), ('code', 'not in', own.mapped('code'))])
        tasks = self.env['project.task']
        if order:
            tasks = tasks.search([('sale_line_id', 'in', order.order_line.ids)])
            recipes |= tasks.construction_execution_template_id
            sold_recipes = order.order_line.construction_execution_template_id.filtered(
                lambda r: not r.project_id or r.project_id == project)
            if sold:
                recipes = sold_recipes | recipes.filtered(
                    lambda r: r.code not in sold_recipes.mapped('code'))
            else:
                recipes |= sold_recipes.filtered(
                    lambda r: r.code not in recipes.mapped('code'))
        if self.env.context.get('construction_with_library'):
            # Paquete 14, CR-112, punto 6: además, la biblioteca de la
            # compañía (la receta de la obra o de la venta manda).
            company = project.company_id or order.company_id if project or order \
                else self.env.company
            recipes |= Template.search([
                ('project_id', '=', False), ('construction_sale_order_id', '=', False),
                ('company_id', '=', (company or self.env.company).id),
                ('code', 'not in', recipes.mapped('code'))])
        insumos = {}
        # CR-22 g: unidades en español y la etapa por su nombre.
        lang = 'es_PE' if 'es_PE' in dict(self.env['res.lang'].get_installed()) \
            else self.env.lang
        Stage = self.env['construction.stage'].with_context(lang=lang, active_test=False)
        stage_names = {stage.code: stage._label() for stage in Stage.search([])}
        hours_default = (project.company_id if project else
                         (order.company_id if order else self.env.company)
                         ).construction_workday_hours or 8.0  # como el envío
        with_library = self.env.context.get('construction_with_library')
        if with_library:
            # Paquete 32, CR-233: el APU del catálogo con el código de uno de la
            # obra o de la venta también se ofrece como APU base.
            in_catalog = lambda recipe: not recipe.project_id and not recipe[  # noqa: E731
                'construction_sale_order_id']
            shadowed = Template.search([
                ('project_id', '=', False), ('construction_sale_order_id', '=', False),
                ('company_id', '=', (company or self.env.company).id)]) - recipes
            catalog = rows['CATALOG'] = {
                'codes': recipes.filtered(in_catalog).mapped('code'), 'APU': [],
                'APU_DETALLE': []}
            recipes += shadowed
        for recipe in recipes.with_context(lang=lang):
            target = catalog if with_library and recipe in shadowed else rows
            # CR-22 e: el rendimiento y las horas de la receta (líneas por
            # cuadrilla), para que el envío recalcule la mano de obra.
            # Paquete 32, CR-233: el de mano de obra y el de los equipos.
            productivity, equipment, crews = recipe._construction_recipe_rates(hours_default)
            target['APU'].append([recipe.code, recipe.name, recipe.uom_id.name or '',
                                  productivity or '', hours_default if productivity else '',
                                  modes.get(recipe.execution_mode, ''),
                                  equipment if equipment != productivity else '',
                                  recipe.construction_base_id.code or ''])
            for line in recipe.line_ids:
                record = line.activity_id or line.product_id
                code = (line.product_id.default_code or line.activity_id.code or
                        'P-%s' % line.product_id.id) if record else ''
                if not code:
                    continue
                kind = 'Herramienta %MO' if line.calc_method == 'pct_labor' else \
                    kinds.get(line.resource_type, 'Material')
                # El nombre sin el código entre corchetes (CR-22 g).
                name = record.name or record.display_name
                uom = line.product_uom_id.name or ''
                # CR-43: el producto del maestro por su nombre, como en LISTAS.
                product = line.product_id if not line.activity_id else False
                pick = '%s · %s' % (product.name, code) if product and \
                    product.default_code == code else ''
                insumos.setdefault(code, [code, name, kind, uom,
                                          line.price_unit or line._construction_default_cost(),
                                          (line.line_currency_id or recipe.currency_id).name,
                                          pick])
                info = insumos[code]
                crew, note = crews.get(line, ('', ''))
                own_rate = crew and line.resource_type == 'equipment' and equipment != productivity
                target['APU_DETALLE'].append([
                    recipe.code, ' · '.join(str(v) for v in (info[2], info[1], info[3], code)),
                    crew if not own_rate else '',
                    line.calc_pct if line.calc_method == 'pct_labor' else '',
                    # El equipo con su rendimiento lleva también su cantidad: es
                    # lo que lee una hoja anterior.
                    line.qty if own_rate or (not crew and line.calc_method != 'pct_labor') else '',
                    line.price_unit or '', stage_names.get(line.stage, line.stage or ''),
                    # El código va al final: en las hojas anteriores es dato.
                    code,
                    # CR-22 g: la receta por nombre, con el código al final.
                    '%s · %s' % (recipe.name, recipe.code),
                    # CR-31 (paquete 4 de CREVAL).
                    self.env._('Sí') if line.is_client_supply else '', note,
                    crew if own_rate else ''])
        for name in ('APU', 'APU_DETALLE') if with_library else ():
            catalog[name] = [dict(zip(ROW_KEYS[name], row)) for row in catalog[name]]
        rows['INSUMOS'] = list(insumos.values())
        if order:
            section = subsection = ''
            # CREVAL 8, CR-69: los títulos de la venta, cada uno antes de la
            # primera partida que cuelga de él.
            titles, pending = set(), []
            for line in order.order_line.sorted(lambda l: (l.sequence, l.id)):
                if line.display_type == 'line_section':
                    section, subsection = line.name, ''
                    pending = [(0, line)]
                    continue
                if line.display_type == 'line_subsection':
                    subsection = line.name
                    pending = [entry for entry in pending if entry[0] == 0] + [(1, line)]
                    continue
                if line.display_type or line.is_downpayment or \
                        line.construction_line_role != 'partida':
                    continue
                task = tasks.filtered(lambda t, l=line: t.sale_line_id == l)[:1]
                item = line.construction_budget_item or ''
                rows['PRESUPUESTO'] += self._construction_budget_title_rows(
                    line, item, pending, titles)
                pending = []
                name = (line.name or '').splitlines()[0]
                if item and name.startswith(item):
                    name = name[len(item):].strip()
                recipe = (line.construction_execution_template_id or
                          task.construction_execution_template_id) if sold else (
                    task.construction_execution_template_id or
                    line.construction_execution_template_id)
                apu = recipe.code or ''
                # Paquete 10, CR-84, punto 8.3: la partida del catálogo de la
                # línea, con su código vigente: «Traer de Odoo» actualiza así
                # las filas propuestas (código definitivo o la partida a la que
                # se unieron).
                catalog = {}
                partida = line['construction_catalog_partida_id'] \
                    if 'construction_catalog_partida_id' in line._fields else False
                if partida:
                    catalog = {
                        'partida_catalog': ' · '.join(filter(None, [
                            partida.name, partida.uom_id.name, partida.code])),
                        'client_description': name,
                        'specialty_catalog': partida.specialty_account_id.name or '',
                        'subspecialty_catalog': partida.group_id.name or '',
                    }
                # Paquete 30, CR-217: la modalidad que escribió presupuestos. En la
                # hoja de la obra manda la de su partida.
                mode = (line.construction_execution_mode or task.construction_execution_mode) \
                    if sold else (task.construction_execution_mode or
                                  line.construction_execution_mode)
                if not mode and self.env.context.get('construction_with_library'):
                    # Vendida y aún sin partida en la obra: la de su APU; con
                    # solo un costo y sin APU es una contrata a todo costo.
                    mode = recipe.execution_mode if recipe else 'full_contract'
                rows['PRESUPUESTO'].append(dict({
                    'item': item, 'specialty': section, 'subspecialty': subsection,
                    'name': name, 'apu': apu,
                    # CR-41: el APU por nombre, con el código al final.
                    'apu_pick': '%s · %s' % (recipe.with_context(lang=lang).name, apu)
                    if apu else '',
                    # D1: sin receta, el costo de la línea (o su precio, si
                    # vino de otro sistema solo con precio por partida).
                    'cost_no_apu': '' if apu else (
                        line.construction_cost_apu or line.price_unit),
                    'cost_apu': line.construction_cost_apu or '',
                    'uom': line.product_uom_id.name or '',
                    'mode': modes.get(mode, ''),
                    'qty_real': line.construction_qty_real or line.product_uom_qty,
                    'qty_slack_pct': line.construction_qty_slack_pct or '',
                    'qty_slack': line.construction_qty_slack or '',
                    'cost_slack_pct': line.construction_cost_slack_pct or '',
                    'cost_slack': line.construction_cost_slack or '',
                    'margin_pct': line.construction_margin_pct or '',
                    'margin': line.construction_margin_amount or '',
                    # Paquete 1.16, M116-05: catálogo de los dos primeros niveles.
                    'specialty_catalog': (line.construction_budget_catalog or ['', ''])[0] or '',
                    'subspecialty_catalog': ((line.construction_budget_catalog or ['', ''])
                                             + [''])[1] or ''}, **catalog))
                # CREVAL, paquete 5, CR-45: lo vendido llega a PLAN aunque la
                # obra aún no tenga su partida.
                if task or item:
                    rows['PLAN'].append([item, name, modes.get(task.construction_execution_mode,
                                                               '') if task else '', '', '', '',
                                         ''])
        # Paquete 14, CR-112: el marco de cada título, si la obra ya lo tiene.
        if self.env.context.get('construction_with_library'):
            rows['FRAMES'] = self._construction_budget_frames(order) if order else {}
            rows['CONTRATAS'] = self._construction_budget_contracts(order) if order else {}
        return rows

    @api.model
    def _construction_budget_contracts(self, order):
        """{ítem: «servicio · código»} de la contrata que la cotización guardó
        de su hoja (paquete 30, CR-219)."""
        lines = order.order_line.filtered(
            lambda l: l.construction_contract_code and l.construction_budget_item)
        names = self._construction_contract_names(
            order.company_id, set(lines.mapped('construction_contract_code')))
        return {line.construction_budget_item: '%s · %s' % (
            names.get(line.construction_contract_code, line.construction_contract_code),
            line.construction_contract_code) for line in lines}

    @api.model
    def _construction_contract_names(self, company, codes):
        """{código: nombre} de los servicios o, sin servicio, de las
        actividades de contrata."""
        domain = lambda name: [(name, 'in', list(codes)),  # noqa: E731
                               ('company_id', 'in', (company.id, False))]
        names = {activity.code: activity.name for activity in
                 self.env['construction.labor.activity'].with_context(active_test=False).search(
                     domain('code'))}
        names.update({product.default_code: product.name for product in
                      self.env['product.product'].with_context(active_test=False).search(
                          domain('default_code'))})
        return names

    @api.model
    def _construction_budget_frames(self, order):
        """{código del título: (inicio, fin)} de los niveles de la obra con
        marco de fechas (paquete 14, CR-111)."""
        result = {}
        for task in self.env['project.task'].search([
                ('sale_line_id', 'in', order.order_line.ids)]):
            ancestors, node = [], task.parent_id
            while node.construction_level:
                ancestors.insert(0, node)
                node = node.parent_id
            codes = budget_code_levels(task.sale_line_id.construction_budget_item or '')[:-1]
            for code, node in zip(codes, ancestors):
                if node.construction_frame_start or node.construction_frame_end:
                    result[code] = (node.construction_frame_start, node.construction_frame_end)
        return result

    @api.model
    def _construction_budget_rows_from_sheets(self, sheets):
        """CREVAL, paquete 5, CR-38, punto 4: las filas de una hoja «Presupuesto
        y plan» (valores calculados, con las claves de _CLAVES ya puestas)
        para rehacerla con la plantilla vigente. Lee cada pestaña por sus
        encabezados, como el envío; el APU y el insumo pasan a elegirse por
        nombre, y la Especialidad y la Sub-especialidad escritas en las filas
        pasan a filas de título (la plantilla 3 las calcula del título)."""
        Wizard = self.env['construction.budget.book.wizard']
        errors = []

        def read(name):
            rows = sheets.get(name) or []
            if not rows:
                return []
            return [{key: value for key, value in row.items() if key != '_row'}
                    for row in Wizard._sheet_rows(rows, name, errors)]

        def text(value):
            return '' if value in (None, False) else str(value).strip()

        values = {'OBRA': [[row[0], row[1]] for row in sheets.get('OBRA') or []
                           if len(row) > 1 and text(row[0])]}
        values['INSUMOS'] = read('INSUMOS')
        names = {text(row.get('code')): row for row in values['INSUMOS']}
        values['APU'] = read('APU')
        apus = {text(row.get('code')): text(row.get('name')) for row in values['APU']}

        def apu_pick(code):
            return '%s · %s' % (apus[code], code) if apus.get(code) else code

        values['APU_DETALLE'] = []
        for row in read('APU_DETALLE'):
            code, apu = text(row.get('code')), text(row.get('apu'))
            insumo = names.get(code)
            if not text(row.get('pick')) and insumo:
                row['pick'] = ' · '.join(text(insumo.get(key)) for key in (
                    'kind', 'name', 'uom', 'code'))
            elif not text(row.get('pick')):
                row['pick'] = code
            row['apu_pick'] = apu_pick(apu) if apu else ''
            values['APU_DETALLE'].append(row)
        partidas, titles = [], set()
        for row in read('PRESUPUESTO'):
            if text(row.get('apu')):
                row['apu_pick'] = apu_pick(text(row['apu']))
            item = text(row.get('item'))
            if item and not text(row.get('apu')) and not text(row.get('uom')) and \
                    text(row.get('qty_real')) in ('', '0') and not text(row.get('cost_no_apu')):
                titles.add(item)
            partidas.append(row)
        values['PRESUPUESTO'] = []
        for row in partidas:
            levels = budget_code_levels(text(row.get('item')))[:-1]
            for depth, field in enumerate(('specialty', 'subspecialty')):
                name = text(row.get(field))
                if depth >= len(levels) or not name or levels[depth] in titles:
                    continue
                code = levels[depth]
                if name.startswith(code + ' '):
                    name = name[len(code):].strip()
                values['PRESUPUESTO'].append({'item': code, 'name': name})
                titles.add(code)
            values['PRESUPUESTO'].append(row)
        # PLAN: sus columnas de dato y el metrado de obra (CR-45).
        plan_rows = sheets.get('PLAN') or []
        values['PLAN'] = []
        if plan_rows:
            header = [text(cell) for cell in plan_rows[0]]
            columns = [header.index(label) if label in header else None
                       for label in PLAN_COLUMNS + ['', '', '', 'Metrado de obra']]
            for row in plan_rows[1:]:
                picked = ['' if index is None or index >= len(row) else row[index]
                          for index in columns]
                if any(text(value) for value in picked):
                    values['PLAN'].append(picked)
        return values

    @api.model
    def _construction_budget_title_rows(self, line, item, pending, titles):
        """CREVAL 8, CR-69: filas de título que van antes de la partida
        ``line``. La línea guarda la ruta de títulos con que se envió la hoja
        de presupuesto (``construction_budget_path``, todos los niveles); sin
        ella (cotización sin hoja de venta), las secciones y subsecciones que
        la preceden (``pending``: [(profundidad, línea)]), con el código que
        da el ítem de la partida. ``titles`` son los ya escritos."""
        result = []

        def clean(code, name):
            name = (name or '').strip()
            if code and name.startswith(code + ' '):
                name = name[len(code):].strip()
            return name

        path = [entry for entry in (line.construction_budget_path or [])
                if isinstance(entry, (list, tuple)) and len(entry) == 2 and entry[0]] \
            if 'construction_budget_path' in line._fields else []
        if path:
            for code, name in path:
                if code not in titles:
                    titles.add(code)
                    result.append({'item': code, 'name': clean(code, name) or code})
            return result
        codes = budget_code_levels(item)[:-1] if item else []
        for depth, title in pending:
            code = codes[depth] if depth < len(codes) else ''
            key = code or ('line', title.id)
            if key in titles:
                continue
            titles.add(key)
            result.append({'item': code, 'name': clean(code, title.name)})
        return result

    @api.model
    def _construction_budget_order_sheets(self, sheets, last):
        """CREVAL, paquete 5, CR-39: INICIO primero y las pestañas en el orden
        de trabajo; LISTAS, REFERENCIAS, _CLAVES e INSTRUCCIONES ocultas."""
        start = self._construction_plan_start_sheet(last) if self.env.context.get(
            'construction_plan_sheet') else self._construction_budget_start_sheet(last)
        sheets = [start] + sheets + [
            self._construction_budget_footer_sheet(last),
            self._construction_budget_control_sheet(last, self.env.company)]
        order = {name: index for index, name in enumerate(BUDGET_SHEET_ORDER)}
        sheets.sort(key=lambda sheet: order.get(sheet['name'], len(order)))
        for sheet in sheets:
            if sheet['name'] in BUDGET_HIDDEN_SHEETS:
                sheet['isVisible'] = False
        return sheets

    @api.model
    def _construction_presupuesto_letters(self):
        """{clave: letra} de PRESUPUESTO; en una hoja copiada, las de sus
        columnas de hoy (el usuario pudo moverlas)."""
        return self.env.context.get('construction_presupuesto_letters') or presupuesto_letters()

    @api.model
    def _construction_plan_columns(self, cells, styles, last, company):
        """CREVAL, paquete 5, CR-45: en PLAN, lo vendido en gris (unidad,
        metrado vendido y APU de PRESUPUESTO, por el ítem), el metrado de obra
        que decide el planificador y el estado de la partida. Las columnas se
        leen por su encabezado."""
        p = self._construction_presupuesto_letters()
        base = len(PLAN_COLUMNS)
        sold = lambda key: ('IF($A{r}="","",IFERROR(XLOOKUP($A{r}&"",PRESUPUESTO!$%s$2:$%s$%s,'
                            'PRESUPUESTO!$%s$2:$%s$%s),""))' % (p['item'], p['item'], last,
                                                              p[key], p[key], last))
        # Un título no tiene unidad ni metrado: la celda vacía se leería 0.
        columns = [
            ('Unidad (calc.)', '=%s&""' % sold('uom'), CALC_STYLE),
            ('Metrado vendido (calc.)', '=IF(%s&""="","",%s)' % (
                sold('qty_real'), sold('qty_real')), CALC_STYLE),
            ('APU vendido (calc.)', '=' + sold('apu'), CALC_STYLE),
            ('Metrado de obra', None, DATA_STYLE),
            ('Estado (calc.)', None, CALC_STYLE),
        ]
        # Paquete 10 de CREVAL, CR-84, punto 11: la partida madre de una
        # subpartida de la obra («02.01» de «02.01.01»), el origen de la fila
        # (venta, obra o fuera de la venta) y la partida del catálogo.
        items = 'PRESUPUESTO!$%s$2:$%s$%s' % (p['item'], p['item'], last)
        # Lo que va antes del último punto del ítem (la posición del último
        # punto sale de sustituirlo por una marca).
        parent = ('IFERROR(LEFT($A{r}&"",FIND("§",SUBSTITUTE($A{r}&"",".","§",'
                  'LEN($A{r}&"")-LEN(SUBSTITUTE($A{r}&"",".",""))))-1),"")')
        mother = _col(base + len(columns))
        columns += [
            (PLAN_MOTHER_HEADER, '=IF(OR($A{r}="",COUNTIF(%s,$A{r}&"")>0),"",IF(COUNTIF(%s,%s)>0,'
             '%s,""))' % (items, items, parent, parent), CALC_STYLE),
            (PLAN_ORIGIN_HEADER, '=IF($A{r}="","",IF(COUNTIF(%s,$A{r}&"")>0,"Venta",IF($%s{r}<>"",'
             '"Obra","Fuera de la venta")))' % (items, mother), CALC_STYLE),
        ]
        if 'partida_catalog' in p:
            columns.append((
                PLAN_CATALOG_HEADER, '=IF($A{r}="","",IFERROR(XLOOKUP(IF($%s{r}<>"",$%s{r},'
                '$A{r}&""),%s,PRESUPUESTO!$%s$2:$%s$%s)&"",""))' % (
                    mother, mother, items, p['partida_catalog'], p['partida_catalog'], last),
                CALC_STYLE))
        letters = {header: _col(base + index) for index, (header, _f, _s) in
                   enumerate(columns)}
        sold_qty, site_qty = letters['Metrado vendido (calc.)'], letters['Metrado de obra']
        state = (
            '=IF($A{r}="","",IF({title}="Título",{title_state},IF($C{r}="","Falta modalidad",'
            'IF(AND({s}{r}<>"",{q}{r}<>"",'
            'IFERROR(VALUE({q}{r}),0)<>IFERROR(VALUE({s}{r}),0)),"Metrado "&TEXT(IFERROR('
            'VALUE({q}{r})/VALUE({s}{r})-1,0),"+0.0%;-0.0%"),IF(AND($E{r}<>"",$F{r}<>"",'
            '$F{r}<$E{r}),"Fecha fuera de orden",{outside})))))'
        ).replace('{s}', sold_qty).replace('{q}', site_qty)
        # Pendiente de la entrega 4: inicio o fin fuera del plazo de la obra
        # (OBRA); las fechas pueden estar escritas como fecha o como texto.
        start, end = ('OBRA!$B$%s' % (OBRA_LABELS.index(label) + 1)
                      for label in ('Inicio de la obra', 'Fin de la obra'))
        day = lambda ref: 'IFERROR(DATEVALUE(%s&""),%s)' % (ref, ref)  # noqa: E731
        outside = (
            'IF(OR(AND($E{r}<>"",%(s)s<>"",%(e1)s<%(s1)s),AND($F{r}<>"",%(e)s<>"",%(f1)s>%(e2)s)),'
            '"Fecha fuera de la obra",{ok})') % {
                's': start, 'e': end, 'e1': day('$E{r}'), 's1': day(start), 'f1': day('$F{r}'),
                'e2': day(end)}
        # Paquete 14, CR-111: fuera del marco de su título (la fila de PLAN
        # con el código de arriba), si el título tiene fechas.
        frame = lambda col: 'IFERROR(XLOOKUP(%s,$A$2:$A$%s,$%s$2:$%s$%s),"")' % (  # noqa: E731
            parent, last, col, col, last)
        in_title = (
            'IF(OR(AND($E{r}<>"",%(s)s<>"",%(e1)s<%(s1)s),AND($F{r}<>"",%(e)s<>"",%(f1)s>%(e2)s)),'
            '"Fecha fuera del título","OK")') % {
                's': frame('E'), 'e': frame('F'), 'e1': day('$E{r}'), 's1': day(frame('E')),
                'f1': day('$F{r}'), 'e2': day(frame('F'))}
        state = state.replace('{outside}', outside.replace('{ok}', in_title)).replace(
            '{title_state}', outside.replace('{ok}', '"Título"')).replace('{title}', sold('state'))
        for index, (header, formula, style) in enumerate(columns):
            letter = _col(base + index)
            cells['%s1' % letter] = header
            styles['%s1' % letter] = style
            text = state if header == 'Estado (calc.)' else formula
            if not text:
                continue
            for row in range(2, last + 1):
                cells['%s%s' % (letter, row)] = text.replace('{r}', str(row))
        state_letter = letters['Estado (calc.)']
        formats = [{'id': 'plan_state', 'ranges': ['%s2:%s%s' % (state_letter, state_letter, last)],
                    'stopIfTrue': False,
                    'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                             'values': ['=AND(%s2<>"",%s2<>"OK",%s2<>"Título")' % (
                                 state_letter, state_letter, state_letter)],
                             'style': {'fillColor': '#FCE5CD'}}},
                   {'id': 'plan_title', 'stopIfTrue': False,
                    'ranges': ['A2:%s%s' % (_col(base + len(columns) - 1), last)],
                    'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                             'values': ['=IFERROR(XLOOKUP($A2&"",%s,PRESUPUESTO!$%s$2:$%s$%s),"")'
                                        '="Título"' % (items, p['state'], p['state'], last)],
                             'style': {'bold': True, 'fillColor': '#DDE4EE'}}}]
        # Paquete 10, CR-84, punto 11.1: el ítem y la partida que bajan de la
        # venta van en gris (no se cambian aquí: el envío conserva lo vendido
        # y avisa); las de la obra y las de fuera de la venta, en blanco.
        origin = letters.get(PLAN_ORIGIN_HEADER)
        if origin:
            formats.append({
                'id': 'plan_sold', 'ranges': ['A2:B%s' % last], 'stopIfTrue': False,
                'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                         'values': ['=$%s2="Venta"' % origin],
                         'style': {'fillColor': '#EEEEEE', 'textColor': '#555555'}}})
        return formats

    @api.model
    def _construction_budget_control_sheet(self, last, company):
        """CREVAL, paquete 5, CR-46: CONTROL vendido frente a planificado,
        partida por partida de PLAN: costo vendido (sin margen, el «Costo
        real» de PRESUPUESTO), costo planificado (metrado de obra × costo
        unitario), diferencia, % y semáforo con el umbral de la compañía."""
        p = self._construction_presupuesto_letters()
        site = _col(len(PLAN_COLUMNS) + 3)
        sold_qty = _col(len(PLAN_COLUMNS) + 1)
        unit = _col(len(PLAN_COLUMNS))
        mother = _col(len(PLAN_COLUMNS) + 5)
        look = lambda key: 'IFERROR(VALUE(XLOOKUP(PLAN!$A{r}&"",PRESUPUESTO!$%s$2:$%s$%s,' \
            'PRESUPUESTO!$%s$2:$%s$%s)),0)' % (p['item'], p['item'], last, p[key], p[key], last)
        threshold = (company.construction_budget_control_pct or 5.0) / 100.0
        # CR-46, punto 3: H e I, el plan de Odoo después del envío (los
        # escribe «Actualizar CONTROL»).
        cells = {'A1': 'Vendido frente a planificado', 'A2': 'Ítem', 'B2': 'Partida',
                 'C2': 'Costo vendido (sin margen)', 'D2': 'Costo planificado',
                 'E2': 'Diferencia', 'F2': '%', 'G2': 'Estado',
                 'H1': CONTROL_PLAN_TITLE, 'H2': CONTROL_PLAN_HEADER,
                 'I2': 'Hoja menos plan de Odoo', 'K2': 'Umbral', 'L2': str(threshold)}
        styles = {'A1': TITLE_STYLE, 'H1': TITLE_STYLE}
        styles.update({'%s2' % c: HEADER_STYLE for c in 'ABCDEFGHIK'})
        title = 'LEFT(PLAN!$%s{r}&"",6)="Título"' % _col(len(PLAN_COLUMNS) + 4)
        for row in range(3, last + 2):
            r = row - 1  # fila de PLAN
            cells.update({
                'A%s' % row: '=IF(PLAN!$A%s="","",PLAN!$A%s&"")' % (r, r),
                'B%s' % row: '=IF($A%s="","",PLAN!$B%s&"")' % (row, r),
                # Un título no tiene costo propio (paquete 14, CR-110).
                'C%s' % row: ('=IF(OR($A{w}="",{title}),"",%s)' % look('cost_real')).replace(
                    '{title}', title).replace(
                    '{w}', str(row)).replace('{r}', str(r)),
                'D%s' % row: ('=IF(OR($A{w}="",{title}),"",IF(PLAN!${s}{r}="",C{w},IFERROR('
                              'VALUE(PLAN!${s}{r}),0)*%s))' % look('unit_cost')).replace(
                    '{title}', title).replace('{w}', str(row)).replace(
                    '{r}', str(r)).replace('{s}', site),
                'E%s' % row: '=IF(OR($A%s="",C%s=""),"",D%s-C%s)' % (row, row, row, row),
                'F%s' % row: '=IF(OR($A%s="",C%s="",C%s=0),"",E%s/C%s)' % (
                    row, row, row, row, row),
                # CR-84, criterio 7: la subpartida se marca, y la partida avisa
                # si el metrado de sus subpartidas no suma el suyo.
                'G%s' % row: (
                    '=IF($A{w}="","",IF({title},"Título",IF(PLAN!${m}{r}<>"","Subpartida",IF(AND('
                    'COUNTIF({mr},$A{w})>0,'
                    'ABS(SUMIF({mr},$A{w},{sr})-{qty})>0.005),"Las subpartidas suman "&TEXT(SUMIF('
                    '{mr},$A{w},{sr}),"0.00")&" de "&TEXT({qty},"0.00")&" "&PLAN!${u}{r},'
                    'IF(ABS(IFERROR(F{w},0))<0.005,"Igual",IF(F{w}<0,'
                    '"Menos de lo vendido",IF(F{w}<=$L$2,'
                    '"Más de lo vendido","Supera el umbral")))))))').replace('{title}', title).replace(
                    '{qty}', 'IFERROR(VALUE(IF(PLAN!${s}{r}="",PLAN!${v}{r},PLAN!${s}{r})),0)'
                ).replace('{mr}', 'PLAN!${m}$2:${m}$%s' % last).replace(
                    '{sr}', 'PLAN!${s}$2:${s}$%s' % last).replace('{w}', str(row)).replace(
                    '{r}', str(r)).replace('{s}', site).replace('{v}', sold_qty).replace(
                    '{m}', mother).replace('{u}', unit),
                'I%s' % row: '=IF(OR($A%s="",H%s=""),"",D%s-H%s)' % (row, row, row, row),
            })
        return {
            'id': 'sheet_control_budget', 'name': 'CONTROL', 'colNumber': 12,
            'rowNumber': last + 10, 'cells': cells, 'styles': styles,
            'formats': {'C3:E%s' % (last + 1): '#,##0.00', 'F3:F%s' % (last + 1): '0.0%',
                        'H3:I%s' % (last + 1): '#,##0.00', 'L2': '0%'},
            'cols': {'1': {'size': 320}, '2': {'size': 140}, '3': {'size': 140},
                     '6': {'size': 150}, '7': {'size': 160}, '8': {'size': 160}},
            'conditionalFormats': [{
                'id': 'control_over', 'ranges': ['G3:G%s' % (last + 1)], 'stopIfTrue': False,
                'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                         'values': ['=OR(G3="Supera el umbral",LEFT(G3,15)="Las subpartidas")'],
                         'style': {'fillColor': '#F6E1E4'}}}],
        }

    @api.model
    def _construction_budget_footer_sheet(self, last):
        """CREVAL, paquete 5, CR-44, punto 1: el pie que verá el cliente,
        todo calculado salvo los porcentajes, que vienen de OBRA; debajo, el
        parcial de cada especialidad con su peso. Mismas reglas que el pie de
        la cotización: gastos generales, imprevistos y utilidad sobre las
        partidas; el descuento sobre su suma."""
        p = self._construction_presupuesto_letters()
        first = self.env.context.get('construction_presupuesto_first', 2)
        rng = lambda key: 'PRESUPUESTO!$%s$%s:$%s$%s' % (  # noqa: E731
            p[key], first, p[key], last)
        pct = lambda label: 'IFERROR(VALUE(OBRA!$B$%s),0)/100' % (  # noqa: E731
            OBRA_LABELS.index(label) + 1)
        rows = [
            ('Partidas con margen', '=SUM(%s)' % rng('subtotal')),
            ('Gastos generales', '=ROUND(B3*%s,2)' % pct('Gastos generales %')),
            ('Imprevistos', '=ROUND(B3*%s,2)' % pct('Imprevistos %')),
            ('Utilidad', '=ROUND(B3*%s,2)' % pct('Utilidad %')),
            ('Subtotal', '=B3+B4+B5+B6'),
            ('Descuento', '=-ROUND(B7*%s,2)' % pct('Descuento %')),
            ('Valor de venta', '=B7+B8'),
            ('IGV', '=ROUND(B9*%s,2)' % pct('IGV %')),
            ('Total', '=B9+B10'),
        ]
        cells = {'A1': 'Pie de presupuesto', 'C2': 'De OBRA'}
        styles = {'A1': TITLE_STYLE}
        for row, (label, formula) in enumerate(rows, start=3):
            cells['A%s' % row] = label
            cells['B%s' % row] = formula
            styles['A%s' % row] = HEADER_STYLE
            styles['B%s' % row] = CALC_STYLE
        for row, label in ((4, 'Gastos generales %'), (5, 'Imprevistos %'), (6, 'Utilidad %'),
                           (8, 'Descuento %'), (10, 'IGV %')):
            cells['C%s' % row] = '=IFERROR(VALUE(OBRA!$B$%s),0)&" %%"' % (
                OBRA_LABELS.index(label) + 1)
        cells.update({'A14': 'Peso por especialidad', 'A15': 'Especialidad', 'B15': 'Parcial',
                      'C15': 'Peso',
                      'A16': '=IFERROR(UNIQUE(FILTER({s},{s}<>"")),"")'.format(
                          s=rng('specialty'))})
        styles.update({'A14': TITLE_STYLE, 'A15': HEADER_STYLE, 'B15': HEADER_STYLE,
                       'C15': HEADER_STYLE})
        formats = {'B3:B11': '#,##0.00', 'B16:B65': '#,##0.00', 'C16:C65': '0.0%'}
        for row in range(16, 66):
            cells['B%s' % row] = '=IF($A{r}="","",SUMIF({s},$A{r},{t}))'.format(
                r=row, s=rng('specialty'), t=rng('subtotal'))
            cells['C%s' % row] = '=IF(OR($A{r}="",$B$3=0),"",B{r}/$B$3)'.format(r=row)
        return {
            'id': 'sheet_pie', 'name': 'PIE DE PRESUPUESTO', 'colNumber': 6, 'rowNumber': 70,
            'cells': cells, 'styles': styles, 'formats': formats,
            'cols': {'0': {'size': 260}, '1': {'size': 140}, '2': {'size': 100}},
        }

    @api.model
    def _construction_budget_start_sheet(self, last):
        """INICIO de la hoja de presupuesto (CR-39): cabecera, ruta con su
        estado calculado por la hoja, «◀ Siguiente» y cuatro indicadores."""
        p = presupuesto_letters()
        state = p['state']
        rng = lambda key: 'PRESUPUESTO!$%s$2:$%s$%s' % (p[key], p[key], last)  # noqa: E731
        states = 'PRESUPUESTO!$%s$2:$%s$%s' % (state, state, last)
        apu = template_letters('APU')
        obra = lambda label: 'OBRA!$B$%s' % (OBRA_LABELS.index(label) + 1)  # noqa: E731
        cells = {
            'A1': 'Hoja de presupuesto', 'A3': 'Obra', 'B3': '=%s&""' % obra('Obra'),
            'A4': 'Cliente', 'B4': '=%s&""' % obra('Cliente'),
            'A5': 'Última validación', 'B5': '=IF(ERRORES!$A$1="","Sin validar",ERRORES!$A$1)',
            'A7': 'Ruta', 'A8': 'Paso', 'B8': 'Qué se hace', 'C8': 'Ir', 'D8': 'Estado',
            'E8': 'Qué falta',
        }
        partidas = 'COUNTIFS(%s,"<>",%s,"<>Título")' % (states, states)
        to_fix = 'COUNTIFS(%s,"<>",%s,"<>OK",%s,"<>Título")' % (states, states, states)
        steps = [
            ('1 · OBRA', 'Moneda, tipo de contrato y porcentajes', 'OBRA',
             'AND(%s<>"",%s<>"")' % (obra('Moneda'), obra('Tipo de contrato')),
             '"Falta la moneda o el tipo de contrato"'),
            ('2 · PRESUPUESTO', 'Títulos, partidas, metrado y APU', 'PRESUPUESTO',
             'AND(%s>0,%s=0)' % (partidas, to_fix),
             'IF(%s=0,"Escriba las partidas",%s&" partidas por corregir (columna Estado)")'
             % (partidas, to_fix)),
            ('3 · APU', 'Cada APU con su detalle', 'APU',
             'COUNTIFS(APU!$%s$2:$%s$%s,0,APU!$%s$2:$%s$%s,"<>")=0' % (
                 apu['Costo unitario'], apu['Costo unitario'], last, apu['code'], apu['code'],
                 last),
             '"Hay APU sin costo: arme su detalle en APU_DETALLE"'),
            ('4 · INSUMOS', 'Precio de cada insumo', 'INSUMOS',
             'TRUE', '""'),
            ('5 · Validar', 'Última validación sin errores', 'ERRORES',
             'AND(LEFT(ERRORES!$A$1,7)="Validad",ISNUMBER(SEARCH("· 0 errores",ERRORES!$A$1)))',
             '"Menú Planificación de obra › Validar"'),
        ]
        for index, (name, what, sheet, condition, missing) in enumerate(steps):
            row = 9 + index
            previous = 'COUNTIF($D$9:D%s,"Falta")=0' % (row - 1) if index else 'TRUE'
            cells.update({
                'A%s' % row: name, 'B%s' % row: what, 'C%s' % row: sheet,
                'D%s' % row: '=IFERROR(IF(%s,"Listo","Falta"),"Falta")' % condition,
                'E%s' % row: '=IF(D{r}<>"Falta","",IF({p},"◀ Siguiente · ","")&{m})'.format(
                    r=row, p=previous, m=missing),
            })
        cells.update({
            'A16': 'Indicadores', 'A17': 'Partidas', 'B17': '=%s' % partidas,
            'A18': 'Por corregir', 'B18': '=%s' % to_fix,
            'A19': 'Costo directo (a costo)', 'B19': '=SUM(%s)' % rng('cost_real'),
            'A20': 'Total con IGV',
            # Paquete 13 de CREVAL, CR-108: el total del pie (con gastos
            # generales, imprevistos, utilidad y descuento).
            'B20': "='PIE DE PRESUPUESTO'!$B$11",
            # CREVAL 8, CR-69: cuántos títulos trae la hoja.
            'A21': 'Títulos', 'B21': '=COUNTIF(%s,"Título")' % states,
        })
        styles = {ref: HEADER_STYLE for ref in ('A3', 'A4', 'A5', 'A8', 'B8', 'C8', 'D8', 'E8',
                                                'A17', 'A18', 'A19', 'A20', 'A21')}
        styles.update({'A1': TITLE_STYLE, 'A7': TITLE_STYLE, 'A16': TITLE_STYLE})
        return {
            'id': 'sheet_inicio', 'name': 'INICIO', 'colNumber': 8, 'rowNumber': 40,
            'cells': cells, 'styles': styles,
            'formats': {'B19': '#,##0.00', 'B20': '#,##0.00'},
            'cols': {'0': {'size': 200}, '1': {'size': 260}, '2': {'size': 120},
                     '3': {'size': 80}, '4': {'size': 380}},
            'conditionalFormats': [
                {'id': 'inicio_ready', 'ranges': ['D9:D13'], 'stopIfTrue': False,
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': ['=D9="Listo"'], 'style': {'fillColor': '#E3F4EC'}}},
                {'id': 'inicio_missing', 'ranges': ['D9:D13'], 'stopIfTrue': False,
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': ['=D9="Falta"'], 'style': {'fillColor': '#F6E1E4'}}},
            ],
        }

    def _construction_plan_sheet(self, plan_rows, rows, last, company):
        """Pestaña PLAN con sus filas de dato y sus columnas calculadas."""
        plan_cells = {'%s1' % _col(i): header for i, header in enumerate(PLAN_COLUMNS)}
        for number, row in enumerate(plan_rows, start=2):
            for i, value in enumerate(row):
                if value not in (None, '', False):
                    plan_cells['%s%s' % (_col(i), number)] = cell_text(value)
        plan_styles = {'%s1' % _col(i): DATA_STYLE for i in range(len(PLAN_COLUMNS))}
        plan_conditional = self._construction_plan_columns(plan_cells, plan_styles, last, company)
        return {'id': 'sheet_plan', 'name': 'PLAN', 'colNumber': 18,
                'rowNumber': rows + 50, 'cells': plan_cells,
                'styles': plan_styles, 'conditionalFormats': plan_conditional,
                # El ítem como texto: «01.01» no se vuelve 1.01 y se encuentra
                # en PRESUPUESTO. Las fechas, siempre como fecha.
                'formats': {'A2:A%s' % last: '@', 'E2:F%s' % last: DATE_FORMAT},
                'panes': {'xSplit': 0, 'ySplit': 1},
                'cols': {'1': {'size': 280}, '2': {'size': 210}, '3': {'size': 160}},
                'dataValidationRules': [{
                    'id': 'plan_mode', 'isBlocking': True,
                    'ranges': ['C2:C%s' % last],
                    'criterion': {'type': 'isValueInList', 'displayStyle': 'arrow',
                                  'values': LISTS['Modalidad']}}]}

    @api.model
    def _construction_presupuesto_sheet(self, partidas, rows, last):
        """Pestaña PRESUPUESTO (CR-18, c; CREVAL, paquete 5, CR-41): ítem y
        partida fijos, lo que escribe el presupuestador y lo que calcula la
        hoja a la vista (costo, precio, parcial, estado y especialidad); las
        holguras, el margen y los catálogos, en el grupo plegable «Holguras y
        margen». Amarillo los datos, gris las fórmulas, que llegan hasta la
        última fila."""
        columns = presupuesto_columns()
        p = presupuesto_letters()
        cells, styles = {}, {}
        for i, (_key, header, kind) in enumerate(columns):
            cells['%s1' % _col(i)] = header
            styles['%s1' % _col(i)] = DATA_STYLE if kind == 'data' else CALC_STYLE
        digits = sheet_digits(self.env)
        for number in range(2, rows + 2):
            index = number - 2
            values = partidas[index] if index < len(partidas) else {}
            for i, content in enumerate(presupuesto_row(values, number, digits=digits)):
                if content:
                    cells['%s%s' % (_col(i), number)] = content
            styles['%s%s' % (p['name'], number)] = WRAP_STYLE
        state = p['state']
        widths = {'item': 62, 'name': 360, 'uom': 44, 'qty_real': 80, 'apu_pick': 200,
                  'cost_no_apu': 80, 'unit_cost': 76, 'price_unit': 80, 'subtotal': 96,
                  'state': 120, 'specialty': 120, 'partida_catalog': 320,
                  'client_description': 320, 'catalog_code': 110, 'save_alias': 90}
        cols = {str(i): {'size': widths.get(key, max(110, 8 * len(header)))}
                for i, (key, header, _kind) in enumerate(columns)}
        money = ['%s2:%s%s' % (p[key], p[key], last) for key in (
            'qty_real', 'cost_no_apu', 'unit_cost', 'price_unit', 'subtotal', 'qty_offered',
            'cost_offered', 'amount_offered', 'cost_real', 'reserve')]
        formats = {'%s2:%s%s' % (p['item'], p['item'], last): '@'}
        formats.update({ref: '#,##0.00' for ref in money})
        keys = [key for key, _header, _kind in columns]
        group_start = keys.index(PRESUPUESTO_GROUP_START)
        apu_pick = template_letters('APU')['Para elegir']
        partida_col = _col(self._construction_partida_list_start()) \
            if 'partida_catalog' in keys and self.env['construction.partida'] \
            ._construction_catalog_active() else False
        # CR-84, punto 14: con la función «Catálogo de partidas» apagada, la
        # hoja funciona como antes: las columnas del catálogo quedan ocultas
        # (la plantilla es la misma; se ven si la función se enciende y la
        # hoja se rehace).
        if not partida_col:
            for index, key in enumerate(keys):
                if key in dict((k, h) for k, h, _t in PRESUPUESTO_CATALOG_COLUMNS):
                    cols[str(index)]['isHidden'] = True
        # CR-84, puntos 8.3 y 8.4: la partida propuesta (escrita fuera de la
        # lista o con código provisional) en violeta; su especialidad,
        # sub-especialidad y unidad en amarillo para completar, y en gris si
        # vienen del catálogo; la descripción para el cliente en amarillo.
        catalog_formats = []
        if partida_col:
            pick, code = p['partida_catalog'], p['catalog_code']
            proposal = '=AND($%s2<>"",OR($%s2="",LEFT($%s2,5)="PROP-"))' % (pick, code, code)
            from_catalog = '=AND($%s2<>"",$%s2<>"",LEFT($%s2,5)<>"PROP-")' % (pick, code, code)
            filled = [p[key] for key in ('specialty_catalog', 'subspecialty_catalog', 'uom')
                      if key in p]
            catalog_formats = [
                {'id': 'PRESUPUESTO_proposal', 'stopIfTrue': False,
                 'ranges': ['%s2:%s%s' % (pick, pick, last), '%s2:%s%s' % (code, code, last)],
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': [proposal], 'style': {'fillColor': '#E6D9F2'}}},
                {'id': 'PRESUPUESTO_proposal_fill', 'stopIfTrue': False,
                 'ranges': ['%s2:%s%s' % (col, col, last) for col in filled],
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': [proposal], 'style': {'fillColor': '#FFF2CC'}}},
                {'id': 'PRESUPUESTO_catalog_fill', 'stopIfTrue': False,
                 'ranges': ['%s2:%s%s' % (col, col, last) for col in filled],
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': [from_catalog], 'style': {'fillColor': '#EEEEEE'}}},
                {'id': 'PRESUPUESTO_client_description', 'stopIfTrue': False,
                 'ranges': ['%s2:%s%s' % (p['client_description'], p['client_description'],
                                          last)],
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': ['=$%s2<>""' % p['name']],
                          'style': {'fillColor': '#FFF2CC'}}},
            ]
        return {
            'id': 'sheet_presupuesto', 'name': 'PRESUPUESTO',
            'colNumber': max(26, len(columns)), 'rowNumber': rows + 50,
            'cells': cells, 'styles': styles,
            'panes': {'xSplit': keys.index('name') + 1, 'ySplit': 1},
            'formats': formats,
            # «Holguras y margen»: plegado; el signo + de la cabecera lo abre.
            'headerGroups': {'ROW': [], 'COL': [
                {'start': group_start, 'end': keys.index('apu'), 'isFolded': True}]},
            'conditionalFormats': [
                {'id': 'PRESUPUESTO_title', 'ranges': ['A2:%s%s' % (_col(len(columns) - 1), last)],
                 'stopIfTrue': False,
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': ['=$%s2="Título"' % state],
                          'style': {'bold': True, 'fillColor': '#EEEEEE'}}},
                {'id': 'PRESUPUESTO_state', 'ranges': ['%s2:%s%s' % (state, state, last)],
                 'stopIfTrue': False,
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': ['=AND(%s2<>"",%s2<>"OK",%s2<>"Título")' % (
                              state, state, state)],
                          'style': {'fillColor': '#F6E1E4'}}},
            ] + catalog_formats,
            'cols': cols,
            'dataValidationRules': [
                {'id': 'PRESUPUESTO_mode', 'isBlocking': True,
                 'ranges': ['%s2:%s%s' % (p['mode'], p['mode'], last)],
                 'criterion': {'type': 'isValueInList', 'displayStyle': 'arrow',
                               'values': LISTS['Modalidad']}},
                # El APU se elige escribiendo parte del nombre (como la
                # receta en APU_DETALLE, CR-22 g).
                {'id': 'PRESUPUESTO_apu_pick', 'isBlocking': False,
                 'ranges': ['%s2:%s%s' % (p['apu_pick'], p['apu_pick'], last)],
                 'criterion': {'type': 'isValueInRange', 'displayStyle': 'arrow',
                               'values': ['APU!$%s$2:$%s$%s' % (apu_pick, apu_pick, last)]}},
            ] + ([
                # CR-84, punto 8.1: la partida del catálogo por nombre o alias,
                # sin rechazar un nombre nuevo (queda como propuesta).
                {'id': 'PRESUPUESTO_partida_catalog', 'isBlocking': False,
                 'ranges': ['%s2:%s%s' % (p['partida_catalog'], p['partida_catalog'], last)],
                 'criterion': {'type': 'isValueInRange', 'displayStyle': 'arrow',
                               'values': ['LISTAS!$%s$2:$%s$%s' % (
                                   partida_col, partida_col, PRODUCT_LIST_ROWS)]}},
                {'id': 'PRESUPUESTO_save_alias', 'isBlocking': False,
                 'ranges': ['%s2:%s%s' % (p['save_alias'], p['save_alias'], last)],
                 'criterion': {'type': 'isValueInList', 'displayStyle': 'arrow',
                               'values': ['Sí']}},
            ] if partida_col else []),
        }

    @api.model
    def _construction_footer_pcts(self, order):
        """Filas de OBRA con los % de gastos generales, imprevistos, utilidad
        y descuento de la cotización (CR-18, d), con 6 decimales (D2): los tres
        primeros sobre las partidas; el descuento, sobre partidas más ellos."""
        lines = order.order_line.filtered(lambda l: not l.display_type and not l.is_downpayment)
        partidas = sum(lines.filtered(
            lambda l: l.construction_line_role == 'partida').mapped('price_subtotal'))
        before_discount = partidas
        amounts = {}
        for role, _label in FOOTER_ROLES:
            amounts[role] = sum(lines.filtered(
                lambda l, r=role: l.construction_line_role == r).mapped('price_subtotal'))
            if role != 'discount':
                before_discount += amounts[role]
        result = []
        for role, label in FOOTER_ROLES:
            base = before_discount if role == 'discount' else partidas
            if not amounts[role] or not base:
                result.append([label, ''])
                continue
            # Paquete 14, CR-110: el porcentaje que se escribió; solo una
            # línea sin él (de otro sistema) lo calcula de su monto.
            written = lines.filtered(
                lambda l, r=role: l.construction_line_role == r)[:1].construction_footer_pct
            pct = abs(written or amounts[role] / base * 100.0)
            result.append([label, round(pct, 6)])
        return result

    @api.model
    def _construction_partida_list_start(self):
        """Primera columna de la lista de partidas en LISTAS: después de las
        listas, las equivalencias y los productos."""
        return len(LISTS) * 2 + 3 + len(PRODUCT_LIST) + 1

    @api.model
    def _construction_partida_rows(self, company, partner=None):
        """Paquete 10, CR-84, punto 8.1: partidas aprobadas y propuestas del
        catálogo y una fila por alias («alias → partida · und · código»), con
        la especialidad, la sub-especialidad, la unidad y la descripción
        sugerida que el complemento escribe al elegir. Los alias de otro
        cliente no van."""
        Partida = self.env['construction.partida']
        if not Partida._construction_catalog_active():
            return []
        partidas = Partida.search([('company_id', '=', company.id),
                                   ('state', 'in', ('approved', 'proposed'))])
        commercial = partner.commercial_partner_id if partner else False
        rows = []
        for partida in partidas:
            label = ' · '.join(filter(None, [partida.name, partida.uom_id.name, partida.code]))
            common = [partida.specialty_account_id.name or '', partida.group_id.name or '',
                      partida.uom_id.name or '']
            state = dict(partida._fields['state'].selection)[partida.state]
            recipe = partida.recipe_id
            apu = '%s · %s' % (recipe.name, recipe.code) if recipe.code else ''
            rows.append([label] + common + [partida.name, state, apu])
            for alias in partida.alias_ids:
                if alias.partner_id and commercial and alias.partner_id != commercial:
                    continue
                if alias.partner_id and not commercial:
                    continue
                rows.append(['%s → %s' % (alias.name, label)] + common + [alias.name, state, apu])
        return rows[:PRODUCT_LIST_ROWS - 1]

    @api.model
    def _construction_product_rows(self, company):
        """CREVAL, paquete 5, CR-43: productos del maestro con código para
        elegir el insumo por nombre (pestaña LISTAS), en el orden de
        ``PRODUCT_LIST``. El tipo es el de la última línea de APU que usa el
        producto (o Servicio o Material por el tipo de producto); el precio,
        el costo vigente del maestro, como «Actualizar insumos», con la fecha
        en que se leyó."""
        lang = 'es_PE' if 'es_PE' in dict(self.env['res.lang'].get_installed()) \
            else self.env.lang
        products = self.env['product.product'].with_company(company).with_context(
            lang=lang).search([('default_code', '!=', False),
                               ('company_id', 'in', (company.id, False))],
                              order='name, id', limit=PRODUCT_LIST_ROWS - 1)
        kinds = {'material': 'Material', 'labor': 'Mano de obra', 'equipment': 'Equipo',
                 'contract': 'Subcontrato', 'service': 'Servicio', 'production': 'Material'}
        used = {}
        for line in self.env['construction.execution.template.line'].search(
                [('product_id', 'in', products.ids)], order='id desc'):
            used.setdefault(line.product_id.id, 'Herramienta %MO' if line.calc_method ==
                            'pct_labor' else kinds.get(line.resource_type, 'Material'))
        today = fields.Date.to_string(fields.Date.context_today(self))
        source = self.env._('Maestro de productos')
        return [['%s · %s' % (product.name, product.default_code), product.name,
                 product.default_code,
                 used.get(product.id) or ('Servicio' if product.type == 'service'
                                          else 'Material'),
                 product.uom_id.name or '', product.standard_price,
                 company.currency_id.name, today, source]
                for product in products]

    @api.model
    def _construction_obra_sheet(self, rows, days_off=(), role='sale'):
        """OBRA: campo y valor y, debajo, los días no laborables de la obra. En la
        hoja de planificación los porcentajes del pie son de consulta (paquete
        22, CR-170)."""
        obra_cells, obra_styles = {}, {}
        given = {row[0]: row[1] for row in rows}
        for index, label in enumerate(OBRA_LABELS, start=1):
            obra_cells['A%s' % index] = label
            obra_styles['A%s' % index] = HEADER_STYLE
            obra_styles['B%s' % index] = DATA_STYLE
            if label in OBRA_FORMULAS:
                obra_cells['B%s' % index] = OBRA_FORMULAS[label]
                obra_styles['B%s' % index] = CALC_STYLE
            elif given.get(label) not in (None, ''):
                obra_cells['B%s' % index] = cell_text(given[label])
            if label in OBRA_NOTES:
                obra_cells['C%s' % index] = OBRA_NOTES[label]
            if role == 'plan' and label in FOOTER_LABELS:
                obra_styles['B%s' % index] = CALC_STYLE
                obra_cells['C%s' % index] = FOOTER_NOTE
        obra_cells['A%s' % DAYS_OFF_ROW] = DAYS_OFF_LABEL
        obra_cells['A%s' % (DAYS_OFF_ROW + 1)] = 'Fecha'
        obra_cells['B%s' % (DAYS_OFF_ROW + 1)] = 'Motivo'
        obra_styles['A%s' % DAYS_OFF_ROW] = TITLE_STYLE
        obra_styles['A%s:B%s' % (DAYS_OFF_ROW + 1, DAYS_OFF_ROW + 1)] = HEADER_STYLE
        obra_styles['A%s:B%s' % (DAYS_OFF_FIRST, DAYS_OFF_LAST)] = DATA_STYLE
        for number, (day, reason) in enumerate(
                list(days_off)[:DAYS_OFF_LAST - DAYS_OFF_FIRST + 1], start=DAYS_OFF_FIRST):
            obra_cells['A%s' % number] = cell_text(day)
            if reason:
                obra_cells['B%s' % number] = cell_text(reason)
        # Paquete 13 de CREVAL, CR-108: Moneda, Tipo de contrato y Formato de
        # impresión se eligen de una lista.
        currencies = self.env['res.currency'].search([('active', '=', True)]).mapped('name')
        obra_rules = []
        for label, options in (('Moneda', currencies),
                               ('Tipo de contrato', LISTS['Tipo de contrato']),
                               ('Formato de impresión', LISTS['Formato de impresión']),
                               *((self._fields[name].string, [
                                   label for _value, label in self._fields[name].selection])
                                 for name in ('construction_work_week',
                                              'construction_holiday_mode'))):
            row = OBRA_LABELS.index(label) + 1
            obra_rules.append({
                'id': 'OBRA_%s' % row, 'isBlocking': True, 'ranges': ['B%s' % row],
                'criterion': {'type': 'isValueInList', 'displayStyle': 'arrow',
                              'values': options}})
        return {'id': 'sheet_obra', 'name': 'OBRA', 'colNumber': 4, 'rowNumber': 60,
                       'cells': obra_cells, 'styles': obra_styles,
                       'cols': {'0': {'size': 260}, '1': {'size': 260}, '2': {'size': 330}},
                       # Paquete 14, CR-112: las fechas, siempre como fecha.
                       'formats': dict(
                           {'B%s' % (OBRA_LABELS.index(label) + 1): DATE_FORMAT
                            for label in ('Fecha', 'Inicio de la obra', 'Fin de la obra',
                                          'Fin contractual')},
                           **{'A%s:A%s' % (DAYS_OFF_FIRST, DAYS_OFF_LAST): DATE_FORMAT}),
                       # CR-162: el fin de la obra, en ámbar si pasa del contrato.
                       'conditionalFormats': [{
                           'id': 'OBRA_contract_end', 'ranges': ['B15'],
                           'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                                    'values': ['=AND($B$15<>"",$B$17<>"",$B$15>$B$17)'],
                                    'style': {'fillColor': '#FCE5CD', 'textColor': '#8A4B08'}}}],
                       'dataValidationRules': obra_rules}

    @api.model
    def _construction_list_cells(self):
        """Los valores válidos y las equivalencias de unidades de LISTAS."""
        list_cells = {}
        for column, (title, items) in enumerate(LISTS.items()):
            list_cells['%s1' % _col(column * 2)] = title
            for number, item in enumerate(items, start=2):
                list_cells['%s%s' % (_col(column * 2), number)] = item
        alias_col = len(LISTS) * 2
        list_cells['%s1' % _col(alias_col)] = 'Escrito como'
        list_cells['%s1' % _col(alias_col + 1)] = 'Unidad'
        for number, alias in enumerate(self.env['construction.uom.alias'].search([]), start=2):
            list_cells['%s%s' % (_col(alias_col), number)] = alias.name
            list_cells['%s%s' % (_col(alias_col + 1), number)] = alias.uom_id.name
        return list_cells

    @api.model
    def _construction_supplier_rows(self):
        """Filas de la lista de contratistas: todos los proveedores y una holgura
        para los que se agreguen con la hoja ya creada."""
        low, spare, high = SUPPLIER_LIST_ROWS
        count = self.env['res.partner'].search_count([('supplier_rank', '>', 0)])
        return min(max(low, count + spare), high)

    @api.model
    def _construction_references_sheet(self, project, company):
        """(REFERENCIAS, listas de Odoo): las listas vivas de la hoja."""
        reference_lists = [
            ('1', 'Actividades', 'construction.labor.activity', ['code', 'name', 'uom_id'], 0,
             300, [['company_id', 'in', [company.id, False]]], 'code'),
            ('2', 'Unidades y equivalencias', 'construction.uom.alias', ['name', 'uom_id'], 4,
             200, [], 'name'),
            ('3', 'Contratistas', 'res.partner', ['name', 'vat', 'construction_sheet_name'], 7,
             self._construction_supplier_rows(), [['supplier_rank', '>', 0]], 'name'),
            ('4', 'Productos', 'product.product',
             ['default_code', 'display_name', 'uom_id', 'standard_price'], 10, 2000,
             [['default_code', '!=', False], ['company_id', 'in', [company.id, False]]],
             'default_code'),
        ]
        ref_cells, ref_styles, lists = {}, {}, {}
        for list_id, title, model, columns, start, count, domain, order_by in reference_lists:
            ref_cells['%s1' % _col(start)] = title
            ref_styles['%s1' % _col(start)] = TITLE_STYLE
            for offset, field in enumerate(columns):
                col = _col(start + offset)
                ref_cells['%s2' % col] = '=ODOO.LIST.HEADER(%s,"%s")' % (list_id, field)
                ref_styles['%s2' % col] = HEADER_STYLE
                for row in range(1, count + 1):
                    ref_cells['%s%s' % (col, row + 2)] = '=ODOO.LIST(%s,%s,"%s")' % (
                        list_id, row, field)
            lists[list_id] = {'id': list_id, 'name': title, 'model': model, 'columns': columns,
                              'domain': domain, 'context': {},
                              'orderBy': [{'name': order_by, 'asc': True}], 'fieldMatching': {}}
        ref_cells['P1'] = 'Especialidades'
        ref_styles['P1'] = TITLE_STYLE
        # Las etapas del perfil de la obra (paquete 1.16, M116-01).
        stage_labels = [stage._label() for stage in
                        self.env['construction.stage']._offered_stages(project)]
        for number, label in enumerate(stage_labels, start=3):
            ref_cells['P%s' % number] = label
        return {'id': 'sheet_referencias', 'name': 'REFERENCIAS', 'colNumber': 26,
                       'rowNumber': 2010, 'cells': ref_cells, 'styles': ref_styles}, lists

    @api.model
    def _construction_errors_sheet(self):
        return {'id': 'sheet_errores', 'name': 'ERRORES', 'colNumber': 8, 'rowNumber': 300,
                       'cells': {'A2': 'Hoja', 'B2': 'Fila', 'C2': 'Columna', 'D2': 'Mensaje',
                                 'E2': 'Tipo', 'F2': 'Ir'},
                       'styles': {'%s2' % c: HEADER_STYLE for c in 'ABCDEF'},
                       'cols': {'3': {'size': 700}}}

    @api.model
    def _construction_sheet_version(self):
        return SPREADSHEET_VERSION

    @api.model
    def _construction_sheet_styles(self):
        return {str(HEADER_STYLE): {'bold': True, 'fillColor': '#DDE4EE'},
                       str(TITLE_STYLE): {'bold': True, 'fontSize': 12},
                       str(CALC_STYLE): {'bold': True, 'fillColor': '#D9D9D9'},
                       str(DATA_STYLE): {'bold': True, 'fillColor': '#FFF2CC'},
                       str(WRAP_STYLE): {'wrapping': 'wrap'},
                # Encabezado de una semana del CRONOGRAMA.
                '6': {'bold': True, 'fillColor': '#1F3864', 'textColor': '#FFFFFF',
                      'fontSize': 8}}

    @api.model
    def _construction_budget_spreadsheet_data(self, order=None, project=None, values=None):
        """Datos de la hoja de presupuesto y plan, con lo que ya hay en Odoo
        (o con ``values``, las filas de una hoja anterior que se actualiza:
        INSUMOS, APU y APU_DETALLE pueden venir como {clave: valor})."""
        if values is None:
            values = self._construction_budget_rows(order, project)
        company = (project.company_id if project else False) or \
            (order.company_id if order else False) or self.env.company
        # CREVAL, paquete 5, CR-43: días de un precio antiguo en INSUMOS.
        price_days = company.construction_budget_price_days or 90
        rows = max((project.construction_spreadsheet_rows if project else 0) or
                   company._construction_sheet_default_rows(),
                   max(len(v) for v in values.values()) + 100)
        last = rows + 1
        sheets = []
        sheets.append({
            'id': 'sheet_instrucciones', 'name': 'INSTRUCCIONES', 'colNumber': 4,
            'rowNumber': 40, 'cells': {'A%s' % (i + 1): text for i, text in
                                       enumerate(INSTRUCTIONS) if text},
            'styles': {'A1': TITLE_STYLE}, 'cols': {'0': {'size': 900}}})
        sheets.append(self._construction_obra_sheet(values['OBRA'], values.get('DAYS_OFF') or ()))
        letters_by_sheet = {}
        # CR-43: la lista de productos va en LISTAS, después de las unidades.
        product_start = len(LISTS) * 2 + 3
        stage_count = len(self.env['construction.stage']._offered_stages(project))
        key_columns = {}
        for name in ('INSUMOS', 'APU', 'APU_DETALLE', 'PRESUPUESTO'):
            data_headers, calc_headers = sheet_headers(name)
            if name == 'PRESUPUESTO':
                # CR-41: las columnas de la plantilla, con su clave.
                key_columns[name] = [
                    (key, i) for i, (key, _header, _kind) in enumerate(presupuesto_columns())
                    if key not in PRESUPUESTO_UNKEYED]
                continue
            keys = data_keys(name)
            letters = {key: _col(i) for i, key in enumerate(keys)}
            calc_letters = {header: _col(len(data_headers) + i)
                            for i, header in enumerate(calc_headers)}
            key_columns[name] = [(key, i) for i, key in enumerate(keys)]
            for header, letter in calc_letters.items():
                key = CALCULATED_KEYS.get((name, header))
                if key:
                    letters[key] = letter
                    key_columns[name].append((key, len(data_headers) + calc_headers.index(header)))
            letters_by_sheet[name] = (letters, calc_letters)
        # Letras de las otras pestañas para las fórmulas ({i:}, {a:}, {d:}).
        others = {prefix: dict(letters_by_sheet[sheet][0], **letters_by_sheet[sheet][1])
                  for prefix, sheet in (('i', 'INSUMOS'), ('a', 'APU'), ('d', 'APU_DETALLE'))}
        others['d']['parcial'] = others['d']['Parcial (calc.)']
        for name in ('INSUMOS', 'APU', 'APU_DETALLE'):
            data_headers, calc_headers = sheet_headers(name)
            letters, calc_letters = letters_by_sheet[name]
            cells, styles = {}, {}
            for i, header in enumerate(data_headers + calc_headers):
                cells['%s1' % _col(i)] = header
                styles['%s1' % _col(i)] = DATA_STYLE if i < len(data_headers) else CALC_STYLE
            # Los datos llegan en el orden de ROW_KEYS; cada uno va a la
            # columna de su clave (las calculadas no se escriben).
            data_letters = {key: letters[key] for key in data_keys(name)}
            for number, row in enumerate(values[name], start=2):
                pairs = row.items() if isinstance(row, dict) else zip(ROW_KEYS[name], row)
                for key, value in pairs:
                    if key in data_letters and value not in (None, '', False):
                        cells['%s%s' % (data_letters[key], number)] = cell_text(value)
            for header, formula in CALCULATED.get(name, []):
                column = calc_letters[header]
                template = formula.replace('{n}', str(last)).replace(
                    '{pd}', str(price_days)).replace('{pa}', presupuesto_letters()['apu'])
                for key, letter in letters.items():
                    template = template.replace('{c:%s}' % key, letter)
                for calc_header, letter in calc_letters.items():
                    template = template.replace('{x:%s}' % calc_header, letter)
                for prefix, sheet_letters in others.items():
                    for key, letter in sheet_letters.items():
                        template = template.replace('{%s:%s}' % (prefix, key), letter)
                for number in range(2, rows + 2):
                    cells['%s%s' % (column, number)] = template.replace('{r}', str(number))
            rules = []
            for key, values_list in (('kind', LISTS['Tipo de insumo']),
                                     ('mode', LISTS['Modalidad']), ('client_supply', YES_NO)):
                if key in letters:
                    rules.append({'id': '%s_%s' % (name, key), 'isBlocking': True,
                                  'ranges': ['%s2:%s%s' % (letters[key], letters[key], last)],
                                  'criterion': {'type': 'isValueInList', 'displayStyle': 'arrow',
                                                'values': values_list}})
            conditional = []
            if 'product_pick' in letters:
                # CR-43: el producto del maestro, escribiendo parte del nombre;
                # un producto nuevo se escribe a mano en las otras columnas.
                pick = _col(product_start)
                rules.append({'id': 'INSUMOS_product_pick', 'isBlocking': False,
                              'ranges': ['%s2:%s%s' % (letters['product_pick'],
                                                       letters['product_pick'], last)],
                              'criterion': {'type': 'isValueInRange', 'displayStyle': 'arrow',
                                            'values': ['LISTAS!$%s$2:$%s$%s' % (
                                                pick, pick, PRODUCT_LIST_ROWS)]}})
            if name == 'APU_DETALLE':
                # CR-22 g: la receta y el insumo se eligen escribiendo parte
                # del nombre (el desplegable nativo filtra al escribir).
                for key, sheet, letter in (
                        ('apu_pick', 'APU', letters_by_sheet['APU'][1]['Para elegir']),
                        ('pick', 'INSUMOS', letters_by_sheet['INSUMOS'][1]['Para elegir'])):
                    rules.append({'id': 'APU_DETALLE_%s' % key, 'isBlocking': False,
                                  'ranges': ['%s2:%s%s' % (letters[key], letters[key], last)],
                                  'criterion': {'type': 'isValueInRange', 'displayStyle': 'arrow',
                                                'values': ['%s!$%s$2:$%s$%s' % (
                                                    sheet, letter, letter, last)]}})
                # Banda de color al cambiar de receta: las recetas impares de
                # APU en celeste.
                band = calc_letters['Receta n.º (calc.)']
                conditional.append({
                    'id': 'APU_DETALLE_band', 'stopIfTrue': False,
                    'ranges': ['A2:%s%s' % (_col(len(data_headers) + len(calc_headers) - 1),
                                            last)],
                    'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                             'values': ['=ISODD(IFERROR(VALUE($%s2),0))' % band],
                             'style': {'fillColor': BAND_FILL}}})
                if stage_count:
                    rules.append({'id': 'APU_DETALLE_stage', 'isBlocking': False,
                                  'ranges': ['%s2:%s%s' % (letters['stage'], letters['stage'],
                                                           last)],
                                  'criterion': {'type': 'isValueInRange', 'displayStyle': 'arrow',
                                                'values': ['REFERENCIAS!$P$3:$P$%s' % (
                                                    stage_count + 2)]}})
            headers = data_headers + calc_headers
            sheets.append({
                'id': 'sheet_%s' % name.lower(), 'name': name,
                'colNumber': max(26, len(headers)), 'rowNumber': rows + 50,
                'cells': cells, 'styles': styles,
                # Encabezado y primeras columnas inmovilizados (CR-22 g).
                'panes': {'xSplit': 0 if name == 'INSUMOS' else 2, 'ySplit': 1},
                'cols': {str(i): {'size': max(110, 8 * len(header))}
                         for i, header in enumerate(headers)},
                'dataValidationRules': rules,
                'conditionalFormats': conditional,
            })
        sheets.append(self._construction_presupuesto_sheet(values['PRESUPUESTO'], rows, last))
        sheets.append(self._construction_plan_sheet(values['PLAN'], rows, last, company))
        # LISTAS: valores válidos y la tabla de equivalencias de unidades.
        list_cells = self._construction_list_cells()
        alias_col = len(LISTS) * 2
        list_styles = {'%s1' % _col(i): HEADER_STYLE for i in range(alias_col + 2)}
        for offset, (_key, header) in enumerate(PRODUCT_LIST):
            list_cells['%s1' % _col(product_start + offset)] = header
            list_styles['%s1' % _col(product_start + offset)] = HEADER_STYLE
        for number, row in enumerate(self._construction_product_rows(company), start=2):
            for offset, value in enumerate(row):
                if value not in (None, '', False):
                    list_cells['%s%s' % (_col(product_start + offset), number)] = \
                        cell_text(value)
        partida_start = self._construction_partida_list_start()
        if self.env['construction.partida']._construction_catalog_active():
            # Paquete 10, CR-84: la lista de partidas del catálogo y sus alias.
            for offset, (_key, header) in enumerate(PARTIDA_LIST):
                list_cells['%s1' % _col(partida_start + offset)] = header
                list_styles['%s1' % _col(partida_start + offset)] = HEADER_STYLE
            partner = order.partner_id if order else (project.partner_id if project else False)
            for number, row in enumerate(self._construction_partida_rows(company, partner),
                                         start=2):
                for offset, value in enumerate(row):
                    if value not in (None, '', False):
                        list_cells['%s%s' % (_col(partida_start + offset), number)] = \
                            cell_text(value)
        sheets.append({'id': 'sheet_listas', 'name': 'LISTAS',
                       'colNumber': partida_start + len(PARTIDA_LIST) + 1,
                       'rowNumber': PRODUCT_LIST_ROWS, 'cells': list_cells,
                       'styles': list_styles})
        references, lists = self._construction_references_sheet(project, company)
        sheets.append(references)
        sheets.append(self._construction_errors_sheet())
        # Clave interna de cada columna (paquete 1.16, M116-09 y CR-22 d).
        sheets.append(keys_sheet(key_columns, header_style=HEADER_STYLE))
        sheets = self._construction_budget_order_sheets(sheets, last)
        # o-spreadsheet lee el formato de cada zona por su número en
        # ``formats`` (como mobiliario): sin esto, el ítem «01» de PRESUPUESTO
        # se volvía número y los importes de INICIO, PIE y CONTROL quedaban
        # sin formato.
        formats = {}
        for sheet in sheets:
            if sheet.get('formats'):
                sheet['formats'] = {ref: formats.setdefault(text, len(formats) + 1)
                                    for ref, text in sheet['formats'].items()}
        settings = self.env['documents.document']._empty_spreadsheet_data().get('settings', {})
        return {
            'version': SPREADSHEET_VERSION, 'sheets': sheets,
            'styles': self._construction_sheet_styles(),
            'formats': {str(format_id): text for text, format_id in formats.items()},
            'settings': settings, 'lists': lists, 'listNextId': len(lists) + 1,
            'pivots': {}, 'pivotNextId': 1, 'revisionId': 'START_REVISION',
        }


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _construction_spreadsheet_folder(self):
        """Carpeta Presupuestos › <cotización> de Documentos."""
        self.ensure_one()
        Document = self.env['documents.document']
        root = Document.search([('type', '=', 'folder'), ('name', '=', 'Presupuestos'),
                                ('folder_id', '=', False)], limit=1) or Document.create(
            {'type': 'folder', 'name': 'Presupuestos'})
        return Document.search([('type', '=', 'folder'), ('name', '=', self.name),
                                ('folder_id', '=', root.id)], limit=1) or Document.create(
            {'type': 'folder', 'name': self.name, 'folder_id': root.id})

    def action_construction_open_spreadsheet(self):
        """«Hoja de trabajo» de la cotización: la crea en Presupuestos ›
        <cotización> con lo que ya tiene la cotización; después, la abre."""
        self.ensure_one()
        Document = self.env['documents.document']
        document = Document.search([('construction_sale_order_id', '=', self.id),
                                    ('construction_source_id', '=', False),
                                    ('handler', '=', 'spreadsheet')], limit=1)
        if not document:
            project = self.project_id
            data = self.env['project.project']._construction_budget_spreadsheet_data(
                self, project)
            document = Document.create({
                'name': self.env._('Presupuesto y plan · %s', self.name),
                'mimetype': 'application/o-spreadsheet', 'handler': 'spreadsheet',
                'datas': base64.b64encode(json.dumps(data).encode()),
                'folder_id': self._construction_spreadsheet_folder().id,
                'construction_sale_order_id': self.id,
                'construction_project_id': project.id,
                'construction_sheet_kind': 'budget',
                'construction_sheet_layout': BUDGET_LAYOUT,
            })
        return document.action_open_spreadsheet()

    def action_construction_open_budget_sheet(self):
        """CREVAL, paquete 5, CR-47 y CR-38: «Hoja de presupuesto» de la
        cotización: la hoja de presupuesto de venta (o la «Presupuesto y plan»
        de antes, si la cotización ya tiene una). Pulsar dos veces abre la
        misma."""
        document = self._construction_budget_document()
        if not document:
            # sudo: el presupuestador no administra recetas; la hoja nace con
            # la biblioteca y las recetas de la cotización (solo lectura).
            document = self._construction_create_budget_document(
                self.env['project.project'].sudo()._construction_budget_sheet_data(
                    self.sudo(), self.project_id.sudo(), 'sale'))
        return document.action_open_spreadsheet()

    def _construction_budget_document(self):
        """La hoja de presupuesto que ya tiene la cotización."""
        self.ensure_one()
        return self.env['documents.document'].search([
            ('construction_sale_order_id', '=', self.id), ('construction_source_id', '=', False),
            ('construction_budget_role', 'in', ('sale', False)),
            ('handler', '=', 'spreadsheet')], limit=1)

    def _construction_create_budget_document(self, data):
        self.ensure_one()
        # sudo: el presupuestador no administra Documentos; la hoja se crea
        # en Presupuestos › <cotización> y queda a su nombre.
        return self.env['documents.document'].sudo().create({
            'name': self.env._('Presupuesto de venta · %(order)s · %(partner)s',
                               order=self.name,
                               partner=self.partner_id.commercial_partner_id.name or ''),
            'mimetype': 'application/o-spreadsheet', 'handler': 'spreadsheet',
            'datas': base64.b64encode(json.dumps(data).encode()),
            'folder_id': self.sudo()._construction_spreadsheet_folder().id,
            'owner_id': self.env.uid,
            'construction_sale_order_id': self.id,
            'construction_project_id': self.project_id.id,
            'construction_sheet_kind': 'budget',
            'construction_budget_role': 'sale',
            'construction_sheet_layout': SHEET_LAYOUT,
        }).sudo(False)
