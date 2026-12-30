# -*- coding: utf-8 -*-
from odoo import api, models
from odoo.fields import Domain

#: Niveles de encima que nombran a un mueble en su obra.
ROUTE = ('construction_floor_task_id', 'construction_apartment_task_id',
         'construction_space_task_id', 'construction_furniture_task_id')


class ProjectTask(models.Model):
    _inherit = 'project.task'

    @api.depends_context('construction_short_route')
    def _compute_display_name(self):
        """Paquete 1.36, M136-07: con ``construction_short_route`` el nivel se
        lee con su ruta corta («Piso 2 · Dpto 201 · Estudio · CLOSET CL03»);
        con el valor «apartment», desde el departamento hacia abajo."""
        mode = self.env.context.get('construction_short_route')
        levels = self.filtered('construction_level') if mode else self.browse()
        super(ProjectTask, self - levels)._compute_display_name()
        names = ROUTE[2:] if mode == 'apartment' else ROUTE
        for task in levels:
            parents = [task[name] for name in names if task[name] and task[name] != task]
            task.display_name = ' · '.join([p.name or '' for p in parents] + [task.name or ''])

    @api.model
    def _search_display_name(self, operator, value):
        """La ruta corta se busca por palabras: «201 CL03»."""
        if not self.env.context.get('construction_short_route') or operator != 'ilike' \
                or not isinstance(value, str):
            return super()._search_display_name(operator, value)
        return Domain.AND(
            Domain.OR(Domain(field, 'ilike', word)
                      for field in ('name', *('%s.name' % name for name in ROUTE)))
            for word in value.split())
