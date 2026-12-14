# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL, CR-123: en la compra masiva, el comprador es quien la
creó."""


def migrate(cr, version):
    cr.execute("""
        UPDATE purchase_request
           SET construction_buyer_id = requested_by
         WHERE construction_plan_id IS NOT NULL
           AND construction_buyer_id IS NULL
    """)
