# -*- coding: utf-8 -*-
"""Paquete 19 de CREVAL, CR-149: el plazo de cobro de los contratos que ya
existen sale de las condiciones de pago de su orden de venta (1 día como
mínimo)."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Contract = env['construction.contract'].with_context(active_test=False, tracking_disable=True)
    for contract in Contract.search([]):
        days = Contract._construction_payment_term_days(contract.sale_order_id.payment_term_id)
        if contract.collection_days != days:
            contract.collection_days = days
    # CR-153: la valorización por partidas enlaza el contrato de su obra.
    Valuation = env['construction.valuation'].with_context(tracking_disable=True)
    for valuation in Valuation.search([('contract_id', '=', False),
                                       ('works_contract_id', '=', False)]):
        contract = valuation.project_id._construction_terms_contract(include_draft=True)
        if contract:
            valuation.works_contract_id = contract
    # CR-157: la cuenta del contrato se rehace por bloques.
    contracts = Contract.search([('account_line_ids', '!=', False)])
    if contracts:
        contracts.action_refresh_account()
