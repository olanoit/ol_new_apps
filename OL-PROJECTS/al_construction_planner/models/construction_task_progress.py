# -*- coding: utf-8 -*-
"""Avance reportado (P-06, P-07): unidades de driver de una actividad en un
módulo o ambiente, con fotos. La contrata (o el supervisor que transcribe)
reporta; el supervisor de obra valida. Solo lo validado suma al acumulado de
la línea del plan y entra a la liquidación semanal (fase 6)."""
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .common import EXCEED_STATES, EXEC_VALIDATOR_GROUP, PROJECT_HEAD_GROUPS
from .construction_resource_plan import OPEN_STATES
from odoo.addons.al_construction_planner.models.common import PROGRESS_FORCE
from .construction_reason import LEGACY_REWORK

PROGRESS_STATES = [
    ('draft', 'Reportado'),
    ('validated', 'Validado'),
    ('rejected', 'Rechazado'),
]
# Campos que solo cambian mientras el avance está reportado.
LOCKED_FIELDS = {'task_id', 'activity_id', 'plan_line_id', 'date', 'qty', 'attachment_ids',
                 'is_rework', 'rework_reason', 'rework_reason_id'}
# Campos de la validación: los escribe quien valida la ejecución (o el
# sistema, con sudo). Quien reporta tiene permiso de escritura sobre sus
# avances y el estado solo es de lectura en la vista: escrito a mano, un avance
# quedaría validado sin el validador y entraría al ejecutado y a la
# valorización de la contrata.
VALIDATION_FIELDS = {'state', 'validator_id', 'validation_date'}
# Campos que cambian el saldo de la línea: un exceso aprobado vuelve a revisarse.
BALANCE_FIELDS = {'task_id', 'activity_id', 'plan_line_id', 'qty', 'tranche_id', 'is_rework'}


class ConstructionTaskProgress(models.Model):
    _name = 'construction.task.progress'
    _description = 'Avance reportado'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'construction.level.labels.mixin']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='Número', required=True, readonly=True, copy=False, default='/')
    task_id = fields.Many2one(
        'project.task', string='Módulo o ambiente', required=True, index=True,
        check_company=True, domain="[('construction_level', 'in', ('space', 'module'))]")
    activity_id = fields.Many2one(
        'construction.labor.activity', string='Actividad (driver)', required=True,
        check_company=True, index=True)
    plan_line_id = fields.Many2one(
        'construction.resource.plan.line', string='Línea del plan', required=True, index=True,
        check_company=True, compute='_compute_plan_line_id', store=True, readonly=False,
        precompute=True, help='Línea del nivel y la actividad en el plan vigente.')
    plan_id = fields.Many2one(
        related='plan_line_id.plan_id', string='Plan', store=True, index=True)
    project_id = fields.Many2one(
        related='plan_line_id.project_id', string='Obra', store=True, index=True)
    # Antes de elegir la línea, la de la partida o la de quien registra: sin
    # compañía, el formulario no ofrecía las actividades (paquete 26, CR-202).
    company_id = fields.Many2one(
        'res.company', string='Compañía', compute='_compute_company_id', store=True, index=True)
    currency_id = fields.Many2one(related='plan_line_id.currency_id', string='Moneda')
    # La contrata que ejecutó el avance: sigue a la línea del plan mientras el
    # avance no tenga una. Si la partida se interviene (CREVAL, CR-20), la
    # línea queda sin contrata y su avance sigue siendo de la que sale.
    partner_id = fields.Many2one(
        'res.partner', string='Contrata', compute='_compute_partner_id', store=True,
        index=True, readonly=True)
    stage = fields.Selection(related='plan_line_id.stage', string='Etapa', store=True)
    floor_task_id = fields.Many2one(
        related='plan_line_id.floor_task_id', string='Piso', store=True, index=True)
    apartment_task_id = fields.Many2one(
        related='plan_line_id.apartment_task_id', string='Departamento', store=True, index=True)
    space_task_id = fields.Many2one(
        related='plan_line_id.space_task_id', string='Ambiente', store=True, index=True)
    furniture_task_id = fields.Many2one(
        related='plan_line_id.furniture_task_id', string='Mueble', store=True, index=True)
    module_task_id = fields.Many2one(
        related='plan_line_id.module_task_id', string='Módulo', store=True, index=True)
    date = fields.Date(
        string='Fecha de ejecución', required=True, default=fields.Date.context_today,
        tracking=True, help='Decide a qué semana de liquidación pertenece.')
    qty = fields.Float(
        string='Unidades de driver', digits='Product Unit', required=True, tracking=True,
        help='Lo que reporta la contrata, en la unidad de la actividad.')
    uom_id = fields.Many2one(related='activity_id.uom_id', string='Unidad')
    tranche_id = fields.Many2one(
        'construction.activity.tranche', string='Tramo', index=True,
        domain="[('activity_id', '=', activity_id)]",
        help='Pase o tramo de la actividad que se reporta (p. ej. limpieza 45 %, acabado 50 %): '
             'cada unidad del tramo vale su % del pago.')
    possible_duplicate = fields.Boolean(
        string='Posible duplicado', compute='_compute_possible_duplicate',
        search='_search_possible_duplicate',
        help='Validación de datos (M15-11): hay otro avance vigente del mismo nivel, actividad, '
             'tramo y fecha; revise que no se pague dos veces.')
    qty_weighted = fields.Float(
        string='Unidades equivalentes', compute='_compute_qty_weighted', store=True,
        digits='Product Unit',
        help='Cantidad × % del tramo: lo que el avance suma a lo ejecutado de la línea.')
    amount = fields.Monetary(
        string='Valor', compute='_compute_amount', store=True, currency_field='currency_id',
        help='Unidades por el costo unitario de la línea del plan: pondera el avance de los '
             'niveles del árbol.')
    qty_planned = fields.Float(
        related='plan_line_id.qty_planned', string='Presupuestado')
    qty_executed = fields.Float(
        related='plan_line_id.qty_executed', string='Acumulado')
    attachment_ids = fields.Many2many(
        'ir.attachment', 'construction_task_progress_attachment_rel', 'progress_id',
        'attachment_id', string='Fotos', copy=False)
    photo_count = fields.Integer(string='Nº de fotos', compute='_compute_photo_count')
    reported_by_id = fields.Many2one(
        'res.users', string='Reportado por', required=True, default=lambda self: self.env.user,
        help='Capataz de la contrata o supervisor que transcribe.')
    # Portal de obra (v1.5, fase 16).
    source = fields.Selection(
        [('internal', 'Planificador'), ('portal', 'Portal de obra')], string='Origen',
        default='internal', required=True, readonly=True, copy=False)
    latitude = fields.Float(string='Latitud', digits=(10, 7), readonly=True, copy=False)
    longitude = fields.Float(string='Longitud', digits=(10, 7), readonly=True, copy=False)
    distance_m = fields.Float(
        string='Distancia a la obra (m)', digits=(12, 1), compute='_compute_distance_m',
        store=True, help='Del lugar donde se reportó a la sede de la obra (si tiene ubicación).')
    state = fields.Selection(
        PROGRESS_STATES, string='Estado', required=True, default='draft', tracking=True,
        copy=False)
    validator_id = fields.Many2one('res.users', string='Validado por', readonly=True, copy=False)
    validation_date = fields.Datetime(string='Fecha de validación', readonly=True, copy=False)
    reject_reason = fields.Text(string='Motivo del rechazo', readonly=True, copy=False)
    # Re-trabajo (v1.8, M18-21): se paga en una línea propia, con motivo, sin
    # sumar al ejecutado de la línea del plan ni a su saldo.
    is_rework = fields.Boolean(
        string='Re-trabajo', copy=False, tracking=True,
        help='Cambio, faltante o mal armado: se liquida sin bloqueo y queda separado en el '
             'análisis de control.')
    # Paquete 1.22, M122-03: el motivo es del catálogo de la compañía. La
    # selección anterior queda para los registros y los celulares que aún la
    # envían: al escribirla se guarda también su motivo del catálogo.
    rework_reason = fields.Selection(
        LEGACY_REWORK, string='Motivo del re-trabajo (lista anterior)', copy=False)
    rework_reason_id = fields.Many2one(
        'construction.portal.reason', string='Motivo del re-trabajo', tracking=True,
        copy=False, ondelete='restrict', index='btree_not_null', check_company=True,
        domain="[('kind', '=', 'rework'), ('company_id', 'in', (company_id, False))]")
    # Trazabilidad (v1.8, M18-11): la evaluación del supervisor queda en el
    # chatter con autor y fecha, junto a las notas, fotos y propuestas.
    supervisor_evaluation = fields.Selection(
        [('compliant', 'Conforme'), ('observed', 'Con observaciones'),
         ('non_compliant', 'No conforme')], string='Evaluación del supervisor', tracking=True,
        copy=False)
    evaluation_note = fields.Text(
        string='Observaciones y propuestas', tracking=True, copy=False,
        help='Lo que observa el supervisor y lo que propone (corregir, completar, re-trabajo).')
    # Exceso sobre el saldo (prototipo del portal de obra): según la política
    # del plan se bloquea, solo alerta o espera la aprobación de la jefatura
    # antes de validarse.
    exceed_state = fields.Selection(
        EXCEED_STATES, string='Control del saldo', default='ok', required=True, readonly=True,
        copy=False, tracking=True,
        help='Excede el plan: con este avance se reporta más que lo presupuestado más la '
             'tolerancia del plan. Si la política pide aprobación, no se valida hasta que la '
             'apruebe la jefatura de proyectos.')
    exceed_qty = fields.Float(
        string='Unidades sobre el saldo', digits='Product Unit', readonly=True, copy=False)
    exceed_approver_id = fields.Many2one(
        'res.users', string='Exceso aprobado por', readonly=True, copy=False)
    # Lo calcula el puente de contratas con la liquidación del avance.
    settled = fields.Boolean(
        string='Liquidado', readonly=True, copy=False,
        help='Entró a una liquidación aprobada: ya no se revierte.')
    period_start = fields.Date(
        string='Semana de liquidación', compute='_compute_period', store=True,
        help='Inicio de la semana a la que pertenece por su fecha de ejecución.')
    settlement_date_planned = fields.Date(
        string='Liquidación prevista', compute='_compute_period', store=True)

    _qty_positive = models.Constraint(
        'CHECK(qty > 0)', 'Las unidades del avance deben ser mayores que cero.')


    @api.model
    def fields_get(self, allfields=None, attributes=None):
        """Paquete 4 de CREVAL, CR-37: sin nivel de módulo en la plantilla
        (construcción por partidas), el avance es de la partida."""
        res = super().fields_get(allfields, attributes)
        terms = self._construction_level_terms()
        if terms and not terms.get('module') and terms.get('space') \
                and 'string' in res.get('task_id', {}):
            res['task_id']['string'] = terms['space']
        return res

    @api.depends('plan_line_id.company_id', 'task_id.company_id')
    def _compute_company_id(self):
        for progress in self:
            progress.company_id = progress.plan_line_id.company_id \
                or progress.task_id.company_id or self.env.company

    @api.depends('task_id', 'activity_id')
    def _compute_plan_line_id(self):
        """Con una sola línea se toma esa; con más de una no se elige por la
        persona (paquete 26 de CREVAL, CR-202)."""
        for progress in self:
            line = progress.plan_line_id
            if line and line.task_id == progress.task_id \
                    and line.activity_id == progress.activity_id:
                continue
            lines = self._construction_open_lines(
                progress.task_id._origin, progress.activity_id._origin)
            progress.plan_line_id = lines if len(lines) == 1 else False

    @api.depends('qty', 'tranche_id.pct')
    def _compute_qty_weighted(self):
        for progress in self:
            factor = progress.tranche_id.pct / 100.0 if progress.tranche_id else 1.0
            progress.qty_weighted = progress.qty * factor

    @api.depends('qty_weighted', 'plan_line_id.price_unit_planned')
    def _compute_amount(self):
        for progress in self:
            currency = progress.currency_id
            amount = progress.qty_weighted * progress.plan_line_id.price_unit_planned
            progress.amount = currency.round(amount) if currency else amount

    @api.depends('attachment_ids')
    def _compute_photo_count(self):
        for progress in self:
            progress.photo_count = len(progress.attachment_ids)

    @api.depends('latitude', 'longitude', 'project_id')
    def _compute_distance_m(self):
        for progress in self:
            progress.distance_m = progress.project_id._construction_distance_m(
                progress.latitude, progress.longitude) if progress.latitude or progress.longitude \
                else 0.0

    @api.depends('date', 'project_id.construction_week_start_day',
                 'project_id.construction_settlement_day')
    def _compute_period(self):
        for progress in self:
            project = progress.project_id
            if not progress.date or not project:
                progress.period_start = progress.settlement_date_planned = False
                continue
            start, _end = project._construction_period(progress.date)
            progress.period_start = start
            progress.settlement_date_planned = project._construction_settlement_dates(start)[0]

    @api.depends('plan_line_id.partner_id')
    def _compute_partner_id(self):
        for progress in self:
            # En el formulario, al elegir otra línea la contrata es la de esa
            # línea (paquete 26 de CREVAL, CR-202).
            chosen = not progress.id \
                and progress.plan_line_id._origin != progress._origin.plan_line_id
            progress.partner_id = progress.plan_line_id.partner_id if chosen \
                else progress.partner_id or progress.plan_line_id.partner_id

    def _duplicate_groups(self, domain=None):
        """Grupos (nivel, actividad, tramo, fecha) con más de un avance
        vigente (no rechazado)."""
        groups = self._read_group(
            [('state', '!=', 'rejected')] + (domain or []),
            groupby=['task_id', 'activity_id', 'tranche_id', 'date:day'],
            aggregates=['id:recordset'], having=[('__count', '>', 1)])
        return [records for *_keys, records in groups]

    @api.depends('task_id', 'activity_id', 'tranche_id', 'date', 'state')
    def _compute_possible_duplicate(self):
        records = self.filtered('id')
        duplicated = self.browse()
        if records:
            for group in self._duplicate_groups([('task_id', 'in', records.task_id.ids)]):
                duplicated |= group
        for progress in self:
            progress.possible_duplicate = progress.state != 'rejected' and progress in duplicated

    def _search_possible_duplicate(self, operator, value):
        if operator not in ('=', '!='):
            return NotImplemented
        ids = [i for group in self._duplicate_groups() for i in group.ids]
        positive = (operator == '=') == bool(value)
        return [('id', 'in' if positive else 'not in', ids)]

    @api.constrains('attachment_ids')
    def _check_photos(self):
        for progress in self:
            if not progress.attachment_ids:
                raise ValidationError(self.env._(
                    'El avance %s necesita al menos una foto.', progress.display_name))

    @api.constrains('task_id', 'activity_id', 'plan_line_id')
    def _check_plan_line(self):
        for progress in self:
            line = progress.plan_line_id
            if line.task_id != progress.task_id or line.activity_id != progress.activity_id:
                raise ValidationError(self.env._(
                    'La actividad %(activity)s no está planificada en %(task)s.',
                    activity=progress.activity_id.display_name,
                    task=progress.task_id.display_name))

    @api.constrains('rework_reason_id', 'is_rework')
    def _check_rework_reason(self):
        for progress in self:
            if progress.is_rework and not progress.rework_reason_id:
                raise ValidationError(self.env._(
                    'El re-trabajo %s necesita su motivo.', progress.display_name))
            if progress.rework_reason_id and progress.rework_reason_id.kind != 'rework':
                raise ValidationError(self.env._(
                    '%s no es un motivo de re-trabajo.', progress.rework_reason_id.name))

    @api.model
    def _construction_legacy_rework_id(self, code, company):
        """M122-03: un avance que llega con el valor de la lista anterior
        (otro módulo, una importación o un celular sin actualizar) toma su
        motivo del catálogo de la compañía."""
        return self.env['construction.portal.reason']._rework_from_legacy(
            code, company or self.env.company).id

    def _construction_balance_excess(self):
        """{(línea, tramo): (reportado, límite)} de las líneas y tramos de
        estos avances que superan lo presupuestado más la tolerancia del
        plan. Cada tramo admite lo presupuestado de la línea; el re-trabajo no
        cuenta (M18-21)."""
        lines = self.filtered(lambda p: p.state != 'rejected' and not p.is_rework).plan_line_id
        result = {}
        for line, tranche, qty in self._read_group(
                [('plan_line_id', 'in', lines.ids), ('state', '!=', 'rejected'),
                 ('is_rework', '=', False)],
                ['plan_line_id', 'tranche_id'], ['qty:sum']):
            limit = line.qty_planned + line._get_tolerance_qty()
            if line.product_uom_id.compare(qty or 0.0, limit) > 0:
                result[line, tranche] = (qty, limit)
        return result

    def _construction_exceed_policy(self):
        self.ensure_one()
        return self.plan_id._exceed_policy_for(self.plan_line_id.resource_type)

    @api.constrains('qty', 'state', 'plan_line_id', 'is_rework')
    def _check_balance(self):
        """Más que lo presupuestado más la tolerancia del plan (especificación,
        «Control de saldo»: avance reportado) se bloquea solo si la política
        del plan lo pide; si no, el avance queda como exceso."""
        for (line, _tranche), (reported, _limit) in self._construction_balance_excess().items():
            if line.plan_id._exceed_policy_for(line.resource_type) != 'block':
                continue
            raise ValidationError(self.env._(
                '%(task)s · %(activity)s: con este avance se reportan %(reported)s de '
                '%(planned)s %(uom)s presupuestados (tolerancia %(tolerance)s %%).',
                task=line.task_id.display_name, activity=line.activity_id.display_name,
                reported=round(reported, 2), planned=round(line.qty_planned, 2),
                uom=line.product_uom_id.name,
                tolerance=round(line.plan_id.exceed_tolerance or 0.0, 2)))

    def _construction_mark_exceed(self, flag=True):
        """Marca los avances reportados que exceden el saldo (los que se
        registran o corrigen, no los anteriores de la misma línea) y avisa a
        la jefatura cuando la política pide su aprobación. Un exceso aprobado
        se mantiene; el que ya no excede vuelve a «En plan». Sin ``flag``,
        solo esto último (al validar)."""
        excess = self._construction_balance_excess()
        flagged = self.browse()
        for progress in self.filtered(lambda p: p.state == 'draft'):
            over = not progress.is_rework \
                and excess.get((progress.plan_line_id, progress.tranche_id))
            if not over:
                if progress.exceed_state != 'ok':
                    progress.write({'exceed_state': 'ok', 'exceed_qty': 0.0,
                                    'exceed_approver_id': False})
                continue
            if progress.exceed_state == 'approved' or not flag:
                continue
            qty = min(progress.qty, over[0] - over[1])
            if progress.exceed_state != 'exceeded' or progress.exceed_qty != qty:
                progress.write({'exceed_state': 'exceeded', 'exceed_qty': qty})
                flagged |= progress
        for progress in flagged:
            line = progress.plan_line_id
            approval = progress._construction_exceed_policy() == 'approval'
            progress.message_post(body=self.env._(
                'Excede el plan: %(qty)s %(uom)s sobre lo presupuestado más la tolerancia '
                '(%(planned)s %(uom)s). %(next)s',
                qty=round(progress.exceed_qty, 2), uom=line.product_uom_id.name or '',
                planned=round(line.qty_planned, 2),
                next=self.env._('Espera la aprobación de la jefatura de proyectos.') if approval
                else self.env._('La política del plan solo alerta.')))
        flagged.filtered(
            lambda p: p._construction_exceed_policy() == 'approval')._notify_exceed_heads()

    def _notify_exceed_heads(self):
        """Actividad para el coordinador y el gerente de la obra (CR-182, punto
        18): un avance excede el plan. Sin ellos, la jefatura de proyectos."""
        group = self.env.ref('al_construction_planner.group_planner_exec_approver',
                             raise_if_not_found=False)
        activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        for progress in self:
            # sudo: quien reporta (capataz, contrata) no lee la obra ni los
            # usuarios del grupo.
            site_sudo = progress.sudo().plan_line_id.project_id or progress.sudo().task_id.project_id
            users = site_sudo.construction_coordination_id \
                | site_sudo.construction_operations_manager_id
            if not users and group:
                users = group.sudo().all_user_ids.filtered(
                    lambda u: not u.share and progress.company_id in u.company_ids)
            # Una actividad por aprobador, como Aprobaciones: el primero del
            # grupo podía ser el administrador.
            for user in users:
                # sudo: quien reporta no suele poder crear actividades para otros.
                progress_sudo = progress.sudo()
                progress_sudo.activity_schedule(
                    activity_type_id=activity_type.id if activity_type else False,
                    summary=self.env._('Aprobar el exceso del avance'), user_id=user.id,
                    note=self.env._('%(qty)s %(uom)s sobre el saldo del plan.',
                                    qty=round(progress.exceed_qty, 2),
                                    uom=progress.uom_id.name or ''))

    @api.depends('name', 'task_id', 'activity_id')
    def _compute_display_name(self):
        for progress in self:
            progress.display_name = progress.name if progress.name != '/' else self.env._(
                'Avance nuevo')

    @api.model_create_multi
    def create(self, vals_list):
        taken = {}
        # CR-182, punto 12: sin residente la obra no registra avances.
        # sudo: quien reporta puede no leer la partida; solo se busca su obra.
        self.env['project.task'].sudo().browse(
            {vals['task_id'] for vals in vals_list if vals.get('task_id')}
        ).project_id._construction_check_resident()
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                # Paquete 18 de CREVAL, CR-144: «<código de la obra>-AVN-0001».
                # sudo: solo la obra de la línea del plan o de la partida, para
                # su código.
                project_sudo = self.env['construction.resource.plan.line'].sudo().browse(
                    vals.get('plan_line_id') or []).project_id \
                    or self.env['project.task'].sudo().browse(vals.get('task_id') or []).project_id
                if project_sudo:
                    vals['name'] = project_sudo._construction_document_name(
                        self._name, 'AVN', taken.get(project_sudo.id, 0))
                    taken[project_sudo.id] = taken.get(project_sudo.id, 0) + 1
                else:
                    vals['name'] = self.env['ir.sequence'].next_by_code(
                        'construction.task.progress') or '/'
            if vals.get('rework_reason') and not vals.get('rework_reason_id'):
                # sudo: solo la compañía de la línea, para elegir su catálogo.
                line_sudo = self.env['construction.resource.plan.line'].sudo().browse(
                    vals.get('plan_line_id') or [])
                vals['rework_reason_id'] = self._construction_legacy_rework_id(
                    vals['rework_reason'], line_sudo.company_id)
        if not self.env.su and any(
                vals.get('state', 'draft') != 'draft' or vals.get('validator_id')
                or vals.get('validation_date') for vals in vals_list):
            self._check_validator()
        progresses = super().create(vals_list)
        # La restricción de fotos solo corre si el campo viene en los valores.
        progresses._check_photos()
        for progress in progresses:
            if progress.plan_id.state not in OPEN_STATES:
                raise UserError(self.env._(
                    'El plan %s no está vigente: el avance se reporta sobre el plan aprobado.',
                    progress.plan_id.display_name))
        progresses.plan_line_id._refresh_control()
        progresses._post_report_message()
        progresses._construction_mark_exceed()
        return progresses

    def _post_report_message(self):
        """Las fotos y evidencias del reporte quedan en el chatter del avance,
        con su autor (la contrata desde el portal o quien lo registró)."""
        for progress in self:
            origin = dict(self._fields['source']._description_selection(self.env)).get(
                progress.source, '')
            body = self.env._(
                'Avance reportado (%(origin)s): %(qty)s %(uom)s de %(activity)s en %(task)s.',
                origin=origin.lower(), qty=progress.qty, uom=progress.uom_id.name or '',
                activity=progress.activity_id.display_name, task=progress.task_id.display_name)
            progress.message_post(
                body=body, attachment_ids=progress.attachment_ids.ids,
                author_id=progress.reported_by_id.partner_id.id or None,
                message_type='comment', subtype_xmlid='mail.mt_note')

    def write(self, vals):
        if VALIDATION_FIELDS & set(vals) and not self.env.su:
            # Volver a reportado no valida nada: basta el permiso.
            if vals.get('state') == 'draft':
                self._check_validator_permission()
            else:
                self._check_validator()
        if LOCKED_FIELDS & set(vals) and self.env.context.get('construction_progress_force') is not PROGRESS_FORCE:
            locked = self.filtered(lambda p: p.state != 'draft')
            if locked:
                raise UserError(self.env._(
                    'Solo se corrige un avance reportado; vuelva a reportado %s primero.',
                    ', '.join(locked.mapped('name'))))
        before = self.plan_line_id
        # Un rechazado que vuelve a reportado cuenta otra vez para el saldo.
        revived = self.filtered(lambda p: p.state == 'rejected') \
            if vals.get('state') == 'draft' else self.browse()
        if BALANCE_FIELDS & set(vals) and 'exceed_state' not in vals:
            # El exceso aprobado era por otra cantidad: se vuelve a revisar.
            vals = dict(vals, exceed_state='ok', exceed_qty=0.0, exceed_approver_id=False)
        if vals.get('rework_reason') and not vals.get('rework_reason_id'):
            vals = dict(vals, rework_reason_id=self._construction_legacy_rework_id(
                vals['rework_reason'], self[:1].company_id))
        res = super().write(vals)
        # Lo validado es el ejecutado de la línea (estado y control).
        if {'state', 'qty', 'plan_line_id', 'settled', 'is_rework'} & set(vals):
            (before | self.plan_line_id)._refresh_control()
        if BALANCE_FIELDS & set(vals):
            self._construction_mark_exceed()
        elif revived:
            revived._construction_mark_exceed()
        return res

    def unlink(self):
        lines = self.plan_line_id
        res = super().unlink()
        lines._refresh_control()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if self.filtered(lambda p: p.state == 'validated'):
            raise UserError(self.env._(
                'Un avance validado no se borra: reviértalo a reportado primero.'))

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def _check_validator(self):
        """Quien valida o rechaza: con permiso y, si el perfil de la obra lo
        pide, distinto de quien registró (paquete 26, CR-201)."""
        self._check_validator_permission()
        self._check_other_validator()

    def _check_validator_permission(self):
        if not self.env.user.has_group(EXEC_VALIDATOR_GROUP):
            raise UserError(self.env._(
                'Valida, rechaza o revierte avances quien valida la ejecución (grupo Ejecución: '
                'valida).'))

    def action_validate(self):
        self._check_validator()
        if self.filtered(lambda p: p.state != 'draft'):
            raise UserError(self.env._('Solo se validan avances reportados.'))
        self._construction_mark_exceed(flag=False)
        waiting = self.filtered(lambda p: p.exceed_state == 'exceeded'
                                and p._construction_exceed_policy() == 'approval')
        if waiting:
            raise UserError(self.env._(
                'Estos avances exceden el plan y esperan la aprobación de la jefatura de '
                'proyectos: %s.', ', '.join(waiting.mapped('name'))))
        self.write({'state': 'validated', 'validator_id': self.env.user.id,
                    'validation_date': fields.Datetime.now(), 'reject_reason': False})
        for progress in self:
            progress.message_post(body=self.env._(
                'Validado: %(qty)s %(uom)s suman al ejecutado de la línea.',
                qty=progress.qty, uom=progress.uom_id.name or ''))
        self.task_id._construction_update_unit_state()

    def action_approve_exceed(self):
        """La jefatura de proyectos aprueba el exceso del avance: queda en el
        registro de excesos autorizados y el avance ya se puede validar."""
        if not self.env.user.has_groups(PROJECT_HEAD_GROUPS):
            raise UserError(self.env._('Aprueba el exceso del avance la jefatura de proyectos '
                                       '(grupo Ejecución: aprueba).'))
        progresses = self.filtered(lambda p: p.state == 'draft' and p.exceed_state == 'exceeded')
        if not progresses:
            raise UserError(self.env._('Solo se aprueban avances reportados que exceden el plan.'))
        progresses.write({'exceed_state': 'approved', 'exceed_approver_id': self.env.user.id})
        values = []
        for progress in progresses:
            amount = progress.exceed_qty * progress.plan_line_id.price_unit_planned
            values.append({
                'kind': 'excess', 'plan_id': progress.plan_id.id,
                'project_id': progress.project_id.id, 'company_id': progress.company_id.id,
                'plan_line_id': progress.plan_line_id.id, 'task_id': progress.task_id.id,
                'activity_id': progress.activity_id.id, 'partner_id': progress.partner_id.id,
                'qty': progress.exceed_qty, 'uom_id': progress.uom_id.id,
                'amount': progress.currency_id.round(amount) if progress.currency_id else amount,
                'reason': self.env._('Avance %s sobre el saldo del plan.', progress.name),
                'document': progress.name, 'res_model': progress._name, 'res_id': progress.id,
            })
            progress.activity_feedback(['mail.mail_activity_data_todo'],
                                       feedback=self.env._('Exceso aprobado.'))
            progress.message_post(body=self.env._(
                'Exceso aprobado por la jefatura: %(qty)s %(uom)s sobre el saldo.',
                qty=round(progress.exceed_qty, 2), uom=progress.uom_id.name or ''))
        self.env['construction.exceed.log']._log(values)

    def action_open_reject_wizard(self):
        self._check_validator()
        if self.filtered(lambda p: p.state != 'draft'):
            raise UserError(self.env._('Solo se rechazan avances reportados.'))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Rechazar avance'),
            'res_model': 'construction.reason.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_model': self._name, 'active_ids': self.ids,
                        'construction_reason_action': 'reject'},
        }

    def _action_reject(self, reason):
        self._check_validator()
        self.write({'state': 'rejected', 'reject_reason': reason,
                    'validator_id': self.env.user.id, 'validation_date': fields.Datetime.now()})
        for progress in self:
            progress.message_post(body=self.env._('Rechazado: %s', reason))

    def action_reset(self):
        """Vuelve a reportado: el rechazado para corregirlo y el validado si no
        está liquidado. Si estaba en una liquidación en borrador, sale de ella."""
        self._check_validator_permission()
        settled = self.filtered('settled')
        if settled:
            raise UserError(self.env._(
                'Estos avances ya se liquidaron y no se revierten: %s.',
                ', '.join(settled.mapped('name'))))
        self._construction_check_resettable()
        validated = self.filtered(lambda p: p.state == 'validated')
        self.write(self._construction_reset_values())
        for progress in self:
            progress.message_post(body=self.env._('Vuelto a reportado para corregirlo.'))
        validated.task_id._construction_update_unit_state(revert=True)

    def _construction_check_resettable(self):
        """Gancho: el puente de contratas no deja revertir un avance de una
        liquidación presentada o validada."""

    def _construction_reset_values(self):
        return {'state': 'draft', 'validator_id': False, 'validation_date': False}

    def action_view_photos(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Fotos de %s', self.name),
            'res_model': 'ir.attachment',
            'view_mode': 'kanban,list,form',
            'domain': [('id', 'in', self.attachment_ids.ids)],
            'context': {'create': False},
        }
