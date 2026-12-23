# -*- coding: utf-8 -*-
"""Impresión del análisis de precios unitarios (paquete 22 de CREVAL, CR-174).

Desde «Imprimir» de una receta o de las elegidas en la lista. El puente de
venta le suma la cotización. El documento lleva solo el costo directo; lo
imprime quien ve montos y no se ofrece en el portal ni va en el correo."""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..models.common import can_see_amounts

LAYOUTS = [
    ('page', 'Una partida por página'),
    ('flow', 'Seguidas'),
]


class ConstructionApuPrintWizard(models.TransientModel):
    _name = 'construction.apu.print.wizard'
    _description = 'Imprimir el análisis de precios unitarios'

    layout = fields.Selection(LAYOUTS, string='Distribución', required=True, default='page')
    template_ids = fields.Many2many(
        'construction.execution.template', 'construction_apu_print_template_rel', 'wizard_id',
        'template_id', string='Recetas')
    summary = fields.Char(string='Contenido', compute='_compute_summary')
    warning = fields.Char(string='Aviso', compute='_compute_summary')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get('active_model') == 'construction.execution.template' \
                and 'template_ids' in fields_list:
            values['template_ids'] = [fields.Command.set(self.env.context.get('active_ids', []))]
        return values

    @api.depends('template_ids')
    def _compute_summary(self):
        for wizard in self:
            sheets, missing = wizard._construction_apu_content()
            wizard.summary = self.env._(
                '%(sheets)s partidas con análisis y %(missing)s sin análisis.',
                sheets=len(sheets), missing=len(missing))
            wizard.warning = wizard._construction_apu_warning(sheets)

    def _construction_apu_warning(self, sheets):
        """Partidas cuyo costo impreso no es la suma de sus recursos."""
        names = [sheet['item'] or sheet['name'] for sheet in sheets if sheet['differs']]
        if not names:
            return False
        return self.env._(
            'El costo de la cotización no coincide con la suma de los recursos de la receta en: '
            '%s. Se imprime el de la cotización.', ', '.join(names))

    def _construction_apu_content(self):
        """Contenido del informe. Los puentes lo reemplazan cuando el origen
        no es una lista de recetas.

        :return: (hojas, partidas sin análisis)"""
        sheets, missing = [], []
        for template in self.template_ids.sorted(lambda t: (t.code or '', t.name or '')):
            if template.line_ids:
                sheets.append(template._construction_apu_sheet())
            else:
                missing.append({'item': template.code, 'name': template.name,
                                'uom': template.uom_id.name})
        return sheets, missing

    def _construction_apu_header(self, sheets):
        """Datos del encabezado de una página: obra, cliente y documento."""
        projects = {sheet['project'] for sheet in sheets}
        project = projects.pop() if len(projects) == 1 else self.env['project.project']
        return {
            'company': self.template_ids.company_id[:1] or self.env.company,
            'project': project.name or False,
            'partner': project.partner_id.name or False,
            'document': False,
        }

    def _construction_apu_pages(self):
        """Páginas del documento según la distribución elegida."""
        self.ensure_one()
        if not can_see_amounts(self.env):
            raise AccessError(self.env._(
                'El análisis de precios unitarios lo imprime quien ve los montos de la obra.'))
        sheets, missing = self._construction_apu_content()
        if self.layout == 'flow':
            groups = [(sheets, missing)]
        else:
            groups = [([sheet], []) for sheet in sheets]
            if missing:
                groups.append(([], missing))
        return [dict(self._construction_apu_header(group or sheets), sheets=group, missing=rest)
                for group, rest in groups]

    def action_print(self):
        self.ensure_one()
        sheets, missing = self._construction_apu_content()
        if not sheets and not missing:
            raise UserError(self.env._('No hay partidas que imprimir.'))
        return self.env.ref(
            'al_construction_planner.action_report_construction_apu').report_action(self)
