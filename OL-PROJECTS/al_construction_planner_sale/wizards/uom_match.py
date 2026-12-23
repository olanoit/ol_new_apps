# -*- coding: utf-8 -*-
"""Unidades sin equivalencia (paquete 22 de CREVAL, CR-172): la revisión de un
presupuesto lista cada unidad desconocida una vez; la que se elige queda como
equivalencia de la compañía."""
from odoo import api, fields, models
from odoo.exceptions import UserError


class ConstructionUomMatchLine(models.TransientModel):
    _name = 'construction.uom.match.line'
    _description = 'Unidad sin equivalencia'
    _order = 'id'

    import_id = fields.Many2one('construction.budget.import.wizard', ondelete='cascade')
    book_id = fields.Many2one('construction.budget.book.wizard', ondelete='cascade')
    name = fields.Char(string='Escrito en el archivo', readonly=True)
    first_row = fields.Char(string='Primera partida', readonly=True)
    line_count = fields.Integer(string='Partidas', readonly=True)
    suggested_id = fields.Many2one('uom.uom', readonly=True)
    uom_id = fields.Many2one('uom.uom', string='Unidad de Odoo')
    state = fields.Selection(
        [('suggested', 'Sugerida'), ('missing', 'Por elegir'), ('chosen', 'Elegida')],
        string='Estado', compute='_compute_state')

    @api.depends('uom_id', 'suggested_id')
    def _compute_state(self):
        for line in self:
            line.state = 'missing' if not line.uom_id else \
                'suggested' if line.uom_id == line.suggested_id else 'chosen'


class ConstructionUomMatchMixin(models.AbstractModel):
    """La tabla y lo que comparten los asistentes que leen un presupuesto."""
    _name = 'construction.uom.match.mixin'
    _description = 'Unidades sin equivalencia de un presupuesto'

    uom_pending = fields.Boolean(compute='_compute_uom_pending')

    @api.depends('uom_line_ids.uom_id')
    def _compute_uom_pending(self):
        for wizard in self:
            wizard.uom_pending = any(not line.uom_id for line in wizard.uom_line_ids)

    @api.model
    def _uom_unknown(self, rows, company):
        """``[(texto, primera partida)]`` → una entrada por texto, con cuántas
        partidas la usan y la unidad parecida."""
        Alias = self.env['construction.uom.alias']
        result = {}
        for text, label in rows:
            entry = result.setdefault(text.strip().lower(), {
                'name': text, 'first_row': label, 'line_count': 0})
            entry['line_count'] += 1
        for entry in result.values():
            entry['suggested_id'] = Alias._construction_suggest(entry['name'], company).id
        return list(result.values())

    def _uom_set_lines(self, rows):
        """Rehace la tabla; lo ya elegido para un texto se conserva."""
        self.ensure_one()
        chosen = {line.name: line.uom_id.id for line in self.uom_line_ids if line.uom_id}
        self.uom_line_ids = [fields.Command.clear()] + [fields.Command.create(dict(
            entry, uom_id=chosen.get(entry['name']) or entry['suggested_id']))
            for entry in self._uom_unknown(rows, self.company_id or self.env.company)]

    def _uom_remember(self):
        """Guarda las unidades elegidas; sin alguna, no sigue."""
        self.ensure_one()
        missing = self.uom_line_ids.filtered(lambda line: not line.uom_id)
        if missing:
            raise UserError(self.env._(
                'Elija la unidad de Odoo de: %s.', ', '.join(missing.mapped('name'))))
        for line in self.uom_line_ids:
            self.env['construction.uom.alias']._construction_remember(
                line.name, line.uom_id, self.company_id or self.env.company)

    @api.model
    def _uom_recognized(self, texts, company):
        """«Se reconocieron «MTS» como MTS. y «GLB/» como GLB.»"""
        Alias = self.env['construction.uom.alias']
        found = []
        for text in dict.fromkeys(filter(None, texts)):
            alias = Alias._construction_match(text, company)
            if alias and not Alias._construction_same_text(alias.name, text):
                found.append(self.env._('«%(text)s» como %(alias)s', text=text,
                                        alias=alias.name.strip()))
        if not found:
            return ''
        joined = self.env._('%(list)s y %(last)s', list=', '.join(found[:-1]), last=found[-1]) \
            if len(found) > 1 else found[0]
        joined = joined.rstrip('.')
        return self.env._('Se reconocieron %s.', joined) if len(found) > 1 else \
            self.env._('Se reconoció %s.', joined)
