# -*- coding: utf-8 -*-
"""El libro de APU y presupuesto sobre las filas de una hoja (paquete 32 de
CREVAL, CR-234): el mismo ítem o código toma el valor del libro, lo que el libro
no trae se conserva y cada pestaña cuenta qué es nuevo, qué cambia, qué queda
igual y qué no se aplica. No escribe nada: la vista previa y la carga usan el
mismo recorrido."""
from datetime import timedelta

from odoo.addons.al_construction_planner.models.common import budget_code_levels, norm
from odoo.addons.al_construction_planner.models.construction_partida import normalize_name
from odoo.addons.al_construction_planner_sale.wizards.budget_book_wizard import (
    KINDS, MODES, OBRA_FIELDS, YES_TEXTS,
)

from .budget_sheet import FROM_PLANNER, FROM_SCHEDULE, OUT_OF_SALE, _sheet_date, text_of
from .excel_cells import item_key
from .project_project import LISTS, OBRA_FORMULAS, OBRA_LABELS
from .project_rows import APART, KINDS as ROW_KINDS, PARTIDA, number_text, row_keys, signature
from .sheet_work import OBRA_DATES, same_value

NEW, CHANGE, SAME, REJECTED = 'new', 'change', 'same', 'rejected'
MODE_LABELS = dict(zip(('own', 'labor_contract', 'full_contract'), LISTS['Modalidad']))
#: Datos de OBRA que salen de la cotización o de la obra.
ORDER_KEYS = ('project', 'customer', 'currency')
#: Columnas de PRESUPUESTO que el libro siempre dice; las otras, solo con dato.
BUDGET_KEYS = ('name', 'uom', 'qty_real', 'mode', 'apu', 'cost_no_apu', 'qty_slack_pct', 'qty_slack',
               'cost_slack_pct', 'cost_slack', 'margin_pct', 'margin')
BUDGET_OPTIONAL = ('partida_catalog', 'client_description', 'specialty_catalog',
                   'subspecialty_catalog', 'start', 'end', 'project')
SCHEDULE_KEYS = ('days', 'start', 'end', 'preds', 'what', 'partida', 'uom')
#: Lo que la hoja CRONOGRAMA del libro agrega a las columnas de Project, por el
#: comienzo de su encabezado.
SCHEDULE_COLUMNS = {'what': 'Qué es', 'partida': 'Partida del catálogo',
                    'confirmed': 'Confirmada', 'other': 'Otra partida',
                    'item': 'Ítem en PRESUPUESTO'}


def is_title(row):
    return not any(text_of(row.get(key)) for key in ('apu', 'uom', 'qty_real', 'cost_no_apu'))


def is_zero(value):
    return text_of(value) in ('', '0', '0.0')


def same_cell(one, other):
    """Como ``same_value``; un porcentaje o un monto vacío es un cero."""
    return same_value(one, other) or (is_zero(one) and is_zero(other))


class BookMerge:
    """Pone un libro leído (``Book``) sobre ``values``, las filas de la hoja.

    :param values: lo que dice la hoja (``_construction_sheet_today``); se modifica.
    :param catalog: códigos de los APU del catálogo de la compañía.
    :param fresh: la hoja aún no existe: todo lo que entra es nuevo.
    """

    def __init__(self, env, role, values, book, catalog, calendar, fresh=False):
        self.env, self.role, self.values, self.book = env, role, values, book
        self.catalog, self.calendar, self.fresh = catalog, calendar, fresh
        self.counts, self.notes, self.rejected = {}, [], {}
        self.dates = self.partida_dates()
        self.in_use = {text_of(row.get('apu')) for row in values['PRESUPUESTO']} - {''}

    def count(self, tab, kind, label='', amount=1):
        counts = self.counts.setdefault(tab, dict.fromkeys((NEW, CHANGE, SAME, REJECTED), 0))
        counts[NEW if self.fresh and kind != REJECTED else kind] += amount
        if kind == REJECTED and label:
            self.rejected.setdefault(tab, []).append(label)

    def run(self):
        sale = self.role == 'sale'
        self.merge_obra()
        if sale:
            self.merge_project()
            self.merge_budget()
        else:
            self.merge_plan()
        self.merge_cards()
        self.merge_prices()
        return self

    # ------------------------------------------------------------------
    # OBRA
    # ------------------------------------------------------------------
    def merge_obra(self):
        """Los datos de OBRA; en la hoja de la obra son de la venta."""
        labels = {norm(label): label for label in OBRA_LABELS}
        aliases = {}
        for label in OBRA_LABELS:
            if OBRA_FIELDS.get(norm(label)):
                aliases.setdefault(OBRA_FIELDS[norm(label)], label)
        given = {row[0]: row[1] for row in self.values['OBRA'] if len(row) > 1}
        for raw, value in self.book['obra']:
            key = OBRA_FIELDS.get(norm(raw).rstrip(':'))
            label = labels.get(norm(raw).rstrip(':')) or aliases.get(key)
            if not key or not label or label in OBRA_FORMULAS:
                continue
            if norm(label) in OBRA_DATES:
                day = _sheet_date(value)
                value = day.isoformat() if day else ''
            before = text_of(given.get(label))
            if not text_of(value) and not before:
                continue
            if same_cell(value, before):
                self.count('OBRA', SAME)
            elif key in ORDER_KEYS or self.role != 'sale':
                if text_of(value):
                    self.count('OBRA', REJECTED, label.lower())
            else:
                self.count('OBRA', CHANGE if before else NEW)
                given[label] = text_of(value)
        if self.role != 'sale':
            return
        self.values['OBRA'] = [[label, value] for label, value in given.items()]
        days = {_sheet_date(row[0]): row for row in self.values.get('DAYS_OFF') or []}
        for day, reason in self.book['days_off']:
            if day not in days:
                days[day] = [day.isoformat(), reason]
                self.count('OBRA', NEW)
        self.values['DAYS_OFF'] = [days[day] for day in sorted(day for day in days if day)]

    # ------------------------------------------------------------------
    # CRONOGRAMA
    # ------------------------------------------------------------------
    def partida_dates(self):
        """``{ítem: {'start', 'end', 'project', 'preds'}}`` de las filas de
        CRONOGRAMA que son cada partida."""
        result, owner = {}, {}
        for row in self.book['schedule']:
            key = item_key(row['item']) if row['item'] else None
            if not key:
                continue
            owner[row['number']] = key
            entry = result.setdefault(key, {'start': '', 'end': '', 'numbers': [], 'links': []})
            entry['start'] = min(filter(None, (entry['start'], row['start'])), default='')
            entry['end'] = max(entry['end'], row['end'] or '')
            entry['numbers'].append(number_text(row['number']))
            entry['links'] += row['links']
        for key, entry in result.items():
            entry['project'] = ', '.join(entry['numbers'])
            entry['preds'] = list(dict.fromkeys(
                owner[link[0]] for link in entry['links'] if owner.get(link[0], key) != key))
        return result

    def merge_project(self):
        """CRONOGRAMA DE PROJECT: las filas del libro con la partida que ya
        eligieron en él. Las que solo tiene la hoja se quedan."""
        rows = self.book['schedule']
        if not rows:
            return
        tab = 'CRONOGRAMA DE PROJECT'
        before = {}
        for old in self.values.get('PROJECT') or []:
            for key in dict.fromkeys((text_of(old.get('key')), text_of(old.get('name_key')))):
                before.setdefault(key, old)
        by_item = {item_key(row['item']): row for row in self.book['partidas'] if row['item']}
        result, taken = [], set()
        for row, (key, name_key) in zip(rows, row_keys(rows)):
            what = row['what'] if row['what'] in ROW_KINDS else ''
            partida = by_item.get(item_key(row['item'])) if row['item'] else None
            label = text_of((partida or {}).get('partida_catalog')) or row['partida']
            parts = label.rsplit(' · ', 2) if label.count(' · ') >= 2 else [label, '', '']
            charged = what in (PARTIDA, APART)
            new = {
                'number': number_text(row['number']), 'name': row['name'], 'level': row['level'],
                'days': row['days'], 'start': row['start'], 'end': row['end'],
                'preds': row['preds'], 'key': key, 'name_key': name_key, 'what': what, 'qty': '',
                'partida': parts[0] if charged else '', 'uom': parts[1] if charged else '',
                'catalog': label if charged and parts[2] else '',
                'confirmed': 'TRUE' if charged and row['confirmed'] else '', 'passed': '',
                'item': text_of(row['item'])}
            if new['item'] and new['confirmed']:
                # Ya está en PRESUPUESTO: la partida viene en el mismo libro.
                new['passed'] = signature(
                    what, new['partida'], new['uom'], row['start'], row['end'])
            old = before.get(key) or before.get(name_key)
            if old:
                taken.add(id(old))
                new['qty'] = text_of(old.get('qty'))
                # La raíz del cronograma se lee «Proyecto»; en el libro, vacía.
                known = dict(old, what=old['what'] if old.get('what') in ROW_KINDS else '')
                changed = any(not same_cell(new[name], known.get(name)) for name in SCHEDULE_KEYS)
                self.count(tab, CHANGE if changed or item_key(new['item'] or '-') != item_key(
                    text_of(old.get('item')) or '-') else SAME)
            else:
                self.count(tab, NEW)
            result.append(new)
        self.values['PROJECT'] = result + [
            old for old in self.values.get('PROJECT') or [] if id(old) not in taken]

    # ------------------------------------------------------------------
    # PRESUPUESTO
    # ------------------------------------------------------------------
    def budget_row(self, row):
        """Una fila del libro con las columnas de la hoja."""
        new = {key: text_of(row.get(key)) for key in BUDGET_KEYS + BUDGET_OPTIONAL}
        new['mode'] = MODE_LABELS.get(MODES.get(norm(new['mode'])), '')
        if new['apu']:
            new['cost_no_apu'] = ''
        dates = self.dates.get(item_key(row['item'])) or {}
        new.update({key: dates.get(key) or '' for key in ('start', 'end', 'project')},
                   item=text_of(row['item']))
        return new

    def merge_budget(self):
        tab, rows = 'PRESUPUESTO · partidas', self.values['PRESUPUESTO']
        by_key = {item_key(row['item']): row for row in rows if text_of(row.get('item'))}
        titles, fresh_titles = {NEW: 0, CHANGE: 0}, []
        for source in self.book['partidas']:
            new, title = self.budget_row(source), is_title(source)
            row = by_key.get(item_key(new['item'])) if new['item'] else None
            if row is None:
                row = dict(new, save_alias=text_of(source.get('save_alias')))
                rows.insert(self.place(rows, new['item']), row)
                by_key[item_key(new['item'])] = row
                kind = NEW
                if title:
                    fresh_titles.append(row)
            else:
                changes = {key: new[key] for key in BUDGET_KEYS
                           if not self.same_budget(key, new[key], row)}
                changes.update({key: new[key] for key in BUDGET_OPTIONAL
                                if new[key] and not same_value(new[key], row.get(key))})
                kind = CHANGE if changes else SAME
                row.update(changes)
                if 'apu' in changes:
                    row['apu_pick'] = ''
                if 'cost_no_apu' in changes:
                    row['unit_cost'] = new['cost_no_apu']
            if not title:
                self.count(tab, kind)
            elif kind in titles:
                titles[kind] += 1
        for row in fresh_titles:
            size = len(budget_code_levels(row['item']))
            inside = [other for other in rows if other is not row and budget_code_levels(
                text_of(other.get('item')))[size - 1:size] == [row['item']]]
            row['start'] = min(filter(None, (text_of(r.get('start')) for r in inside)), default='')
            row['end'] = max((text_of(r.get('end')) for r in inside), default='')
        if any(titles.values()) and not self.fresh:
            self.notes.append(self.env._(
                'Títulos de PRESUPUESTO: %(new)s nuevos y %(change)s que cambian.', **titles))

    def same_budget(self, key, value, row):
        before = row.get(key)
        if key == 'mode' and not value:
            return True
        if key == 'uom':
            return self.book['same_uom'](value, before)
        if key == 'apu':
            before = text_of(before) or text_of(row.get('apu_pick')).split(' · ')[-1]
        return same_cell(value, before)

    @staticmethod
    def place(rows, item):
        """Después de la última fila que va antes por su código."""
        if not item:
            return len(rows)
        def levels(code):
            return [item_key(level[len(up):].lstrip('.')) for up, level in zip(
                [''] + budget_code_levels(code), budget_code_levels(code))]
        wanted, position = levels(item), 0
        for index, row in enumerate(rows, start=1):
            code = text_of(row.get('item'))
            try:
                if not code or levels(code) < wanted:
                    position = index
            except TypeError:
                # Un código con letras no se ordena con los de números.
                continue
        return position

    # ------------------------------------------------------------------
    # CRONOGRAMA de la obra
    # ------------------------------------------------------------------
    def merge_plan(self):
        """Fechas y predecesoras de lo vendido; lo que la venta no tiene entra
        fuera de ella. Lo vendido no cambia."""
        schedule = self.values['CRONOGRAMA']
        sold = {item_key(row['item']): row for row in self.values['PRESUPUESTO']
                if text_of(row.get('item'))}
        planned = {item_key(item): row for item, row in schedule.items()}
        names = {key: text_of(row.get('item')) for key, row in sold.items()}
        names.update({item_key(item): item for item in schedule})
        names.update({item_key(row['item']): text_of(row['item'])
                      for row in self.book['partidas'] if row['item'] and not names.get(
                          item_key(row['item']))})
        for source in self.book['partidas']:
            if not source['item'] or is_title(source):
                continue
            new, key = self.budget_row(source), item_key(source['item'])
            item, dates = names[key], self.plan_dates(key, names)
            row, sale_row = planned.get(key), sold.get(key)
            if sale_row is not None:
                differs = any(not self.same_budget(name, new[name], sale_row) for name in (
                    'name', 'uom', 'qty_real', 'cost_no_apu', 'margin_pct', 'margin'))
                self.count('PRESUPUESTO · partidas', REJECTED if differs else SAME,
                           new['item'] if differs else '')
            if row is None and sale_row is None:
                schedule[item] = dict(
                    dates or {}, item=item, name=new['name'], origin=OUT_OF_SALE, uom=new['uom'],
                    site_qty=new['qty_real'], mode=new['mode'], apu=new['apu'],
                    unit_cost=new['cost_no_apu'], date_source=FROM_PLANNER if dates else '')
                self.count('CRONOGRAMA', NEW)
                continue
            if row is None:
                row = schedule[item] = {'item': item}
            if not dates:
                self.count('CRONOGRAMA', SAME)
                continue
            if all(same_value(value, row.get(name)) for name, value in dates.items()):
                self.count('CRONOGRAMA', SAME)
            elif text_of(row.get('date_source')) == FROM_SCHEDULE or any(
                    code.startswith(item + '.') for code in schedule):
                # Manda el cronograma de la obra o el de sus subpartidas.
                self.count('CRONOGRAMA', REJECTED, item)
            else:
                row.update(dates, confirmed='', date_source=FROM_PLANNER)
                self.count('CRONOGRAMA', CHANGE)

    def plan_dates(self, key, names):
        """``{'fixed', 'days', 'pred'}`` de una partida: con la predecesora de
        la que sale su inicio o, si ninguna lo da, con la fecha fija."""
        entry = self.dates.get(key)
        start = _sheet_date((entry or {}).get('start'))
        if not start:
            return {}
        start = self.calendar.on_or_after(start)
        end = _sheet_date(entry['end']) or start
        pred = next((names[other] for other in entry['preds'] if other in names and (
            finish := _sheet_date(self.dates[other]['end'])) and self.calendar.on_or_after(
                finish + timedelta(days=1)) == start), '')
        return {'fixed': '' if pred else start.isoformat(),
                'days': str(max(self.calendar.count(start, max(start, end)), 1)), 'pred': pred}

    # ------------------------------------------------------------------
    # ARMAR APU
    # ------------------------------------------------------------------
    def merge_cards(self):
        """Una ficha por APU del libro. Con su código en el catálogo, queda
        ligada a él y solo lleva lo que cambia."""
        tab, values = 'ARMAR APU · fichas', self.values
        used = {text_of(row.get('apu')) for row in values['PRESUPUESTO']} | {
            text_of(row.get('apu')) for row in values['CRONOGRAMA'].values()}
        # El que usa una partida es una ficha, aunque salga del catálogo.
        known = {text_of(row['code']): row for row in values['APU']
                 if row.get('block') or text_of(row['code']) in self.in_use}
        lines = {}
        for row in values['APU_DETALLE']:
            lines.setdefault(text_of(row.get('apu')), []).append(row)
        prices = {text_of(row.get('code')): row.get('price') for row in values['INSUMOS']}
        missing = []
        for apu in self.book['apus']:
            code, before = apu['code'], known.get(apu['code'])
            if 'base' not in apu:
                apu['base'] = text_of((before or {}).get('base'))
            elif apu['base'] and apu['base'] not in self.catalog:
                missing.append(code)
                apu['base'] = ''
            if before is None:
                self.count(tab, NEW)
            else:
                mine = self.card_text(dict(before, lines=lines.get(code, [])), prices,
                                      code in used)
                other = self.card_text(apu, dict(prices, **{
                    row['code']: row['price'] for row in self.book['insumos']
                    if not is_zero(row['price'])}), code in used)
                self.count(tab, SAME if mine == other else CHANGE)
            values['APU'] = [row for row in values['APU'] if text_of(row['code']) != code]
            values['APU_DETALLE'] = [
                row for row in values['APU_DETALLE'] if text_of(row.get('apu')) != code]
            values['APU'].append({key: value for key, value in dict(apu, block=True).items()
                                  if key != 'lines'})
            values['APU_DETALLE'] += [dict(line, apu=code, block=True) for line in apu['lines']]
        if missing:
            self.notes.append(self.env._(
                'APU base que no está en el catálogo: la ficha se escribe completa en %s.',
                ', '.join(missing)))

    def card_text(self, entry, prices, used):
        """El APU en una lista comparable: lo que cambia su costo o su ficha."""
        number = lambda value: round(float(value), 6) if not is_zero(value) else 0  # noqa: E731
        rate = number(entry.get('productivity'))
        rate_eq = number(entry.get('equipment_productivity')) or rate
        stage = norm(text_of(entry.get('stage')))
        head = [rate, rate_eq, text_of(entry.get('base')), number(entry.get('hours')) if rate else 0]
        if not used:
            # Con partida, el nombre, la unidad y la modalidad son los de ella.
            head += [normalize_name(text_of(entry.get('name'))), norm(text_of(entry.get('mode')))]
        lines = []
        for line in entry['lines']:
            crew = number(line.get('crew')) or number(line.get('equip_crew'))
            pct, code = number(line.get('pct')), text_of(line.get('code'))
            # El precio de INSUMOS no es propio de la ficha: se cuenta allá.
            price = '' if same_cell(line.get('price'), prices.get(code)) else line.get('price')
            lines.append((
                code, crew, pct, 0 if crew or pct else number(line.get('qty')),
                0 if pct else number(price), norm(text_of(line.get('client_supply'))) in YES_TEXTS,
                norm(text_of(line.get('stage'))) or stage))
        return head + sorted(lines)

    # ------------------------------------------------------------------
    # INSUMOS
    # ------------------------------------------------------------------
    def merge_prices(self):
        tab = 'INSUMOS · precios'
        by_code = {text_of(row.get('code')): row for row in self.values['INSUMOS']}
        for new in self.book['insumos']:
            row = by_code.get(new['code'])
            if row is None:
                self.values['INSUMOS'].append(dict(new, current=new['price']))
                self.count(tab, NEW)
                continue
            other_money = new['currency'] and text_of(row.get('currency')) and norm(
                new['currency']) != norm(text_of(row['currency']))
            if is_zero(new['price']) or (same_value(new['price'], row.get('price'))
                                         and not other_money):
                self.count(tab, SAME)
                continue
            current = row.get('current', row.get('price'))
            row.update(current=current, price=new['price'], quote='' if same_value(
                new['price'], current) else new['price'])
            row.update({key: new[key] for key in ('currency', 'date', 'source') if new[key]})
            self.count(tab, CHANGE)


def kind_label(text):
    """El tipo de insumo, como lo escribe la hoja."""
    labels = {'material': 'Material', 'labor': 'Mano de obra', 'equipment': 'Equipo',
              'contract': 'Subcontrato', 'service': 'Servicio', 'equipment_pct': 'Herramienta %MO'}
    return labels.get(KINDS.get(norm(text)), text)


def merge_schedule(old, new):
    """El cronograma del libro con las filas que solo tenía el de antes: siguen
    con su título y sus vínculos, y con otro número si el suyo ya está tomado."""
    if not old or not old.get('rows'):
        return new
    numbers = {key: row['number'] for row, (key, _name) in zip(new['rows'], row_keys(new['rows']))}
    renamed, kept = {}, []
    following = max(numbers.values(), default=0)
    taken = set(numbers.values())
    for row, (key, _name) in zip(old['rows'], row_keys(old['rows'])):
        if key in numbers:
            renamed[row['number']] = numbers[key]
            continue
        number = row['number']
        if number in taken:
            following = number = max(following, row['number']) + 1
        taken.add(number)
        following = max(following, number)
        renamed[row['number']] = number
        kept.append(dict(row, number=number))
    for row in kept:
        row['parent'] = renamed.get(row['parent']) or False
        row['links'] = [[renamed[link[0]], *link[1:]] for link in row['links']
                        if link[0] in renamed]
    return dict(new, rows=new['rows'] + kept)
