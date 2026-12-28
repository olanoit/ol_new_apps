# -*- coding: utf-8 -*-
"""Lo nuevo de Project en la hoja de planificación (paquete 30 de CREVAL,
CR-225, puntos 13 y 17): cada partida o subpartida cargada entra a CRONOGRAMA
con su código al abrir la hoja, y sale si la carga se deshace."""
from odoo import models
from odoo.tools import SQL


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_schedule_dates(self, order):
        result = super()._construction_schedule_dates(order)
        if result:
            # Lo que espera la aprobación aún no está en el Cronograma: sus fechas
            # se escriben en la hoja.
            # sudo: solo se leen sus códigos.
            for task in self.env['project.task'].sudo().search([
                    ('project_id', '=', self.id), ('construction_waiting_plan_id', '!=', False)]):
                result.pop(task.construction_item, None)
        return result


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    def _construction_project_loads(self):
        """Las cargas con filas por agregar o por quitar en esta hoja."""
        self.ensure_one()
        if self.construction_budget_role != 'plan' or self.construction_source_id \
                or not self.construction_project_id:
            return self.env['construction.project.load']
        return self.env['construction.project.load'].search([
            ('project_id', '=', self.construction_project_id.id),
            ('sheet_state', 'in', ('add', 'drop'))], order='id')

    def _get_spreadsheet_metadata(self, access_token=None):
        data = super()._get_spreadsheet_metadata(access_token)
        # sudo: quien abre la hoja puede no ver la carga; solo se dice si hay algo.
        data['construction_project_rows'] = bool(self.sudo()._construction_project_loads())
        return data

    def construction_project_rows_take(self):
        """La hoja pide las filas para escribirlas; se entregan una sola vez.

        :return: ``{'add': [{'item', 'parent', 'kind', 'name', 'uom', 'qty',
            'start', 'days'}], 'drop': [ítems]}``
        """
        self.ensure_one()
        self.check_access('write')
        self.env.cr.execute(SQL(
            'SELECT id FROM documents_document WHERE id = %s FOR UPDATE', self.id))
        # sudo: la hoja que puede escribir es la de esta obra.
        loads_sudo = self.sudo()._construction_project_loads()
        adding = loads_sudo.filtered(lambda load: load.sheet_state == 'add')
        dropping = loads_sudo - adding
        keys = ('item', 'parent', 'kind', 'name', 'uom', 'qty', 'start', 'days')
        rows = [{key: row[key] for key in keys} for load in adding for row in load.sheet_rows or []]
        items = {row['item'] for row in rows}
        # Las de una carga deshecha salen aunque otra use su código: entran con lo
        # que dice la nueva.
        undone = {row['item'] for load in dropping for row in load.sheet_rows or []}
        gone = {item for load in adding for item in load.sheet_drop or []}
        adding.sheet_state = 'done'
        dropping.sheet_state = 'none'
        return {'add': rows, 'drop': sorted(undone | gone - items)}
