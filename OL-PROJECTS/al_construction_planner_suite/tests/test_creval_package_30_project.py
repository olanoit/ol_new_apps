# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-224: la plantilla de Project con el catálogo y el
XML de regreso, con un presupuestador sin derechos de administrador."""
import base64
from datetime import date

from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.al_construction_planner.tests.project_file import build_file, taller_rows
from odoo.addons.al_project_gantt_base.tools import project_xml
from odoo.addons.al_project_gantt_base.tools.pred_notation import parse_predecessors

from .test_package10_catalog_sale import TestPackage10CatalogSale

NS = {'p': project_xml.NAMESPACE}
WEEK = {'weekdays': {0, 1, 2, 3, 4}, 'days_off': [
    (date(2026, 7, 23), 'Feriado'), (date(2026, 7, 28), 'Feriado'),
    (date(2026, 7, 29), 'Feriado'), (date(2026, 8, 6), 'Feriado')]}


@tagged('post_install', '-at_install')
class TestCrevalPackage30Project(TestPackage10CatalogSale):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order.user_id = cls.estimator
        cls.order.construction_work_week = 'mon_fri'
        cls.Reader = cls.env['construction.schedule.file'].with_user(cls.estimator)

    def _wizard(self, content=None, filename='obra.xml'):
        order = self.order.with_user(self.estimator)
        action = order.action_construction_load_schedule()
        wizard = order.env[action['res_model']].browse(action['res_id'])
        if content:
            wizard.write({'file': base64.b64encode(content), 'filename': filename})
        return wizard

    def _xml(self, changes=None, fields=()):
        """El taller de 98 filas como XML; ``changes``: {N°: datos}."""
        rows = []
        given = taller_rows()
        for index, row in enumerate(given):
            following = given[index + 1]['level'] if index + 1 < len(given) else 0
            rows.append(dict(
                row, uid=row['number'] + 1000, summary=following > row['level'],
                links=parse_predecessors(row['preds']), **(changes or {}).get(row['number'], {})))
        return project_xml.write_project('Taller', rows, WEEK, fields)

    def _fields(self):
        return [self.Reader._partida_field(self.env.company), self.Reader._qty_field()]

    def _template(self, action):
        attachment = self.env['ir.attachment'].browse(
            int(action['url'].split('/')[-1].split('?')[0]))
        self.assertEqual(attachment.name, 'Plantilla_Project.xml')
        return etree.fromstring(attachment.raw)

    def test_cr224_template(self):
        """La plantilla se descarga sin elegir archivo y lleva la lista
        cerrada del catálogo y el calendario de la cotización."""
        self.order.write({'construction_date_start': '2026-07-13',
                          'construction_site_name': 'Taller ZZ'})
        self.env['construction.site.day.off'].create({
            'sale_order_id': self.order.id, 'date': '2026-07-15', 'reason': 'Aniversario'})
        wizard = self._wizard()
        self.assertIn('partidas al', wizard.template_note)
        root = self._template(wizard.action_download_template())
        self.assertEqual(root.findtext('p:Name', namespaces=NS), 'Taller ZZ')
        table = root.find('.//p:OutlineCode', NS)
        self.assertEqual(table.findtext('p:OnlyTableValuesAllowed', namespaces=NS), '1')
        attribute = root.find('.//p:ExtendedAttributes/p:ExtendedAttribute', NS)
        self.assertEqual(attribute.findtext('p:Alias', namespaces=NS), 'Partida del catálogo')
        self.assertEqual(attribute.findtext('p:Ltuid', namespaces=NS),
                         table.findtext('p:Guid', namespaces=NS))
        values = {node.findtext('p:Value', namespaces=NS):
                  node.findtext('p:Description', namespaces=NS)
                  for node in table.findall('.//p:Values/p:Value', NS)}
        self.assertEqual(values['Tabique tipo 1 (m2 ZZ10)'].split(' · ')[0], self.tipo1.code)
        self.assertIn('ARQ', values['Tabique tipo 1 (m2 ZZ10)'])
        off = [node.text[:10] for node in root.iterfind('.//p:Exception//p:FromDate', NS)]
        self.assertIn('2026-07-15', off)
        # La propia plantilla vuelve a leerse.
        data = self.Reader._read_book(base64.b64encode(etree.tostring(root)))
        self.assertFalse(data['errors'])
        self.assertEqual(data['calendar']['weekdays'], [0, 1, 2, 3, 4])

    def test_cr224_template_from_the_catalog(self):
        action = self.env['construction.partida'].with_user(
            self.estimator).action_download_project_template()
        self.assertTrue(self._template(action).findall('.//p:Values/p:Value', NS))

    def test_cr224_same_as_the_excel(self):
        """El .xlsx y el .xml dan las mismas fechas y predecesoras."""
        def key(data):
            return [(row['number'], row['name'], row['parent'], row['days'], row['start'],
                     row['end'], row['links']) for row in data['rows']]
        xml = self.Reader._read_book(base64.b64encode(self._xml()))
        excel = self.Reader._read_book(build_file())
        self.assertFalse(xml['errors'])
        self.assertEqual(key(xml), key(excel))
        self.assertIn('13CC', self.Reader._pred_text(13, 'SS', 0))
        self.assertEqual(self.Reader._pred_text(12, 'FS', -3), '12FC-3 días')

    def test_cr224_mode_constraint_and_catalog(self):
        labels = (self.tipo1 | self.tipo3)._construction_project_labels()
        detail = self.tipo1._construction_project_detail()
        self.assertTrue(detail.startswith(self.tipo1.code))
        content = self._xml({
            13: {'manual': True, 'constraint': 4, 'constraint_date': date(2026, 8, 11),
                 'notes': 'Con cuadrilla <propia>',
                 'fields': {'partida': labels[self.tipo1.id], 'qty': 12.5}},
            15: {'fields': {'partida': labels[self.tipo3.id]}}}, self._fields())
        self.tipo1.name = 'Tabique simple'
        self.tipo3.with_user(self.catalog_admin).action_archive_partida()
        wizard = self._wizard(content)
        self.assertTrue(wizard.can_load, wizard.report_html)
        rows = {row['number']: row for row in wizard.data['rows']}
        self.assertEqual(rows[13]['partida_id'], self.tipo1.id)
        self.assertEqual(rows[13]['qty'], 12.5)
        self.assertNotIn('partida_id', rows[15])
        self.assertIn('ahora es «Tabique simple', wizard.lost_note)
        self.assertIn('ya no está en el catálogo', wizard.lost_note)
        wizard.action_load()
        stored = {row['number']: row for row in self.order.construction_schedule_data['rows']}
        self.assertEqual((stored[13]['manual'], stored[13]['constraint'],
                          stored[13]['constraint_date']), (True, 4, '2026-08-11'))
        vals = self.env['project.task']._construction_project_values(stored[13])
        self.assertEqual(vals['construction_project_constraint'], 4)
        self.assertEqual(vals['construction_project_constraint_date'], date(2026, 8, 11))
        self.assertIn('&lt;propia>', vals['description'])

    def test_cr224_what_odoo_does_not_keep(self):
        """Recursos, costos… se nombran con su número de filas; el calendario
        se compara con el de la cotización."""
        root = etree.fromstring(self._xml())
        tasks = root.findall('.//p:Task', NS)
        for task in (tasks[4], tasks[5]):
            etree.SubElement(task, '{%s}Cost' % project_xml.NAMESPACE).text = '120'
        assignments = etree.SubElement(root, '{%s}Assignments' % project_xml.NAMESPACE)
        assignment = etree.SubElement(assignments, '{%s}Assignment' % project_xml.NAMESPACE)
        etree.SubElement(assignment, '{%s}TaskUID' % project_xml.NAMESPACE).text = '1005'
        etree.SubElement(assignment, '{%s}ResourceUID' % project_xml.NAMESPACE).text = '1'
        content = etree.tostring(root)
        wizard = self._wizard(content)
        self.assertIn('recursos en 1 fila, costos en 2 filas', wizard.lost_note)
        self.assertTrue(wizard.can_load)
        self.order.construction_work_week = 'mon_sat'
        wizard = self._wizard(content)
        self.assertIn('En la obra se trabaja y en Project no: sábado', wizard.report_html)

    def test_cr224_wrong_files(self):
        def read(content):
            return self.Reader._read_book(base64.b64encode(content))
        mpp = b'\xd0\xcf\x11\xe0' + b'\x00' * 600 + 'MSProject'.encode('utf-16-le')
        with self.assertRaisesRegex(UserError, 'Guarde el archivo en Project como XML'):
            read(mpp)
        with self.assertRaisesRegex(UserError, 'no es de Microsoft Project'):
            read(b'<?xml version="1.0"?><Otro/>')
        with self.assertRaisesRegex(UserError, 'no es un XML válido'):
            read(b'<Project>')
        with self.assertRaisesRegex(UserError, 'entidades externas'):
            read(b'<!DOCTYPE Project [<!ENTITY x SYSTEM "file:///etc/hostname">]>'
                 b'<Project xmlns="http://schemas.microsoft.com/project"><Name>&x;</Name>'
                 b'</Project>')
        with self.assertRaisesRegex(UserError, 'Importar libro de APU'):
            self.Reader._read_book(self._book([]))

    def test_cr224_half_days(self):
        content = self._xml().replace(b'PT24H0M0S', b'PT20H0M0S', 1)
        data = self.Reader._read_book(base64.b64encode(content))
        self.assertIn('2.5 días', data['errors'][0]['message'])
