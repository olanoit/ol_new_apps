# -*- coding: utf-8 -*-
from datetime import date

from odoo.tests import Form, tagged
from odoo.tests.common import TransactionCase
from odoo.addons.al_account_base.tests.common import use_pe_company


@tagged('post_install', 'post_install_l10n', '-at_install')
class TestDeliveryGuideReport(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        use_pe_company(cls)
        cls.company = cls.env.company
        cls.company.write({
            'vat': '20512528458',
            'country_id': cls.env.ref('base.pe').id,
        })
        cls.district = cls.env.ref('l10n_pe.district_pe_030101')
        cls.partner = cls.env['res.partner'].create({
            'name': 'Cliente Guía SAC',
            'vat': '20557912879',
            'l10n_latam_identification_type_id': cls.env.ref('l10n_pe.it_RUC').id,
            'l10n_pe_district': cls.district.id,
            'street': 'Av. Prueba 123',
        })
        cls.operator = cls.env['res.partner'].create({
            'name': 'Conductor de Prueba',
            'vat': '70025425',
            'l10n_latam_identification_type_id': cls.env.ref('l10n_pe.it_DNI').id,
        })
        cls.vehicle = cls.env['l10n_pe_edi.vehicle'].create({
            'name': 'Camión de prueba',
            'license_plate': 'ABC-123',
            'operator_id': cls.operator.id,
        })
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1)
        cls.product = cls.env['product.product'].create({
            'name': 'Producto Guía', 'is_storable': True, 'weight': 1.0,
        })

    def _create_picking(self):
        picking_form = Form(self.env['stock.picking'].with_context(
            default_picking_type_id=self.warehouse.out_type_id.id))
        picking_form.partner_id = self.partner
        with picking_form.move_ids.new() as line:
            line.product_id = self.product
            line.product_uom_qty = 5.0
        picking = picking_form.save()
        picking.write({
            'l10n_pe_edi_transport_type': '02',
            'l10n_pe_edi_operator_id': self.operator.id,
            'l10n_pe_edi_vehicle_id': self.vehicle.id,
            'l10n_pe_edi_reason_for_transfer': '01',
            'l10n_pe_edi_departure_start_date': date.today(),
        })
        picking.action_confirm()
        picking.move_ids.write({'quantity': 5.0, 'picked': True})
        picking.button_validate()
        return picking

    def test_grouped_move_lines(self):
        picking = self._create_picking()
        grouped = picking._get_grouped_move_lines()
        self.assertEqual(len(grouped), 1)
        self.assertEqual(grouped[0]['product'], self.product)
        self.assertEqual(grouped[0]['quantity'], 5.0)

    def test_weight_fallback_to_shipping_weight(self):
        # producto sin peso: la suma de pesos de línea da 0 y el compute
        # debe caer al shipping_weight
        self.product.weight = 0.0
        picking = self._create_picking()
        picking.shipping_weight = 42.0
        picking._cal_weight()
        self.assertEqual(picking.weight, 42.0)
        self.product.weight = 1.0

    def test_report_renders_without_error(self):
        picking = self._create_picking()
        report = self.env.ref(
            'al_l10n_pe_delivery_guide_report.action_report_guia_remision')
        html, _ = report._render_qweb_html(report.report_name, picking.ids)
        self.assertTrue(html)

    # ------------------------------------------------------------------
    # Correcciones de la auditoría (septiembre de 2026)
    # ------------------------------------------------------------------
    def _render(self, picking):
        report = self.env.ref(
            'al_l10n_pe_delivery_guide_report.action_report_guia_remision')
        return report._render_qweb_html(report.report_name, picking.ids)[0].decode()

    def test_sender_is_the_company_not_the_warehouse_partner(self):
        """El remitente es la compañía, como en el XML; antes salía el
        contacto del almacén (vacío si el almacén no tenía)."""
        warehouse_partner = self.env['res.partner'].create({
            'name': 'ALMACÉN SIN RUC', 'street': 'Jr. Almacén 1',
            'l10n_pe_district': self.district.id,
        })
        self.warehouse.partner_id = warehouse_partner
        picking = self._create_picking()
        html = self._render(picking)
        self.assertIn(self.company.name, html)
        self.assertIn(self.company.vat, html)
        self.assertNotIn('ALMACÉN SIN RUC', html)
        # El almacén aparece como punto de partida, con su ubigeo.
        self.assertEqual(picking._l10n_pe_report_departure_partner(), warehouse_partner)
        self.assertIn('Punto de partida', html)
        self.assertIn('Jr. Almacén 1', html)
        self.assertIn(self.district.code, html)

    def test_departure_falls_back_to_company(self):
        self.warehouse.partner_id = False
        picking = self._create_picking()
        self.assertEqual(picking._l10n_pe_report_departure_partner(),
                         self.company.partner_id)

    def test_driver_license_is_printed(self):
        """«Licencia» imprime la licencia de conducir, no el DNI; el DNI
        va en su propia fila."""
        self.operator.l10n_pe_edi_operator_license = 'Q70025425'
        picking = self._create_picking()
        html = self._render(picking)
        self.assertIn('Q70025425', html)
        self.assertIn('70025425', html)

    def test_weight_unit_is_not_hardcoded(self):
        picking = self._create_picking()
        html = self._render(picking)
        self.assertIn('Peso bruto total (%s)' % picking.weight_uom_name, html)

    def test_print_button_requires_accepted_guide(self):
        """El botón solo aparece con la guía aceptada (estado «sent»), no
        con un ticket pendiente de CDR."""
        view = self.env.ref(
            'al_l10n_pe_delivery_guide_report.view_picking_form_delivery_guide_report')
        self.assertIn("l10n_pe_edi_status != 'sent'", view.arch_db)
        self.assertNotIn('l10n_pe_edi_ticket_number', view.arch_db)

    def test_unsent_guide_prints_as_draft(self):
        """El menú Imprimir saca la guía antes del envío: la impresión dice
        que no tiene validez hasta que SUNAT la acepte."""
        picking = self._create_picking()
        self.assertIn('Borrador sin validez', self._render(picking))
        picking.l10n_pe_edi_status = 'sent'
        self.assertNotIn('Borrador sin validez', self._render(picking))

    def _action_records(self, xmlid):
        from odoo.tools.safe_eval import safe_eval
        action = self.env.ref(xmlid)
        return self.env[action.res_model].search(safe_eval(action.domain or '[]'))

    def test_guide_menu_actions(self):
        """Perú ▸ Clientes ▸ Comprobantes: la entrega hecha sin guía enviada sale en
        «Guías de remisión», «Por enviar» y el análisis; al enviarla deja de
        estar pendiente."""
        picking = self._create_picking()
        self.assertIn(picking, self._action_records('al_l10n_pe_delivery_guide_report.action_guides'))
        self.assertIn(picking, self._action_records('al_l10n_pe_delivery_guide_report.action_guides_to_send'))
        self.assertIn(picking, self._action_records('al_l10n_pe_delivery_guide_report.action_guides_analysis'))
        picking.l10n_pe_edi_status = 'sent'
        self.assertNotIn(picking, self._action_records('al_l10n_pe_delivery_guide_report.action_guides_to_send'))
        # Perú ▸ Clientes ▸ Comprobantes y Perú ▸ Informes ▸ Análisis.
        ref = self.env.ref
        documents = ref('al_account_base.al_l10n_pe_customers_documents')
        self.assertEqual(ref('al_l10n_pe_delivery_guide_report.menu_guides').parent_id, documents)
        self.assertEqual(ref('al_l10n_pe_delivery_guide_report.menu_guides_to_send').parent_id, documents)
        self.assertEqual(ref('al_l10n_pe_delivery_guide_report.menu_guides_analysis').parent_id,
                         ref('al_account_base.al_l10n_pe_reporting_analysis'))
