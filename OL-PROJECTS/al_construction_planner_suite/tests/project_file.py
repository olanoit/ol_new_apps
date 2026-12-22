# -*- coding: utf-8 -*-
"""Excel de Project de prueba (paquete 20): el cronograma de un taller de 98
filas, reconstruido con nombres propios, con las tres pestañas que exporta
Project. Cada fila: nivel, días, comienzo, fin y predecesoras."""
import base64
import io
from datetime import date

ROWS = """
1|21|1307|1408
2|21|1307|1408
3|21|1307|1408
4|20|1307|1308
5|1|1307|1307
5|1|1307|1307|5CC
5|0|1307|1307|8CC
5|5|1307|1707|5CC
5|0|1707|1707|8
5|20|1307|1308|8CC
5|20|1307|1308|10CC
5|20|1307|1308|11CC
5|3|1108|1308|12FC-3d
4|20|1407|1408
5|3|1407|1607|6
5|1|1707|1707|15
5|2|1607|1707|8FC-2d
5|2|1607|1707|17CC
5|16|2007|1408
6|2|2007|2107|50
6|1|2107|2107|20FC-1d
6|0|2107|2107|21CC
6|1|2107|2107|20FC-1d
6|2|1308|1408|20FC+12d
4|3|2207|2707
5|0|2207|2207|28CC
5|1|2207|2207|28CC
5|1|2207|2207|20
5|2|2407|2707|28
5|2|2407|2707|28
5|0|2707|2707|30FC-1d
4|12|2707|1408
5|0|2707|2707|34CC
5|12|2707|1408|30FC-1d
5|12|2707|1408|30FC-1d
5|0|1408|1408|34FC-1d
4|3|1008|1208
5|3|1008|1208|34FC-5d
5|1|1208|1208|35FC-3d
5|3|1008|1208|34FC-5d
5|0|1208|1208|40FC-1d
5|0|1208|1208|40FC-1d
3|8|1507|2707
4|6|1507|2207
5|5|1507|2107|15CC+1d
5|1|2207|2207|45
5|1|2207|2207|45
4|7|1507|2407
5|5|1507|2107|15CC+1d
5|3|1507|1707|6FC+1d
5|1|2407|2407|50FC+3d
5|1|2407|2407|50FC+3d
4|5|1507|2107
5|4|1507|2007|49CC
5|4|1607|2107|54FC-3d
4|3|2207|2707
5|1|2207|2207|46CC
5|0|2207|2207|57CC
5|2|2407|2707|52FC-1d
5|0|2707|2707|59FC-1d
3|18|1507|1308
4|5|0308|1008
5|5|0308|1008|70FC+2d
5|0|1008|1008|63FC-1d
5|0|1008|1008|63FC-1d
5|0|1008|1008|63FC-1d
5|0|1008|1008|63FC-1d
4|11|1707|0508
5|0|1707|1707|70CC
5|6|1707|2707|17FC-1d
5|2|0408|0508|63CC+1d
5|0|2707|2707|70FC-1d
5|3|3007|0308|70
5|0|0308|0308|73FC-1d
4|8|1507|2707
5|3|2207|2707|70FC-3d
5|3|1507|1707|6FC+1d
5|3|1507|1707|6FC+1d
4|4|1008|1308
5|2|1208|1308|63FC+1d
5|2|1208|1308|63FC+1d
5|2|1008|1108|63FC-1d
5|2|1008|1108|63FC-1d
5|0|1108|1108|83FC-1d
4|13|1707|1008
5|0|1707|1707|87CC
5|5|1707|2407|70CC
5|5|1707|2407|70CC
5|5|1707|2407|70CC
5|5|1707|2407|70CC
5|5|1707|2407|70CC
5|0|2407|2407|87FC-1d
5|5|0308|1008|91FC+3d
5|0|1008|1008|93FC-1d
5|0|1008|1008|93FC-1d
4|1|1008|1008
5|1|1008|1008|63FC-1d
3|0|1408|1408|97;89;87;24
"""

TYPES = {'FC': 'FS', 'CC': 'SS', 'FF': 'FF', 'CF': 'SF'}
MONTHS = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
          'septiembre', 'octubre', 'noviembre', 'diciembre')


def taller_rows():
    result = []
    for number, line in enumerate(ROWS.strip().splitlines(), start=1):
        level, days, start, end, preds = (line.split('|') + [''])[:5]
        result.append({
            'number': number, 'level': int(level), 'days': int(days), 'preds': preds,
            'name': 'Taller de prueba' if number == 1 else 'Tarea %02d' % number,
            'start': date(2026, int(start[2:]), int(start[:2])),
            'end': date(2026, int(end[2:]), int(end[:2]))})
    return result


def build_file(rows=None, english=False, drop=(), as_dates=False):
    """El .xlsx en base64. ``rows`` puede cambiar el texto de cualquier celda
    con ``duration``, ``active``…; ``drop`` quita columnas."""
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.title = 'Tabla_Tareas'
    headers = ['ID', 'Active', 'Task Mode', 'Name', 'Duration', 'Start', 'Finish',
               'Predecessors', 'Outline Level', 'Notes'] if english else [
        'Id', 'Activo', 'Modo de tarea', 'Nombre', 'Duración', 'Comienzo', 'Fin',
        'Predecesoras', 'Nivel de esquema', 'Notas']
    kept = [index for index, name in enumerate(headers) if name not in drop]
    sheet.append([headers[index] for index in kept])

    def moment(day, hour):
        if as_dates:
            return day
        if english:
            return day.strftime('%B %d, %Y ') + hour
        return '%s %s %s %s' % (day.day, MONTHS[day.month - 1], day.year, hour)
    for row in rows or taller_rows():
        preds = row['preds']
        if english:
            for spanish, other in TYPES.items():
                preds = preds.replace(spanish, other)
        days = row['days']
        unit = ('day' if days == 1 else 'days') if english else ('día' if days == 1 else 'días')
        line = [row['number'], row.get('active', 'Yes' if english else 'Sí'), 'Auto', row['name'],
                row.get('duration', '%s %s' % (days, unit)), moment(row['start'], '08:00'),
                moment(row['end'], '17:00'), preds or None, row['level'], None]
        sheet.append([line[index] for index in kept])
    book.create_sheet('Tabla_Recursos').append(['Id', 'Nombre', 'Tipo'])
    book.create_sheet('Tabla_asignación').append(['Nombre de tarea', 'Nombre de recurso'])
    stream = io.BytesIO()
    book.save(stream)
    return base64.b64encode(stream.getvalue())
