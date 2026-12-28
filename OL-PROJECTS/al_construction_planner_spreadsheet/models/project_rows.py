# -*- coding: utf-8 -*-
"""Qué es cada fila de un cronograma de Project y cómo pasa a PRESUPUESTO
(paquete 30 de CREVAL, CR-221). Python puro: lo usan la pestaña «CRONOGRAMA DE
PROJECT» y sus pruebas."""
import re
from datetime import date

from odoo.addons.al_construction_planner.models.common import budget_code_levels
from odoo.addons.al_construction_planner.models.construction_partida import normalize_name

PROJECT, TITLE, PARTIDA, APART, ACTIVITY, CONTROL, OUT = (
    'Proyecto', 'Título', 'Partida', 'Partida aparte', 'Actividad', 'Control', 'No va')
#: Lo que se elige en «Qué es».
KINDS = (TITLE, PARTIDA, APART, ACTIVITY, CONTROL, OUT)
#: «Inicio de protocolo», «Fin protocolo…»: controla, no se cobra.
CONTROL_NAME = re.compile(r'^(inicio|inicia|fin|cierre)( de| del)? protocolo\b')
#: Lo que la persona elige en la pestaña y otra carga conserva.
CHOSEN = ('what', 'partida', 'uom', 'qty', 'confirmed', 'catalog', 'passed', 'item')


def text(value):
    return '' if value is None or value is False else str(value).strip()


def number_text(value):
    """12.0 → «12»: los números de fila llegan de la hoja con decimales."""
    try:
        return '%g' % float(value)
    except (TypeError, ValueError):
        return text(value)


def row_keys(rows):
    """``[(clave, clave por nombre)]`` de cada fila: la de Project si el archivo
    la trae; si no, su título, su nombre y cuántas veces se repite ahí."""
    names, seen, result = {row['number']: row['name'] for row in rows}, {}, []
    for row in rows:
        base = '%s|%s' % (normalize_name(names.get(row.get('parent')) or ''),
                          normalize_name(row['name']))
        seen[base] = seen.get(base, 0) + 1
        by_name = '%s|%s' % (base, seen[base])
        result.append(('uid:%s' % row['uid'] if row.get('uid') else by_name, by_name))
    return result


def project_rows(data, resolve, previous=()):
    """Las filas de la pestaña, con lo que propone el sistema o lo que la
    persona ya eligió en la carga anterior.

    :param data: lo leído del archivo (``construction.schedule.file``).
    :param resolve: ``resolve(row)`` → ``({'name', 'uom', 'label'} o None,
        ¿segura?)``, la partida de una fila que se cobra.
    :param previous: las filas de la pestaña de la carga anterior.
    """
    rows, root = data['rows'], data['root']
    template = any(row.get('partida_id') or row.get('partida') or row.get('qty') for row in rows)
    parents = {row['number']: row.get('parent') for row in rows}
    marked = {row['number'] for row in rows
              if template and (row.get('partida_id') or row.get('partida') or row.get('qty'))}
    used = {}
    for row in rows:
        if row['number'] in marked and row.get('partida_id'):
            used[row['partida_id']] = used.get(row['partida_id'], 0) + 1

    def under_partida(number):
        number = parents.get(number)
        while number:
            if number in marked:
                return True
            number = parents.get(number)
        return False

    def proposal(row):
        if row['number'] == root:
            return PROJECT
        if row['number'] in marked:
            return APART if used.get(row.get('partida_id'), 0) > 1 else PARTIDA
        if row['summary']:
            return TITLE
        if not row['days'] or CONTROL_NAME.match(normalize_name(row['name'])):
            return CONTROL
        return PARTIDA

    before = {}
    for old in previous:
        for key in dict.fromkeys((text(old.get('key')), text(old.get('name_key')))):
            if key:
                before.setdefault(key, []).append(old)
    result = []
    for row, (key, name_key) in zip(rows, row_keys(rows)):
        proposed = proposal(row)
        base = dict(
            {name: row[name] for name in ('number', 'name', 'level', 'days', 'start', 'end',
                                          'preds')},
            parent=row.get('parent') or '', key=key, name_key=name_key, proposed=proposed,
            what='', partida='', uom='', catalog='', confirmed=False, qty=row.get('qty') or '',
            passed='', item='')
        olds = before.get(key) or before.get(name_key) or []
        # La misma clave con otro nombre ya no es lo que se confirmó.
        same = [old for old in olds
                if normalize_name(old.get('name')) == normalize_name(row['name'])]
        if olds:
            for old in same or olds:
                kept = dict(base, **{name: old.get(name) or '' for name in CHOSEN})
                kept['qty'] = kept['qty'] or base['qty']
                kept['confirmed'] = bool(old.get('confirmed')) and bool(same)
                result.append(kept)
            continue
        if proposed in (PARTIDA, APART) and not under_partida(row['number']):
            partida, sure = resolve(row)
            # En la plantilla nada se adivina: o es del catálogo o es nueva.
            if partida and (sure or row['number'] not in marked):
                base.update(partida=partida['name'], uom=partida['uom'],
                            catalog=partida['label'], confirmed=bool(sure))
            elif row['number'] in marked:
                # Con metrado y sin partida elegida: es nueva, con su nombre.
                base.update(partida=row['name'], confirmed=True)
        result.append(base)
    return result


def serial(day):
    """El número con que la hoja guarda una fecha."""
    return str((date.fromisoformat(day) - date(1899, 12, 30)).days) if day else ''


def signature(what, partida, uom, start, end):
    """Lo que hace falta pasar otra vez si cambia; la fórmula de «Estado» arma
    el mismo texto."""
    return '|'.join((what, partida, uom, serial(start), serial(end)))


def next_item(parent, siblings, taken):
    """El código que sigue al último hermano, con su misma forma."""
    last = max(siblings, key=lambda code: [int(part) if part.isdigit() else 0
                                           for part in budget_code_levels(code)[-1].split('.')],
               default='')
    match = re.fullmatch(r'(.*?)(\d+)', last)
    head, digits = match.groups() if match else ('%s.' % parent if parent else '', '00')
    number = int(digits)
    while True:
        number += 1
        code = head + str(number).zfill(len(digits))
        if code not in taken:
            return code


def groups_of(rows):
    """Las partidas que salen de la pestaña: ``[{'rows', 'what', 'partida',
    'uom', 'catalog', 'parent', 'qty', 'start', 'end', 'items'}]``. Las filas del
    mismo título con la misma partida son una; «Partida aparte» no se junta, y
    las actividades de debajo van con la suya."""
    groups, by_key, owner = [], {}, None
    for row in rows:
        what = text(row.get('what'))
        if what == ACTIVITY and owner:
            owner['activities'].append(row)
            continue
        if what not in (PARTIDA, APART):
            owner = None
            continue
        key = (number_text(row.get('parent')), normalize_name(text(row.get('partida'))),
               text(row.get('uom')))
        group = by_key.get(key) if what == PARTIDA else None
        if group is None:
            group = {'rows': [], 'activities': [], 'what': what,
                     'partida': text(row.get('partida')), 'uom': text(row.get('uom')),
                     'catalog': text(row.get('catalog')), 'parent': key[0]}
            groups.append(group)
            if what == PARTIDA:
                by_key[key] = group
        group['rows'].append(row)
        owner = group
    for group in groups:
        dated = [row for row in group['rows'] + group['activities']
                 if row.get('start') and row.get('end')]
        group['start'] = min((row['start'] for row in dated), default='')
        group['end'] = max((row['end'] for row in dated), default='')
        amounts = [float(row['qty']) for row in group['rows'] if text(row.get('qty'))]
        group['qty'] = sum(amounts) if amounts else ''
        group['items'] = list(dict.fromkeys(
            text(row.get('item')) for row in group['rows'] if text(row.get('item'))))
    return groups


def passage(rows, budget, catalog):
    """Lo que el botón escribe en PRESUPUESTO.

    :param rows: filas de la pestaña con «Qué es» ya calculado.
    :param budget: filas de PRESUPUESTO ``{'_row', 'item', 'name', 'uom', 'title',
        'catalog', 'project'}``, en orden.
    :param catalog: ``catalog(grupo)`` → ``{'name', 'uom', 'label', 'specialty',
        'group', 'group_code', 'apu', 'whole'}``.
    :return: ``{'updates': [{'row', 'values'}], 'inserts': [{'after', 'values'}],
        'links': [(filas de la pestaña, código)], 'new', 'known', 'titles',
        'joined', 'orphans'}``; ``after`` es la fila de hoy debajo de la que va.
    """
    groups = groups_of(rows)
    names = {number_text(row['number']): text(row.get('name')) for row in rows}
    for group in groups:
        group['record'] = catalog(group)
    # La misma partida en varios pisos o zonas lleva el nombre de su título.
    places = {}
    for group in groups:
        if group['what'] == PARTIDA:
            key = (group['record']['name'], group['record']['uom'])
            places.setdefault(key, set()).add(group['parent'])
    for group in groups:
        record = group['record']
        group['name'] = record['name']
        if group['what'] == PARTIDA and len(places[(record['name'], record['uom'])]) > 1:
            group['name'] = '%s · %s' % (record['name'], names.get(group['parent'], ''))

    # 1. Las que ya están: por el ítem con que pasaron; después, por partida.
    by_item = {text(row['item']): row for row in budget if text(row['item'])}
    free = {id(row): row for row in budget if not row['title'] and text(row['item'])}

    def take(row):
        return free.pop(id(row), None) if row else None
    for group in groups:
        group['target'] = next(filter(None, (take(by_item.get(item))
                                             for item in group['items'])), None)
    for group in groups:
        if group['target']:
            continue
        record = group['record']
        same = [row for row in free.values() if (
            record['label'] and text(row.get('catalog')) == record['label']
            or normalize_name(row['name']) in (
                normalize_name(group['name']), normalize_name(record['name'])))
            and (not text(row['uom']) or normalize_name(row['uom']) == normalize_name(
                record['uom'])) and not text(row.get('project'))]
        same.sort(key=lambda row: normalize_name(row['name']) != normalize_name(group['name']))
        group['target'] = take(same[0]) if same else None

    # 2. Las nuevas, debajo de su especialidad y su sub-especialidad.
    taken, tree = set(by_item), []
    for row in budget:
        if text(row['item']):
            tree.append({'code': text(row['item']), 'name': text(row['name']),
                         'title': row['title'], 'row': row['_row']})
    titles_new = []

    def children(parent):
        size = len(budget_code_levels(parent)) if parent else 0
        return [node for node in tree if len(budget_code_levels(node['code'])) == size + 1
                and (not parent or budget_code_levels(node['code'])[size - 1] == parent)]

    def end_of(parent):
        """La posición después del último de ``parent``, en cualquier nivel."""
        size = len(budget_code_levels(parent))
        inside = [index for index, node in enumerate(tree) if node['code'] == parent or (
            len(budget_code_levels(node['code'])) > size
            and budget_code_levels(node['code'])[size - 1] == parent)]
        return inside[-1] + 1

    def add(parent, name, values, title):
        code = next_item(parent, [node['code'] for node in children(parent)], taken)
        taken.add(code)
        node = {'code': code, 'name': name, 'title': title, 'row': None,
                'values': dict(values, item=code, name=name)}
        tree.insert(end_of(parent) if parent else len(tree), node)
        if title:
            titles_new.append(node)
        return node

    def title(parent, name):
        wanted = normalize_name(name)
        found = next((node for node in children(parent)
                      if node['title'] and normalize_name(node['name']) == wanted), None)
        return found or add(parent, name, {}, True)
    fresh = [group for group in groups if not group['target']]
    order = list(dict.fromkeys(group['record']['specialty'] for group in fresh))
    # Cada título donde aparece por primera vez en el cronograma, no por su código.
    places = [(group['record']['specialty'], group['record']['group']) for group in fresh]
    seen = list(dict.fromkeys(places))
    ranked = sorted(range(len(fresh)), key=lambda index: (
        order.index(places[index][0]), seen.index(places[index]), index))
    for index in ranked:
        group = fresh[index]
        record = group['record']
        under = title('', record['specialty'])
        if record['group']:
            under = title(under['code'], record['group'])
        qty = group['qty'] if group['qty'] != '' else 1 if record['whole'] else ''
        node = add(under['code'], group['name'], {
            'uom': record['uom'], 'qty_real': qty, 'partida_catalog': record['label'],
            'specialty_catalog': record['specialty'], 'subspecialty_catalog': record['group'],
            'client_description': text(group['rows'][0].get('name'))
            if group['what'] == APART else '',
            'apu_pick': record['apu'], 'start': group['start'], 'end': group['end']}, False)
        group['code'] = node['code']
        node['values']['project'] = activity_numbers(group)
    # 3. Los títulos nuevos abarcan lo suyo.
    for node in titles_new:
        size = len(budget_code_levels(node['code']))
        inside = [group for group in fresh if len(budget_code_levels(group['code'])) > size
                  and budget_code_levels(group['code'])[size - 1] == node['code']]
        node['values'].update(
            start=min((group['start'] for group in inside if group['start']), default=''),
            end=max((group['end'] for group in inside if group['end']), default=''))
    updates, inserts, after = [], [], None
    for node in tree:
        if node['row'] is None:
            inserts.append({'after': after, 'values': node['values']})
        else:
            after = node['row']
    for group in groups:
        if group['target']:
            group['code'] = text(group['target']['item'])
            updates.append({'row': group['target']['_row'], 'values': {
                'start': group['start'], 'end': group['end'],
                'project': activity_numbers(group)}})
    joined = [group for group in groups if len(group['rows']) > 1]
    claimed = {group['code'] for group in groups}
    return {
        'updates': updates, 'inserts': inserts, 'groups': groups,
        'new': len(fresh), 'known': len(groups) - len(fresh), 'titles': len(titles_new),
        'joined': joined,
        # Pasó antes desde el cronograma y ya ninguna actividad la nombra.
        'orphans': [row for row in budget if text(row.get('project'))
                    and text(row['item']) not in claimed],
    }


def activity_numbers(group):
    return ', '.join(dict.fromkeys(
        number_text(row['number']) for row in group['rows'] + group['activities']))
