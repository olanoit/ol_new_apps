# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-184 y CR-185: regla única de «completo», tarjetas
y solicitud de aprobación. Usuarios sin derechos de administrador; obra
ficticia de construcción por partidas."""
from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner.models.construction_planning_content import (
    MISSING, NA, OK, PENDING)

from .common import PlannerCommon

GRP = 'al_construction_planner.group_planner_'
GOOD = {
    'item': '01.01.01', 'name': 'Falso cielo raso', 'parent': False, 'group': 1,
    'group_name': '01 Arquitectura', 'uom': 'm²', 'qty': 600.0, 'start': '2026-12-07',
    'end': '2027-01-15', 'source': 'planner', 'confirmed': True, 'cost': 100.0,
    'mode': 'labor_contract', 'partner': True, 'materials': [(2.0, 5.0)], 'labor': False,
}


@tagged('post_install', '-at_install')
class TestCrevalPackage24Content(PlannerCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company.write({'construction_send_parts': 'scope,time',
                           'construction_require_resident': False,
                           'construction_approval_engine': 'tier'})
        env['tier.definition'].search(
            [('model', '=', 'construction.resource.plan')]).active = False
        groups = f'{GRP}user,{GRP}plan_planner,project.group_project_user'
        cls.resident = new_test_user(env, 'p24_residente', name='Residente (test)', groups=groups)
        cls.coordinator = new_test_user(env, 'p24_coord', name='Coordinador (test)', groups=groups)
        cls.viewer = new_test_user(env, 'p24_consulta', name='Consulta (test)',
                                   groups=f'{GRP}user,{GRP}plan_viewer')
        manager = new_test_user(env, 'p24_gerente', name='Gerente (test)',
                                groups=f'{groups},{GRP}operations_manager')
        cls.site = env['project.project'].create({
            'name': 'ZZ-SEDE (test)', 'is_construction_site': True,
            'construction_level_template_id': env.ref(
                'al_construction_planner.level_template_works').id,
            'construction_resident_id': cls.resident.id, 'user_id': cls.coordinator.id,
            'construction_operations_manager_id': manager.id})
        cls.plan = env['construction.resource.plan'].create({
            'project_id': cls.site.id, 'date_start': '2026-12-07', 'date_end': '2027-03-26'})
        levels = cls.site.construction_level_template_id.line_ids.sorted('sequence')
        Task = env['project.task']

        def task(name, position, parent=False, **vals):
            return Task.create(dict({
                'name': name, 'project_id': cls.site.id, 'parent_id': parent and parent.id,
                'construction_level_line_id': levels[position].id,
                'construction_level': levels[position].level}, **vals))
        cls.arch = task('01 Arquitectura', 0)
        cls.elec = task('02 Eléctricas', 0)
        sub_a, sub_e = task('01.01 Cielos', 1, cls.arch), task('02.01 Tableros', 1, cls.elec)
        cls.unit = env.ref('uom.product_uom_unit')
        vals = {'construction_qty': 10.0, 'construction_uom_id': cls.unit.id}
        cls.ceiling = task('01.01.01 Falso cielo raso', 2, sub_a, construction_item='01.01.01',
                           construction_execution_mode='labor_contract', **vals)
        cls.board = task('02.01.01 Tablero', 2, sub_e, construction_item='02.01.01',
                         construction_execution_mode='own', **vals)
        cls.tasks = cls.ceiling | cls.board
        cls.supplier = env['res.partner'].create({'name': 'CONTRATISTA ZZ-1'})
        activity = env['construction.labor.activity'].search([], limit=1)
        stage = env.ref('al_construction_planner.stage_works_execution').code

        def line(where, kind, **extra):
            values = {'plan_id': cls.plan.id, 'task_id': where.id, 'resource_type': kind,
                      'stage': stage, 'qty_planned': 10.0, 'price_unit_planned': 5.0,
                      'product_uom_id': cls.unit.id}
            if kind == 'material':
                values['product_id'] = env['product.product'].create(
                    {'name': 'Plancha (test)', 'is_storable': True}).id
            else:
                values['activity_id'] = activity.id
            return env['construction.resource.plan.line'].create(dict(values, **extra))
        cls.contract_line = line(cls.ceiling, 'contract')
        cls.material_line = line(cls.ceiling, 'material')
        cls.labor_line = line(cls.board, 'labor')

    def _states(self, **changes):
        content = self.site._construction_content_evaluate([dict(GOOD, key=1, **changes)])
        return content['partidas'][0]['parts'], [i['text'] for i in content['issues']]

    def _dates(self, source='planner', tasks=None):
        start, end = self.env['construction.space.stage']._task_date_fields()
        tasks = tasks or self.tasks
        tasks.write({start: '2026-12-07 13:00:00', end: '2027-01-15 22:00:00'})
        tasks._construction_mark_dates(source)

    def _cards(self, user=None):
        self.env.invalidate_all()
        data = self.site.with_user(user or self.resident).get_construction_planning_matrix()
        return {card['code']: card for card in data['content']['cards']}, data

    # ------------------------------------------------------------------
    # CR-185: la regla
    # ------------------------------------------------------------------
    def test_rule_table(self):
        self.assertEqual(self._states(), (dict.fromkeys(
            ('scope', 'time', 'cost', 'materials', 'labor'), OK), []))
        for changes, part, state, text in (
                ({'uom': ''}, 'scope', MISSING, 'Falta unidad'),
                ({'qty': 0}, 'scope', MISSING, 'Falta metrado'),
                ({'start': False}, 'time', MISSING, 'Falta fecha'),
                ({'end': False}, 'time', MISSING, 'Falta fecha'),
                ({'source': 'system'}, 'time', MISSING, 'Falta fecha'),
                ({'source': 'none'}, 'time', MISSING, 'Falta fecha'),
                ({'source': 'budget', 'confirmed': False}, 'time', PENDING, 'Fechas por confirmar'),
                ({'source': 'budget'}, 'time', OK, None),
                ({'cost': 0}, 'cost', MISSING, 'Falta costo'),
                ({'materials': []}, 'materials', NA, None),
                ({'mode': 'full_contract', 'materials': [(0, 0)]}, 'materials', NA, None),
                ({'materials': [(2, 0), (1, 1)]}, 'materials', MISSING,
                 'Falta cantidad o precio en 1 material(es)'),
                ({'partner': False}, 'labor', MISSING, 'Falta contratista'),
                ({'mode': False}, 'labor', MISSING, 'Falta modalidad'),
                ({'mode': 'own'}, 'labor', MISSING, 'Falta mano de obra o cuadrilla'),
                ({'mode': 'own', 'labor': True}, 'labor', OK, None)):
            with self.subTest(changes=changes):
                parts, texts = self._states(**changes)
                self.assertEqual(parts[part], state)
                self.assertEqual(texts, [text] if text else [])

    def test_sublevels(self):
        """La partida con subpartidas vale lo que ellas, y sus metrados suman."""
        rows = [dict(GOOD, key=1, start=False, partner=False),
                dict(GOOD, key=2, parent=1, item='01.01.01.01', qty=300.0),
                dict(GOOD, key=3, parent=1, item='01.01.01.02', qty=260.0, partner=False)]
        content = self.site._construction_content_evaluate(rows)
        self.assertEqual(len(content['partidas']), 1)
        self.assertEqual(content['partidas'][0]['parts'], {
            'scope': MISSING, 'time': OK, 'cost': OK, 'materials': OK, 'labor': MISSING})
        self.assertEqual([(i['key'], i['text']) for i in content['issues']], [
            (1, 'Las subpartidas suman 560.00 de 600.00 m²'), (3, 'Falta contratista')])
        rows[2].update(qty=300.0, partner=True)
        self.assertFalse(self.site._construction_content_evaluate(rows)['issues'])

    # ------------------------------------------------------------------
    # CR-184: tarjetas
    # ------------------------------------------------------------------
    def test_cards(self):
        self._dates('budget')
        cards, data = self._cards()
        self.assertEqual({code: card['text'] for code, card in cards.items()}, {
            'scope': 'Completo', 'time': '2 por confirmar', 'cost': 'Completo',
            'materials': 'Completo', 'labor': 'Falta 1'})
        self.assertEqual((cards['materials']['total'], cards['materials']['na']), (1, 1))
        self.assertEqual(data['content']['plan_label'], 'Plan en preparación')
        self.assertEqual([issue['item'] for issue in data['content']['issues']
                          if issue['part'] == 'labor'], ['01.01.01'])
        self.assertEqual(len(data['content']['groups']), 2)

    def test_system_dates_are_missing(self):
        self.env['construction.space.stage']._sync_from_plan(self.plan)
        self.assertEqual(set(self.tasks.mapped('construction_date_source')), {'system'})
        self.assertEqual(self._cards()[0]['time']['text'], 'Faltan 2')
        # Moverla en el Cronograma la completa.
        stage = self.ceiling.construction_stage_ids[:1]
        stage.with_user(self.resident).sudo().action_gantt_reschedule('2026-12-14', '2026-12-18')
        self.assertEqual(self._cards()[0]['time']['text'], 'Falta 1')

    def test_confirm_dates(self):
        self._dates('budget')
        with self.assertRaises(AccessError):
            self.site.with_user(self.viewer).action_construction_confirm_dates()
        site = self.site.with_user(self.resident)
        self.assertEqual(site.action_construction_confirm_dates(self.elec.id), 1)
        self.assertEqual(self._cards()[0]['time']['text'], '1 por confirmar')
        site.action_construction_confirm_dates()
        self.assertEqual(self._cards()[0]['time']['text'], 'Completo')
        self.assertIn('Fechas de presupuestos confirmadas', self.site.message_ids[0].body)

    def test_viewer_has_the_tab(self):
        """Quien consulta ve las tarjetas en la ficha, sin márgenes ni ajustes;
        quien ejecuta, la pestaña de siempre y una sola vez."""
        reader = new_test_user(self.env, 'p24_solo_consulta', groups=f'{GRP}plan_viewer')
        form = self.env.ref('project.edit_project')
        for user, name in ((reader, 'construction_planning_viewer'),
                           (self.viewer, 'construction_planning')):
            arch = etree.fromstring(self.site.with_user(user).get_view(form.id, 'form')['arch'])
            pages = arch.xpath("//page[starts-with(@name, 'construction_planning')]")
            self.assertEqual([page.get('name') for page in pages], [name])
            self.assertTrue(pages[0].xpath(".//widget[@name='construction_planning_matrix']"))
        self.assertFalse(etree.fromstring(self.site.with_user(reader).get_view(
            form.id, 'form')['arch']).xpath("//field[@name='construction_work_week']"))
        self.assertTrue(self.site.with_user(reader).get_construction_planning_matrix()['content'])

    def test_viewer_sees_the_list_only(self):
        cards, data = self._cards(self.viewer)
        self.assertTrue(data['content']['issues'])
        self.assertFalse(data['content']['can_edit'])
        with self.assertRaises(AccessError):
            self.site.with_user(self.viewer).action_construction_content_open(
                self.ceiling.id, 'labor', 'partner')

    def test_approved_plan_keeps_what_is_missing(self):
        self._dates()
        self.plan.with_user(self.resident).action_request_approval()
        self.assertEqual(self.plan.state, 'approved')
        cards, data = self._cards()
        self.assertEqual(cards['labor']['text'], 'Falta 1')
        self.assertEqual(data['content']['plan_label'], 'Plan aprobado')
        # Lo que decide si opera no cambia.
        self.assertEqual(data['parts'][2]['state'], 'approved')
        strip = self.site._construction_planning_strip()
        self.assertEqual([part['content'] for part in strip], [OK, OK, OK, OK, MISSING])

    def test_other_vertical_does_not_change(self):
        self.site.construction_level_template_id.planning_by_content = False
        data = self.site.with_user(self.resident).get_construction_planning_matrix()
        self.assertFalse(data['content'])
        self.assertNotIn('content', self.site._construction_planning_strip()[0])
        self.assertFalse(self.plan.get_construction_plan_content())
        self.plan.with_user(self.resident).action_request_approval()
        self.assertEqual(self.plan.state, 'approved')

    # ------------------------------------------------------------------
    # CR-185: solicitud de aprobación
    # ------------------------------------------------------------------
    def test_request_stops_and_setting(self):
        plan = self.plan.with_user(self.resident)
        with self.assertRaisesRegex(UserError, r'(?s)Tiempo: 2.*01\.01\.01 Falso.*Falta fecha'):
            plan.action_request_approval()
        self._dates()
        self.company.construction_send_parts = 'scope,time,labor'
        with self.assertRaisesRegex(UserError, 'Mano de obra: 1'):
            plan.action_request_approval()
        self.contract_line.partner_id = self.supplier
        plan.action_request_approval()
        self.assertEqual(plan.state, 'approved')

    def test_empty_setting_only_warns(self):
        self.company.construction_send_parts = ''
        blocking, warnings = self.site._construction_content_split(
            self.site._construction_content())
        self.assertFalse(blocking)
        self.assertEqual(len(warnings), 3)
        self.plan.with_user(self.resident).action_request_approval()
        self.assertEqual(self.plan.state, 'approved')

    def test_plan_view_of_the_approver(self):
        """Fuera de la venta y tramos, con «Ve montos» y sin él."""
        self.board.construction_out_of_sale = True
        self.env['tier.definition'].create({
            'name': 'Coordinador (test)', 'model_id': self.env['ir.model']._get_id(self.plan._name),
            'review_type': 'individual', 'reviewer_id': self.coordinator.id,
            'definition_domain': '[]', 'company_id': self.company.id})
        self._dates()
        self.plan.with_user(self.resident).action_request_approval()
        self.assertEqual(self.plan.state, 'to_approve')
        self.env.invalidate_all()
        data = self.plan.with_user(self.coordinator).get_construction_plan_content()
        self.assertEqual(data['plan_label'], 'Plan por aprobar')
        self.assertEqual([(s['user'], s['state']) for s in data['steps']],
                         [(self.coordinator.name, 'pending')])
        self.assertFalse(data['outside']['amounts'])
        self.assertEqual(data['outside']['rows'][0]['cost'], '')
        self.coordinator.group_ids += self.env.ref(GRP + 'amounts')
        self.env.invalidate_all()
        data = self.plan.with_user(self.coordinator).get_construction_plan_content()
        self.assertEqual(data['outside']['rows'][0]['cost'], '50.00')
        self.assertIn('50.00', data['outside']['title'])
