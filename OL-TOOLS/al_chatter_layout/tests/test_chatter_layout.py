from odoo.tests import HttpCase, tagged


class ChatterLayoutCommon(HttpCase):

    def _run_tour(self, tour):
        admin = self.env.ref('base.user_admin')
        settings = self.env['res.users.settings']._find_or_create_for_user(admin)
        partner = self.env['res.partner'].create({'name': 'Ferretería Los Andes'})
        self.start_tour(f'/odoo/res.partner/{partner.id}', tour, login='admin')
        settings.invalidate_recordset()
        return settings


@tagged('post_install', '-at_install')
class TestChatterLayoutWide(ChatterLayoutCommon):
    browser_size = '1920x1080'

    def test_wide(self):
        settings = self._run_tour('al_chatter_layout_wide')
        self.assertEqual(settings.al_chatter_position, 'bottom')
        self.assertTrue(settings.al_chatter_hidden)

    def test_settings_reach_the_browser(self):
        settings = self.env['res.users.settings']._find_or_create_for_user(self.env.user)
        settings.set_res_users_settings({'al_chatter_position': 'side', 'al_chatter_width': 400})
        values = settings._res_users_settings_format()
        self.assertEqual(
            (values['al_chatter_position'], values['al_chatter_hidden'], values['al_chatter_width']),
            ('side', False, 400))


@tagged('post_install', '-at_install')
class TestChatterLayoutMedium(ChatterLayoutCommon):
    browser_size = '1100x800'

    def test_medium(self):
        settings = self._run_tour('al_chatter_layout_medium')
        self.assertEqual(settings.al_chatter_position, 'auto')
