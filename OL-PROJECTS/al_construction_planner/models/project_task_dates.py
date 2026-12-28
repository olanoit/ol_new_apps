# -*- coding: utf-8 -*-
"""Origen de las fechas de una partida (paquete 24 de CREVAL, CR-185 y CR-189).

El sistema propone fechas al crear el plan; presupuestos pone las suyas y
quien planifica las escribe, las mueve en el Cronograma o las carga de
Project. Solo las de quien planifica, o las que alguien confirmó, completan
el tiempo de la partida."""
from odoo import api, fields, models

from .common import PLAN_FORCE

DATE_SOURCES = [
    ('none', 'Sin fechas'),
    ('system', 'Puestas por el sistema'),
    ('budget', 'De presupuestos'),
    ('planner', 'De quien planifica'),
]


class ProjectTask(models.Model):
    _inherit = 'project.task'

    construction_date_source = fields.Selection(
        DATE_SOURCES, string='Origen de las fechas', default='none', copy=False)
    construction_dates_confirmed = fields.Boolean(
        string='Fechas confirmadas', copy=False,
        help='Las revisó quien planifica. Las de presupuestos quedan por confirmar.')
    construction_uom_id = fields.Many2one(
        'uom.uom', string='Unidad de la partida',
        help='En una partida fuera de la venta o que entró desde Project: las demás usan la de su receta o su venta.')
    construction_unit_cost = fields.Float(
        string='Costo unitario escrito', digits='Product Price',
        help='Solo en una partida fuera de la venta y sin receta.')

    def _construction_mark_dates(self, source, confirmed=None):
        """Guarda de dónde salen las fechas. Las de quien planifica van
        confirmadas; las del sistema no reemplazan otro origen."""
        tasks = self.filtered('construction_level')
        if source == 'system':
            tasks = tasks.filtered(lambda t: (t.construction_date_source or 'none') == 'none')
        confirmed = source == 'planner' if confirmed is None else confirmed
        tasks = tasks.filtered(lambda t: t.construction_date_source != source
                               or t.construction_dates_confirmed != confirmed)
        if tasks:
            tasks.with_context(construction_plan_force=PLAN_FORCE, tracking_disable=True).write({
                'construction_date_source': source, 'construction_dates_confirmed': confirmed})
        return tasks


class ConstructionSpaceStage(models.Model):
    _inherit = 'construction.space.stage'

    def _construction_keep_source(self):
        # Quien aplica fechas en bloque (la hoja) escribe su propio origen.
        return bool(self.env.context.get('construction_keep_date_source'))

    @api.model_create_multi
    def create(self, vals_list):
        stages = super().create(vals_list)
        if not self._construction_keep_source():
            stages.space_task_id._construction_mark_dates(
                self.env.context.get('construction_date_source') or 'planner')
        return stages

    def write(self, vals):
        res = super().write(vals)
        if {'date_start', 'date_end'} & set(vals) and not self._construction_keep_source():
            self.space_task_id._construction_mark_dates('planner')
        return res

    @api.model
    def _sync_from_plan(self, plan):
        return super(ConstructionSpaceStage, self.with_context(
            construction_date_source='system'))._sync_from_plan(plan)
