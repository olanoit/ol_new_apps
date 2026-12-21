"""Cálculo del cronograma, sin base de datos."""
from datetime import date

from odoo.tests import BaseCase, tagged

from odoo.addons.al_l10n_pe_financing.tools import amortization


def rnd(value):
    return round(value + 0.0, 2)


@tagged('post_install', '-at_install')
class TestAmortization(BaseCase):

    def _rows(self, method, tea=40.0, igv=0.18, count=12, financed=10000.0):
        start = date(2026, 1, 31)
        dates = amortization.due_dates(date(2026, 2, 28), count, 1, 31)
        principals = amortization.principals(financed, tea, start, dates, method, igv, rnd)
        return amortization.interest_rows(principals, start, tea, igv, rnd), start

    def test_period_rate(self):
        self.assertAlmostEqual(amortization.period_rate(40, 360), 0.40)
        self.assertAlmostEqual(amortization.period_rate(40, 30), 0.0284361557, 8)
        self.assertEqual(amortization.period_rate(0, 30), 0)

    def test_due_dates_end_of_month(self):
        self.assertEqual(amortization.due_dates(date(2026, 2, 28), 3, 1, 31),
                         [date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)])

    def test_french(self):
        rows, _start = self._rows('french')
        self.assertAlmostEqual(sum(row['principal'] for row in rows), 10000.0, 2)
        self.assertEqual(rows[-1]['balance'], 0)
        amounts = [row['amount'] for row in rows]
        self.assertLess(max(amounts) - min(amounts), 0.15, 'la cuota incluye el IGV del interés y es fija')

    def test_german(self):
        rows, _start = self._rows('german')
        self.assertEqual({row['principal'] for row in rows[:-1]}, {833.33})
        self.assertEqual(rows[-1]['principal'], 833.37)
        self.assertGreater(rows[0]['amount'], rows[-1]['amount'])

    def test_no_interest(self):
        rows, start = self._rows('french', tea=0)
        self.assertFalse(sum(row['interest'] + row['interest_tax'] for row in rows))
        self.assertEqual(amortization.annual_cost(10000, [((r['date_due'] - start).days, r['amount'])
                                                          for r in rows]), 0)

    def test_annual_cost(self):
        rows, start = self._rows('french', igv=0)
        flows = [((row['date_due'] - start).days, row['amount']) for row in rows]
        self.assertAlmostEqual(amortization.annual_cost(10000, flows), 40.0, 1)
        rows, start = self._rows('french')
        flows = [((row['date_due'] - start).days, row['amount']) for row in rows]
        self.assertGreater(amortization.annual_cost(10000, flows), 47, 'el IGV del interés sube la TCEA')
