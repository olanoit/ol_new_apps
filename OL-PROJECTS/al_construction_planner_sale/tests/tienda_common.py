# -*- coding: utf-8 -*-
"""Presupuesto ZZ-TIENDA de los criterios del paquete 22 de CREVAL: ítems que
Excel guarda como número (con residuo y sin el cero de 2.10) y unidades escritas
de otra forma. Todo es ficticio."""
import base64
import io

import openpyxl

# ítem como lo guarda Excel, descripción, unidad, metrado, precio
TIENDA = [
    (1, 'OBRAS PROVISIONALES, TRABAJOS PRELIMINARES Y SSOMA'),
    (1.01, 'OBRAS PROVISIONALES Y SSOMA'),
    (1.0101, 'MOVILIZACIÓN DE EQUIPOS Y HERRAMIENTAS', 'GLB', 1, 900),
    (1.0102, 'CERRAMIENTO PROVISIONAL DE DRYWALL', 'M2', 30, 84),
    (2, 'ARQUITECTURA'),
    (2.01, 'TABIQUERÍA DE DRYWALL'),
    (2.0101, 'TABIQUE DE DRYWALL, 2 CARAS', 'M2', 120, 123.4),
    (2.0103000000000004, 'REFUERZO DE TABIQUES', 'MTS', 40, 25),
    (2.0199999999999996, 'PISOS'),
    (2.0201, 'CONTRAPISO E=5 CM', 'M2', 68, 72.9),
    (2.099999999999998, 'OTROS'),
    (2.100099999999998, 'REJILLA DE VENTILACIÓN', 'PLG2', 144, 1.5),
    (3, 'INSTALACIONES ELÉCTRICAS'),
    (3.01, 'SALIDAS ELÉCTRICAS'),
    (3.0101, 'SALIDA DE TOMACORRIENTE', 'PTO', 36, 95),
    (3.0102, 'TABLERO DE DISTRIBUCIÓN', 'GLB/', 1, 1800),
]
TIENDA_ITEMS = ['1', '1.01', '1.0101', '1.0102', '2', '2.01', '2.0101', '2.0103', '2.02', '2.0201',
                '2.10', '2.1001', '3', '3.01', '3.0101', '3.0102']
TIENDA_LEVELS = [1, 2, 3, 3, 1, 2, 3, 3, 2, 3, 2, 3, 1, 2, 3, 3]
TIENDA_COST = 29621.20


def workbook(rows=TIENDA, number_format=None):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = 'PRESUPUESTO'
    sheet.append(['Ítem', 'Descripción', 'Unidad', 'Metrado', 'Precio unitario', 'Parcial'])
    for row in rows:
        sheet.append(list(row) + ([row[3] * row[4]] if len(row) > 3 else []))
        if number_format:
            sheet.cell(sheet.max_row, 1).number_format = number_format
    output = io.BytesIO()
    book.save(output)
    return base64.b64encode(output.getvalue())


class TiendaMixin:
    """Importa ZZ-TIENDA a una cotización."""

    def _tienda_uoms(self):
        """Equivalencias «MTS.», «GLB» y «pg2» de los criterios (y «M2», «PTO»)."""
        Alias = self.env['construction.uom.alias']
        result = {}
        for text, name in (('MTS.', 'm (test)'), ('GLB', 'Global (test)'), ('pg2', 'pulg² (test)'),
                           ('M2', 'm2 (test)'), ('PTO', 'Punto (test)')):
            uom = self.env['uom.uom'].create({'name': name})
            Alias.search([('name', '=ilike', text)]).unlink()
            Alias.create({'name': text, 'uom_id': uom.id})
            result[text] = uom
        return result

    def _tienda_wizard(self, order, user=None, **kwargs):
        return self.env['construction.budget.import.wizard'].with_user(
            user or self.env.user).create({
                'sale_order_id': order.id, 'file': workbook(**kwargs),
                'filename': 'ZZ-TIENDA.xlsx'})
