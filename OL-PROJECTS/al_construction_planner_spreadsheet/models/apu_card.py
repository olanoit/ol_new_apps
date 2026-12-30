# -*- coding: utf-8 -*-
"""ARMAR APU por fichas (paquete 32 de CREVAL, CR-233): una ficha por APU con su
cabecera, cuatro grupos de recursos y el simulador a la derecha.

La ficha se llena por fórmula desde el APU base (la biblioteca de la compañía,
que vive en APU y APU_DETALLE); lo que se escribe encima vale solo en la hoja.
Cada fila dice qué es en la columna oculta ``row`` y toma sus fórmulas de la
fila plantilla de ese nombre: así una fila insertada nace completa.

El motor marca referencia circular si una fila de mano de obra contiene una
fórmula que lee el subtotal de mano de obra, aunque esa rama no se use: el
«% MO» solo existe en Equipos y herramientas."""
from odoo import api, models

from .budget_sheet import (
    CONTRACT_KIND, FULL, GROUPS, MONEY, OUTSIDE, PCT_KIND, PCT_UOM, QTY, WARN, group_of, number,
    same, text_of,
)
from .project_project import LISTS, TITLE_STYLE, YES_NO
from .sheet_tab import Tab, in_range

GROUP_ROWS = 10
HEAD_ROWS = ('bar', 'base', 'mode', 'stage', 'head')
# Filas de una ficha recién nacida, con la que la separa de la siguiente.
CARD_ROWS = len(HEAD_ROWS) + len(GROUPS) * (GROUP_ROWS + 1) + 1
# Fichas libres que se ofrecen además de las que ya tienen APU.
SPARE_CARDS = 3
PURPLE = {'textColor': '#7030A0'}
BAR, LABEL, INPUT, CALC, HEAD, GROUP, HINT, INPUT_BOLD = range(10, 18)
CARD_STYLES = {
    BAR: {'bold': True, 'fillColor': '#1F3864', 'textColor': '#FFFFFF'},
    LABEL: {'bold': True, 'fillColor': '#EFEFEF'},
    INPUT: {'fillColor': '#FFF2CC'},
    CALC: {'fillColor': '#EFEFEF'},
    HEAD: {'bold': True, 'fillColor': '#E3EAF5', 'wrapping': 'wrap', 'verticalAlign': 'middle'},
    GROUP: {'bold': True, 'fillColor': '#C9D7EB', 'textColor': '#1F3864'},
    HINT: {'textColor': '#666666'},
    INPUT_BOLD: {'bold': True, 'fillColor': '#FFF2CC'},
}
# La columna «Recurso» lleva también la partida, el APU base, la modalidad y la
# etapa de la cabecera. Los encabezados van dentro de cada ficha.
ARMAR = [
    ('insumo', 'Código', 'calc', 100), ('pick', 'Recurso: escriba parte del nombre', 'data', 350),
    ('uom', 'Und', 'calc', 50), ('crew', 'Cuadrilla', 'data', 72),
    ('qty', 'Cantidad', 'data', 82), ('price', 'Precio', 'data', 70),
    ('partial', 'Parcial', 'calc', 82), ('gap', '', 'calc', 14),
    ('sim_crew', 'Cuadrilla simulada', 'data', 82), ('sim_qty', 'Cantidad simulada', 'calc', 82),
    ('sim_partial', 'Parcial simulado', 'calc', 82),
    ('client_supply', 'Suministro del cliente', 'data', 96), ('note', 'Aviso', 'calc', 230),
    ('row', 'Fila', 'hidden', 0), ('slot', 'Orden en el APU base', 'hidden_data', 0),
    ('block', 'Ficha', 'hidden', 0), ('code', 'Código del APU', 'hidden_data', 0),
    ('apu_name', 'Nombre del APU', 'hidden_data', 0),
    ('stage', 'Etapa del recurso', 'hidden_data', 0),
    ('item', 'Ítem', 'hidden', 0), ('apu', 'APU de la ficha', 'hidden', 0),
    ('base', 'APU base', 'hidden', 0), ('at', 'Fila del APU base', 'hidden', 0),
    ('kind', 'Tipo', 'hidden', 0), ('output', 'Rendimiento MO', 'hidden', 0),
    ('output_eq', 'Rendimiento de equipos', 'hidden', 0),
    ('sim_output', 'Rendimiento MO simulado', 'hidden', 0),
    ('sim_output_eq', 'Rendimiento de equipos simulado', 'hidden', 0),
    ('hours', 'Jornada', 'hidden', 0),
    ('rate', 'Horas por unidad', 'hidden', 0), ('rate_eq', 'Horas de equipo por unidad', 'hidden', 0),
    ('sim_rate', 'Horas simuladas', 'hidden', 0),
    ('sim_rate_eq', 'Horas de equipo simuladas', 'hidden', 0),
    ('use', 'Usa lo simulado', 'hidden', 0),
    ('crew_own', 'Cuadrilla en uso', 'hidden', 0), ('crew_sim', 'Cuadrilla simulada en uso', 'hidden', 0),
    ('quantity', 'Cantidad (número)', 'hidden', 0), ('labor', 'Parcial MO', 'hidden', 0),
    ('sim_labor', 'Parcial MO simulado', 'hidden', 0),
    ('labor_total', 'MO de la ficha', 'hidden', 0),
    ('sim_labor_total', 'MO simulada de la ficha', 'hidden', 0),
    ('amount', 'Parcial (número)', 'hidden', 0), ('sim_amount', 'Parcial simulado (número)', 'hidden', 0),
    ('cost', 'Costo de la ficha', 'hidden', 0), ('sim_cost', 'Costo simulado', 'hidden', 0),
    ('manual', 'Precio manual', 'hidden', 0), ('sold', 'Metrado del APU', 'hidden', 0),
    ('items', 'Usado en', 'hidden', 0), ('line_apu', 'Detalle: APU', 'hidden', 0),
    ('key', 'Detalle: APU y tipo', 'hidden', 0),
    ('full_name', 'APU: descripción', 'hidden', 0), ('full_uom', 'APU: unidad', 'hidden', 0),
    ('full_mode', 'APU: modalidad', 'hidden', 0), ('full_stage', 'APU: etapa', 'hidden', 0),
    ('choice', 'APU: para elegir', 'hidden', 0), ('contract', 'APU: contrata', 'hidden', 0),
    ('contract_cost', 'APU: costo de la contrata', 'hidden', 0),
]
# Lo que pasa de una fila a la siguiente dentro de la ficha.
CHAINED = ('block', 'apu', 'base', 'rate', 'rate_eq', 'sim_rate', 'sim_rate_eq', 'use',
           'labor_total', 'sim_labor_total', 'sold', 'items')
# Datos de la cabecera: clave de la ficha → (columna, filas debajo de la barra).
CARD_CELLS = {
    'title': ('pick', 0), 'code': ('code', 0), 'apu_name': ('apu_name', 0),
    'base': ('pick', 1), 'mode': ('pick', 2), 'stage': ('pick', 3),
    'productivity': ('qty', 1), 'equipment_productivity': ('qty', 2),
    'uom': ('partial', 1), 'hours': ('partial', 2),
}
LINE_KEYS = ('pick', 'uom', 'crew', 'qty', 'price', 'client_supply', 'stage', 'note')


class ProjectProject(models.Model):
    _inherit = 'project.project'

    @api.model
    def _construction_sheet_styles(self):
        return dict(super()._construction_sheet_styles(), **{
            str(key): style for key, style in CARD_STYLES.items()})

    # ------------------------------------------------------------------
    # De un APU a su ficha
    # ------------------------------------------------------------------
    @api.model
    def _construction_card(self, entry, insumos, library):
        """La ficha de un APU: ``{'head': {clave: valor}, 'groups': {grupo:
        [{clave: valor}]}}``. Con APU base, solo lleva lo que cambia respecto
        de él: lo demás lo pone la fórmula. Una fila vacía es la del APU base;
        la que ya no va lleva ``pick`` = ``=""``.

        :param library: ``{código: APU de la biblioteca}``.
        """
        code = text_of(entry.get('base'))
        base = library.get(code)
        title = ' · '.join(filter(None, [entry['item'], entry['partida']])) or entry['name']
        head = {
            'title': title, 'code': entry['code'],
            'apu_name': entry['name'] if text_of(entry.get('name')) != entry['partida'] else '',
            'base': '%s · %s' % (base['name'], base['code']) if base else code,
            'uom': '' if entry['item'] else text_of(entry.get('uom')),
            'stage': text_of(entry.get('stage')),
        }
        own_mode = '' if entry['item'] else text_of(entry.get('mode'))
        head['mode'] = own_mode if not base or not same(own_mode, base.get('mode')) else ''
        for key in ('productivity', 'equipment_productivity', 'hours'):
            head[key] = text_of(entry.get(key))
            if base and same(head[key], base.get(key)):
                head[key] = ''
        if base:
            if same(head['stage'], base.get('stage')):
                head['stage'] = ''
            if same(head['uom'], base.get('uom')):
                head['uom'] = ''
            if text_of(base.get('equipment_productivity')) and not text_of(
                    entry.get('equipment_productivity')):
                # Sin rendimiento propio, el de mano de obra.
                head['equipment_productivity'] = text_of(entry.get('productivity'))
        lines = self._construction_card_lines(entry, insumos)
        groups = {group: [] for group in GROUPS}
        based = self._construction_card_lines(base, insumos) if base else groups
        for group in GROUPS:
            left = list(lines[group])
            for origin in based[group]:
                line = next((one for one in left if one['code'] == origin['code']), None)
                if line is None:
                    groups[group].append({'pick': '=""'})
                    continue
                left.remove(line)
                groups[group].append(self._construction_card_changes(line, origin))
            groups[group] += [{key: line[key] for key in LINE_KEYS if line[key]} for line in left]
        return {'head': head, 'groups': groups}

    @api.model
    def _construction_card_changes(self, line, origin):
        """Lo que la obra cambió de un recurso del APU base."""
        changes = {key: line[key] for key in ('crew', 'price', 'client_supply', 'stage', 'note')
                   if line[key] and not same(line[key], origin[key])}
        if line['uom'] != origin['uom']:
            changes['uom'] = line['uom']
        if not line['crew'] and (origin['crew'] or not same(line['qty'], origin['qty'])):
            changes['qty'] = line['qty'] or '0'
        if origin['price'] and not line['price']:
            changes['price'] = line['list_price']
        if origin['client_supply'] and not line['client_supply']:
            changes['client_supply'] = '=""'
        return changes

    @api.model
    def _construction_card_lines(self, entry, insumos):
        """Los recursos de un APU en su grupo, con lo que se ve en la ficha."""
        groups = {group: [] for group in GROUPS}
        for line in entry['lines']:
            code = text_of(line.get('code'))
            insumo = insumos.get(code) or {}
            kind = text_of(insumo.get('kind')) or 'Material'
            pct = text_of(line.get('pct')) or (text_of(line.get('qty')) if kind == PCT_KIND else '')
            crew = '' if pct else text_of(line.get('crew')) or text_of(line.get('equip_crew'))
            price, listed = text_of(line.get('price')), text_of(insumo.get('price'))
            groups[group_of(kind, pct)].append({
                'code': code, 'crew': crew,
                'pick': '%s · %s' % (text_of(insumo.get('name')) or code, code),
                # Un recurso por «% MO» que no es una herramienta lo dice aquí.
                'uom': PCT_UOM if pct and kind != PCT_KIND else '',
                'qty': pct or ('' if crew else text_of(line.get('qty'))),
                'price': '' if pct or same(price, listed) else price, 'list_price': listed,
                'client_supply': text_of(line.get('client_supply')),
                'stage': text_of(line.get('stage')), 'note': text_of(line.get('note'))})
        return groups

    @api.model
    def _construction_card_sizes(self, card):
        """Filas de cada grupo: las diez de siempre o las que pide la ficha."""
        return {group: max(GROUP_ROWS, len(lines)) for group, lines in card['groups'].items()}

    @api.model
    def _construction_cards(self, values, rows):
        """Las fichas de la hoja: una por APU y las libres."""
        library = {entry['code']: entry for entry in values['library']}
        cards = [self._construction_card(entry, values['insumos'], library)
                 for entry in values['blocks']]
        spare = max(SPARE_CARDS, rows // CARD_ROWS - len(cards))
        return cards + [{'head': {}, 'groups': {group: [] for group in GROUPS}}
                        for _index in range(spare)]

    @api.model
    def _construction_card_height(self, card):
        return len(HEAD_ROWS) + 1 + sum(
            size + 1 for size in self._construction_card_sizes(card).values())

    # ------------------------------------------------------------------
    # Las fórmulas, por tipo de fila
    # ------------------------------------------------------------------
    @api.model
    def _construction_card_formulas(self, tab):
        """{tipo de fila: {clave: fórmula o texto}}."""
        partida = lambda key, up='': 'IFERROR(XLOOKUP([item%s],[P.item],[P.%s])&"","")' % (  # noqa: E731
            up, key)
        # En la fila plantilla no hay ficha arriba: sin el MAX se derramaría.
        head = lambda key, at='at': 'INDEX([~U.%s],MAX(1,[%s]))' % (key, at)  # noqa: E731
        base = lambda key: 'INDEX([~D.%s],[at])' % key  # noqa: E731
        given = lambda text, other='""': 'IF(%s="",%s,%s)' % (text, other, text)  # noqa: E731
        total = lambda key, *rows: '+'.join(  # noqa: E731
            'SUMIFS([$%s],[$block],[block],[$row],"%s")' % (key, row) for row in rows)
        chain = {key: '=[%s-]' % key for key in CHAINED}
        rate = lambda output: '=IF([%s]>0,[hours]/[%s],0)' % (output, output)  # noqa: E731
        diff = 'ABS([sim_cost]-[cost])'
        rows = {
            'bar': {
                'insumo': 'Partida', 'price': '="S/ por "&[partial+1]',
                'partial': '=IF([use]=1,[sim_cost],[cost])', 'sim_crew': 'SIMULADOR',
                'sim_partial': '=[sim_cost]',
                'note': '=IF([pick]="","",IF(ROUND({d},2)=0,"Sin diferencia",IF([sim_cost]<[cost],'
                        '"Baja ","Sube ")&TEXT({d},"#,##0.00")&IF([cost]=0,""," ("&TEXT({d}/'
                        '[cost]*100,"0.0")&" %)")))'.replace('{d}', diff),
                'block': '=ROW([pick])', 'item': '=TRIM(TEXTBEFORE([pick]&" · "," · ",1))',
                'apu': '=IF([pick]="","",IF([code]<>"",[code]&"","APU-"&[item]))',
                'base': '=IF([pick+1]="","",TEXTAFTER(" · "&[pick+1]," · ",-1))',
                'at': '=IF([base]="",ROWS([~U.code]),IFERROR(MATCH([base],[~U.code],0),'
                      'ROWS([~U.code])))',
                'output': '=' + number('[qty+1]'),
                'output_eq': '=IF({0}>0,{0},[output])'.format(number('[qty+2]')),
                'sim_output': '=IF({0}>0,{0},[output])'.format(number('[sim_partial+1]')),
                # Sin rendimiento propio de equipos, también se simula con el
                # de mano de obra.
                'sim_output_eq': '=IF({0}>0,{0},IF([output_eq]=[output],[sim_output],'
                                 '[output_eq]))'.format(number('[sim_partial+2]')),
                'hours': '=' + number('[partial+2]'),
                'rate': rate('output'), 'rate_eq': rate('output_eq'),
                'sim_rate': rate('sim_output'), 'sim_rate_eq': rate('sim_output_eq'),
                'use': '=IF([sim_partial+3]="Sí",1,0)',
                'labor_total': '=SUMIF([$block],[block],[$labor])',
                'sim_labor_total': '=SUMIF([$block],[block],[$sim_labor])',
                'cost': '=SUMIF([$block],[block],[$amount])',
                'sim_cost': '=SUMIF([$block],[block],[$sim_amount])',
                'sold': '=SUMIFS([P.qty_real],[P.apu],[apu],[P.mode_eff],"<>%s")' % FULL,
                'items': '=IFERROR(TEXTJOIN(", ",TRUE,FILTER([P.item],([P.apu]=[apu])*'
                         '([P.mode_eff]<>"%s")=1)),"")' % FULL,
                'full_name': '=IF([apu_name]<>"",[apu_name],IF({0}<>"",{0},[pick]&""))'.replace(
                    '{0}', partida('name')),
                'full_uom': '=[partial+1]&""', 'full_mode': '=[pick+2]&""',
                'full_stage': '=[pick+3]&""',
                'choice': '=IF([pick]="","",IF([apu_name]<>"",[apu_name],TEXTAFTER(" · "&[pick],'
                          '" · ",-1))&" · "&[apu])',
                'contract': '=IFERROR(XLOOKUP([apu]&"|%s",[$key],[$insumo])&"","")'
                            % CONTRACT_KIND,
                'contract_cost': '=IF([apu]="",0,SUMIF([$key],[apu]&"|%s",IF([use]=1,'
                                 '[$sim_amount],[$amount])))' % CONTRACT_KIND,
            },
            'base': {
                'insumo': 'APU base', 'uom': 'Rend. M. O.',
                'qty': '=' + given(head('productivity', 'at-')), 'price': 'Unidad',
                'partial': '=IF({0}<>"",{0},{1}&"")'.format(
                    partida('uom', '-'), head('uom', 'at-')),
                'sim_crew': 'Rend. M. O.',
                'note': '=IF([base]="","",IF([at-]=ROWS([~U.code]),"El APU base no está en la hoja",'
                        'IF({0}="","El APU base no tiene rendimiento",IF(ROUND({0},4)='
                        'ROUND({1},4),"Rendimiento del catálogo","Rendimiento del catálogo: "&'
                        'TEXT({0},"#,##0.00")))))'.format(
                            head('productivity', 'at-'), number('[qty]')),
            },
            'mode': {
                'insumo': 'Modalidad',
                'pick': '=IF({0}<>"",{0},{1}&"")'.format(
                    partida('mode', '-2'), head('mode', 'at-2')),
                'uom': 'Rend. equipos',
                'qty': '=' + given(head('equipment_productivity', 'at-2'),
                                   'IF([qty-]="","",[qty-])'),
                'price': 'Jornada (h)',
                'partial': '=' + given(head('hours', 'at-2'), '$%s$1' % tab.letters['hours']),
                'sim_crew': 'Rend. equipos',
            },
            'stage': {
                'insumo': 'Etapa', 'pick': '=%s&""' % head('stage', 'at-3'),
                'uom': 'hh por unidad', 'qty': '=' + total('quantity', 'mo'),
                'sim_crew': '¿Usar lo simulado?',
                'note': '=IF([sim_partial]="Sí","EN USO: el costo es el simulado","")',
            },
            'head': {key: header for key, header, kind, _width in ARMAR[:13]},
        }
        for group, (title, kinds) in GROUPS.items():
            rows['g_' + group] = {
                'insumo': title, 'partial': '=' + total('amount', group),
                'sim_partial': '=' + total('sim_amount', group)}
            crew = base('crew')
            own_qty = given(base('qty'))
            hours, simulated = '[rate]', '[sim_rate]'
            if group == 'eq':
                hours, simulated = '[rate_eq]', '[sim_rate_eq]'
                # Con rendimiento propio, su cuadrilla va en otra columna.
                crew = 'IF(%s<>"",%s,%s)' % (base('equip_crew'), base('equip_crew'), crew)
            pct = '[uom]="%s"' % PCT_UOM
            price = 'IF(AND(ISFORMULA([pick]),{0}<>""),{0},IFERROR(XLOOKUP([insumo],[N.code],' \
                '[N.price]),0))'.format(base('price'))
            uom = 'IFERROR(XLOOKUP([insumo],[N.code],[N.uom])&"","")'
            qty = 'IF(AND([crew]<>"",%s>0),%s*%s,%s)' % (hours, number('[crew]'), hours, own_qty)
            amount, sim_amount = ('[quantity]*%s' % number('[price]'),
                                  '%s*%s' % (number('[sim_qty]'), number('[price]')))
            is_labor = 'IF(OR([kind]="Mano de obra",[kind]="%s"),%%s,0)' % CONTRACT_KIND
            sim_qty = 'IF(AND([crew_sim]<>"",%s>0),%s*%s,[qty])' % (
                simulated, number('[crew_sim]'), simulated)
            if group == 'eq':
                uom = 'IF(OR([kind]="%s",AND(ISFORMULA([pick]),%s<>"")),"%s",%s)' % (
                    PCT_KIND, base('pct'), PCT_UOM, uom)
                qty = 'IF(%s,%s,%s)' % (pct, given(base('pct'), own_qty), qty)
                price = 'IF(%s,"",%s)' % (pct, price)
                sim_qty = 'IF(%s,[qty],%s)' % (pct, sim_qty)
                amount = 'IF(%s,[quantity]/100*[labor_total],%s)' % (pct, amount)
                sim_amount = 'IF(%s,[quantity]/100*[sim_labor_total],%s)' % (pct, sim_amount)
            filled = lambda text, empty='""': '=IF([pick]="",%s,%s)' % (empty, text)  # noqa: E731
            rows[group] = dict({
                'pick': '=%s&""' % base('label'),
                'insumo': filled('TEXTAFTER(" · "&[pick]," · ",-1)'),
                'at': '=IF(OR([base]="",[slot]=""),ROWS([~D.slot]),IFERROR(MATCH([base]&"|%s|"&'
                      '[slot],[~D.slot],0),ROWS([~D.slot])))' % group,
                'kind': filled('IFERROR(XLOOKUP([insumo],[N.code],[N.kind])&"","%s")' % kinds[0]),
                'uom': filled(uom), 'crew': filled(given(crew)), 'qty': filled(qty),
                'price': filled(price), 'partial': filled('[amount]'),
                'sim_qty': filled(sim_qty), 'sim_partial': filled('[sim_amount]'),
                'client_supply': '=IF(AND([pick]<>"",ISFORMULA([pick])),%s&"","")' % base(
                    'client_supply'),
                'crew_own': '=IF(AND([crew]<>"",ISFORMULA([qty]),OR(%s>0,[qty]="")),[crew],"")'
                            % hours,
                'crew_sim': '=IF([sim_crew]<>"",[sim_crew],[crew_own])',
                'quantity': filled(number('[qty]'), '0'),
                'labor': '=0' if group == 'eq' else filled(is_labor % amount, '0'),
                'sim_labor': '=0' if group == 'eq' else filled(is_labor % sim_amount, '0'),
                'amount': filled(amount, '0'), 'sim_amount': filled(sim_amount, '0'),
                'manual': filled('IF(ISFORMULA([price]),IF(ISFORMULA([pick]),%s&"",""),[price])'
                                 % base('price')),
                'line_apu': filled('[apu]'), 'key': filled('[apu]&"|"&[kind]'),
                'note': filled(
                    'IF(AND([base]<>"",NOT(ISFORMULA([pick])),COUNTIFS([~D.apu],[base],[~D.code],'
                    '[insumo])=0),"Agregado en esta obra",IF(AND(%s),"Es «"&[kind]&"»: va en otro '
                    'grupo",IF(AND([crew]<>"",NOT(ISFORMULA([qty]))),"Cantidad escrita: no usa la '
                    'cuadrilla",IF([stage]<>"","Etapa: "&[stage],""))))' % ','.join(
                        '[kind]<>"%s"' % kind for kind in kinds)),
            })
        for name, formulas in rows.items():
            formulas['row'] = '="%s"' % name
            for key, text in chain.items():
                formulas.setdefault(key, text)
        return rows

    # ------------------------------------------------------------------
    # La pestaña
    # ------------------------------------------------------------------
    @api.model
    def _construction_armar_tab(self, rows):
        return Tab('ARMAR APU', 'sheet_armar', ARMAR, 2, rows)

    @api.model
    def _construction_card_styles(self):
        """{tipo de fila: {clave: estilo}}."""
        shown = [column[0] for column in ARMAR[:13] if column[0] != 'gap']
        left = shown[:7]
        styles = {
            'bar': dict.fromkeys(shown, BAR), 'head': dict.fromkeys(shown, HEAD),
            'base': dict(dict.fromkeys(left, LABEL), pick=INPUT_BOLD, qty=INPUT_BOLD,
                         sim_crew=LABEL, sim_qty=LABEL, sim_partial=INPUT_BOLD, note=HINT),
            'mode': dict(dict.fromkeys(left, LABEL), pick=INPUT, qty=INPUT_BOLD,
                         partial=INPUT_BOLD, sim_crew=LABEL, sim_qty=LABEL,
                         sim_partial=INPUT_BOLD),
            'stage': dict(dict.fromkeys(left, LABEL), pick=INPUT, sim_crew=LABEL, sim_qty=LABEL,
                          sim_partial=INPUT_BOLD, note=HINT),
        }
        for group in GROUPS:
            styles['g_' + group] = dict.fromkeys(shown, GROUP)
            styles[group] = dict(dict.fromkeys(shown, CALC), pick=INPUT, crew=INPUT, qty=INPUT,
                                 price=INPUT, client_supply=INPUT)
            if group in ('mo', 'eq'):
                styles[group]['sim_crew'] = INPUT
        return styles

    @api.model
    def _construction_card_formats(self):
        """{tipo de fila: {clave: formato}}."""
        formats = {'bar': dict.fromkeys(('partial', 'sim_partial'), MONEY),
                   'base': dict.fromkeys(('qty', 'sim_partial'), MONEY),
                   'mode': dict.fromkeys(('qty', 'sim_partial'), MONEY),
                   'stage': {'qty': MONEY}}
        for group in GROUPS:
            formats['g_' + group] = dict.fromkeys(('partial', 'sim_partial'), MONEY)
            formats[group] = dict(dict.fromkeys(
                ('crew', 'price', 'partial', 'sim_crew', 'sim_partial'), MONEY),
                qty=QTY, sim_qty=QTY)
        return formats

    @api.model
    def _construction_armar_sheet(self, tabs, values, lists, project, company):
        """ARMAR APU: una ficha por APU y las libres, con sus grupos de filas
        plegados desde la primera fila libre."""
        tab = tabs['A']
        hours = company.construction_workday_hours or 8.0
        formulas = self._construction_card_formulas(tab)
        styles, formats = self._construction_card_styles(), self._construction_card_formats()
        rows, folds, heights = {name: [] for name in formulas}, [], {}
        row = tab.first
        for card in values['cards']:
            for index, name in enumerate(HEAD_ROWS):
                rows[name].append(row + index)
            heights[str(row + HEAD_ROWS.index('head') - 1)] = {'size': 38}
            for key, value in card['head'].items():
                column, down = CARD_CELLS[key]
                tab.put(column, row + down, value)
            row += len(HEAD_ROWS)
            sizes = self._construction_card_sizes(card)
            for group, lines in card['groups'].items():
                rows['g_' + group].append(row)
                for index in range(sizes[group]):
                    at = row + 1 + index
                    rows[group].append(at)
                    tab.put('slot', at, index + 1)
                    for key, value in (lines[index] if index < len(lines) else {}).items():
                        tab.put(key, at, value)
                # Una ficha libre deja a la vista dónde se empieza a escribir.
                used = len(lines) or (0 if card['head'] or group == 'sub' else 1)
                if used < sizes[group]:
                    folds.append({'start': row + used, 'end': row + sizes[group] - 1,
                                  'isFolded': True})
                row += sizes[group] + 1
            row += 1
        for name, texts in formulas.items():
            for key, text in texts.items():
                tab.fill(key, text, tabs, rows[name], name)
            for key, style in styles[name].items():
                tab.styles.update({'%s%s' % (tab.letters[key], at): style for at in rows[name]})
            for key, text in formats.get(name, {}).items():
                tab.formats.update({'%s%s' % (tab.letters[key], at): text for at in rows[name]})
        # Los encabezados van en cada ficha: la fila de las claves queda libre.
        for letter in tab.letters.values():
            tab.cells.pop('%s%s' % (letter, tab.header_row), None)
            tab.styles.pop('%s%s' % (letter, tab.header_row), None)
        tab.cells['A1'] = 'APU por armar'
        tab.cells['B1'] = tab.formula(
            '=IFERROR(TEXTJOIN(", ",TRUE,ARRAY.CONSTRAIN(FILTER([P.unarmed],[P.unarmed]<>""),5,'
            '1)),"ninguna")', 1, tabs)
        tab.cells['%s1' % tab.letters['uom']] = \
            'Morado: viene del catálogo. Negro: cambiado en esta obra.'
        tab.cells['%s1' % tab.letters['hours']] = text_of(hours)
        tab.styles.update({'A1': TITLE_STYLE, 'B1': TITLE_STYLE,
                           '%s1' % tab.letters['uom']: HINT})
        # En la fila de arriba de la primera no puede haber texto: se arrastra.
        purple = lambda rule, first, last, out: {  # noqa: E731
            'id': '%s_%s' % (tab.sheet_id, rule), 'stopIfTrue': False,
            'ranges': ['%s%s:%s%s' % (tab.letters[first], tab.first, tab.letters[last], tab.last)],
            'rule': {'type': 'CellIsRule', 'operator': 'customFormula', 'style': PURPLE,
                     'values': ['=' + tab.formula(
                         'AND([base]<>"",%s,ISFORMULA({0}),{0}<>"")'.replace(
                             '{0}', '%s%s' % (tab.letters[first], tab.first)) % ','.join(
                                 '[row]<>"%s"' % name for name in out), tab.first)]}}
        conditional = [
            purple('from_base', 'pick', 'pick', ['bar']),
            purple('from_base_numbers', 'crew', 'price', ['bar', 'stage']),
            tab.rule('added', ['note'], '[note]="Agregado en esta obra"', OUTSIDE),
            tab.rule('warn', ['note'], 'OR(LEFT([note],6)="EN USO",LEFT([note],4)="Es «",'
                                       'LEFT([note],8)="Cantidad",LEFT([note],9)="Cuadrilla",'
                                       'LEFT([note],11)="El APU base")', WARN),
        ]
        cells = lambda name, key: ['%s%s' % (tab.letters[key], at) for at in rows[name]]  # noqa: E731
        zones = lambda key, names: [  # noqa: E731
            zone for name in names for zone in self._construction_card_zones(
                tab.letters[key], rows[name])]
        stages = len(self.env['construction.stage']._offered_stages(project))
        rules = [
            in_range('ARMAR_title', cells('bar', 'pick'), tabs['K'].ref('picks')
                     if 'K' in tabs else tabs['P'].ref('pick')),
            in_range('ARMAR_base', cells('base', 'pick'), tabs['U'].library('pick')),
            in_range('ARMAR_mode', cells('mode', 'pick'), LISTS['Modalidad']),
            in_range('ARMAR_pick', zones('pick', GROUPS), lists['resource_names']),
            in_range('ARMAR_use', cells('stage', 'sim_partial'), YES_NO),
            in_range('ARMAR_client_supply', zones('client_supply', GROUPS), YES_NO)]
        if stages:
            rules.append(in_range('ARMAR_stage', cells('stage', 'pick'),
                                  'REFERENCIAS!$P$3:$P$%s' % (stages + 2)))
        return tab.data(rows=heights, panes={'xSplit': 0, 'ySplit': 1},
                        headerGroups={'ROW': folds, 'COL': []},
                        conditionalFormats=conditional, dataValidationRules=rules)

    @api.model
    def _construction_card_zones(self, letter, rows):
        """Las filas seguidas de una columna, en una zona."""
        zones, start = [], None
        for index, row in enumerate(rows):
            start = row if start is None else start
            if index + 1 == len(rows) or rows[index + 1] != row + 1:
                zones.append('%s%s:%s%s' % (letter, start, letter, row))
                start = None
        return zones
