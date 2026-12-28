# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ConstructionPartidaCorrectWizard(models.TransientModel):
    """El jefe de presupuestos corrige la partida propuesta antes de aprobarla
    (paquete 30 de CREVAL, CR-226, punto 14), sin administrar el catálogo."""
    _name = 'construction.partida.correct.wizard'
    _description = 'Corregir la partida propuesta'

    partida_id = fields.Many2one('construction.partida', string='Partida propuesta', required=True,
                                 readonly=True)
    company_id = fields.Many2one(related='partida_id.company_id')
    name = fields.Char(string='Partida', required=True, compute='_compute_values', store=True,
                       readonly=False)
    uom_id = fields.Many2one('uom.uom', string='Unidad', required=True, compute='_compute_values',
                             store=True, readonly=False)
    specialty_account_id = fields.Many2one(
        'account.analytic.account', string='Especialidad', required=True,
        domain="[('construction_prefix', '!=', False), ('company_id', 'in', (company_id, False))]",
        compute='_compute_values', store=True, readonly=False)
    group_id = fields.Many2one(
        'construction.partida.group', string='Sub-especialidad', required=True,
        domain="[('specialty_account_id', '=', specialty_account_id), "
               "('company_id', '=', company_id)]",
        compute='_compute_values', store=True, readonly=False)

    @api.depends('partida_id')
    def _compute_values(self):
        for wizard in self:
            partida = wizard.partida_id
            wizard.name = partida.name
            wizard.uom_id = partida.uom_id
            wizard.specialty_account_id = partida.specialty_account_id
            wizard.group_id = partida.group_id

    @api.onchange('specialty_account_id')
    def _onchange_specialty_account_id(self):
        if self.group_id.specialty_account_id != self.specialty_account_id:
            self.group_id = False

    def action_save(self):
        self.ensure_one()
        self.partida_id._construction_correct({
            'name': self.name.strip(), 'uom_id': self.uom_id.id,
            'specialty_account_id': self.specialty_account_id.id, 'group_id': self.group_id.id})
        return {'type': 'ir.actions.act_window_close'}
