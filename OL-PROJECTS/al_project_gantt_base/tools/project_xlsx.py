# -*- coding: utf-8 -*-
"""La tabla de tareas con las columnas y la escritura que usa Microsoft Project
al exportar a Excel, sin Odoo."""
import io

import xlsxwriter

from .schedule_engine import FF, FS, SF, SS

SHEET = 'Tabla_Tareas'
LETTERS = {FS: 'FC', SS: 'CC', FF: 'FF', SF: 'CF'}
MONTHS = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
          'septiembre', 'octubre', 'noviembre', 'diciembre')
#: (encabezado, ancho) de las 10 columnas que exporta Project.
COLUMNS = (('Id', 6), ('Activo', 8), ('Modo de tarea', 27), ('Nombre', 62), ('Duración', 11),
           ('Comienzo', 25), ('Fin', 25), ('Predecesoras', 24), ('Nivel de esquema', 10),
           ('Notas', 14))
#: Excel admite hasta 15 niveles de sangría.
MAX_INDENT = 15


def days_text(count):
    return '%s %s' % (count, 'día' if abs(count) == 1 else 'días')


def moment_text(day, end=False):
    """«13 julio 2026 08:00»"""
    return '%s %s %s %s' % (day.day, MONTHS[day.month - 1], day.year, '17:00' if end else '08:00')


def pred_text(source, kind, lag):
    """La predecesora como la escribe Project: «23CC+1 día»."""
    if kind == FS and not lag:
        return str(source)
    text = '%s%s' % (source, LETTERS[kind])
    return '%s%+d %s' % (text, lag, 'día' if abs(lag) == 1 else 'días') if lag else text


def write_table(rows, columns=()):
    """El libro, en bytes.

    :param rows: las filas de ``project_xml.write_project``.
    :param columns: columnas a la derecha: ``{'label', 'width', 'value':
        función de la fila, 'format' (de número)}``.
    """
    output = io.BytesIO()
    # Un nombre que empieza con «=» es texto, no una fórmula.
    book = xlsxwriter.Workbook(output, {
        'in_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False})
    sheet = book.add_worksheet(SHEET)
    head = book.add_format({'bold': True, 'bg_color': '#D9E2F3', 'border': 1,
                            'border_color': '#BFBFBF', 'valign': 'vcenter', 'text_wrap': True})
    formats = {}

    def style(bold=False, indent=0, number=None):
        key = (bold, indent, number)
        if key not in formats:
            formats[key] = book.add_format({
                'bold': bold, 'indent': indent, 'valign': 'top',
                **({'num_format': number} if number else {})})
        return formats[key]

    headers = list(COLUMNS) + [(column['label'], column['width']) for column in columns]
    for index, (label, width) in enumerate(headers):
        sheet.set_column(index, index, width)
        sheet.write_string(0, index, label, head)
    for line, row in enumerate(rows, start=1):
        bold = bool(row.get('summary'))
        milestone = not bold and not row['days']
        values = [
            row['number'], 'Sí',
            'Programada manualmente' if row.get('manual') else 'Programada automáticamente',
            row['name'], days_text(row['days']), moment_text(row['start'], milestone),
            moment_text(row['end'], True),
            ';'.join(pred_text(*link) for link in row.get('links') or []), row['level'],
            row.get('notes') or '']
        for index, value in enumerate(values):
            sheet.write(line, index, None if value == '' else value,
                        style(bold, min(row['level'] - 1, MAX_INDENT) if index == 3 else 0))
        for index, column in enumerate(columns, start=len(values)):
            value = column['value'](row)
            sheet.write(line, index, None if value in ('', False, None) else value,
                        style(bold, 0, column.get('format')))
    sheet.freeze_panes(1, 4)
    sheet.autofilter(0, 0, len(rows), len(headers) - 1)
    book.close()
    return output.getvalue()
