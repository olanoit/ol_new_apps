# -*- coding: utf-8 -*-


def migrate(cr, version):
    """Paquete 1.36, M136-04: «Genera adicional al cliente» pasa a «Quién
    asume» = Cliente."""
    cr.execute("""
        UPDATE construction_production_reason SET charged_to = 'client'
         WHERE generates_additional AND charged_to IS DISTINCT FROM 'client'""")
