# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-190: tabla de casos de lo que se escribe en Excel."""
from datetime import date, datetime

from odoo.tests import BaseCase, tagged

from odoo.addons.al_construction_planner_spreadsheet.models.excel_cells import (
    CellError, item_key, next_item, read_date, read_flag, read_item, read_number,
)


@tagged('-at_install', 'post_install')
class TestExcelCells(BaseCase):

    def _table(self, reader, cases):
        for value, wanted in cases:
            with self.subTest(value=value):
                if wanted is CellError:
                    self.assertRaises(CellError, reader, value)
                else:
                    self.assertEqual(reader(value), wanted)

    def test_numbers(self):
        self._table(read_number, [
            (360, 360), (360.5, 360.5), ('360,5', 360.5), ('360.5', 360.5), (' 1 234,50 ', 1234.5),
            ('1,234.50', 1234.5), ('1.234,50', 1234.5), ('1,234', 1234), ('1.234.567', 1234567),
            ('0,125', 0.125), ('-3', -3), ('12 m²', CellError), ('diez', CellError), (True, CellError),
            (datetime(2026, 12, 7), CellError)])

    def test_dates(self):
        day = date(2026, 12, 7)
        self._table(read_date, [
            (datetime(2026, 12, 7), day), (day, day), (46363, day), ('07/12/2026', day),
            ('7/12/2026', day), ('07-12-2026', day), ('07.12.2026', day), ('2026-12-07', day),
            ('07/12/26', day), ('2026-12-07 00:00:00', day), (10, CellError), ('mañana', CellError),
            ('31/02/2027', CellError)])

    def test_items(self):
        self._table(read_item, [
            ('01.01.01', '01.01.01'), ('1.1.1', '01.01.01'), (' 01.02. ', '01.02'), (1, '01'),
            (1.01, '01.01'), (1.1, '01.10'), (13.0102, '13.0102'), ('01.0102', '01.0102'),
            (datetime(2003, 2, 1), CellError), ('A.1', CellError)])
        self.assertEqual(item_key('1.1.01'), item_key('01.01.01'))
        self.assertEqual(next_item(['01', '01.01', '01.02', '01.02.01'], '01'), '01.03')
        self.assertEqual(next_item(['01.02', '01.02.01'], '01.02'), '01.02.02')
        self.assertEqual(next_item(['01', '03'], ''), '04')
        self.assertEqual(next_item(['01.01', '01.0101'], '01.01'), '01.0102')

    def test_flags(self):
        self._table(read_flag, [('Sí', True), ('si', True), (True, True), ('x', True), ('No', False),
                                (False, False), ('quizás', CellError)])
