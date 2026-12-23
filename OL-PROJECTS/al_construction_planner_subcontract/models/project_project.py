# -*- coding: utf-8 -*-
from odoo import fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    construction_settlement_count = fields.Integer(
        string='Nº de liquidaciones', compute='_compute_construction_settlement_count')

    def _construction_site_address(self):
        """Dirección de la obra en los impresos de contratas (CR-191, CR-193):
        la de entrega de su venta si es otro contacto que el cliente, la de su
        sede o la del contacto de la obra. Calle, distrito y ciudad."""
        self.ensure_one()
        # sudo: la venta es de Ventas y la sede, de Nómina; solo se imprime la
        # dirección.
        project_sudo = self.sudo()
        partner = self.env['res.partner']
        if 'sale_order_id' in project_sudo._fields:
            order_sudo = project_sudo.sale_order_id
            if order_sudo.partner_shipping_id != order_sudo.partner_id:
                partner = order_sudo.partner_shipping_id
        if not partner and 'construction_hr_site_ids' in project_sudo._fields:
            site = project_sudo.construction_hr_site_ids[:1]
            for name in ('address_id', 'partner_id'):
                if name in site._fields and site[name]:
                    partner = site[name]
                    break
        partner = partner or project_sudo.partner_id
        district = 'l10n_pe_district' in partner._fields and partner.l10n_pe_district.name
        return ', '.join(p for p in (partner.street, district, partner.city) if p)

    def _compute_construction_settlement_count(self):
        counts = dict(self.env['construction.contract.settlement']._read_group(
            [('project_id', 'in', self.ids)], ['project_id'], ['__count']))
        for project in self:
            project.construction_settlement_count = counts.get(project, 0)

    def action_view_construction_settlements(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Liquidaciones de %s', self.display_name),
            'res_model': 'construction.contract.settlement',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }
