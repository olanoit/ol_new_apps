# -*- coding: utf-8 -*-
from odoo.tools import SQL


def migrate(cr, version):
    """Las notas de crédito revertidas de una factura con detracción copiaban
    su tipo y porcentaje (y mostraban la pestaña Detracción): se limpian."""
    cr.execute(SQL(
        """
        UPDATE account_move
           SET l10n_pe_detraction_type_id = NULL,
               l10n_pe_detraction_percent = 0
         WHERE move_type IN ('in_refund', 'out_refund')
           AND (l10n_pe_detraction_type_id IS NOT NULL
                OR COALESCE(l10n_pe_detraction_percent, 0) != 0)
        """))
