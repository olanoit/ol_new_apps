# -*- coding: utf-8 -*-
"""Paquete 26 de CREVAL en el portal de obra: contrata y orden (CR-196),
cifras al día (CR-197), horas de la compañía (CR-198), equivalencia del
metrado (CR-200) y avance que valida otra persona (CR-201), con usuarios del
portal. Datos ficticios."""
import json

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE
from odoo.addons.al_construction_planner.models.construction_progress_validation import (
    VALIDATE_ACTIVITY,
)
from odoo.addons.al_construction_planner_subcontract.tests.test_contract_terms_creval import (
    PHOTO, ContractTermsCommon,
)

from .test_portal_service import PHOTOS

RULE = 'Un avance lo valida una persona distinta de quien lo registró.'


class Package26PortalMixin:
    """ZZ-FMT: partida 01.01 con contrata (100 m², 40 validados, con orden) y
    personal propio (20 m²); residente y capataz del portal, coordinador y
    gerente internos."""

    @classmethod
    def _p26_setup(cls):
        env = cls.env
        groups = ('al_construction_planner.group_planner_plan_planner,'
                  'al_construction_planner.group_planner_exec_validator,'
                  'project.group_project_manager')
        cls.coordinator = new_test_user(env, 'p26p_coordinador', name='ZZ Coordinador',
                                        groups=groups)
        cls.boss = new_test_user(
            env, 'p26p_gerente', name='ZZ Gerente',
            groups=groups + ',al_construction_planner.group_planner_operations_manager')
        cls.resident_user, cls.foreman_user = (
            new_test_user(env, login, name=name, groups='base.group_portal', password=login)
            for login, name in (('p26p_residente', 'ZZ Residente'),
                                ('p26p_capataz', 'ZZ Capataz')))
        cls.company.partner_id.tz = 'America/Lima'
        cls.contractor.name = 'ZZ DRYWALL S.A.C.'
        cls.partida.name = '01.01 Tabique drywall 12 cm'
        cls.act_wall.name = 'Tabiquería'
        cls.project.write({
            'name': 'ZZ-FMT - ZZ Oficina piso 16 (Prueba)', 'user_id': cls.coordinator.id,
            'construction_resident_id': cls.resident_user.id,
            'construction_operations_manager_id': cls.boss.id, 'construction_work_form': 'full'})
        cls.profile = env['construction.vertical.profile'].create({
            'name': 'Construcción ZZ (test)', 'code': 'zz_p26p',
            'level_template_id': cls.project.construction_level_template_id.id,
            'feature_progress_other_validator': True})
        cls.project.construction_profile_id = cls.profile
        Member = env['construction.portal.member']
        if not Member.search_count([('project_id', '=', cls.project.id),
                                    ('user_id', '=', cls.resident_user.id)]):
            Member.create({'project_id': cls.project.id, 'user_id': cls.resident_user.id,
                           'role': 'resident', 'is_default_approver': True})
        Member.create({'project_id': cls.project.id, 'user_id': cls.foreman_user.id,
                       'role': 'foreman'})
        cls.wall = cls.plan.line_ids.filtered(lambda l: l.activity_id == cls.act_wall)
        cls.wall.with_context(construction_plan_force=PLAN_FORCE).qty_planned = 100.0
        _wizard, cls.order = cls._assign(cls)
        cls.order.button_confirm()
        cls.own_line = env['construction.resource.plan.line'].with_context(
            construction_plan_force=PLAN_FORCE).create({
                'plan_id': cls.plan.id, 'task_id': cls.partida.id, 'resource_type': 'labor',
                'activity_id': cls.act_wall.id, 'stage': 'creval_tab', 'qty_planned': 20.0,
                'price_unit_planned': 30.0, 'product_uom_id': cls.m2.id})
        env['construction.task.progress'].create({
            'task_id': cls.partida.id, 'activity_id': cls.act_wall.id,
            'plan_line_id': cls.wall.id, 'qty': 40.0,
            'attachment_ids': [Command.create({'name': 'foto.jpg', 'datas': PHOTO})],
        }).action_validate()

    def _service(self, user):
        return self.env['construction.portal.service'].with_user(user).with_context(
            construction_portal_login='password')

    def _send(self, user, line, uuid, **values):
        result = self._service(user).progress(dict({
            'uuid': uuid, 'project_id': self.project.id, 'plan_line_id': line.id,
            'photos': PHOTOS, 'latitude': -12.1, 'longitude': -77.0}, **values))
        return self.env['construction.task.progress'].browse(int(result['ids']))

    def _activities(self):
        return self.project.activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref(VALIDATE_ACTIVITY))


@tagged('post_install', '-at_install')
class TestCrevalPackage26Portal(Package26PortalMixin, ContractTermsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._p26_setup()

    def _executors(self, user):
        return {row['id']: row['executor']
                for row in self._service(user).sync(self.project.id)['partidas']}

    def test_cr196_executor(self):
        executors = self._executors(self.resident_user)
        self.assertEqual(executors[self.wall.id], {
            'name': 'ZZ DRYWALL S.A.C.', 'details': ['orden %s' % self.order.name]})
        self.assertEqual(executors[self.own_line.id], {'name': 'Personal propio', 'details': []})
        self.assertEqual(self._executors(self.foreman_user),
                         {self.own_line.id: {'name': 'Personal propio', 'details': []}})
        progress = self._send(self.resident_user, self.wall, 'p26-1', qty=10)
        self.assertEqual(progress.partner_id, self.contractor)
        row = self._service(self.resident_user).sync(self.project.id)['resident']['progress'][0]
        self.assertEqual(row['executor'], executors[self.wall.id])
        progress.with_user(self.coordinator).action_validate()
        self.assertEqual(progress.construction_purchase_order_id, self.order)
        # Cancelar la orden libera la línea; con la contrata puesta, «sin orden».
        self.order.button_cancel()
        self.assertEqual(self._executors(self.resident_user)[self.wall.id]['name'],
                         'Contrata por asignar')
        self.wall.with_context(
            construction_plan_force=PLAN_FORCE).partner_id = self.contractor
        self.assertEqual(self._executors(self.resident_user)[self.wall.id], {
            'name': 'ZZ DRYWALL S.A.C.', 'details': ['sin orden']})

    def test_cr201_own_progress(self):
        service = self._service(self.resident_user)
        own = self._send(self.resident_user, self.wall, 'p26-2', qty=10)
        data = service.sync(self.project.id)
        row = data['resident']['progress'][0]
        self.assertTrue(row['own'])
        self.assertEqual(row['own_note'], 'Lo valida el coordinador de obra: ZZ Coordinador.')
        self.assertEqual((data['counters']['inbox_progress'], data['counters']['own_progress']),
                         (0, 1))
        self.assertEqual(data['own_validator'], 'el coordinador de obra')
        self.assertFalse([i for i in data['resident']['agenda'] if i['kind'] == 'cutoff'])
        rework = self.env['construction.portal.reason']._rework_for(self.company)[:1]
        reject = data['resident']['reasons']['progress_reject'][0][0]
        for action, extra in (('validate', {}), ('validate', {'qty': 5}),
                              ('reject', {'reason_id': reject}),
                              ('rework', {'rework_reason_id': rework.id})):
            with self.assertRaisesRegex(UserError, RULE):
                service.resident_progress(dict({
                    'uuid': 'p26-v-%s-%s' % (action, len(extra)), 'project_id': self.project.id,
                    'action': action, 'items': [{'id': own.id, 'seen_qty': 10}]}, **extra))
        self.assertEqual((own.state, own.qty, own.is_rework), ('draft', 10, False))
        self.assertEqual(self._activities().user_id, self.coordinator)
        self.assertEqual(self._activities().summary, 'Validar avances: 1 por validar')
        # El del capataz lo valida el residente y no cambia la actividad.
        crew = self._send(self.foreman_user, self.own_line, 'p26-3', qty=4)
        self.assertEqual(self._activities().summary, 'Validar avances: 1 por validar')
        counters = service.sync(self.project.id)['counters']
        self.assertEqual((counters['inbox_progress'], counters['own_progress']), (1, 1))
        with self.assertRaisesRegex(UserError, RULE):
            service.resident_progress({
                'uuid': 'p26-lote', 'project_id': self.project.id, 'action': 'validate',
                'items': [{'id': own.id, 'seen_qty': 10}, {'id': crew.id, 'seen_qty': 4}]})
        service.resident_progress({
            'uuid': 'p26-v-crew', 'project_id': self.project.id, 'action': 'validate',
            'items': [{'id': crew.id, 'seen_qty': 4}]})
        self.assertEqual((crew.state, crew.validator_id), ('validated', self.resident_user))
        self.assertEqual(self._activities().summary, 'Validar avances: 1 por validar')
        # Para el capataz todo sigue igual.
        self.assertEqual(self._service(self.foreman_user).sync(
            self.project.id)['own_validator'], '')
        own.with_user(self.coordinator).action_validate()
        self.assertFalse(self._activities())

    def test_cr201_forms_and_feature_off(self):
        own = self._send(self.resident_user, self.wall, 'p26-4', qty=10)
        self.project.write({'construction_work_form': 'no_coordinator'})
        service = self._service(self.resident_user)
        data = service.sync(self.project.id)
        self.assertEqual(data['resident']['progress'][0]['own_note'],
                         'Lo valida el gerente de operaciones: ZZ Gerente.')
        self.assertEqual(data['own_validator'], 'el gerente de operaciones')
        self.assertEqual(self._activities().user_id, self.boss)
        self.profile.feature_progress_other_validator = False
        self.assertFalse(self._activities())
        self.assertFalse(service.sync(self.project.id)['resident']['progress'][0]['own'])
        service.resident_progress({
            'uuid': 'p26-off', 'project_id': self.project.id, 'action': 'validate',
            'items': [{'id': own.id, 'seen_qty': 10}]})
        self.assertEqual(own.state, 'validated')
        self.assertFalse(self._activities())

    def test_cr197_cr200_duplicate_and_percentage(self):
        first = self._send(self.resident_user, self.wall, 'p26-5', mode='pct', pct=50)
        self.assertEqual(first.qty, 10.0)
        again = self._send(self.resident_user, self.wall, 'p26-5', mode='pct', pct=50)
        self.assertEqual(again, first)
        with self.assertRaisesRegex(UserError, 'mayor que lo ya registrado'):
            self._send(self.resident_user, self.wall, 'p26-6', mode='pct', pct=30)
        self.assertEqual(self._service(self.resident_user).sync(
            self.project.id)['project']['tz'], 'America/Lima')


@tagged('post_install', '-at_install')
class TestCrevalPackage26Screen(Package26PortalMixin, HttpCase, ContractTermsCommon):
    """Recorrido del portal en 360 × 800: registrar sin y con señal, la
    bandeja y los textos."""
    browser_size = '360x800'
    touch_enabled = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._p26_setup()

    def _run(self, user, script):
        response = self.url_open(
            '/construction/api/v1/login', headers={'Content-Type': 'application/json'},
            data=json.dumps({'login': user.login, 'password': user.login}))
        session = json.dumps({'token': response.json()['token'], 'name': user.name})
        self.browser_js('/obra/app/', """
(async () => {
    const wait = async (test, what) => {
        for (let i = 0; i < 100; i++) {
            const found = test();
            if (found) return found;
            await new Promise((r) => setTimeout(r, 100));
        }
        throw new Error("Sin " + what + ": " + document.getElementById("app").innerText);
    };
    const text = () => document.getElementById("app").innerText.replace(/\\s+/g, " ");
    const see = (value) => wait(() => text().includes(value), "«" + value + "»");
    const hide = (value) => { if (text().includes(value)) throw new Error("Sobra «" + value + "»: " + text()); };
    const click = async (selector, label) => (await wait(() => [...document.querySelectorAll(selector)].find(
        (el) => !el.disabled && (!label || el.innerText.includes(label))), selector + " " + (label || ""))).click();
    const type = async (selector, value) => {
        const el = await wait(() => document.querySelector(selector), selector);
        el.value = value;
        el.dispatchEvent(new Event("input", { bubbles: true }));
    };
    const photo = async () => {
        const input = await wait(() => document.querySelector("[data-photos=progress]"), "fotos");
        const canvas = document.createElement("canvas");
        canvas.width = canvas.height = 40;
        const blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
        const files = new DataTransfer();
        files.items.add(new File([blob], "foto.png", { type: "image/png" }));
        input.files = files.files;
        input.dispatchEvent(new Event("change", { bubbles: true }));
        await wait(() => document.querySelector(".thumb"), "la foto");
    };
    const signal = (on) => {
        Object.defineProperty(navigator, "onLine", { configurable: true, get: () => on });
        window.dispatchEvent(new Event(on ? "online" : "offline"));
    };
    localStorage.setItem("obra-session", '%s');
    localStorage.setItem("obra-project", "%s");
    navigator.geolocation.getCurrentPosition = (ok) => ok({ coords: { latitude: -12.1, longitude: -77 } });
    try {
        %s
        console.log("test successful");
    } catch (error) {
        console.error(error.message);
    }
})();""" % (session, self.project.id, script), ready="document.readyState === 'complete'",
            login=None, timeout=90)

    # La página arranca con la sesión ya guardada.
    BOOT = """
        if (!sessionStorage.getItem("p26")) { sessionStorage.setItem("p26", "1"); }
        const P = window.ObraPortal;
        P.state.session = JSON.parse(localStorage.getItem("obra-session"));
        P.state.projectId = Number(localStorage.getItem("obra-project"));
        await P.h.refresh();
        P.h.go("home");
    """

    def test_resident_screen(self):
        order = self.order.name
        self._run(self.resident_user, self.BOOT + """
        await see("Datos de la obra del");
        if (!/Datos de la obra del \\d\\d\\/\\d\\d\\/\\d{4} \\d\\d:\\d\\d\\./.test(text())) throw new Error(text());
        P.h.go("partidas");
        await see("residente: ZZ Residente");
        document.querySelectorAll("[data-group][aria-expanded=false]").length && await click("[data-group]");
        while (document.querySelector("[data-group][aria-expanded=false]")) document.querySelector("[data-group][aria-expanded=false]").click();
        await see("ZZ DRYWALL S.A.C. · orden ORDER");
        await see("Personal propio");
        await see("40 de 100");
        if (document.documentElement.scrollWidth > window.innerWidth) throw new Error("La lista se sale del ancho");
        await click("[data-go=progress][data-id='LINE']");
        await see("ZZ DRYWALL S.A.C. · orden ORDER");
        // CR-200
        await type("[data-bind='progress.qty']", "10");
        await see("Quedará en 50.00 % acumulado");
        await click("button", "Porcentaje");
        await type("[data-bind='progress.pct']", "30");
        await see("El avance debe ser mayor que lo ya registrado.");
        await type("[data-bind='progress.pct']", "50");
        await see("Equivale a 10.00 " + "UOM" + " hoy · quedará en 50 de 100");
        // CR-199: el aviso de la foto se retira.
        await click("[data-action=save-progress]");
        await see("Tome al menos una foto del avance.");
        await photo();
        hide("Tome al menos una foto del avance.");
        // CR-197: sin señal.
        signal(false);
        await click("[data-action=save-progress]");
        await see("Avance 01.01 Tabique drywall 12 cm: 10 ");
        await see("Reintentar el envío ahora");
        P.h.go("partidas");
        await see("10 UOM por enviar");
        signal(true);
        await see("10 UOM por validar");
        P.h.go("queue", { saved: "progress" });
        await see("Ya está en Odoo: lo valida el coordinador de obra.");
        await see("ZZ DRYWALL S.A.C. · orden ORDER · 1 foto · enviado a las");
        hide("Reintentar el envío ahora");
        P.h.go("home");
        await see("1 registrado por usted, en validación");
        if (!text().includes("0 por validar")) throw new Error(text());
        await click("[data-go=inbox]");
        await see("Por validar (1)");
        await click("[data-go=inbox][data-id]");
        await see("Usted registró este avance. Lo valida el coordinador de obra: ZZ Coordinador.");
        await see("ZZ DRYWALL S.A.C. · orden ORDER");
        if (document.querySelector("[data-action=resident-progress]") || document.querySelector(".pick-box")) throw new Error("Con botones");
        // CR-198: la misma hora con el celular en otra zona.
        P.state.data.synced_at = "2027-01-13 22:04:00";
        P.h.go("home");
        await see("Datos de la obra del 13/01/2027 17:04.");
        if (P.h.clock("2027-01-13T22:03:00Z") !== "17:03" || P.h.clock("2027-01-13 05:00:00") !== "00:00") throw new Error("Hora");
        """.replace('ORDER', order).replace('UOM', self.m2.name).replace('LINE', str(self.wall.id)))
        progress = self.wall.progress_ids.filtered(lambda p: p.state == 'draft')
        self.assertEqual((len(progress), progress.qty), (1, 10.0))

    def test_foreman_screen_and_resident_validates(self):
        self._run(self.foreman_user, self.BOOT + """
        P.h.go("partidas");
        await see("cuadrilla de ZZ Capataz");
        while (document.querySelector("[data-group][aria-expanded=false]")) document.querySelector("[data-group][aria-expanded=false]").click();
        await see("Personal propio");
        hide("ZZ DRYWALL");
        await click("[data-go=progress]");
        await type("[data-bind='progress.qty']", "4");
        await photo();
        // Dos toques seguidos registran una sola vez.
        const save = document.querySelector("[data-action=save-progress]");
        save.click();
        save.click();
        await see("Ya está en Odoo: queda por validar por el residente.");
        P.h.go("partidas");
        await see("4 UOM por validar");
        """.replace('UOM', self.m2.name))
        progress = self.own_line.progress_ids
        self.assertEqual((len(progress), progress.qty), (1, 4.0))
        self._run(self.resident_user, self.BOOT + """
        await see("1 por validar");
        P.h.go("inbox", { tab: "progress" });
        await click("[data-go=inbox][data-id]");
        await click("[data-action=resident-progress][data-kind=validate]");
        await see("Por validar (0)");
        P.h.go("partidas");
        while (document.querySelector("[data-group][aria-expanded=false]")) document.querySelector("[data-group][aria-expanded=false]").click();
        await see("4 de 20");
        hide("por validar 4");
        """)
        self.assertEqual((progress.state, progress.validator_id),
                         ('validated', self.resident_user))
