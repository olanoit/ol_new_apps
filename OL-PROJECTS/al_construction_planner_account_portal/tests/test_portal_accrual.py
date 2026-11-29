# -*- coding: utf-8 -*-
"""Paquete 9, entrega 2: tareo de obra y consumo del mes desde el portal de
obra, con un maestro de obra y un residente del portal (CR-86, CR-76 y el
CR-83, punto 7). Datos ficticios."""
from datetime import date

from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner_account.tests.common import AccrualCommon


@tagged('post_install', '-at_install')
class TestPortalAccrual(AccrualCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.site, cls.p = cls._make_site('ZZ-01 (test)', [('Tabique tipo 1', 150000.0, 1000.0)],
                                         user=cls.coordinator)
        cls.foreman = new_test_user(env, 'zz_maestro_portal', groups='base.group_portal',
                                    name='Maestro de obra (test)')
        cls.resident = new_test_user(env, 'zz_residente_portal', groups='base.group_portal',
                                     name='Residente (test)')
        Member = env['construction.portal.member']
        Member.create({'project_id': cls.site.id, 'user_id': cls.foreman.id, 'role': 'foreman'})
        Member.create({'project_id': cls.site.id, 'user_id': cls.resident.id, 'role': 'resident'})

    def _service(self, user):
        return self.env['construction.portal.service'].with_user(user)

    def test_portal_tiles_follow_the_profile(self):
        data = self._service(self.resident).sync(self.site.id)
        self.assertIn('accrual', data['features'])
        self.assertIn('timesheet', data['accrual'])
        self.assertIn('accrual_timesheets', data['counters'])
        # Con la función apagada en el perfil de la obra, el portal no la ve
        # y el servicio la rechaza.
        self.profile.feature_accrual = False
        data = self._service(self.resident).sync(self.site.id)
        self.assertNotIn('accrual', data['features'])
        self.assertNotIn('accrual', data)
        with self.assertRaises(UserError):
            self._service(self.foreman).accrual_timesheet({
                'uuid': 'zz-1', 'project_id': self.site.id, 'timesheet_id': 0, 'action': 'send'})
        # Sin perfil en la obra ni en la compañía, el portal enciende todo
        # menos el cierre del devengado, que nace apagado.
        self.site.construction_profile_id = False
        self.company.construction_profile_id = False
        data = self._service(self.resident).sync(self.site.id)
        self.assertIn('progress', data['features'])
        self.assertNotIn('accrual', data['features'])

    def test_portal_timesheet_send_and_approve(self):
        timesheet = self._service(self.foreman).sync(self.site.id)['accrual']['timesheet']
        service = self._service(self.foreman)
        service.accrual_timesheet({'uuid': 'zz-send', 'project_id': self.site.id,
                                   'timesheet_id': timesheet['id'], 'action': 'send'})
        record = self.env['construction.site.timesheet'].browse(timesheet['id'])
        self.assertEqual(record.state, 'sent')
        # El mismo envío repetido (sin señal) no se aplica dos veces.
        result = service.accrual_timesheet({'uuid': 'zz-send', 'project_id': self.site.id,
                                            'timesheet_id': timesheet['id'], 'action': 'send'})
        self.assertTrue(result.get('repeated'))
        data = self._service(self.resident).sync(self.site.id)
        self.assertEqual(data['counters']['accrual_timesheets'], 1)
        with self.assertRaises(AccessError):
            self._service(self.foreman).accrual_timesheet({
                'uuid': 'zz-ok', 'project_id': self.site.id, 'timesheet_id': timesheet['id'],
                'action': 'approve'})
        self._service(self.resident).accrual_timesheet({
            'uuid': 'zz-ok2', 'project_id': self.site.id, 'timesheet_id': timesheet['id'],
            'action': 'approve'})
        self.assertIn(record.state, ('to_approve', 'approved'))

    def test_portal_consumption_send(self):
        self._report(self.p['Tabique tipo 1'], 400, date(2026, 11, 10))
        period = self.env['construction.accrual.period']._accrual_current(self.company)
        report = self.env['construction.accrual.consumption']._accrual_get_or_create(
            period, self.site)
        data = self._service(self.resident).sync(self.site.id)['accrual']['consumption']
        self.assertEqual(data['id'], report.id)
        with self.assertRaises(AccessError):
            self._service(self.foreman).accrual_consumption({
                'uuid': 'zz-c1', 'project_id': self.site.id, 'report_id': report.id,
                'lines': [], 'send': True})
        self._service(self.resident).accrual_consumption({
            'uuid': 'zz-c2', 'project_id': self.site.id, 'report_id': report.id,
            'lines': [], 'send': True})
        self.assertIn(report.state, ('to_approve', 'approved'))
