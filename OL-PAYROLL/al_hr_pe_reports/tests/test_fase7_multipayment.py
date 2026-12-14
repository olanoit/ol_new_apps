# -*- coding: utf-8 -*-
"""Fase 7: formatos puros de los TXT bancarios de pago masivo.

Las expectativas (anchos de campo, padding, montos sin separador,
checksums, tabs literales heredados) están extraídas del generador v18
``hr_automate_multipayment/models/hr_automate_multipayment.py``.
Las funciones bajo prueba son puras (dicts → str): no requieren datos
en BD.
"""
from datetime import date, datetime, timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.al_hr_pe_reports.models.hr_multipayment import (
    banbif_cts_txt,
    banbif_haberes_txt,
    bbva_cts_txt,
    bbva_haberes_txt,
    bcp_cts_txt,
    bcp_haberes_txt,
    clean_text,
    interbank_cts_txt,
    interbank_haberes_txt,
    scotiabank_cts_txt,
    scotiabank_haberes_txt,
    txt_field,
)


def make_header(**overrides):
    """Cabecera tipo: cuenta de cargo BCP corriente en soles."""
    header = {
        'charge_acc': '1912345678901',
        'charge_acc_type': '0',
        'charge_branch': '0170',
        'currency': 'PEN',
        'payment_date': date(2026, 7, 24),
        'now': datetime(2026, 7, 24, 14, 30, 9),
        'glosa': 'JUL 2026',
        'company_name': 'ALTA LATAM SAC',
        'company_vat': '20123456789',
        'process_type': 'A',
        'process_hour': ' ',
        'owner_validation': 'S',
        'alert_indicator': '',
        'idc_flag': True,
        'subtype': 'O',
        'person_type': 'P',
        'payment_way': '3',
        'subtype_banbif': '5',
        'cts_dollars': False,
        'cts_name': 'CTS Mayo - Octubre 2026',
        'cts_checksum_accs': [],
    }
    header.update(overrides)
    return header


def make_line(**overrides):
    """Línea tipo: cuenta de ahorros con abono de S/ 1500.50."""
    line = {
        'doc_bbva': 'L',
        'doc_bcp': '1',
        'doc_interbank': '01',
        'doc_banbif': '1',
        'doc_sunat': '1',
        'doc_number': '12345678',
        'name': 'PEREZ QUISPE JUAN',
        'last_name': 'PEREZ',
        'm_last_name': 'QUISPE',
        'names': 'JUAN',
        'account_number': '01230000009876543210',
        'acc_type': '1',
        'acc_bic': '038',
        'amount': 1500.50,
        'amount_soles': 1500.50,
        'computable_base': 4000.0,
        'reference': 'SLIP001',
        'email': 'jperez@empresa.pe',
        'phone': '999888777',
        'street': 'AV SIEMPRE VIVA 123',
        'mobile': '999888777',
    }
    line.update(overrides)
    return line


def rows(content):
    """Divide el TXT en filas; toda fila debe terminar en CRLF."""
    assert content == '' or content.endswith('\r\n')
    return content.split('\r\n')[:-1]


@tagged('post_install', '-at_install')
class TestFase7MultipaymentFormats(TransactionCase):
    """Formatos puros por banco (paridad con el generador v18)."""

    # ------------------------------------------------------------------
    # Helpers de bajo nivel
    # ------------------------------------------------------------------
    def test_txt_field_str(self):
        """'str': limpia caracteres, trunca y rellena con espacios."""
        self.assertEqual(txt_field('ABC', 'str', 6), 'ABC   ')
        self.assertEqual(txt_field('ABC', 'str', 6, left=False), '   ABC')
        self.assertEqual(txt_field('ABCDEFGH', 'str', 4), 'ABCD')
        self.assertEqual(txt_field('ÑOÑO SAC', 'str', 10), 'NONO SAC  ')

    def test_txt_field_int(self):
        """'int': relleno con ceros."""
        self.assertEqual(txt_field(7, 'int', 6, left=False), '000007')
        self.assertEqual(txt_field(7, 'int', 6), '700000')  # rareza v18

    def test_txt_field_float(self):
        """'float': 2 decimales, con/sin punto, relleno de ceros."""
        self.assertEqual(txt_field(1500.5, 'float', 15, left=False),
                         '000000000150050')
        self.assertEqual(
            txt_field(1500.5, 'float', 17, left=False, decimal_point=True),
            '00000000001500.50')
        self.assertEqual(txt_field(1500, 'float', 15, left=False),
                         '000000000150000')
        # left=True rellena ceros a la DERECHA (rareza v18 conservada,
        # usada en el total USD de Interbank).
        self.assertEqual(txt_field(2000.25, 'float', 15), '200025000000000')

    def test_txt_field_dates(self):
        self.assertEqual(txt_field(date(2026, 7, 5), 'date'), '20260705')
        self.assertEqual(
            txt_field(datetime(2026, 7, 5, 14, 30, 9), 'datetime'),
            '20260705143009')

    def test_clean_text(self):
        self.assertEqual(clean_text('ÑANDÚ PÉREZ'), 'NANDU PEREZ')
        self.assertEqual(clean_text('J.R.R. / TOLKIEN-2'), 'JRR  TOLKIEN2')
        self.assertEqual(clean_text('a@b:c'), 'aabc')
        self.assertEqual(clean_text(None), '')

    # ------------------------------------------------------------------
    # BBVA
    # ------------------------------------------------------------------
    def test_bbva_haberes(self):
        """Cabecera '700' de 155 posiciones y detalle '002' de 233; la
        cabecera cuenta TODAS las líneas pero el detalle omite ≤ 0."""
        header = make_header(charge_acc='01230000001234567890')
        lines = [make_line(), make_line(amount=0.0)]
        result = rows(bbva_haberes_txt(header, lines))
        self.assertEqual(len(result), 2)  # cabecera + 1 detalle
        head = result[0]
        self.assertEqual(len(head), 155)
        self.assertEqual(head[0:3], '700')
        # Cuenta de cargo con la sucursal insertada tras la posición 8.
        self.assertEqual(head[3:27], '012300000170001234567890')
        self.assertEqual(head[27:30], 'PEN')
        self.assertEqual(head[30:45], '000000000150050')  # total sin punto
        self.assertEqual(head[45], 'A')
        self.assertEqual(head[46:54], ' ' * 8)  # fecha solo si proceso F
        self.assertEqual(head[55:80], 'JUL 2026'.ljust(25))
        self.assertEqual(head[80:86], '000002')  # cuenta la línea en 0
        self.assertEqual(head[86], 'S')
        self.assertEqual(head[87:105], '0' * 18)
        detail = result[1]
        self.assertEqual(len(detail), 233)
        self.assertEqual(detail[0:3], '002')
        self.assertEqual(detail[3], 'L')
        self.assertEqual(detail[4:16], '12345678    ')
        self.assertEqual(detail[16], 'P')  # 'I' solo para CCI
        self.assertEqual(detail[17:37], '01230000009876543210')
        self.assertEqual(detail[37:77], 'PEREZ QUISPE JUAN'.ljust(40))
        self.assertEqual(detail[77:92], '000000000150050')
        self.assertEqual(detail[92:132], 'SLIP001'.ljust(40))
        self.assertEqual(detail[132], ' ')  # sin indicador de aviso

    def test_bbva_haberes_cci(self):
        """Cuenta CCI: tipo de abono 'I'."""
        header = make_header(charge_acc='01230000001234567890')
        lines = [make_line(acc_type='3',
                           account_number='00212345678901234567')]
        detail = rows(bbva_haberes_txt(header, lines))[1]
        self.assertEqual(detail[16], 'I')

    def test_bbva_cts(self):
        """Cabecera 600/610 y TAB literal v18 entre monto y referencia."""
        header = make_header(charge_acc='01230000001234567890',
                             process_type='F')
        lines = [make_line()]
        result = rows(bbva_cts_txt(header, lines))
        head = result[0]
        self.assertEqual(head[0:3], '600')  # 610 en dólares
        self.assertEqual(head[27:30], 'PEN')
        self.assertEqual(head[45], 'F')
        self.assertEqual(head[46:54], '20260724')  # process_type == 'F'
        self.assertEqual(head[54], 'D')  # hora fija v18
        self.assertEqual(head[80:86], '000001')
        self.assertEqual(len(head), 155)  # 87 + 68 espacios
        detail = result[1]
        self.assertEqual(detail[92], '\t')  # tab heredado del v18
        # La referencia pasa por la limpieza de caracteres ('-' cae),
        # igual que en el parse_to_txt del v18.
        self.assertEqual(detail[93:133],
                         'CTS Mayo  Octubre 2026'.ljust(40))
        self.assertEqual(detail[184:237], ' ' * 53)
        self.assertEqual(detail[252:255], 'PEN')
        self.assertEqual(len(detail), 273)
        # En dólares: cabecera 610 y moneda USD.
        usd = rows(bbva_cts_txt(
            make_header(charge_acc='01230000001234567890',
                        cts_dollars=True),
            [make_line(amount=500.0)]))
        self.assertEqual(usd[0][0:3], '610')
        self.assertEqual(usd[0][27:30], 'USD')

    # ------------------------------------------------------------------
    # BCP
    # ------------------------------------------------------------------
    def test_bcp_haberes(self):
        """Cabecera de 113 con checksum de cuentas y detalle de 195 con
        monto de 17 posiciones CON punto decimal."""
        header = make_header()
        lines = [
            make_line(account_number='19187654321098', amount=1200.0),
            make_line(account_number='00219100112233445566', acc_type='3',
                      amount=800.25),
            make_line(amount=0.0),
        ]
        result = rows(bcp_haberes_txt(header, lines))
        self.assertEqual(len(result), 3)
        head = result[0]
        self.assertEqual(len(head), 113)
        self.assertEqual(head[0], '1')
        self.assertEqual(head[1:7], '000002')  # solo montos > 0
        self.assertEqual(head[7:15], '20260724')
        self.assertEqual(head[15], 'O')   # subtipo de planilla
        self.assertEqual(head[16], 'C')   # cargo en cuenta
        self.assertEqual(head[17:21], '0001')  # soles
        self.assertEqual(head[21:41], '1912345678901'.ljust(20))
        self.assertEqual(head[41:58], '00000000002000.25')
        # Checksum: ahorro desde posición 3, CCI desde posición 10,
        # más la cuenta de cargo desde posición 3, a 15 con ceros.
        expected = str(int('87654321098') + int('2233445566')
                       + int('2345678901')).rjust(15, '0')
        self.assertEqual(head[98:113], expected)
        detail = result[1]
        self.assertEqual(len(detail), 195)
        self.assertEqual(detail[0], '2')
        self.assertEqual(detail[1], 'A')  # ahorros
        self.assertEqual(detail[2:22], '19187654321098'.ljust(20))
        self.assertEqual(detail[22], '1')  # código BCP del DNI
        self.assertEqual(detail[23:35], '12345678'.ljust(12))
        self.assertEqual(detail[35:38], '   ')
        self.assertEqual(detail[38:113], 'PEREZ QUISPE JUAN'.ljust(75))
        self.assertEqual(detail[113:153], 'SLIP001'.ljust(40))
        self.assertEqual(detail[153:173], 'ALTA LATAM SAC'.ljust(20))
        self.assertEqual(detail[173:177], '0001')
        self.assertEqual(detail[177:194], '00000000001200.00')
        self.assertEqual(detail[194], 'S')  # idc_flag
        self.assertEqual(result[2][1], 'B')  # CCI → tipo B

    def test_bcp_cts(self):
        """Cabecera con RUC y detalle cuyo campo de monto concatena
        monto + moneda + base computable ×4."""
        header = make_header(
            cts_checksum_accs=['19187654321098', '19112223334445'])
        lines = [make_line(account_number='19187654321098')]
        result = rows(bcp_cts_txt(header, lines))
        head = result[0]
        self.assertEqual(len(head), 125)
        self.assertEqual(head[1:7], '000001')
        self.assertEqual(head[15], 'C')
        self.assertEqual(head[16:20], '0001')
        self.assertEqual(head[40], '6')  # tipo de doc de la empresa: RUC
        self.assertEqual(head[41:53], '20123456789'.ljust(12))
        # solo las cuentas emitidas: la de la otra moneda no va en el archivo
        expected = str(int('2345678901') + int('87654321098')).rjust(15, '0')
        self.assertEqual(head[110:125], expected)
        detail = result[1]
        self.assertEqual(len(detail), 214)
        self.assertEqual(detail[176:193], '00000000001500.50')
        self.assertEqual(detail[193:197], '0001')
        self.assertEqual(detail[197:214], '00000000004000.00')

    # ------------------------------------------------------------------
    # Interbank
    # ------------------------------------------------------------------
    def test_interbank_haberes(self):
        """Cabecera '0104' de 104 y detalle de 380 con el nombre
        descompuesto en 20+20+20 para persona natural."""
        header = make_header(charge_acc='1231234567890')
        lines = [make_line(account_number='1239876543210', acc_type='0'),
                 make_line(amount=0.0)]
        result = rows(interbank_haberes_txt(header, lines))
        self.assertEqual(len(result), 2)
        head = result[0]
        self.assertEqual(len(head), 104)
        self.assertEqual(head[0:4], '0104')
        self.assertEqual(head[4:40], ' ' * 36)
        self.assertEqual(head[40:54], '20260724143009')
        self.assertEqual(head[54:63], ' ' * 9)
        self.assertEqual(head[63:69], '000002')  # cuenta la línea en 0
        self.assertEqual(head[69:84], '000000000150050')  # soles
        self.assertEqual(head[84:99], '0' * 15)  # sin USD
        self.assertEqual(head[99:104], 'MC001')
        detail = result[1]
        self.assertEqual(len(detail), 380)
        self.assertEqual(detail[0:2], '02')
        self.assertEqual(detail[2:4], '01')
        self.assertEqual(detail[4:24], '12345678'.ljust(20))
        self.assertEqual(detail[51:53], '01')  # moneda de cargo
        self.assertEqual(detail[53:68], '000000000150050')
        self.assertEqual(detail[68], ' ')
        self.assertEqual(detail[69:71], '09')  # no CCI
        self.assertEqual(detail[71:74], '001')  # corriente
        self.assertEqual(detail[74:76], '01')
        self.assertEqual(detail[76:99], '1239876543210'.ljust(23))
        self.assertEqual(detail[99], 'P')
        self.assertEqual(detail[100:102], '01')
        self.assertEqual(detail[102:117], '12345678'.ljust(15))
        self.assertEqual(detail[117:177], 'PEREZ'.ljust(20)
                         + 'QUISPE'.ljust(20) + 'JUAN'.ljust(20))
        self.assertEqual(detail[177:179], '  ')
        self.assertEqual(detail[179:194], '0' * 15)
        self.assertEqual(detail[194:380], ' ' * 186)

    def test_interbank_haberes_usd_total_alineado(self):
        """Total USD de cabecera alineado a la derecha con ceros a la
        izquierda (v18 rellenaba a la derecha y multiplicaba el importe)."""
        header = make_header(charge_acc='1231234567890', currency='USD')
        head = rows(interbank_haberes_txt(
            header, [make_line(amount=2000.25)]))[0]
        self.assertEqual(head[69:84], '0' * 15)
        self.assertEqual(head[84:99], '000000000200025')

    def test_interbank_cts(self):
        """Cabecera '0106' y 7 TABs literales heredados en el detalle;
        el tipo de cuenta de ahorros pasa a '007'."""
        header = make_header(charge_acc='1231234567890')
        lines = [make_line(account_number='1239876543210')]
        result = rows(interbank_cts_txt(header, lines))
        self.assertEqual(result[0][0:4], '0106')
        detail = result[1]
        self.assertEqual(detail[69:71], '09')
        self.assertEqual(detail[71:74], '007')  # ahorros CTS
        self.assertEqual(detail[74:81], '\t' * 7)  # tabs heredados v18
        self.assertEqual(detail[81:83], '01')
        # Base computable ×4 como «monto CTS» de 15 posiciones.
        self.assertEqual(detail[184:201], '01' + '000000000400000')

    # ------------------------------------------------------------------
    # Scotiabank
    # ------------------------------------------------------------------
    def test_scotiabank_haberes(self):
        """Sin cabecera; fila de 140 con monto de 11 posiciones sin
        punto y la glosa como concepto."""
        header = make_header(charge_acc='12345678901234')
        lines = [make_line(account_number='1234567890'),
                 make_line(amount=0.0)]
        result = rows(scotiabank_haberes_txt(header, lines))
        self.assertEqual(len(result), 1)  # sin cabecera, omite ≤ 0
        row = result[0]
        self.assertEqual(len(row), 140)
        self.assertEqual(row[0], '1')  # DNI (sunat 1 → 1)
        self.assertEqual(row[1:13], '12345678'.ljust(12))
        self.assertEqual(row[13:73], 'PEREZ QUISPE JUAN'.ljust(60))
        self.assertEqual(row[73], '3')  # forma de pago
        self.assertEqual(row[74:84], '1234567890')
        self.assertEqual(row[84:104], ' ' * 20)  # sin CCI
        self.assertEqual(row[104:115], '00000150050')
        self.assertEqual(row[115], '1')  # régimen laboral
        self.assertEqual(row[116:118], '00')  # soles
        self.assertEqual(row[118:138], 'JUL 2026'.ljust(20))
        self.assertEqual(row[138:140], '02')

    def test_scotiabank_cts(self):
        """rem_amount: 2 decimales sin punto a 11 con ceros, SIEMPRE del
        monto en soles; concepto = slice crudo de 20 del nombre CTS."""
        header = make_header(charge_acc='12345678901234')
        lines = [make_line(account_number='1234567890')]
        row = rows(scotiabank_cts_txt(header, lines))[0]
        self.assertEqual(row[0], '1')
        self.assertEqual(row[1:13], '12345678'.ljust(12))
        self.assertEqual(row[73], '1')  # abono en cuenta CTS
        self.assertEqual(row[74:84], '1234567890')  # 10 primeras
        self.assertEqual(row[84:104], ' ' * 20)
        self.assertEqual(row[104:115], '00000150050')
        self.assertEqual(row[115:117], '00')
        self.assertEqual(row[117:137], 'CTS Mayo - Octubre 2026'[0:20])
        self.assertEqual(row[137:139], '05')

    def test_scotiabank_cts_campos_de_ancho_fijo(self):
        """Concepto corto rellenado a 20; documento o monto que no caben
        se rechazan en vez de desplazar el registro."""
        header = make_header(charge_acc='12345678901234', cts_name='CTS')
        row = rows(scotiabank_cts_txt(
            header, [make_line(account_number='1234567890')]))[0]
        self.assertEqual(row[117:137], 'CTS'.ljust(20))
        self.assertEqual(row[137:139], '05')
        with self.assertRaises(UserError):
            scotiabank_cts_txt(header, [make_line(
                account_number='1234567890', doc_number='PASAPORTE12345')])
        with self.assertRaises(UserError):
            scotiabank_cts_txt(header, [make_line(
                account_number='1234567890', amount_soles=1234567890.0)])

    def test_banbif_cuenta_de_mas_de_20(self):
        for fn in (banbif_haberes_txt, banbif_cts_txt):
            with self.assertRaises(UserError):
                fn(make_header(), [make_line(account_number='1' * 21)])

    def test_txt_de_un_byte_por_caracter(self):
        Multipayment = self.env['hr.automate.multipayment']
        self.assertEqual(Multipayment._encode_txt('PEÑA\r\n'), b'PE\xd1A\r\n')
        with self.assertRaises(UserError):
            Multipayment._encode_txt('PEREZ \u2192 QUISPE')

    # ------------------------------------------------------------------
    # BanBif
    # ------------------------------------------------------------------
    def test_banbif_haberes(self):
        """Correlativo a 7 con espacios (solo filas emitidas), monto de
        14 sin punto con espacios y cuenta a 20 con espacios."""
        header = make_header()
        lines = [make_line(amount=0.0), make_line()]
        result = rows(banbif_haberes_txt(header, lines))
        self.assertEqual(len(result), 1)  # omite la línea en 0
        row = result[0]
        self.assertEqual(row[0:7], '      1')  # correlativo reinicia
        self.assertEqual(row[7], '1')  # código BanBif del DNI
        self.assertEqual(row[8:19], '12345678'.ljust(11))
        self.assertEqual(row[19:39], 'PEREZ'.ljust(20))
        self.assertEqual(row[39:59], 'QUISPE'.ljust(20))
        self.assertEqual(row[59:103], 'JUAN'.ljust(44))
        self.assertEqual(row[103:163], 'AV SIEMPRE VIVA 123'.ljust(60))
        self.assertEqual(row[163:173], '999888777 ')
        self.assertEqual(row[173], 'H')
        self.assertEqual(row[174:177], '038')
        self.assertEqual(row[177:197], '01230000009876543210')
        self.assertEqual(row[197], '1')  # soles
        self.assertEqual(row[198:212], '        150050')
        self.assertEqual(row[212], '5')  # quinta categoría
        self.assertEqual(len(row), 213)

    def test_banbif_haberes_defaults(self):
        """Sin dirección/celular: SIN DIRECCION / SINTELEFON."""
        header = make_header()
        row = rows(banbif_haberes_txt(
            header, [make_line(street='', mobile='')]))[0]
        self.assertEqual(row[103:163], 'SIN DIRECCION'.ljust(60))
        self.assertEqual(row[163:173], 'SINTELEFON')

    def test_banbif_cts(self):
        """CTS: planilla 'C', motivo '0', SIN filtro de monto > 0
        (rareza v18 conservada) y moneda 2 en dólares."""
        header = make_header()
        lines = [make_line(), make_line(amount=0.0)]
        result = rows(banbif_cts_txt(header, lines))
        self.assertEqual(len(result), 2)  # también la línea en 0
        row = result[0]
        self.assertEqual(row[0:7], '      1')
        self.assertEqual(result[1][0:7], '      2')
        self.assertEqual(row[173], 'C')
        self.assertEqual(row[197], '1')
        self.assertEqual(row[212], '0')
        usd = rows(banbif_cts_txt(
            make_header(cts_dollars=True), [make_line(amount=500.0)]))[0]
        self.assertEqual(usd[197], '2')
        self.assertEqual(usd[198:212], '         50000')


@tagged('post_install', '-at_install')
class TestFase7MultipaymentOrigen(TransactionCase):
    """Extracción de las líneas de pago desde el lote de planilla.

    Regresión: ``_iter_origin_lines`` leía ``slip.number``, campo que la
    v18 tenía y la v19 eliminó, de modo que generar el TXT de haberes
    desde un lote reventaba con AttributeError.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({
            'name': 'PE TXT origen SAC',
            'country_id': cls.env.ref('base.pe').id,
        })
        cls.env = cls.env(context=dict(
            cls.env.context, allowed_company_ids=cls.company.ids))
        cls.bank = cls.env['l10n_pe.bank'].create({
            'name': 'Banco de prueba', 'format_bank': 'bcp'})
        cls.employee = cls.env['hr.employee'].create({
            'names': 'Ana', 'last_name': 'Ruiz', 'm_last_name': 'Paz',
            'company_id': cls.company.id,
            'date_version': date(2025, 1, 1),
            'contract_date_start': date(2025, 1, 1),
            'wage': 3000.0,
        })
        partner = cls.employee.work_contact_id or cls.env['res.partner'].create(
            {'name': cls.employee.name, 'company_id': cls.company.id})
        cls.employee.work_contact_id = partner
        cls.account = cls.env['res.partner.bank'].create({
            'account_number': '19100000001',
            'partner_id': partner.id,
            'l10n_pe_bank_id': cls.bank.id,
            'company_id': cls.company.id,
        })
        # primary_bank_account_id es un compute NO almacenado a partir de
        # bank_account_ids: asignarlo solo llenaba la caché y se perdía en
        # cuanto una escritura (p. ej. validar la boleta) la invalidaba.
        cls.employee.bank_account_ids = [(6, 0, cls.account.ids)]
        cls.lote = cls.env['hr.payslip.run'].create({
            'name': 'Lote TXT origen',
            'date_start': date(2026, 4, 1),
            'date_end': date(2026, 4, 30),
            'company_id': cls.company.id,
        })
        cls.slip = cls.env['hr.payslip'].create({
            'name': 'Boleta TXT origen',
            'employee_id': cls.employee.id,
            'version_id': cls.employee.version_id.id,
            'date_from': date(2026, 4, 1),
            'date_to': date(2026, 4, 30),
            'payslip_run_id': cls.lote.id,
        })

    def test_neto_peruano_no_nativo(self):
        """El abono sale de la regla NETO peruana, no de net_wage.

        Regresión: ``slip.net_wage`` es el neto NATIVO (categoría NET de
        Odoo), que las estructuras peruanas no usan, así que el TXT
        bancario salía con importes en cero.
        """
        estructura = self.env['hr.payroll.structure'].create({
            'name': 'Estructura TXT neto',
            'type_id': self.env.ref('al_hr_pe.base_structure').type_id.id,
        })
        regla_neto = self.env['hr.salary.rule'].create({
            'name': 'Neto a pagar', 'code': 'NETO',
            'category_ids': [(6, 0, self.env.ref('al_hr_pe.ING').ids)],
            'struct_ids': [(6, 0, estructura.ids)], 'sequence': 500,
            'amount_select': 'fix', 'amount_fix': 1234.56,
        })
        self.env['hr.main.parameter'].create({
            'company_id': self.company.id,
            'net_to_pay_sr_id': regla_neto.id,
        })
        self.slip.struct_id = estructura
        self.slip.compute_sheet()
        self.slip.action_payslip_done()
        # Aunque el neto nativo estuviera en cero, manda la regla.
        self.slip.net_wage = 0.0

        journal = self.env['account.journal'].create({
            'name': 'Banco neto', 'type': 'bank', 'code': 'BNET',
            'company_id': self.company.id,
        })
        pago = self.env['hr.automate.multipayment'].create({
            'company_id': self.company.id,
            'journal_id': journal.id,
            'payment_date': date(2026, 5, 5),
            'payslip_run_id': self.lote.id,
            'subtype': 'G',
            'subtype_banbif': '4',
        })
        linea = list(pago._iter_origin_lines())[0]
        self.assertAlmostEqual(linea['amount'], 1234.56, places=2)

    def test_lineas_origen_del_lote(self):
        # Solo se pagan boletas cerradas (ver test_borrador_no_se_paga).
        self.slip.write({'state': 'validated'})
        journal = self.env['account.journal'].create({
            'name': 'Banco TXT', 'type': 'bank', 'code': 'BTXT',
            'company_id': self.company.id,
            # Odoo 20: el banco del diario es el de su cuenta bancaria.
            'bank_account_id': self._company_bank_account().id,
        })
        pago = self.env['hr.automate.multipayment'].create({
            'company_id': self.company.id,
            'journal_id': journal.id,
            'payment_date': date(2026, 5, 5),
            'payslip_run_id': self.lote.id,
            'subtype': 'G',
            'subtype_banbif': '4',
        })
        lineas = list(pago._iter_origin_lines())
        self.assertEqual(len(lineas), 1)
        linea = lineas[0]
        self.assertEqual(linea['employee'], self.employee)
        self.assertEqual(linea['account'], self.account)
        # La referencia lleva el mes y cabe en las 40 posiciones del banco.
        self.assertEqual(linea['reference'], 'Haberes abril 2026')

    def test_referencia_de_periodo_parcial(self):
        """Dos semanas del mismo mes no comparten referencia."""
        slip = self.slip.new({
            'date_from': date(2026, 11, 2), 'date_to': date(2026, 11, 8)})
        reference = self.env['hr.automate.multipayment']._get_wage_reference(slip)
        self.assertEqual(clean_text(reference), 'Haberes 02 nov al 08 nov 2026')
        slip = self.slip.new({
            'date_from': date(2026, 9, 28), 'date_to': date(2026, 10, 4)})
        reference = self.env['hr.automate.multipayment']._get_wage_reference(slip)
        self.assertLessEqual(len(reference), 40)

    def _pago(self, code):
        journal = self.env['account.journal'].create({
            'name': 'Banco %s' % code, 'type': 'bank', 'code': code,
            'company_id': self.company.id,
            # Odoo 20: el banco del diario es el de su cuenta bancaria.
            'bank_account_id': self._company_bank_account().id,
        })
        return self.env['hr.automate.multipayment'].create({
            'company_id': self.company.id,
            'journal_id': journal.id,
            'payment_date': date(2026, 5, 5),
            'payslip_run_id': self.lote.id,
            'subtype': 'G',
            'subtype_banbif': '4',
        })

    def test_fecha_de_pago_del_origen(self):
        """La gratificación futura se abona en su fecha; la vencida y el
        lote de nómina (sin fecha de pago), hoy."""
        Pago = self.env['hr.automate.multipayment']
        today = fields.Date.context_today(Pago)
        for days, expected in ((5, today + timedelta(days=5)), (-5, today)):
            grati = self.env['hr.gratification'].new({
                'deposit_date': today + timedelta(days=days)})
            self.assertEqual(Pago._get_payment_date(grati), expected)
        self.assertEqual(Pago._get_payment_date(self.lote), today)

    def test_cuenta_cts_sin_moneda(self):
        """Con una cuenta CTS sin moneda el aviso pide completarla; antes
        decía que una cuenta «PEN» era distinta de PEN."""
        self.company.currency_id = self.env.ref('base.PEN')
        self.account.currency_id = False
        cts = self.env['hr.cts'].create({
            'year': 2026, 'type': '05', 'company_id': self.company.id,
            'payslip_run_id': self.lote.id, 'deposit_date': date(2026, 5, 15)})
        pago = self._pago('BCTS')
        pago.write({'payslip_run_id': False, 'cts_id': cts.id, 'line_ids': [(0, 0, {
            'employee_id': self.employee.id, 'bank_account_id': self.account.id,
            'amount': 100.0, 'is_txt': True})]})
        self.assertEqual(len(pago._get_txt_lines()), 1)
        self.assertIn('especificado una moneda',
                      pago._check_account(self.account, 'bcp'))
        pago.cts_dollars = True
        self.assertFalse(pago._get_txt_lines())

    def test_borrador_no_se_paga(self):
        """Las boletas en borrador o anuladas no van al TXT bancario."""
        pago = self._pago('BDRF')
        for state in ('draft', 'cancel'):
            self.slip.write({'state': state})
            self.assertFalse(list(pago._iter_origin_lines()),
                             'una boleta %s no debe pagarse' % state)
        self.slip.write({'state': 'paid'})
        self.assertEqual(len(list(pago._iter_origin_lines())), 1)

    def test_lote_sin_validar_no_genera_pagos(self):
        """Con el lote aún abierto no se generan los pagos bancarios."""
        self.assertEqual(self.lote.state, '01_ready')
        with self.assertRaises(UserError):
            self.lote.action_generate_multipayment()

    def test_moneda_distinta_a_la_de_cargo(self):
        """En haberes, una cuenta destino en otra moneda queda fuera."""
        self.slip.write({'state': 'validated'})
        pago = self._pago('BMON')
        pago.action_load_lines()
        self.assertEqual(len(pago._get_txt_lines()), 1)
        other = self.env.ref('base.USD')
        if other == self.company.currency_id:
            other = self.env.ref('base.EUR')
        other.active = True
        self.account.currency_id = other
        self.assertFalse(pago._get_txt_lines(),
                         'una cuenta en otra moneda no cabe en el TXT')

    def test_otra_moneda_bloquea_el_txt(self):
        """Una línea marcada con cuenta en otra moneda no se omite en
        silencio: el TXT no se genera hasta desmarcarla."""
        self.slip.write({'state': 'validated'})
        pago = self._pago('BMOB')
        pago.action_load_lines()
        other = self.env.ref('base.USD')
        if other == self.company.currency_id:
            other = self.env.ref('base.EUR')
        other.active = True
        self.account.currency_id = other
        with self.assertRaises(UserError):
            pago.action_generate_txt()
        pago.line_ids.is_txt = False
        self.assertFalse(pago.line_ids.filtered('is_txt') - pago._get_txt_lines())

    def test_borrador_respeta_otro_pago_finalizado(self):
        """Volver a borrador un pago no desmarca el origen si otro pago
        del mismo origen sigue finalizado."""
        pago_a = self._pago('BFA')
        pago_b = pago_a.copy({'journal_id': pago_a.journal_id.copy({
            'name': 'Banco BFB', 'code': 'BFB'}).id})
        pago_a.action_done()
        pago_b.action_done()
        pago_b.action_draft()
        self.assertTrue(self.lote.txt_generated)
        pago_a.action_draft()
        self.assertFalse(self.lote.txt_generated)

    def _company_bank_account(self):
        return self.env['res.partner.bank'].create({
            'account_number': '19100000999', 'partner_id': self.company.partner_id.id,
            'l10n_pe_bank_id': self.bank.id, 'company_id': self.company.id,
        })

    def test_cci_de_otro_banco(self):
        """Un trabajador con CCI en un banco sin diario de pago masivo se
        paga desde el diario elegido para CCI (BCP tipo B); sin ese
        diario queda fuera del TXT y se avisa."""
        self.slip.write({'state': 'validated'})
        other_bank = self.env['l10n_pe.bank'].create({
            'name': 'Banco sin diario', 'format_bank': 'interbank'})
        self.account.write({
            'l10n_pe_bank_id': other_bank.id, 'type_of_account': '3',
            'account_number': '00320000300123456713',
            'currency_id': self.company.currency_id.id})
        journal = self.env['account.journal'].create({
            'name': 'Banco CCI', 'type': 'bank', 'code': 'BCCI',
            'company_id': self.company.id,
            'bank_account_id': self._company_bank_account().id,
        })
        param = self.env['hr.main.parameter'].get_main_parameter(self.company)
        param.journals_banks = journal
        Multipayment = self.env['hr.automate.multipayment']
        result = Multipayment._generate_for_origin(
            self.lote, 'payslip_run_id', '04-2026')
        self.assertFalse(self.lote.multipayment_ids)
        self.assertIn(self.employee.name, result['params']['message'])

        param.l10n_pe_cci_journal_id = journal
        # Desde el kanban agrupado por estado llega default_state del lote.
        Multipayment.with_context(default_state='02_close')._generate_for_origin(
            self.lote, 'payslip_run_id', '04-2026')
        pago = self.lote.multipayment_ids
        self.assertEqual(pago.journal_id, journal)
        self.assertEqual(pago.state, 'draft')
        self.assertEqual(pago.line_ids.bank_account_id, self.account)
        line = pago._line_dict(pago.line_ids)
        self.assertEqual(line['acc_type'], '3')

    def test_txt_sin_abonos(self):
        """Sin líneas no se genera un TXT con solo la cabecera: el banco
        lo rechazaría."""
        charge = self.env['res.partner.bank'].create({
            'account_number': '1949887183033', 'partner_id': self.company.partner_id.id,
            'l10n_pe_bank_id': self.bank.id, 'type_of_account': '0',
            'currency_id': self.company.currency_id.id, 'company_id': self.company.id})
        journal = self.env['account.journal'].create({
            'name': 'Banco vacío', 'type': 'bank', 'code': 'BVAC',
            'company_id': self.company.id, 'bank_account_id': charge.id})
        pago = self.env['hr.automate.multipayment'].create({
            'company_id': self.company.id, 'journal_id': journal.id,
            'payment_date': date(2026, 5, 5)})
        with self.assertRaisesRegex(UserError, 'No hay abonos'):
            pago.action_generate_txt()
