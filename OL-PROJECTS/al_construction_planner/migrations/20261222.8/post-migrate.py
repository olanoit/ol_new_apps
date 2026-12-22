# -*- coding: utf-8 -*-
"""Paquete 23, CR-182: el gerente por defecto de la compañía pasa a ser el
gerente de operaciones y completa las obras; el coordinador de cada obra
(``user_id``) no cambia."""
from odoo import SUPERUSER_ID, Command, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {
        'construction_responsibles_migration': True, 'mail_notrack': True,
        'tracking_disable': True, 'active_test': False})
    group = env.ref('al_construction_planner.group_planner_operations_manager')
    # Odoo no retira un grupo incluido al recargar los datos de una base
    # actualizada con otros módulos: se comprueba aquí.
    env.ref('al_construction_planner.group_planner_exec_approver').implied_ids = [
        Command.unlink(env.ref('al_construction_planner.group_planner_assign_manager').id)]
    for company in env['res.company'].search([('construction_default_manager_id', '!=', False)]):
        manager = company.construction_default_manager_id
        if manager.share or not manager.active:
            continue
        group.user_ids = [Command.link(manager.id)]
        company.write({'construction_default_operations_manager_id': manager.id,
                       'construction_default_manager_id': False})
        env['project.project'].search([
            ('is_construction_site', '=', True), ('is_template', '=', False),
            ('construction_operations_manager_id', '=', False),
            ('company_id', 'in', (company.id, False))]).write(
                {'construction_operations_manager_id': manager.id})
