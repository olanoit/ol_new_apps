# -*- coding: utf-8 -*-
"""Asiento contable de planilla por lote (partición peruana).

Portado de ``hr_payslip_run_move`` + ``hr_payslip_run_move_analytic``
(v18), donde una vista SQL (``payslip_run_move``) y dos funciones
PL/pgSQL agregaban las líneas de ``hr.payslip.line`` por cuenta para
generar un asiento único del lote. En v19 toda la agregación se hace
por ORM sobre ``hr.payslip.line`` — la vista SQL desaparece.

Convivencia con el flujo nativo (``hr_payroll_account`` v19, "nativo
primero"): al validar boletas, ``action_payslip_done`` genera asientos
usando ``account_debit``/``account_credit`` (company_dependent) de cada
regla y el diario de la estructura (``struct_id.journal_id``). Ese flujo
queda intacto. El asiento de lote peruano es **opt-in**: la compañía que
lo use activa «Contabilizar solo por lote» (el nativo no genera nada)
y lanza el asistente «Asiento de planilla por lote», que aporta lo que
el nativo no da:

* **Bloque AFP por afiliación**: el abono de las reglas de aportes AFP
  (configurables en ``hr.main.parameter.afp_rule_ids``; en v18 códigos
  fijos COMFI/COMMIX/SEGI/A_JUB) se imputa a la cuenta de la afiliación
  del trabajador (``hr.membership.account_id``, company_dependent), una
  línea por AFP.
* **Asiento único del lote** agrupado por regla salarial y cuenta
  (paridad con la función ``payslip_run_move(int, int)`` v18).
* **Detalle por trabajador**: las reglas con ``employee_move_line``
  (nativo; sustituye al ``is_detail_cta`` v18) abonan una línea por
  empleado con su partner.
* **Analítica opcional** (`detail_analytic` por compañía): las líneas
  llevan el ``analytic_distribution`` JSON nativo de la regla o de
  ``hr.version`` (el modelo propio v18 ``hr.analytic.distribution``
  queda eliminado). El prorrateo por porcentaje lo hace el motor
  analítico nativo — no se desdoblan importes como en v18.
"""
import json

from odoo import fields, models
from odoo.exceptions import UserError

from odoo.addons.al_hr_pe.tools import custom_round

# v18: el bloque AFP se emitía con secuencia fija 58 para ordenarlo al
# final del asiento, después de los descuentos al trabajador.
AFP_MOVE_SEQUENCE = 58


class HrPayslipRun(models.Model):
    _inherit = 'hr.payslip.run'

    # ``move_id`` ya existe en hr_payroll_account (reemplaza al
    # ``account_move_id`` propio de v18): reutilizamos su stat button del
    # kanban y ``action_open_move``.

    def action_pe_open_batch_move_wizard(self):
        """Abre el asistente de generación del asiento de lote."""
        if len(self) > 1:
            raise UserError(self.env._(
                'No se puede seleccionar más de un lote para este '
                'proceso.'))
        self.ensure_one()
        if self.move_id:
            raise UserError(self.env._(
                'El lote ya tiene un asiento contable (%(move)s). '
                'Anúlelo y elimínelo para generar uno nuevo.',
                move=self.move_id.display_name))
        return {
            'name': self.env._('Asiento de planilla por lote'),
            'type': 'ir.actions.act_window',
            'res_model': 'hr.payslip.run.move.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_payslip_run_id': self.id},
        }

    # ------------------------------------------------------------------
    # Núcleo: agregación ORM (reemplaza la vista SQL payslip_run_move)
    # ------------------------------------------------------------------
    def _pe_get_batch_slips(self):
        """Boletas del lote que entran al asiento.

        v18 tomaba todas las líneas del lote sin filtrar estado; aquí solo
        entran las boletas validadas o pagadas (un borrador puede cambiar
        todavía y una anulada no se paga).
        """
        self.ensure_one()
        return self.slip_ids.filtered(
            lambda slip: slip.state in ('validated', 'paid'))

    def _pe_prepare_batch_move_lines(self, with_analytic=None):
        """Agrega ``hr.payslip.line`` del lote en líneas de asiento.

        Paridad con ``payslip_run_move(payslip_run_id, company_id)`` v18
        (y su variante ``payslip_run_analytic_move``), en tres bloques:

        1. **Cargo** por ``account_debit`` de cada regla, agrupado por
           (regla, cuenta[, distribución analítica]).
        2. **Abono** por ``account_credit`` (excluyendo reglas AFP),
           agrupado igual; las reglas con ``employee_move_line`` se
           detallan por trabajador con su partner (v18:
           ``is_detail_cta`` + ``he.user_partner_id``).
        3. **Abono AFP**: reglas de ``afp_rule_ids`` imputadas a la
           cuenta de la afiliación (una línea por ``hr.membership``),
           con secuencia fija 58.

        :param with_analytic: fuerza el modo analítico; ``None`` usa el
            flag ``detail_analytic`` de ``hr.main.parameter``.
        :return: lista de dicts con claves ``sequence``,
            ``salary_rule_id``, ``name``, ``account_id``, ``partner_id``,
            ``analytic_distribution``, ``debit`` y ``credit``.
        """
        self.ensure_one()
        company = self.company_id
        param = self.env['hr.main.parameter'].get_main_parameter(company)
        if with_analytic is None:
            with_analytic = param.detail_analytic
        afp_rules = param.afp_rule_ids
        split = with_analytic and param.move_split_by_cost_center

        groups = {}
        missing_afp_account = []
        # Cuentas que alguna regla detalla por trabajador (sus abonos):
        # son cuentas del trabajador y sus cargos también van con él.
        detail_accounts = set()

        def accumulate(key, amount, **vals):
            group = groups.setdefault(key, dict(vals, amount=0.0))
            group['amount'] += amount

        for slip in self._pe_get_batch_slips():
            version = slip.version_id
            # Reparto por obra según el tareaje del periodo (hook de
            # al_hr_pe; lo implementa al_hr_pe_attendance). Sin tareaje con
            # centro de costo devuelve False y se usa la ficha.
            tareaje_distribution = (slip._l10n_pe_tareaje_distribution()
                                    if with_analytic else False)
            for line in slip.line_ids:
                # Igual que el flujo nativo, solo cuentan las líneas con
                # categoría (resultados de reglas reales).
                if not line.category_ids or not line.total:
                    continue
                # with_company: account_debit/account_credit son
                # company_dependent en v19 (la regla ya no tiene
                # company_id).
                rule = line.salary_rule_id.with_company(company)
                distribution = False
                if with_analytic:
                    # Precedencia: regla > tareaje (obra del día) >
                    # hr.version (la del nativo _prepare_line_values con el
                    # tareaje intercalado).
                    # TODO(fase5-revisar): v18 solo desdoblaba cuentas
                    # con check_moorage (account.account); en v19 la
                    # aplicabilidad analítica por cuenta la gobiernan
                    # los planes analíticos nativos.
                    distribution = (rule.analytic_distribution
                                    or tareaje_distribution
                                    or version.analytic_distribution
                                    or False)
                for part_total, part_distribution, analytic_ids in \
                        self._pe_split_by_cost_center(rule, line.total, distribution, split=split):
                    account_debit, account_credit = rule._l10n_pe_get_accounts(
                        company, version, analytic_ids)
                    self._pe_accumulate_rule_line(
                        accumulate, missing_afp_account, slip, version, rule,
                        part_total, part_distribution,
                        account_debit, account_credit, afp_rules)
                    if account_credit and rule.employee_move_line \
                            and rule not in afp_rules:
                        detail_accounts.add(account_credit.id)

        if missing_afp_account:
            raise UserError(self.env._(
                'Los siguientes trabajadores tienen aportes AFP pero su '
                'afiliación no tiene cuenta contable configurada para '
                'la compañía %(company)s:\n- %(employees)s',
                company=company.display_name,
                employees='\n- '.join(sorted(set(missing_afp_account)))))

        # Redondeo por grupo (v18: round(sum(total), 2) en el SQL) y
        # normalización de signos: account.move.line no admite importes
        # negativos, así que un grupo negativo cambia de columna (mismo
        # criterio que el nativo _prepare_slip_lines).
        groups = self._pe_merge_undetailed_debits(groups, detail_accounts)
        lines = []
        for vals in groups.values():
            amount = custom_round(vals.pop('amount'))
            if not amount:
                # v18: WHERE debit != 0 OR credit != 0.
                continue
            side = vals.pop('side')
            if side == 'debit':
                debit, credit = (amount, 0.0) if amount > 0 \
                    else (0.0, -amount)
            else:
                debit, credit = (0.0, amount) if amount > 0 \
                    else (-amount, 0.0)
            vals.update(debit=debit, credit=credit)
            lines.append(vals)
        lines.sort(key=lambda vals: (vals['sequence'], vals['name'] or ''))
        return lines

    def _pe_split_by_cost_center(self, rule, total, distribution, split=False):
        """Partes ``(importe, distribución, ids analíticos)`` de una línea.

        Si la regla tiene cuentas por centro de costo o la compañía pide una
        línea por centro, el importe se reparte según el porcentaje de cada
        clave de la distribución; si no, va entero.

        * Solo se reparte por el plan de los centros de costo de la regla
          (o el primero): las claves de los demás planes son otra dimensión
          que suma su propio 100 % y viajan con cada parte.
        * Lo que el plan no distribuye (``{A: 60}``) queda en una parte sin
          centro de costo de ese plan; el redondeo lo absorbe la última
          parte solo cuando el plan suma el 100 %.
        """
        by_center = split or rule._l10n_pe_uses_analytic_accounts(self.company_id)
        if not distribution or not by_center:
            analytic_ids = {int(account_id) for key in (distribution or {})
                            for account_id in str(key).split(',')}
            return [(total, distribution, analytic_ids)]

        def key_ids(key):
            return [int(account_id) for account_id in str(key).split(',')]

        Analytic = self.env['account.analytic.account'].sudo()

        def key_plans(key):
            return frozenset(Analytic.browse(key_ids(key)).root_plan_id.ids)

        cost_center_plans = set(rule._l10n_pe_rule_account_lines(
            self.company_id).analytic_account_id.sudo().root_plan_id.ids)
        by_plans = {}
        for key, percent in distribution.items():
            by_plans.setdefault(key_plans(key), []).append((key, percent))
        split_plans = next(
            (plans for plans in by_plans if plans & cost_center_plans),
            next(iter(by_plans)))
        items = by_plans.pop(split_plans)
        others = {key: percent for rest in by_plans.values()
                  for key, percent in rest}
        other_ids = {account_id for key in others for account_id in key_ids(key)}

        parts, assigned = [], 0.0
        full = sum(percent for _key, percent in items) >= 100.0 - 1e-6
        for index, (key, percent) in enumerate(items):
            amount = (total - assigned if full and index == len(items) - 1
                      else custom_round(total * percent / 100.0))
            assigned += amount
            parts.append((amount, dict(others, **{key: 100.0}),
                          set(key_ids(key)) | other_ids))
        rest = total - assigned
        if not full and custom_round(rest):
            parts.append((rest, others or False, other_ids))
        return parts

    @staticmethod
    def _pe_cost_distribution(account, distribution):
        """Distribución y clave de agrupación para una cuenta.

        Solo las cuentas de resultados llevan centro de costo. Cada línea con
        analítica crea su apunte: en una cuenta por pagar, el abono anularía el
        gasto del mismo centro y este quedaría en cero.
        """
        if not distribution or account.internal_group not in ('expense', 'income'):
            return False, False
        return distribution, json.dumps(distribution, sort_keys=True)

    def _pe_accumulate_rule_line(self, accumulate, missing_afp_account, slip,
                                 version, rule, total, distribution,
                                 account_debit, account_credit, afp_rules):
        """Acumula una parte de ``hr.payslip.line`` en los tres bloques."""
        company = self.company_id
        # Bloque 1: cargo por cuenta de débito de la regla
        # (v18: sin exclusión de códigos AFP).
        if account_debit:
            line_distribution, dist_key = self._pe_cost_distribution(account_debit, distribution)
            # Un cargo a una cuenta de balance (descuentos contra la 4111,
            # vacaciones contra la provisión 4115) es un movimiento de la
            # cuenta del trabajador: se acumula con su partner y, si esa
            # cuenta no se detalla por trabajador, se vuelve a juntar en
            # _pe_merge_undetailed_debits.
            partner = (slip.employee_id.work_contact_id
                       if account_debit.internal_group not in ('expense', 'income')
                       else self.env['res.partner'])
            accumulate(
                ('debit', rule.id, account_debit.id, dist_key, partner.id),
                total,
                sequence=rule.sequence,
                salary_rule_id=rule.id,
                name=rule.name,
                account_id=account_debit.id,
                partner_id=partner.id or False,
                analytic_distribution=line_distribution,
                side='debit',
            )

        # Bloque 3: abono AFP a la cuenta de la afiliación (la
        # cuenta de crédito de la regla se ignora, como en v18).
        if rule in afp_rules:
            membership = version.membership_id
            account = (membership.with_company(company).account_id
                       if membership else False)
            if not account:
                # TODO(fase5-revisar): v18 descartaba en
                # silencio estas líneas (el descuadre acababa en
                # la línea de ajuste); aquí se detiene el
                # proceso para no perder importes.
                missing_afp_account.append(self.env._(
                    '%(employee)s (afiliación: %(membership)s)',
                    employee=slip.employee_id.display_name,
                    membership=membership.name or self.env._(
                        'sin afiliación')))
                return
            accumulate(
                ('afp', membership.id, account.id),
                total,
                sequence=AFP_MOVE_SEQUENCE,
                salary_rule_id=False,
                name=membership.name,
                account_id=account.id,
                partner_id=False,
                # v18: el bloque AFP nunca llevaba analítica
                # (cuenta de pasivo).
                analytic_distribution=False,
                side='credit',
            )
        # Bloque 2b: detalle por trabajador (v18 is_detail_cta →
        # flag nativo employee_move_line).
        elif account_credit and rule.employee_move_line:
            # TODO(fase5-revisar): v18 usaba he.user_partner_id;
            # el nativo v19 usa work_contact_id — se sigue al
            # nativo.
            partner = slip.employee_id.work_contact_id
            accumulate(
                ('detail', rule.id, account_credit.id, partner.id),
                total,
                sequence=rule.sequence,
                salary_rule_id=rule.id,
                name=rule.name,
                account_id=account_credit.id,
                partner_id=partner.id,
                # v18: las líneas detalladas iban sin analítica.
                analytic_distribution=False,
                side='credit',
            )
        # Bloque 2: abono agregado por cuenta de crédito.
        elif account_credit:
            line_distribution, dist_key = self._pe_cost_distribution(account_credit, distribution)
            accumulate(
                ('credit', rule.id, account_credit.id, dist_key),
                total,
                sequence=rule.sequence,
                salary_rule_id=rule.id,
                name=rule.name,
                account_id=account_credit.id,
                partner_id=False,
                analytic_distribution=line_distribution,
                side='credit',
            )

    @staticmethod
    def _pe_merge_undetailed_debits(groups, detail_accounts):
        """Junta en una línea por regla los cargos con partner cuya
        cuenta no se detalla por trabajador (ninguna regla la abona con
        ``employee_move_line``)."""
        merged = {}
        for key, vals in groups.items():
            if key[0] == 'debit' and vals['partner_id'] \
                    and vals['account_id'] not in detail_accounts:
                key = key[:-1] + (False,)
                if key in merged:
                    merged[key]['amount'] += vals['amount']
                    continue
                vals = dict(vals, partner_id=False)
            merged[key] = vals
        return merged

    def _pe_slips_without_cost_center(self):
        """Boletas con gasto que no llega a ningún centro de costo."""
        self.ensure_one()
        company = self.company_id
        slips = self.env['hr.payslip']
        for slip in self._pe_get_batch_slips():
            version = slip.version_id
            if slip._l10n_pe_tareaje_distribution() or version.analytic_distribution:
                continue
            for line in slip.line_ids:
                rule = line.salary_rule_id.with_company(company)
                if not line.category_ids or not line.total or rule.analytic_distribution:
                    continue
                account_debit = rule._l10n_pe_get_accounts(company, version, set())[0]
                if account_debit.internal_group == 'expense':
                    slips |= slip
                    break
        return slips

    # ------------------------------------------------------------------
    # Generación del asiento
    # ------------------------------------------------------------------
    def _pe_benefits_moves(self):
        """Asientos de BBSS ya generados que se pagan con las boletas de
        este lote (CTS, gratificación y liquidaciones de cese)."""
        self.ensure_one()
        moves = self.env['account.move']
        for model, run_field in (('hr.cts', 'payslip_run_id'),
                                 ('hr.gratification', 'payslip_run_id'),
                                 ('hr.liquidation.move',
                                  'liquidation_id.payslip_run_id')):
            moves |= self.env[model].search([
                (run_field, '=', self.id),
                ('account_move_id', '!=', False),
            ]).account_move_id
        return moves

    def _pe_get_batch_move_ref(self):
        """Referencia del asiento: ``PLA`` + MM + AAAA (paridad v18).

        v18: ``'PLA' + periodo.code[4:6] + periodo.code[0:4]`` con el
        código de periodo en formato AAAAMM. Sin periodo se deriva de
        ``date_end``.
        """
        self.ensure_one()
        code = self.periodo_id.code or ''
        if len(code) >= 6:
            return 'PLA%s%s' % (code[4:6], code[0:4])
        if self.date_end:
            return self.date_end.strftime('PLA%m%Y')
        return self.name

    def _pe_generate_batch_move(self, adjust_account=None,
                                with_analytic=None):
        """Crea y publica el asiento único del lote.

        Paridad con ``hr.payslip.run.move.wizard.generate_move`` v18:
        diario y partner por defecto de ``hr.main.parameter``, fecha =
        fin del lote, línea «Ajuste por Redondeo» contra la cuenta de
        ajuste si debe y haber difieren.

        Cambios v19: el asiento se enlaza en el ``move_id`` nativo del
        lote y de sus boletas (igual que el modo *batch* nativo), con lo
        que anular una boleta revierte/elimina el asiento compartido.

        TODO(fase5-revisar): v18 además forzaba ``run.state = 'close'``
        y marcaba las boletas como hechas; en v19 los estados los
        gobierna el flujo nativo (``action_validate`` del lote) y no se
        tocan aquí.
        """
        self.ensure_one()
        if self.move_id:
            raise UserError(self.env._(
                'El lote ya tiene un asiento contable. Anúlelo y '
                'elimínelo para generar uno nuevo.'))
        # Con «asiento por lote» desactivado, el flujo nativo de nómina
        # escribe el asiento en cada boleta y no en el lote: sin esta
        # comprobación el gasto quedaba contabilizado dos veces.
        posted_slips = self._pe_get_batch_slips().filtered('move_id')
        if posted_slips:
            raise UserError(self.env._(
                'Las boletas %(slips)s ya tienen asiento contable (generado por la '
                'nómina estándar: active «Contabilizar solo por lote» en Ajustes '
                'de Nómina para usar el asiento peruano del lote).',
                slips=', '.join(posted_slips[:10].mapped('employee_id.name'))))
        param = self.env['hr.main.parameter'].get_main_parameter(
            self.company_id)
        param.check_batch_move_values()
        # Si el lote ya tiene asientos de BBSS (CTS, gratificación o
        # liquidación), sus boletas no deben volver a cargar ese gasto.
        if self._pe_benefits_moves():
            param.check_benefits_double_expense(self._pe_get_batch_slips())
        drafts = self.slip_ids.filtered(lambda slip: slip.state == 'draft')
        if drafts:
            raise UserError(self.env._(
                'El lote tiene boletas en borrador (%(slips)s): valídelas '
                'o anúlelas antes de generar el asiento.',
                slips=', '.join(drafts[:10].mapped('employee_id.name'))))

        if with_analytic is None:
            with_analytic = param.detail_analytic
        if with_analytic and param.move_require_cost_center:
            slips = self._pe_slips_without_cost_center()
            if slips:
                raise UserError(self.env._(
                    'Estos trabajadores tienen gasto sin centro de costo: %(employees)s. '
                    'Indíquelo en la regla, el tareaje o la ficha.',
                    employees=', '.join(slips[:10].mapped('employee_id.name'))))

        lines = self._pe_prepare_batch_move_lines(
            with_analytic=with_analytic)
        if not lines:
            raise UserError(self.env._(
                'El lote no tiene líneas contabilizables: revise las '
                'cuentas de las reglas salariales y que las boletas '
                'estén calculadas.'))

        total_debit = custom_round(sum(l['debit'] for l in lines))
        total_credit = custom_round(sum(l['credit'] for l in lines))
        difference = custom_round(abs(total_debit - total_credit))
        currency = self.company_id.currency_id

        line_vals = [{
            'account_id': line['account_id'],
            'name': line['name'] or '/',
            'partner_id': line['partner_id'] or param.move_partner_id.id,
            'analytic_distribution': line['analytic_distribution'] or False,
            'debit': line['debit'],
            'credit': line['credit'],
        } for line in lines]

        if not currency.is_zero(difference):
            param.check_rounding_difference(difference, len(lines))
            if not adjust_account:
                raise UserError(self.env._(
                    'El asiento no cuadra (diferencia %(diff)s): '
                    'indique una cuenta de ajuste por redondeo.',
                    diff=difference))
            line_vals.append({
                'account_id': adjust_account.id,
                'name': self.env._('Ajuste por Redondeo'),
                'partner_id': param.move_partner_id.id,
                'debit': difference if total_credit > total_debit else 0.0,
                'credit': difference if total_debit > total_credit else 0.0,
            })

        # sudo como el nativo (_create_account_move): el gestor de
        # nómina puede no tener permisos contables.
        move = self.env['account.move'].sudo().create({
            'journal_id': param.move_journal_id.id,
            'date': self.date_end,
            'ref': self._pe_get_batch_move_ref(),
            'line_ids': [(0, 0, vals) for vals in line_vals],
        })
        move.action_post()
        self.move_id = move
        # Igual que el modo batch nativo: el mismo asiento en todas las
        # boletas y la fecha contable sincronizada.
        self._pe_get_batch_slips().write({
            'move_id': move.id,
            'date': self.date_end,
        })
        return move


class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    def action_payslip_cancel(self):
        """Anular una boleta revierte el asiento compartido del lote
        completo (nativo ``_unlink_or_reverse``). El lote y las demás
        boletas quedaban apuntando al asiento revertido y el asistente se
        negaba a regenerarlo: se desenlazan para poder generar el asiento
        del lote otra vez sin la boleta anulada."""
        runs = self.payslip_run_id.filtered(
            lambda run: run.move_id and run.move_id in self.move_id)
        shared = {run: run.move_id for run in runs}
        res = super().action_payslip_cancel()
        for run, move in shared.items():
            move = move.sudo().exists()
            if move and not move.reversal_move_ids \
                    and move.state != 'cancel':
                continue
            others = run.slip_ids.filtered(
                lambda slip: move and slip.move_id == move) - self
            others.write({'move_id': False})
            run.move_id = False
        return res
