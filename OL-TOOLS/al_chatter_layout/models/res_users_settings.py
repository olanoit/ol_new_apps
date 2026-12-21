from odoo import fields, models


class ResUsersSettings(models.Model):
    _inherit = 'res.users.settings'

    # Llegan al navegador con la sesión y se guardan con set_res_users_settings.
    al_chatter_position = fields.Selection(
        [('auto', 'Automático'), ('side', 'Al costado'), ('bottom', 'Debajo')],
        string='Posición del chatter', default='auto', required=True)
    al_chatter_hidden = fields.Boolean(string='Chatter oculto')
    al_chatter_width = fields.Integer(
        string='Ancho del chatter', help='Ancho en píxeles cuando está al costado; 0 es el de Odoo.')
