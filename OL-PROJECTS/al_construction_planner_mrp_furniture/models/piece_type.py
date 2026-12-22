# -*- coding: utf-8 -*-
"""Tipos de pieza (paquete 1.34, M134-01): el despiece escribe el mismo tipo de
varias formas; el catálogo las reúne para embalar y recibir por tipo."""
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .request_breakdown import norm

INITIAL_TYPES = ('Puerta', 'Base', 'Lateral', 'Frente de cajón', 'Repisa', 'Fondo', 'Divisor',
                 'Techo', 'Tapa', 'Zócalo', 'Suple')


class ConstructionPieceType(models.Model):
    _name = 'construction.piece.type'
    _description = 'Tipo de pieza'
    _order = 'sequence, id'

    name = fields.Char(string='Tipo de pieza', required=True)
    sequence = fields.Integer(string='Orden', default=10)
    active = fields.Boolean(string='Activo', default=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True,
        default=lambda self: self.env.company)
    key = fields.Char(compute='_compute_key', store=True)
    alias_ids = fields.One2many(
        'construction.piece.type.alias', 'type_id', string='Otros nombres en el despiece')

    _key_unique = models.UniqueIndex('(company_id, key)', 'Ese tipo de pieza ya existe.')

    @api.depends('name')
    def _compute_key(self):
        for record in self:
            record.key = norm(record.name)

    @api.constrains('name', 'company_id')
    def _check_name(self):
        for record in self:
            other = record.env['construction.piece.type.alias'].search([
                ('company_id', '=', record.company_id.id), ('key', '=', record.key),
                ('type_id', '!=', record.id), ('type_id', '!=', False)], limit=1)
            if other:
                raise ValidationError(self.env._(
                    '«%(name)s» ya es otro nombre de %(type)s.', name=record.name,
                    type=other.type_id.name))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        # sudo: las piezas de cualquier requerimiento de la compañía cuentan.
        used = self.env['construction.breakdown.piece'].sudo().search(
            [('piece_type_id', 'in', self.ids)], limit=1).piece_type_id \
            or self.env['construction.packing.group'].sudo().search(
                [('piece_type_id', 'in', self.ids)], limit=1).piece_type_id
        if used:
            raise UserError(self.env._(
                '«%s» ya se usó en un despiece: archívalo en vez de borrarlo.', used[:1].name))

    @api.model
    def _by_key(self, company):
        """{texto normalizado: tipo} de los tipos activos de la compañía."""
        types = self.search([('company_id', '=', company.id)])
        result = {alias.key: alias.type_id for alias in types.alias_ids}
        result.update({record.key: record for record in types})
        return result

    def _learn(self, texts):
        """Suma los textos a los otros nombres del tipo."""
        self.ensure_one()
        Alias = self.env['construction.piece.type.alias']
        for text in texts:
            key = norm(text)
            if not key or key == self.key:
                continue
            alias = Alias.search([
                ('company_id', '=', self.company_id.id), ('key', '=', key)], limit=1)
            if alias:
                alias.type_id = self
            else:
                Alias.create({'name': ' '.join(text.split()), 'type_id': self.id,
                              'company_id': self.company_id.id})

    @api.model
    def _create_initial(self, companies):
        """Los tipos con que empieza cada compañía que aún no tiene ninguno."""
        for company in companies:
            if self.with_context(active_test=False).search_count(
                    [('company_id', '=', company.id)], limit=1):
                continue
            self.create([{'name': name, 'sequence': number * 10, 'company_id': company.id}
                         for number, name in enumerate(INITIAL_TYPES, start=1)])

    @api.model
    def _assign_loaded(self, companies):
        """Da tipo a las piezas ya cargadas. Devuelve {(compañía, texto):
        piezas} de los textos que nadie reconoce."""
        pending = defaultdict(lambda: self.env['construction.breakdown.piece'])
        for company in companies:
            by_key = self._by_key(company)
            for text, pieces in self.env['construction.breakdown.piece']._read_group(
                    [('company_id', '=', company.id), ('piece_type_id', '=', False)],
                    ['piece_type'], ['id:recordset']):
                found = by_key.get(norm(text))
                if found:
                    pieces.piece_type_id = found
                else:
                    pending[company, text or ''] |= pieces
        return pending

    @api.model
    def action_assign_loaded(self):
        """«Asignar a los despieces cargados»: asigna y lista lo que falta."""
        self.check_access('write')
        # sudo: quien configura Manufactura no edita los requerimientos.
        pending_sudo = self.sudo()._assign_loaded(self.env.company)
        wizard = self.env['construction.piece.type.assign'].create({
            'line_ids': [fields.Command.create({
                'text': text, 'qty': sum(pieces.mapped('qty')),
                'request_names': ', '.join(pieces.request_id.mapped('name'))})
                for (_company, text), pieces in sorted(
                    pending_sudo.items(), key=lambda item: item[0][1])]})
        return {'type': 'ir.actions.act_window', 'res_model': wizard._name, 'res_id': wizard.id,
                'view_mode': 'form', 'target': 'new',
                'name': self.env._('Tipos de los despieces cargados')}


class ConstructionPieceTypeAlias(models.Model):
    _name = 'construction.piece.type.alias'
    _description = 'Otro nombre de un tipo de pieza'
    _order = 'name, id'

    name = fields.Char(string='Texto en el despiece', required=True)
    key = fields.Char(compute='_compute_key', store=True)
    type_id = fields.Many2one(
        'construction.piece.type', string='Tipo de pieza', ondelete='cascade', index=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True,
        default=lambda self: self.env.company)

    _key_unique = models.UniqueIndex(
        '(company_id, key)', 'Ese texto ya es otro nombre de un tipo de pieza.')

    @api.depends('name')
    def _compute_key(self):
        for alias in self:
            alias.key = norm(alias.name)

    @api.constrains('name', 'type_id', 'company_id')
    def _check_type_name(self):
        for alias in self:
            other = self.env['construction.piece.type'].search([
                ('company_id', '=', alias.company_id.id), ('key', '=', alias.key),
                ('id', '!=', alias.type_id.id)], limit=1)
            if alias.type_id and other:
                raise ValidationError(self.env._(
                    '«%s» es el nombre de otro tipo de pieza.', alias.name))

    @api.model
    def name_create(self, name):
        """La etiqueta se crea antes de guardar la fila: la que quedó suelta o
        es de un tipo archivado se vuelve a usar."""
        alias = self.search([('company_id', '=', self.env.company.id),
                             ('key', '=', norm(name))], limit=1)
        if alias and alias.type_id.active:
            raise UserError(self.env._(
                '«%(text)s» ya es otro nombre de %(type)s.', text=alias.name,
                type=alias.type_id.name))
        alias = alias or self.create({'name': ' '.join(name.split())})
        return alias.id, alias.display_name


class ConstructionPieceTypeAssign(models.TransientModel):
    _name = 'construction.piece.type.assign'
    _description = 'Textos de los despieces cargados sin tipo de pieza'

    line_ids = fields.One2many('construction.piece.type.assign.line', 'wizard_id')

    def action_assign(self):
        self.ensure_one()
        self.env['construction.piece.type'].check_access('write')
        for line in self.line_ids.filtered('type_id'):
            line.type_id._learn([line.text])
        # sudo: quien configura Manufactura no edita los requerimientos.
        Type_sudo = self.env['construction.piece.type'].sudo()
        Type_sudo._assign_loaded(self.env.company)
        blank = self.line_ids.filtered(lambda l: l.type_id and not norm(l.text))
        if blank:
            self.env['construction.breakdown.piece'].sudo().search([
                ('company_id', '=', self.env.company.id), ('piece_type_id', '=', False),
                ('piece_type', 'in', (False, ''))]).piece_type_id = blank[:1].type_id.id
        return {'type': 'ir.actions.act_window_close'}


class ConstructionPieceTypeAssignLine(models.TransientModel):
    _name = 'construction.piece.type.assign.line'
    _description = 'Texto sin tipo de pieza'

    wizard_id = fields.Many2one('construction.piece.type.assign', required=True, ondelete='cascade')
    text = fields.Char(string='Texto en el despiece', readonly=True)
    qty = fields.Integer(string='Piezas', readonly=True)
    request_names = fields.Char(string='Requerimientos', readonly=True)
    type_id = fields.Many2one('construction.piece.type', string='Tipo de pieza')


class ConstructionBreakdownPiece(models.Model):
    _inherit = 'construction.breakdown.piece'

    # El texto del archivo (piece_type) se conserva como llegó.
    piece_type_id = fields.Many2one(
        'construction.piece.type', string='Tipo de pieza', ondelete='restrict', index=True)


class ResCompany(models.Model):
    _inherit = 'res.company'

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        # sudo: crear una compañía no da acceso a la configuración de Manufactura.
        self.env['construction.piece.type'].sudo()._create_initial(companies)
        return companies


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    # ------------------------------------------------------------------
    # Tipos en la carga del despiece
    # ------------------------------------------------------------------
    def _breakdown_types(self, load):
        """[{text, key, pieces, type_id, known}] de los textos del archivo,
        primero los que faltan elegir."""
        # sudo: el encargado de corte no configura Manufactura.
        by_key = self.env['construction.piece.type'].sudo()._by_key(self.company_id)
        chosen = load.data.get('types') or {}
        rows = {}
        for row in self._breakdown_kept(load.data) + self._breakdown_unassigned(load.data):
            key = norm(row['type'])
            found = by_key.get(key)
            item = rows.setdefault(key, {
                'key': key, 'text': ' '.join(row['type'].split()) or self.env._('(sin texto)'),
                'pieces': 0, 'type_id': chosen.get(key) or (found.id if found else False),
                'known': bool(found)})
            item['pieces'] += int(row['qty'])
        return sorted(rows.values(), key=lambda r: (r['known'], -r['pieces'], r['text']))

    def _breakdown_types_data(self, load):
        rows = self._breakdown_types(load)
        return {
            'rows': rows, 'pending': sum(1 for row in rows if not row['type_id']),
            'unknown': sum(1 for row in rows if not row['known']),
            'options': [{'id': t.id, 'name': t.name} for t in self.env['construction.piece.type']
                        .sudo().search([('company_id', '=', self.company_id.id)])]}

    def _breakdown_step1(self, load):
        return dict(super()._breakdown_step1(load), types=self._breakdown_types_data(load))

    def _check_breakdown_types(self, load):
        missing = [row['text'] for row in self._breakdown_types(load) if not row['type_id']]
        if missing:
            raise UserError(self.env._(
                'Elige el tipo de pieza de: %s.', ', '.join(missing[:10])))

    def breakdown_types(self, load_id, choices):
        """``choices``: {texto normalizado: tipo}."""
        load = self._breakdown_load(load_id)
        valid = set(self.env['construction.piece.type'].sudo().search(
            [('company_id', '=', self.company_id.id)]).ids)
        keys = {row['key'] for row in self._breakdown_types(load)}
        chosen = dict(load.data.get('types') or {})
        for key, type_id in (choices or {}).items():
            if key not in keys or type_id and type_id not in valid:
                raise UserError(self.env._('Elige un tipo de pieza de la lista.'))
            chosen[key] = type_id or False
        load.data = dict(load.data, types=chosen)
        return self._breakdown_types_data(load)

    def breakdown_create_type(self, load_id, name):
        """«Crear tipo» desde la carga, por el encargado de corte."""
        self._breakdown_load(load_id)
        name = ' '.join((name or '').split())
        if not name:
            raise UserError(self.env._('Escribe el nombre del tipo de pieza.'))
        Type_sudo = self.env['construction.piece.type'].sudo()
        found = Type_sudo.with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id), ('key', '=', norm(name))], limit=1)
        if found:
            found.active = True
        else:
            last = Type_sudo.search([('company_id', '=', self.company_id.id)],
                                    order='sequence desc', limit=1)
            found = Type_sudo.create({'name': name, 'company_id': self.company_id.id,
                                      'sequence': last.sequence + 10})
        return {'id': found.id, 'name': found.name}

    def breakdown_match(self, load_id):
        self._check_breakdown_types(self._breakdown_load(load_id))
        return super().breakdown_match(load_id)

    def breakdown_apply(self, load_id):
        self._check_breakdown_types(self._breakdown_load(load_id))
        return super().breakdown_apply(load_id)

    def _breakdown_remember(self, load, products):
        super()._breakdown_remember(load, products)
        by_key = self.env['construction.piece.type']._by_key(self.company_id)
        for row in self._breakdown_types(load):
            found = by_key.get(row['key'])
            if row['key'] and row['type_id'] and (not found or found.id != row['type_id']):
                self.env['construction.piece.type'].browse(row['type_id'])._learn([row['text']])

    def _breakdown_store_pieces(self, load, products):
        types = {row['key']: row['type_id'] for row in self._breakdown_types(load)}
        return super(ConstructionManufacturingRequest, self.with_context(
            construction_piece_types=types))._breakdown_store_pieces(load, products)

    def _breakdown_piece_values(self, load, row, products):
        types = self.env.context.get('construction_piece_types') or {}
        return dict(super()._breakdown_piece_values(load, row, products),
                    piece_type_id=types.get(norm(row['type'])))
