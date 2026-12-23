# -*- coding: utf-8 -*-
"""Paquete 29 de CREVAL. CR-211, punto 8: la frecuencia del contrato no se
usaba y «Semanal» era el valor por defecto; esos contratos toman la de su
obra. Los que alguien pasó a «Semanal» a propósito (queda en el historial) la
conservan. CR-210, punto 9: el «Cobro previsto» de las valorizaciones abiertas
sale del contrato."""
import logging

from odoo import SUPERUSER_ID, Command, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    cr.execute("""
        SELECT DISTINCT ON (message.res_id) message.res_id, tracking.new_value_char
          FROM mail_tracking_value tracking
          JOIN mail_message message ON message.id = tracking.mail_message_id
          JOIN ir_model_fields field ON field.id = tracking.field_id
         WHERE message.model = 'construction.contract' AND field.name = 'valuation_frequency'
      ORDER BY message.res_id, tracking.id DESC""")
    chosen = {res_id for res_id, value in cr.fetchall() if value in ('Semanal', 'Weekly')}
    contracts = env['construction.contract'].with_context(tracking_disable=True).search([
        ('valuation_frequency', '=', 'weekly'), ('id', 'not in', list(chosen))])
    for contract in contracts:
        project = contract.project_id
        dates = project.construction_valuation_cutoff_ids.mapped('date')
        if project.construction_valuation_unit == 'dates' and dates:
            contract.write({'valuation_frequency': 'dates', 'valuation_date_ids': [
                Command.clear()] + [Command.create({'date': day}) for day in dates]})
        else:
            contract.write({'valuation_frequency': 'weeks',
                            'valuation_weeks': max(project.construction_valuation_every, 1)})
    _logger.info('CR-211: %s contratos con la frecuencia de su obra; %s la conservan.',
                 len(contracts), len(chosen))
    Valuation = env['construction.valuation']
    valuations = Valuation.search([('state', 'in', ('draft', 'sent', 'observed'))])
    for name in ('planned_submit_date', 'planned_confirm_date', 'planned_invoice_date',
                 'planned_collection_date'):
        env.add_to_compute(Valuation._fields[name], valuations)
    env.flush_all()
    env['project.project'].search([('is_construction_site', '=', True)]).write(
        {'construction_indicators_stale': True})
