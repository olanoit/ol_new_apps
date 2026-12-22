# -*- coding: utf-8 -*-
"""Celdas de un Excel llenado en obra (paquete 24 de CREVAL, CR-190): fechas
escritas como texto, coma decimal, ítems que Excel volvió número. Python puro."""
import re
from datetime import date, datetime, timedelta

from odoo.addons.al_construction_planner.models.common import budget_code_levels, norm

EXCEL_EPOCH = date(1899, 12, 30)
DATE_FORMATS = ('%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y', '%Y-%m-%d', '%d/%m/%y', '%d-%m-%y')
YES = ('true', 'verdadero', 'si', '1', 'x')
NO = ('false', 'falso', 'no', '0')


class CellError(ValueError):
    """La celda no se entiende; el texto es el motivo que ve la persona."""


def is_blank(value):
    return value is None or (isinstance(value, str) and not value.replace('\xa0', ' ').strip())


def read_number(value):
    """Número de una celda: 360 · «360,5» · «1,234.50» · «1.234,50» · «12 m²» no."""
    if isinstance(value, bool) or isinstance(value, (date, datetime)):
        raise CellError('No es un número.')
    if isinstance(value, (int, float)):
        return round(float(value), 6)
    text = re.sub(r'[\s\xa0]', '', str(value))
    if not re.fullmatch(r'-?\d[\d.,]*', text):
        raise CellError('No es un número.')
    if ',' in text and '.' in text:
        # El último separador es el decimal.
        decimal = max(',.', key=text.rfind)
        text = text.replace('.' if decimal == ',' else ',', '').replace(decimal, '.')
    elif re.fullmatch(r'-?[1-9]\d{0,2}(,\d{3})+', text) or text.count('.') > 1:
        text = text.replace(',', '').replace('.', '')
    else:
        text = text.replace(',', '.')
    try:
        return round(float(text), 6)
    except ValueError:
        raise CellError('No es un número.') from None


def read_date(value):
    """Fecha de una celda: de Excel, su número de serie o escrita como texto."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        # Entre los años 2000 y 2100: otro número no es una fecha.
        if 36526 <= value <= 73050:
            return EXCEL_EPOCH + timedelta(days=int(value))
        raise CellError('No es una fecha.')
    text = str(value).replace('\xa0', ' ').strip()
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(text[:10] if pattern == '%Y-%m-%d' else text, pattern).date()
        except ValueError:
            continue
    raise CellError('No es una fecha.')


def read_flag(value):
    text = norm(str(value))
    if text in YES:
        return True
    if text in NO:
        return False
    raise CellError('Escriba «Sí» o déjela vacía.')


def read_item(value):
    """Código de un ítem como texto. Excel guarda «01.10» escrito a mano como
    1.1 y «01» como 1: se completan los dos dígitos de cada nivel."""
    if isinstance(value, (date, datetime)):
        raise CellError('Excel leyó el ítem como fecha: escríbalo como texto.')
    if isinstance(value, bool):
        raise CellError('No es un ítem.')
    if isinstance(value, (int, float)):
        text = ('%.8f' % value).rstrip('0').rstrip('.')
        whole, _dot, fraction = text.partition('.')
        fraction += '0' * (len(fraction) % 2)
        return whole.zfill(2) + ('.' + fraction if fraction else '')
    text = re.sub(r'[\s\xa0]', '', str(value)).strip('.')
    if not re.fullmatch(r'\d+(\.\d+)*', text):
        raise CellError('No es un ítem.')
    return '.'.join(part.zfill(2) for part in text.split('.'))


def item_key(item):
    """«1.1.01» y «01.01.01» son el mismo ítem."""
    return tuple(int(part) if part.isdigit() else part
                 for part in str(item).strip().rstrip('.').split('.'))


def parent_item(item):
    levels = budget_code_levels(item)
    return levels[-2] if len(levels) > 1 else ''


def next_item(items, parent):
    """Código siguiente de los que cuelgan de ``parent``; no llena los huecos."""
    last, separator, width = 0, '.' if parent else '', 2
    for item in items:
        match = parent_item(item) == parent and re.fullmatch(r'(\.?)(\d+)', item[len(parent):])
        if match:
            separator, width = match[1], len(match[2])
            last = max(last, int(match[2]))
    return '%s%s%s' % (parent, separator, str(last + 1).zfill(width))
