# -*- coding: utf-8 -*-
"""Reporte «Devengado, facturado y cobrado» (paquete 10 de CREVAL, CR-95, h).

La vista de gráfico de Odoo muestra una medida a la vez: para ver las tres
series juntas, el reporte lee una vista con una fila por cierre de ingresos y
concepto (devengado, facturado, cobrado). Los importes son los acumulados al
corte que guarda el cierre de ingresos; el reporte no recalcula nada."""
from odoo import fields, models
from odoo.tools import SQL

KINDS = [('1_income', 'Devengado'), ('2_invoiced', 'Facturado'), ('3_collected', 'Cobrado')]


class ConstructionAccrualIncomeBilling(models.Model):
    _name = 'construction.accrual.income.billing'
    _description = 'Devengado, facturado y cobrado por obra'
    _auto = False
    _order = 'cutoff_date, project_id, kind'

    income_id = fields.Many2one('construction.accrual.income', string='Cierre de ingresos',
                                readonly=True)
    period_id = fields.Many2one('construction.accrual.period', string='Periodo', readonly=True)
    project_id = fields.Many2one('project.project', string='Obra', readonly=True)
    company_id = fields.Many2one('res.company', string='Compañía', readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    cutoff_date = fields.Date(string='Fecha de corte', readonly=True)
    kind = fields.Selection(KINDS, string='Concepto', readonly=True)
    amount = fields.Monetary(string='Acumulado al corte', readonly=True)

    @property
    def _table_sql(self):
        # Odoo 20: _table_query pasó a _table_sql (consulta entre paréntesis).
        return SQL(
            """(
            SELECT i.id * 3 + k.position AS id, i.id AS income_id, i.period_id, i.project_id,
                   i.company_id, p.cutoff_date, k.kind,
                   CASE k.position WHEN 0 THEN i.income_cumulative
                                   WHEN 1 THEN i.invoiced ELSE i.collected END AS amount
              FROM construction_accrual_income i
              JOIN construction_accrual_period p ON p.id = i.period_id
             CROSS JOIN (VALUES (0, %s), (1, %s), (2, %s)) AS k(position, kind)
             WHERE i.state != 'excluded')
            """, KINDS[0][0], KINDS[1][0], KINDS[2][0])
