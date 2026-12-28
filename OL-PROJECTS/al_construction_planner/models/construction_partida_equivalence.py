# -*- coding: utf-8 -*-
"""De qué partida es una actividad de Project (paquete 30 de CREVAL, CR-221).

Lo que quien cotiza confirmó en un cronograma se recuerda por compañía para el
siguiente. No es un alias del catálogo: «Habilitación de estructura» dice qué
partida es esa actividad en un cronograma y no cambia cómo se leen los libros
ni los presupuestos importados."""
from odoo import api, fields, models

from .construction_partida import normalize_name


class ConstructionPartidaEquivalence(models.Model):
    _name = 'construction.partida.equivalence'
    _description = 'Equivalencia de una actividad de Project'
    _order = 'name, id'
    _check_company_auto = True

    name = fields.Char(string='Actividad de Project', required=True)
    normalized_name = fields.Char(compute='_compute_normalized_name', store=True, index=True)
    partida_id = fields.Many2one(
        'construction.partida', string='Partida del catálogo', required=True, ondelete='cascade',
        index=True, check_company=True, domain="[('state', '=', 'approved')]")
    uom_id = fields.Many2one(related='partida_id.uom_id', string='Unidad')
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, readonly=True, index=True,
        default=lambda self: self.env.company)

    _company_name_unique = models.Constraint(
        'UNIQUE(company_id, normalized_name)',
        'Esa actividad de Project ya tiene una partida.')

    @api.depends('name')
    def _compute_normalized_name(self):
        for equivalence in self:
            equivalence.normalized_name = normalize_name(equivalence.name)

    @api.model
    def _construction_known(self, company):
        """``{nombre normalizado: partida}`` de las que siguen en el catálogo; la
        partida que se unió a otra responde con la otra."""
        known = {}
        for equivalence in self.search([('company_id', '=', company.id)]):
            partida = equivalence.partida_id
            partida = partida.merged_into_id or partida
            if partida.state == 'approved':
                known[equivalence.normalized_name] = partida
        return known

    @api.model
    def _construction_remember(self, company, partidas):
        """Guarda ``{nombre de la actividad: partida}``; la última decisión
        reemplaza a la anterior. El nombre igual al de su partida no hace falta."""
        wanted = {}
        for name, partida in partidas.items():
            key = normalize_name(name)
            if key and partida.state == 'approved' and key != partida.normalized_name:
                wanted[key] = (name.strip(), partida)
        # sudo: quien cotiza recuerda lo que confirmó sin administrar el catálogo.
        self_sudo = self.sudo()
        for equivalence_sudo in self_sudo.search([
                ('company_id', '=', company.id), ('normalized_name', 'in', list(wanted))]):
            _name, partida = wanted.pop(equivalence_sudo.normalized_name)
            if equivalence_sudo.partida_id != partida:
                equivalence_sudo.partida_id = partida.id
        self_sudo.create([{'name': name, 'partida_id': partida.id, 'company_id': company.id}
                          for name, partida in wanted.values()])
