# -*- coding: utf-8 -*-
"""Asientos del cierre del devengado (paquete 9, entrega 2).

Cada asiento del puente lleva su periodo de cierre y su origen. Lo calculado
por el sistema se contabiliza con fecha de corte y se revierte el primer día
del mes contable siguiente; la reversión lleva la marca
``construction_accrual_reversal`` (CR-87, punto 7)."""
from dateutil.relativedelta import relativedelta

from odoo import fields, models
from odoo.exceptions import UserError

ACCRUAL_SOURCES = [
    ('labor', 'Costo de personal'),
    ('labor_reclass', 'Reclasificación de planilla'),
    ('consumption', 'Consumo de materiales'),
    ('contracts', 'Contratas'),
    ('cost_closing', 'Cierre de costos del mes'),
    ('deferral', 'Costos posteriores al corte'),
    ('income', 'Cierre de ingresos'),
    ('cancel', 'Anulación'),
]


class AccountMove(models.Model):
    _inherit = 'account.move'

    construction_accrual_period_id = fields.Many2one(
        'construction.accrual.period', string='Periodo de cierre del devengado', copy=False,
        readonly=True, index='btree_not_null')
    construction_accrual_source = fields.Selection(
        ACCRUAL_SOURCES, string='Origen en el cierre', copy=False, readonly=True)
    construction_accrual_reversal = fields.Boolean(
        string='Reversión del devengado', copy=False, readonly=True,
        help='Reversión automática de lo calculado por el sistema en el cierre del devengado.')


class ConstructionAccrualPeriod(models.Model):
    _inherit = 'construction.accrual.period'

    move_ids = fields.One2many('account.move', 'construction_accrual_period_id',
                               string='Asientos del cierre', readonly=True)
    move_count = fields.Integer(compute='_compute_move_count')

    def _compute_move_count(self):
        # sudo: solo se cuentan; el jefe de la línea que revisa el cierre de
        # ingresos abre el periodo sin acceso a Contabilidad (paquete 10,
        # CR-91). Los asientos los abre quien ve Contabilidad.
        Move_sudo = self.env['account.move'].sudo()
        for period in self:
            period.move_count = Move_sudo.search_count(
                [('construction_accrual_period_id', '=', period.id)]) if period.id else 0

    def _accrual_reversal_date(self):
        """Primer día del mes contable siguiente al de la fecha de corte."""
        self.ensure_one()
        return self.cutoff_date.replace(day=1) + relativedelta(months=1)

    def _accrual_journal(self):
        self.ensure_one()
        journal = self.company_id.construction_accrual_journal_id
        if not journal:
            raise UserError(self.env._(
                'Configure el diario del cierre del devengado en Ajustes › Planificación de obra '
                '› Cierre del devengado.'))
        return journal

    def _accrual_create_move(self, source, lines, ref, reverse=False, date=None, journal=None):
        """Crea y contabiliza un asiento del cierre con ``lines`` (valores de
        ``account.move.line``). Con ``reverse``, programa su reversión el
        primer día del mes siguiente. Lo llaman las acciones tras comprobar
        el alcance: escribe con sudo."""
        self.ensure_one()
        lines = [line for line in lines if not self.company_id.currency_id.is_zero(
            (line.get('debit') or 0.0) - (line.get('credit') or 0.0))]
        if not lines:
            return self.env['account.move']
        # sudo: el asiento lo genera el sistema con la cuenta y el diario de la
        # compañía; quien cierra puede no tener permiso de contabilizar.
        Move_sudo = self.env['account.move'].sudo().with_company(self.company_id)
        move = Move_sudo.create({
            'move_type': 'entry',
            'journal_id': (journal or self._accrual_journal()).id,
            'date': date or self.cutoff_date,
            'ref': ref,
            'company_id': self.company_id.id,
            'construction_accrual_period_id': self.id,
            'construction_accrual_source': source,
            'line_ids': [fields.Command.create(line) for line in lines],
        })
        move.action_post()
        if reverse:
            reversal = move._reverse_moves([{
                'date': self._accrual_reversal_date(),
                'ref': self.env._('Reversión: %s', ref),
                'construction_accrual_period_id': self.id,
                'construction_accrual_source': source,
                'construction_accrual_reversal': True,
            }])
            # Con fecha futura, Odoo la deja programada para contabilizarse
            # sola ese día (auto_post «En la fecha»).
            reversal._post(soft=True)
        return move.sudo(False)

    def _accrual_cancel_moves(self, moves):
        """Anula asientos del cierre («Volver a borrador», «Anular el
        devengo»): un asiento contabilizado se revierte con un contraasiento
        de la misma fecha (un asiento validado no se modifica); una reversión
        programada que aún no se contabilizó se cancela."""
        # sudo: mismos asientos que generó el sistema.
        moves_sudo = moves.sudo()
        everything = moves_sudo | moves_sudo.reversal_move_ids
        pending = everything.filtered(lambda m: m.state == 'draft')
        pending.button_cancel()
        for move in (everything - pending).filtered(lambda m: m.state == 'posted'):
            if move.reversal_move_ids.filtered(lambda r: r.state == 'posted'
                                               and r.construction_accrual_source == 'cancel'):
                continue
            counter = move._reverse_moves([{
                'date': move.date, 'ref': self.env._('Anulación: %s', move.ref or move.name),
                'construction_accrual_period_id': self.id,
                'construction_accrual_source': 'cancel',
            }])
            counter._post(soft=False)
        return True

    def action_open_moves(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Asientos · %s', self.name),
            'res_model': 'account.move', 'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('construction_accrual_period_id', '=', self.id)],
            'context': {'create': False},
        }


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_accrual_journal_id = fields.Many2one(
        'account.journal', string='Diario del cierre del devengado',
        domain="[('type', '=', 'general'), ('company_id', 'in', [id, False])]",
        help='Diario de los asientos de costo de personal, contratas, consumo calculado y cierre '
             'de costos del mes.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_accrual_journal_id = fields.Many2one(
        related='company_id.construction_accrual_journal_id', readonly=False)
