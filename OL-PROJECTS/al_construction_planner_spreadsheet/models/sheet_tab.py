# -*- coding: utf-8 -*-
"""Pestaña de una hoja del planificador descrita por columnas (paquete 14 de
CREVAL, CR-112 y CR-113).

Las fórmulas se escriben con la clave de la columna entre corchetes y no con su
letra, así el orden de las columnas se cambia en un solo lugar:

* ``[qty]``     la celda de la columna en la misma fila;
* ``[qty-]``    la celda de la fila de arriba;
* ``[$qty]``    toda la columna de datos (``$E$3:$E$602``);
* ``[^qty]``    lo que hay encima de la fila (``$E$1:$E4``): una búsqueda que
  incluyera la propia fila sería una referencia circular;
* ``[P.qty]``   toda la columna de otra pestaña (``P``, su prefijo).

Python puro."""
import re

from .sheet_keys import col_letter, sheet_ref

# Estilos de la plantilla (project_project.py).
CALC_STYLE, DATA_STYLE = 3, 4

_TOKEN = re.compile(r'\[([$^])?(?:([A-Z])\.)?([a-z_0-9]+)(-)?\]')


class Tab:
    """Columnas ``[(clave, encabezado, tipo, ancho)]``; ``tipo`` es «data» (la
    escribe la persona), «calc» (la calcula la hoja) o «hidden»/«hidden_data»
    (auxiliar oculta)."""

    def __init__(self, name, sheet_id, columns, header_row=1, rows=600):
        self.name, self.sheet_id, self.columns = name, sheet_id, columns
        self.header_row = header_row
        self.first, self.last = header_row + 1, header_row + rows
        self.letters = {column[0]: col_letter(i) for i, column in enumerate(columns)}
        self.cells, self.styles, self.formats = {}, {}, {}
        self.variants = {}
        # Fila donde empieza lo que llega de ARMAR APU.
        self.block_row = self.first
        for key, header, kind, _width in columns:
            ref = '%s%s' % (self.letters[key], header_row)
            self.cells[ref] = header
            # Amarillo lo escribe la persona y gris lo calcula la hoja: el
            # pegado de un bloque salta las columnas de encabezado gris.
            self.styles[ref] = DATA_STYLE if kind in ('data', 'hidden_data') else CALC_STYLE

    def rng(self, key):
        """Columna de datos sin la pestaña."""
        letter = self.letters[key]
        return '$%s$%s:$%s$%s' % (letter, self.first, letter, self.last)

    def ref(self, key):
        """Columna de datos con la pestaña, para las otras."""
        return '%s!%s' % (sheet_ref(self.name), self.rng(key))

    def zone(self, *keys, first=None):
        """Zonas relativas de las columnas, para listas y formatos."""
        return ['%s%s:%s%s' % (self.letters[key], first or self.first, self.letters[key],
                               self.last) for key in keys]

    def compile(self, text, others=None):
        """Fórmula con las letras puestas y la fila por poner."""
        def token(match):
            mark, prefix, key, above = match.groups()
            if prefix:
                return others[prefix].ref(key)
            letter = self.letters[key]
            if mark == '$':
                return self.rng(key)
            if mark == '^':
                return '$%s$1:$%s\x01' % (letter, letter)
            return '$%s%s' % (letter, '\x01' if above else '\x02')
        return _TOKEN.sub(token, text)

    def fill(self, key, text, others=None, rows=None, variant='row'):
        """Escribe la fórmula en las filas de datos (o en ``rows``), sin pisar
        lo que ya tienen. La fórmula de cada ``variant`` queda además en su
        fila plantilla; con ``variant`` vacío, no."""
        template, letter = self.compile(text, others), self.letters[key]
        if variant:
            self.variants.setdefault(variant, {})[letter] = template
        for row in range(self.first, self.last + 1) if rows is None else rows:
            self.cells.setdefault('%s%s' % (letter, row), template.replace(
                '\x01', str(row - 1)).replace('\x02', str(row)))

    def formula(self, text, row, others=None):
        return self.compile(text, others).replace('\x01', str(row - 1)).replace(
            '\x02', str(row))

    def put(self, key, row, value):
        """Dato de una celda, como texto; el vacío no se escribe."""
        if value not in (None, '', False):
            self.cells['%s%s' % (self.letters[key], row)] = value if isinstance(value, str) \
                else str(value)

    def format(self, text, *keys):
        for zone in self.zone(*keys):
            self.formats[zone] = text

    def rule(self, rule_id, keys, condition, style):
        """Formato condicional por fórmula, escrita para la primera fila."""
        return {'id': '%s_%s' % (self.sheet_id, rule_id), 'ranges': self.zone(*keys),
                'stopIfTrue': False, 'rule': {
                    'type': 'CellIsRule', 'operator': 'customFormula', 'style': style,
                    'values': ['=' + self.formula(condition, self.first)]}}

    def templates(self):
        """{variante: fila plantilla}. Son filas ocultas debajo de los datos con
        las fórmulas de la pestaña: al insertar una fila o al vaciar una celda
        calculada, la hoja las copia de ahí (``row_formulas.js``)."""
        return {variant: self.last + 10 + index * 3
                for index, variant in enumerate(self.variants)}

    def keys(self):
        return [column[0] for column in self.columns]

    def data(self, **extra):
        """La pestaña como la guarda la hoja de cálculo."""
        cols = {}
        for index, (_key, _header, kind, width) in enumerate(self.columns):
            cols[str(index)] = {'size': width or 100}
            if kind.startswith('hidden'):
                cols[str(index)]['isHidden'] = True
        hidden_rows = {}
        for variant, row in self.templates().items():
            hidden_rows[str(row - 1)] = {'isHidden': True}
            for letter, template in self.variants[variant].items():
                self.cells['%s%s' % (letter, row)] = template.replace(
                    '\x01', str(row - 1)).replace('\x02', str(row))
        return dict({
            'id': self.sheet_id, 'name': self.name, 'colNumber': len(self.columns) + 4,
            'rowNumber': self.last + 50, 'cells': self.cells, 'styles': self.styles,
            'formats': self.formats, 'cols': cols, 'rows': hidden_rows}, **extra)


def in_range(rule_id, zones, values, blocking=False):
    """Lista desplegable desde un rango (``values`` es texto) o fija."""
    criterion = {'type': 'isValueInRange', 'displayStyle': 'arrow', 'values': [values]} \
        if isinstance(values, str) else {
            'type': 'isValueInList', 'displayStyle': 'arrow', 'values': values}
    return {'id': rule_id, 'isBlocking': blocking, 'ranges': zones, 'criterion': criterion}
