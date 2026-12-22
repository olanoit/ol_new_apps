# -*- coding: utf-8 -*-
"""Dependencia entre dos tareas, con tipo y desfase (paquete 20, CR-159).

Odoo guarda las predecesoras en ``depend_on_ids``, que solo dice que una tarea
bloquea a otra. Este modelo agrega el tipo y el desfase de cada par y va en
sincronía con el campo nativo en los dos sentidos: la pestaña «Bloqueada por»,
el Gantt de Enterprise y el control de dependencias circulares siguen leyendo
el campo de siempre.
"""
from odoo import api, fields, models
from odoo.fields import Command, Domain

from ..tools.schedule_engine import FF, FS, SF, SS

#: Marca de contexto: el cambio ya viene del otro lado de la sincronía.
SYNC = 'al_gantt_link_sync'
#: Abreviaturas de MS Project en español.
SHORT_TYPES = {FS: 'FC', SS: 'CC', FF: 'FF', SF: 'CF'}


class GanttLink(models.Model):
    _name = 'al.gantt.link'
    _description = 'Dependencia entre tareas con tipo y desfase'
    _order = 'successor_id, id'

    predecessor_id = fields.Many2one(
        'project.task', string='Tarea', required=True, ondelete='cascade', index=True,
        help='Tarea de la que depende.')
    successor_id = fields.Many2one(
        'project.task', string='Sucesora', required=True, ondelete='cascade', index=True)
    link_type = fields.Selection(
        [(FS, 'Fin a comienzo (FC)'), (SS, 'Comienzo a comienzo (CC)'),
         (FF, 'Fin a fin (FF)'), (SF, 'Comienzo a fin (CF)')],
        string='Tipo', required=True, default=FS)
    lag = fields.Integer(
        string='Desfase (días hábiles)', default=0,
        help='Positivo: días de espera. Negativo: días de traslape.')
    predecessor_state = fields.Selection(related='predecessor_id.state', string='Estado')
    predecessor_end = fields.Datetime(related='predecessor_id.date_deadline', string='Fin')
    predecessor_start = fields.Datetime(
        string='Inicio', compute='_compute_predecessor_start')
    short_name = fields.Char(string='Notación', compute='_compute_short_name')

    _pair_unique = models.Constraint(
        'UNIQUE(predecessor_id, successor_id)',
        'La tarea ya depende de esa predecesora: cambie su tipo o su desfase en la misma línea.')

    @api.depends('predecessor_id.date_deadline')
    def _compute_predecessor_start(self):
        # El campo del inicio lo pone Enterprise u otro módulo: sale del mapeo.
        name = self.env['al.gantt.field.map'].get_map()['date_start']
        for link in self:
            link.predecessor_start = link.predecessor_id[name] if name else False

    @api.depends('predecessor_id', 'link_type', 'lag')
    def _compute_short_name(self):
        for link in self:
            task = link.predecessor_id
            link.short_name = self._notation(
                task.gantt_number or task.id or '', link.link_type, link.lag)

    @api.depends('short_name')
    def _compute_display_name(self):
        for link in self:
            link.display_name = link.short_name

    @api.model
    def _notation(self, number, link_type, lag):
        """Como lo escribe MS Project: ``8``, ``12FC-3``, ``5CC``, ``15CC+1``."""
        if link_type == FS and not lag:
            return str(number)
        return '%s%s%s' % (number, SHORT_TYPES.get(link_type, ''), '%+d' % lag if lag else '')

    def _blocks_start(self):
        """¿Impide empezar la sucesora? Solo fin a comienzo sin traslape."""
        self.ensure_one()
        return self.link_type == FS and self.lag >= 0

    # ------------------------------------------------------------------
    # Permisos: los de las dos tareas
    # ------------------------------------------------------------------
    @api.model
    def _search(self, domain, *args, **kwargs):
        if not self.env.su and not kwargs.get('bypass_access'):
            # Como «Bloqueada por»: no se listan predecesoras que no puede ver.
            Task = self.env['project.task'].with_context(active_test=False)
            domain = Domain(domain) & Domain('predecessor_id', 'in', Task._search([])) \
                & Domain('successor_id', 'in', Task._search([]))
        return super()._search(domain, *args, **kwargs)

    def _check_task_access(self):
        """Quien no puede leer la predecesora o escribir la sucesora no crea,
        cambia ni quita la dependencia."""
        if self.env.su:
            return
        self.predecessor_id.check_access('read')
        self.successor_id.check_access('write')

    # ------------------------------------------------------------------
    # Sincronía con ``depend_on_ids``
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        links = super().create(vals_list)
        links._check_task_access()
        if not self.env.context.get(SYNC):
            for link in links:
                link.successor_id.with_context(**{SYNC: True}).write(
                    {'depend_on_ids': [Command.link(link.predecessor_id.id)]})
        return links

    def write(self, vals):
        moves = {'predecessor_id', 'successor_id'} & set(vals)
        self._check_task_access()
        before = [(link.successor_id, link.predecessor_id) for link in self] if moves else []
        result = super().write(vals)
        if moves:
            self._check_task_access()
            for link, (successor, predecessor) in zip(self, before):
                if (link.successor_id, link.predecessor_id) == (successor, predecessor):
                    continue
                successor.with_context(**{SYNC: True}).write(
                    {'depend_on_ids': [Command.unlink(predecessor.id)]})
                link.successor_id.with_context(**{SYNC: True}).write(
                    {'depend_on_ids': [Command.link(link.predecessor_id.id)]})
        return result

    def unlink(self):
        self._check_task_access()
        pairs = [] if self.env.context.get(SYNC) else [
            (link.successor_id, link.predecessor_id) for link in self]
        result = super().unlink()
        for successor, predecessor in pairs:
            successor.with_context(**{SYNC: True}).write(
                {'depend_on_ids': [Command.unlink(predecessor.id)]})
        return result
