# -*- coding: utf-8 -*-
"""Odoo 20: hr_payroll archiva hr.structure_type_employee en cada
actualización y al_hr_pe lo usaba como «MENSUAL». Lo que apuntaba a él pasa
al tipo propio al_hr_pe.structure_type_monthly, que propone BASE en la boleta
suelta; el registro nativo vuelve a ser el «Employee» de Odoo."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    old = env.ref('hr.structure_type_employee', raise_if_not_found=False)
    new = env.ref('al_hr_pe.structure_type_monthly', raise_if_not_found=False)
    if not old or not new or old == new:
        return
    new.write({
        'default_struct_id': env.ref('al_hr_pe.base_structure').id,
        'default_work_entry_type_id': new.default_work_entry_type_id.id
        or old.default_work_entry_type_id.id,
        'default_resource_calendar_id': new.default_resource_calendar_id.id
        or old.default_resource_calendar_id.id,
    })
    # Las estructuras propias de hr_payroll se quedan con el tipo nativo.
    native = env['ir.model.data'].search([
        ('module', '=', 'hr_payroll'), ('model', '=', 'hr.payroll.structure')]).mapped('res_id')
    fields = env['ir.model.fields'].search([
        ('relation', '=', 'hr.payroll.structure.type'), ('ttype', '=', 'many2one'),
        ('store', '=', True)])
    for field in fields:
        model = env.get(field.model)
        if model is None or not model._auto or field.name not in model._fields:
            continue
        domain = [(field.name, '=', old.id)]
        if field.model == 'hr.payroll.structure':
            domain.append(('id', 'not in', native))
        records = model.with_context(active_test=False).search(domain)
        if records:
            cr.execute(
                'UPDATE "%s" SET "%s" = %%s WHERE id IN %%s' % (model._table, field.name),
                (new.id, tuple(records.ids)))
    # Nombre en todos los idiomas (si no, en español seguiría «MENSUAL»).
    cr.execute(
        "UPDATE hr_payroll_structure_type SET name = '{\"en_US\": \"Employee\"}'::jsonb,"
        " country_id = NULL WHERE id = %s", (old.id,))
    env.invalidate_all()
