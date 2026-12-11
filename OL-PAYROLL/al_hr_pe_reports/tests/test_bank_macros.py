# -*- coding: utf-8 -*-
"""TXT de haberes contra las macros oficiales de los bancos.

Cada fila esperada se arma campo por campo como lo hacen las macros
de Excel que entregan los bancos al cliente: «Archivo Excel Haberes
Input» del BCP (Telecrédito, cabecera de 113 y abono de 195) y
«Sueldos_WIN» de Scotiabank (SCOTIA EN LÍNEA, fila de 140 sin
cabecera). Los datos son los del ejemplo de cada plantilla.
"""
from datetime import date

from odoo.tests import TransactionCase, tagged

from odoo.addons.al_hr_pe_reports.models.hr_multipayment import (
    bcp_haberes_txt,
    scotiabank_haberes_txt,
)

from .test_fase7_multipayment import make_header, make_line, rows


@tagged('post_install', '-at_install')
class TestBankMacros(TransactionCase):

    def test_scotiabank_sueldos_macro(self):
        """Fila de la plantilla de Scotiabank: DNI, cuenta de ahorros,
        quinta categoría, concepto «QUINCENA MARZO» y S/ 3 000."""
        header = make_header(glosa='Quincena marzo', labor_regime='1')
        line = make_line(doc_sunat='1', doc_number='10470135',
                         name='Miriam Janett Jiménez Campos',
                         account_number='833-0113236', acc_type='1',
                         amount=3000.0)
        expected = ('1' + '10470135'.ljust(12)
                    + 'MIRIAM JANETT JIMENEZ CAMPOS'.ljust(60)
                    + '3' + '8330113236' + ' ' * 20 + '00000300000'
                    + '1' + '00' + 'QUINCENA MARZO'.ljust(20) + '02')
        self.assertEqual(rows(scotiabank_haberes_txt(header, [line])),
                         [expected])

    def test_scotiabank_payment_way_by_account(self):
        """La forma de pago sale de la cuenta de cada trabajador:
        corriente 2, ahorros 3 e interbancaria 4 en el mismo archivo."""
        header = make_header(labor_regime='2')
        lines = [
            make_line(account_number='1234567890', acc_type='0'),
            make_line(account_number='1234567891', acc_type='1'),
            make_line(account_number='00219100112233445566', acc_type='3'),
        ]
        result = rows(scotiabank_haberes_txt(header, lines))
        self.assertEqual([row[73] for row in result], ['2', '3', '4'])
        self.assertEqual(result[2][74:84], ' ' * 10)
        self.assertEqual(result[2][84:104], '00219100112233445566')
        self.assertEqual({row[115] for row in result}, {'2'})

    def test_bcp_haberes_macro(self):
        """Cabecera y abono como los arma la macro del BCP, con cuenta de
        cargo maestra y subtipo gratificación."""
        header = make_header(charge_acc='1919864095021', subtype='G',
                             bcp_charge_type='M', glosa='Gratificacion julio',
                             payment_date=date(2026, 7, 15))
        line = make_line(doc_bcp='1', doc_number='10470135',
                         name='JIMENEZ CAMPOS MIRIAM',
                         account_number='19422496979019', acc_type='1',
                         amount=318.6, reference='Referencia Beneficiario')
        result = rows(bcp_haberes_txt(header, [line]))
        checksum = str(int('22496979019') + int('9864095021')).rjust(15, '0')
        self.assertEqual(result[0], '1' + '000001' + '20260715' + 'G' + 'M'
                         + '0001' + '1919864095021'.ljust(20)
                         + '318.60'.rjust(17, '0')
                         + 'Gratificacion julio'.ljust(40) + checksum)
        self.assertEqual(result[1], '2' + 'A' + '19422496979019'.ljust(20)
                         + '1' + '10470135'.ljust(12) + '   '
                         + 'JIMENEZ CAMPOS MIRIAM'.ljust(75)
                         + 'Referencia Beneficiario'.ljust(40)
                         + 'ALTA LATAM SAC'.ljust(20) + '0001'
                         + '318.60'.rjust(17, '0') + 'S')
        self.assertEqual([len(row) for row in result], [113, 195])

    def test_bcp_accounts_with_hyphens(self):
        """Cuentas registradas con guiones («194-9887183-0-33»): el TXT
        del BCP lleva solo los dígitos, como la macro."""
        plain = bcp_haberes_txt(
            make_header(charge_acc='1949887183033'),
            [make_line(account_number='19422496979019')])
        hyphens = bcp_haberes_txt(
            make_header(charge_acc='194-9887183-0-33'),
            [make_line(account_number='194-22496979-0-19')])
        self.assertEqual(hyphens, plain)
