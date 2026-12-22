# -*- coding: utf-8 -*-
"""El contratista en las hojas de trabajo (paquete 24 de CREVAL, CR-189): su
nombre y, si otro proveedor se llama igual, también su RUC."""
from odoo import api, fields, models

SEPARATOR = ' · '


class ResPartner(models.Model):
    _inherit = 'res.partner'

    construction_sheet_name = fields.Char(
        string='Nombre en las hojas de obra', compute='_compute_construction_sheet_name')

    @api.depends('name', 'vat', 'supplier_rank')
    def _compute_construction_sheet_name(self):
        names = [name for name in self.mapped('name') if name]
        repeated = {name for name, count in self._read_group(
            [('supplier_rank', '>', 0), ('name', 'in', names)], ['name'], ['__count'])
            if count > 1} if names else set()
        for partner in self:
            name = partner.name or ''
            if name in repeated:
                name += SEPARATOR + (partner.vat or 'ID %s' % partner.id)
            partner.construction_sheet_name = name

    @api.model
    def _construction_from_sheet(self, text, company):
        """Los proveedores que se llaman como dice la hoja: uno, si el nombre
        no se repite o lleva su RUC."""
        text = (text or '').strip()
        if not text:
            return self.browse()
        domain = [('company_id', 'in', (company.id, False))]

        def named(name):
            found = self.search(domain + [('name', '=', name)])
            return found.filtered('supplier_rank') or found
        found = named(text)
        if not found and SEPARATOR in text:
            name, mark = text.rsplit(SEPARATOR, 1)
            found = named(name.strip()).filtered(
                lambda p: (p.vat or '') == mark or 'ID %s' % p.id == mark)
        return found
