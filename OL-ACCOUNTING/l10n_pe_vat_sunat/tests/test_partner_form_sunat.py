# -*- coding: utf-8 -*-
"""Los indicadores de padrón del contacto (buen contribuyente, agente de
retención y los que añaden otros módulos) van en la pestaña «SUNAT», con su
etiqueta: junto al RUC se pintaban como casillas sueltas, sin nombre."""
from lxml import etree

from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPartnerFormSunat(TransactionCase):

    def test_padron_flags_are_in_the_sunat_page_with_label(self):
        view = self.env.ref('base.view_partner_form')
        arch = etree.fromstring(self.env['res.partner'].get_view(view.id, 'form')['arch'])
        group = arch.xpath("//page[@name='l10n_pe_sunat']//group[@name='l10n_pe_igv_regimes']")
        self.assertEqual(len(group), 1)
        flags = ['is_good_taxpayer', 'is_retention_agent']
        # Los que suman retenciones y percepciones, si están instalados.
        flags += [name for name in ('l10n_pe_is_perception_agent', 'l10n_pe_perception_excluded')
                  if name in self.env['res.partner']._fields]
        for name in flags:
            nodes = arch.xpath("//field[@name='%s']" % name)
            self.assertEqual(len(nodes), 1, name)
            node = nodes[0]
            self.assertIs(node.getparent(), group[0],
                          "%s debe estar en «Regímenes del IGV» de la pestaña SUNAT" % name)
            self.assertNotEqual(node.get('nolabel'), '1', name)
        # Hijo directo de un <group>: el cliente web le pone su etiqueta.
        self.assertEqual(group[0].tag, 'group')
