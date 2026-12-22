# -*- coding: utf-8 -*-
"""Paquete 1.27, entrega 2: analizar y aprobar el requerimiento.

M127-01: estado del análisis («En análisis», «Por aprobar desvío»,
«Aprobado») aparte del estado del documento; el pedido para corte espera la
aprobación.
M127-02: versus del plan contra lo real, por nivel, en cantidad o en soles.
M127-05: el desvío se mide al aprobar, con la política «Exceso en
producción» del plan: «Solo alerta» aprueba y avisa a la jefatura,
«Aprobación adicional» pide aprobación (Aprobaciones o la jefatura en la
vista) y «Bloquear» no deja aprobar."""
from collections import defaultdict

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import formatLang

from odoo.addons.al_construction_planner.models.common import can_see_amounts
from odoo.addons.al_construction_planner.models.construction_exceed import EXCEED_POLICIES

from .global_order_config import PLANT_MANAGER_GROUP
from .request_global import ACTIVITY, PROJECT_HEAD

ANALYSIS_STATES = [
    ('analysis', 'En análisis'),
    ('pending', 'Por aprobar desvío'),
    ('approved', 'Aprobado'),
]
#: Claves con importes en el versus (no salen a quien no ve montos).
AMOUNT_KEYS = ('plan_amount', 'real_amount', 'diff_amount', 'price')
KIND_ORDER = {'board': 0, 'edge': 1, 'accessory': 2, 'consumable': 3}


class ConstructionManufacturingRequestMaterial(models.Model):
    _inherit = 'construction.manufacturing.request.material'

    qty_approved = fields.Float(
        string='Aprobado', digits='Product Unit', readonly=True,
        help='Cantidad al aprobar el requerimiento: el pedido para corte no vuelve a pedir '
             'aprobación por ella.')


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    analysis_state = fields.Selection(
        ANALYSIS_STATES, string='Análisis', readonly=True, copy=False, tracking=True,
        help='En análisis: se carga lo real y se revisa el versus. Por aprobar desvío: el '
             'desvío sobre la tolerancia espera a la jefatura. Aprobado: se puede pedir para '
             'corte.')
    analysis_approved_by = fields.Many2one(
        'res.users', string='Aprobado por', readonly=True, copy=False)
    analysis_approved_date = fields.Datetime(string='Aprobado el', readonly=True, copy=False)
    analysis_approved_in = fields.Selection(
        [('view', 'En la vista'), ('approvals', 'En Aprobaciones')], string='Aprobado en',
        readonly=True, copy=False,
        help='Dónde se aprobó el desvío: la vista del requerimiento o la aplicación '
             'Aprobaciones (paquete 1.28, M128-03).')
    analysis_comment = fields.Text(string='Comentario para la jefatura', readonly=True, copy=False)
    real_source = fields.Selection(
        [('breakdown', 'Despiece'), ('manual', 'Registrado a mano')], string='Origen de lo real',
        readonly=True, copy=False,
        help='El último registro manda: el despiece o lo registrado a mano desde la orden '
             'impresa (M127-03).')
    real_date = fields.Datetime(string='Real registrado el', readonly=True, copy=False)
    real_previous = fields.Json(string='Versión anterior del material', readonly=True, copy=False)
    analysis_alert = fields.Boolean(
        string='Desvío informado', readonly=True, copy=False,
        help='Se aprobó con desvío sobre la tolerancia y la obra en «Solo alerta».')

    @api.model
    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {
            'analysis_state', 'analysis_approved_by', 'analysis_approved_date',
            'analysis_approved_in', 'analysis_comment', 'analysis_alert', 'real_source', 'real_date', 'real_previous'}

    @api.model_create_multi
    def create(self, vals_list):
        requests = super().create(vals_list)
        for request_sudo in requests.sudo().filtered('is_global'):
            request_sudo.analysis_state = 'analysis' \
                if request_sudo.company_id.construction_block_analysis else 'approved'
        return requests

    def _in_analysis(self):
        self.ensure_one()
        return self.is_global and self.analysis_state in ('analysis', 'pending')

    # ------------------------------------------------------------------
    # M127-02 · Versus
    # ------------------------------------------------------------------
    def _plan_prices(self, stage='cut'):
        """Precio por unidad del producto con que el plan valoriza su
        material (importe de la línea entre su cantidad); sin línea, el costo
        del producto. Es el mismo valor que usa la comparación de la orden
        con lo presupuestado."""
        amounts = defaultdict(lambda: [0.0, 0.0])
        for line in self._plan_material(stage):
            amounts[line.product_id][0] += line.amount_planned
            amounts[line.product_id][1] += line._qty_to_product_uom(line.qty_planned)
        return {product: amount / qty for product, (amount, qty) in amounts.items() if qty}

    def _real_origin(self, stage='cut'):
        """(clave, texto) de dónde sale lo real. El despiece y el registro
        desde la orden impresa son del corte; lo del armado es lo cargado en
        su bloque."""
        self.ensure_one()
        if stage != 'cut':
            return 'block', ''
        if self.real_source == 'manual':
            return 'manual', self.env._('Real: registrado a mano %s',
                                        self._moment_label(self.real_date))
        if self.breakdown_date:
            return 'breakdown', self.env._('Real: despiece cargado %s',
                                           self._moment_label(self.breakdown_date))
        return 'none', self.env._('Sin real: se compara el plan consigo mismo')

    def _real_by_space(self, products):
        """{ambiente: {producto: real}} repartiendo lo real del bloque por el
        área (tableros) o el canto (cantos) de las piezas de cada mueble."""
        weights = defaultdict(lambda: defaultdict(float))
        for piece in self.sudo().piece_ids:
            weights[piece.product_id][piece.task_id] += piece.area_m2
            for edge in (piece.edge_l1_id, piece.edge_l2_id, piece.edge_a1_id,
                         piece.edge_a2_id):
                if edge:
                    weights[edge][piece.task_id] += piece.edge_m / 4.0
        result = defaultdict(dict)
        for product, real in products.items():
            total = sum(weights[product].values())
            for space, weight in weights[product].items():
                # La parte de las piezas sin mueble no es de ningún nivel.
                if total and space:
                    result[space][product] = real * weight / total
        return result

    def _matching_spaces(self):
        """Muebles del corte con piezas propias en el despiece."""
        self.ensure_one()
        plan = self._plan_qty('cut')
        spaces = self.space_task_ids.filtered(lambda s: any(plan.get(s, {}).values()))
        return spaces, spaces & self.sudo().piece_ids.task_id

    def get_versus(self, space_ids=None):
        """M127-02: plan contra real por material, del requerimiento o de los
        ambientes de un nivel. Lo real de un nivel solo existe si el despiece
        calza mueble a mueble."""
        self._check_screen()
        result = self._versus_by_stage(space_ids)
        if not result['see_amounts']:
            for block in result['blocks']:
                for row in block['rows']:
                    for key in AMOUNT_KEYS:
                        row.pop(key, None)
            for totals in (result, result['all'], *result['blocks']):
                for key in ('plan_amount', 'real_amount', 'pct'):
                    totals.pop(key)
        return result

    def _versus(self, space_ids=None, stage='cut'):
        """El versus con importes de una parte, sin controles (también lo usa
        el tablero, M127-06)."""
        see_amounts = can_see_amounts(self.env)
        request = self.sudo()
        origin, origin_text = request._real_origin(stage)
        plan_by_space = request._plan_qty(stage)
        spaces = request.space_task_ids
        if space_ids:
            spaces = spaces.filtered(lambda s: s.id in space_ids)
        plan = defaultdict(float)
        for space in spaces:
            for product, qty in plan_by_space.get(space, {}).items():
                plan[product] += qty
        totals = request._stage_totals(stage)
        all_spaces, matched = request._matching_spaces()
        own_real = True
        if not space_ids or set(spaces.ids) >= set(request.space_task_ids.ids):
            real = dict(totals)
        elif stage == 'assembly':
            # Paquete 1.31, M131-02: lo de un nivel sale del reparto por mueble.
            real = defaultdict(float)
            for product, split in request._assembly_split().items():
                for _order, space, qty in split:
                    if space in spaces:
                        real[product] += qty
        elif origin == 'manual':
            # M127-03: lo registrado a mano es del total del requerimiento.
            own_real, real = False, {}
        elif origin == 'breakdown':
            by_space = request._real_by_space(totals)
            missing = (spaces & all_spaces) - matched
            own_real = not missing
            real = defaultdict(float)
            for space in spaces:
                for product, qty in by_space.get(space, {}).items():
                    real[product] += qty
        else:
            # Sin real, cada nivel se compara con su plan.
            real = dict(plan)
        prices = request._plan_prices(stage)
        products = set(plan) | set(real)
        families = self.env['construction.material.family'].sudo()._by_product(products)
        tolerance = request.plan_id.exceed_tolerance
        no_budget = not request.plan_id
        rows = []
        for product in products:
            plan_qty, real_qty = plan.get(product, 0.0), real.get(product, 0.0)
            if product.uom_id.is_zero(plan_qty) and product.uom_id.is_zero(real_qty):
                continue
            data = request._product_data(product, families[product])
            price = prices.get(product, product.standard_price)
            # Paquete 1.33, M133-08: sin registro del real, el plan redondeado a
            # planchas no es desvío.
            exact = real_qty if request.real_source else request._exact_qty(
                product, real_qty, plan_qty)
            diff = exact - plan_qty
            # Paquete 1.28, M128-02: el tablero en planchas enteras se mide
            # contra su plan en planchas; el total en soles, contra el exacto.
            compare = request._compare_plan(product, plan_qty)
            whole = compare != plan_qty
            measured = real_qty
            if whole and origin == 'none':
                # Sin real cargado, lo pedido sale del almacén en planchas
                # enteras: se mide igual que el plan (no es un desvío).
                measured = request._compare_plan(product, real_qty)
            gap = measured - compare
            pct = gap / compare * 100 if compare else (100.0 if real_qty else 0.0)
            data.update({
                'product_id': product.id, 'plan': plan_qty, 'real': real_qty, 'diff': diff,
                'plan_whole': compare if whole else False, 'diff_whole': gap if whole else False,
                'pct': pct, 'over': pct > tolerance + 1e-6, 'under': gap < 0
                and not product.uom_id.is_zero(gap),
                'unit': request._unit_label(product, data['kind'], 2), 'price': price,
                'plan_amount': plan_qty * price, 'real_amount': exact * price,
                'diff_amount': diff * price,
            })
            rows.append(data)
        rows.sort(key=lambda r: (KIND_ORDER.get(r['kind'], 2), -r['plan'], r['name']))
        plan_amount = sum(r['plan_amount'] for r in rows)
        real_amount = sum(r['real_amount'] for r in rows)
        result = {
            'rows': rows, 'own_real': own_real, 'origin': origin, 'origin_text': origin_text,
            'match': self._match_text(all_spaces, matched) if origin == 'breakdown' else '',
            'tolerance': tolerance, 'see_amounts': see_amounts,
            # Paquete 1.30, M130-03: sin plan, la columna del plan va en «—».
            'no_budget': no_budget,
            'over': len([r for r in rows if r['over']]),
            'plan_amount': plan_amount, 'real_amount': real_amount,
            # Sin plan, todo lo real es desvío (como en cada fila).
            'pct': (real_amount - plan_amount) / plan_amount * 100 if plan_amount
            else (100.0 if real_amount else 0.0),
            'currency': request.currency_id.symbol,
        }
        return result

    def _match_text(self, spaces, matched):
        return self.env._('%(matched)s de %(total)s %(noun)s calzan con el plan',
                          matched=len(matched), total=len(spaces), noun=self._noun(len(spaces)))

    # ------------------------------------------------------------------
    # M127-05 · Regla de la obra
    # ------------------------------------------------------------------
    def _analysis_policy(self):
        """(política, tolerancia, de dónde viene: plan, obra o empresa)."""
        self.ensure_one()
        plan_sudo = self.sudo().plan_id
        if not plan_sudo:
            # Paquete 1.30, M130-03: sin presupuesto el desvío solo avisa.
            return 'warn', 0.0, 'none'
        project_sudo, company = plan_sudo.project_id, self.company_id
        policy = plan_sudo._exceed_policy_for('production')
        company_policy = company.construction_exceed_policy_production \
            or company.construction_exceed_policy
        project_policy = project_sudo.construction_exceed_policy_production \
            or project_sudo.construction_exceed_policy or company_policy
        if policy != project_policy or plan_sudo.exceed_tolerance \
                != project_sudo.construction_exceed_tolerance:
            source = 'plan'
        elif project_policy != company_policy or project_sudo.construction_exceed_tolerance \
                != company.construction_exceed_tolerance:
            source = 'project'
        else:
            source = 'company'
        return policy, plan_sudo.exceed_tolerance, source

    def _excess_count_text(self, rows):
        return self.env._('1 material sobre la tolerancia') if len(rows) == 1 \
            else self.env._('%s materiales sobre la tolerancia', len(rows))

    def _versus_pct_text(self):
        pct = self._versus_by_stage()['all']['pct']
        return '%s%s %%' % ('+' if pct > 0 else '', formatLang(self.env, pct, digits=1))

    def _event_rows(self, rows):
        """Paquete 1.28, M128-08: los materiales sobre la tolerancia en ese
        momento, con el plan de comparación (M128-02)."""
        families = self.env['construction.material.family'].sudo()._by_product(
            [product for product, _qty, _plan in rows])
        return [{
            'name': product.construction_plant_name or product.name, 'real': qty, 'plan': plan,
            'unit': self._unit_label(product, families[product].kind, 2),
            'decimals': 2 if families[product].kind == 'board' else 0,
        } for product, qty, plan in rows]

    def _analysis_rows_text(self, rows):
        return ', '.join('%s %s (plan %s)' % (
            product.construction_plant_name or product.name,
            formatLang(self.env, qty, digits=2), formatLang(self.env, plan, digits=2))
            for product, qty, plan in rows)

    def get_analysis_dialog_data(self):
        """Pantalla 21: cifras, regla de la obra y qué pasa al aprobar."""
        self._check_screen()
        versus = self.get_versus()
        policy, tolerance, source = self._analysis_policy()
        rows = self._analysis_excess()
        labels = dict(EXCEED_POLICIES)
        sources = {'plan': self.env._('del plan'), 'project': self.env._('de la obra'),
                   'company': self.env._('de la empresa'), 'none': ''}
        effects = {
            'warn': self.env._('Queda aprobado y la jefatura recibe el aviso con el versus.'),
            'approval': self.env._('Con desvío queda «Por aprobar desvío» hasta que lo apruebe la '
                                   'jefatura.'),
            'block': self.env._('Con desvío no se puede aprobar: corrige el material.'),
        }
        return {
            'title': self._title(), 'versus': versus, 'policy': policy,
            'policy_label': labels.get(policy, ''), 'tolerance': tolerance,
            'source': sources[source], 'project_id': self.sudo().project_id.id,
            # Paquete 1.28, M128-05: la regla en una línea y la tabla de lo que pasa.
            'rule': self.env._(
                'Regla: «%(policy)s», tolerancia %(tol)s %%, %(origin)s. %(effect)s',
                policy=labels.get(policy, ''), tol=formatLang(self.env, tolerance, digits=0),
                origin=sources[source], effect=effects.get(policy, '')),
            'excess_rows': self._excess_table(rows),
            'excess': len(rows), 'excess_text': self._analysis_rows_text(rows),
            'button': self.env._('Enviar a aprobación') if rows and policy == 'approval'
            else self.env._('Aprobar requerimiento'),
            'blocked': bool(rows and policy == 'block'),
            'no_budget': not self.plan_id,
        } if self.plan_id else dict(self._analysis_dialog_no_budget(versus))

    def _analysis_dialog_no_budget(self, versus):
        """Paquete 1.30, M130-03: el requerimiento sin plan no tiene contra
        qué medir: muestra el costo real y aprueba sin enviar a aprobación."""
        return {
            'title': self._title(), 'versus': versus, 'policy': 'warn',
            'policy_label': self.env._('Sin presupuesto: solo alerta'), 'tolerance': 0.0,
            'source': '', 'project_id': self.sudo().project_id.id,
            'rule': self.env._('Sin presupuesto: solo alerta. Queda aprobado con el costo real '
                               'del material registrado.'),
            'excess_rows': [], 'excess': 0, 'excess_text': '',
            'button': self.env._('Aprobar requerimiento'), 'blocked': False, 'no_budget': True,
        }

    def _excess_table(self, rows):
        """M128-05: Material · Plan · Real · Diferencia · Desvío, con las
        unidades y decimales del versus (tableros en planchas, M128-02)."""
        families = self.env['construction.material.family'].sudo()._by_product(
            [product for product, _qty, _plan in rows])
        table = []
        for product, qty, plan in rows:
            kind = families[product].kind
            table.append({
                'product_id': product.id, 'name': product.construction_plant_name or product.name,
                'plan': plan, 'real': qty, 'diff': qty - plan,
                'pct': (qty - plan) / plan * 100 if plan else 100.0,
                'unit': self._unit_label(product, kind, 2),
                'decimals': 2 if kind == 'board' else 0,
            })
        return table

    def _analysis_pending_info(self):
        """M128-05: dónde y quién aprueba el desvío enviado. El puente con
        Aprobaciones lo cambia por la solicitud y su tramo."""
        self.ensure_one()
        sent = self.sudo().event_ids.filtered(
            lambda e: e.name.startswith(self.env._('Envió el requerimiento')))[-1:]
        return {
            'text': ' · '.join(filter(None, [
                self.env._('En esta vista: lo aprueba %s', ', '.join(
                    self._analysis_heads().mapped('name'))),
                self.env._('enviado %s', self._event_moment(sent.date)) if sent else ''])),
            'approval_id': False,
        }

    def _analysis_notice(self):
        """El aviso del botón: cuántos materiales pasan la tolerancia y la
        regla de la obra."""
        self.ensure_one()
        if not self.plan_id:
            return self.env._('Sin presupuesto: solo alerta')
        rows = self._analysis_excess()
        if not rows:
            return self.env._('Todo dentro de la tolerancia del plan')
        policy, tolerance, _source = self._analysis_policy()
        count = (self.env._('1 material sobre la tolerancia del %s %%', formatLang(
            self.env, tolerance, digits=0)) if len(rows) == 1 else self.env._(
            '%(count)s materiales sobre la tolerancia del %(tol)s %%', count=len(rows),
            tol=formatLang(self.env, tolerance, digits=0)))
        rule = {
            'warn': self.env._('la obra: «Solo alerta», se avisa a la jefatura'),
            'approval': self.env._('la obra: «Aprobación adicional», lo aprueba la jefatura'),
            'block': self.env._('la obra: «Bloquear», no se puede aprobar'),
        }.get(policy, '')
        return ' · '.join(filter(None, [count, rule]))

    # ------------------------------------------------------------------
    # M127-01 · Aprobar, volver a analizar
    # ------------------------------------------------------------------
    def _check_analysis(self, states=('analysis',)):
        self._check_stage_manager('cut')
        self._check_global()
        if self.analysis_state not in states:
            raise UserError(self.env._('%s no está en análisis.', self.name))
        if self.cut_requested_date:
            raise UserError(self.env._('%s ya se pidió para corte.', self.name))

    def action_analysis_approve(self, comment=None):
        """«Aprobar requerimiento» o «Enviar a aprobación»."""
        self.ensure_one()
        self._check_analysis()
        self.lock_for_update()
        request = self.sudo()
        policy, _tolerance, _source = request._analysis_policy()
        rows = request._analysis_excess()
        if rows and policy == 'block':
            raise UserError(self.env._('La obra bloquea el desvío sobre la tolerancia: %s',
                                       request._analysis_rows_text(rows)))
        request.analysis_comment = comment or False
        if rows and policy == 'approval':
            request.analysis_state = 'pending'
            # Paquete 1.28, M128-08: el historial guarda la lista; el avance, un resumen.
            self.message_post(body='%s: %s' % (self.env.user.name, self.env._(
                'Envió el requerimiento a aprobación del desvío: %s',
                request._analysis_rows_text(rows))))
            request._add_event(self.env._(
                'Envió el requerimiento a aprobación del desvío: %(count)s · %(pct)s',
                count=request._excess_count_text(rows), pct=request._versus_pct_text()),
                role=self._event_role(self.env.user), rows=request._event_rows(rows))
            if not request._analysis_submit_approval():
                request._analysis_schedule_heads('analysis_approval', rows)
            return {'state': request.analysis_state}
        request._analysis_set_approved(self.env.user, rows, comment)
        if rows:
            request._analysis_alert_heads(rows, comment)
        return {'state': request.analysis_state}

    def _analysis_submit_approval(self):
        """Gancho del puente con la aplicación Aprobaciones: verdadero si la
        solicitud quedó creada en su ruta."""
        return False

    def _analysis_heads(self):
        """El coordinador de obra; si no tiene, quien pidió."""
        self.ensure_one()
        return self.sudo().project_id.construction_coordination_id or self.user_id

    def _analysis_versus_html(self, rows):
        items = Markup('').join(Markup('<li>%s: %s, plan %s</li>') % (
            product.construction_plant_name or product.name,
            formatLang(self.env, qty, digits=2), formatLang(self.env, plan, digits=2))
            for product, qty, plan in rows)
        return Markup('<p>%s</p><ul>%s</ul>') % (self._title(), items)

    def _analysis_schedule_heads(self, name, rows, comment=None):
        note = self._analysis_versus_html(rows)
        if comment:
            note += Markup('<p>%s</p>') % comment
        self._schedule(name, self._analysis_heads(), note=note)

    def _analysis_alert_heads(self, rows, comment=None):
        """«Solo alerta» con desvío: actividad para la jefatura, mensaje en
        la obra y marca para la tarjeta del tablero."""
        self.analysis_alert = True
        self._analysis_schedule_heads('analysis_deviation', rows, comment)
        self.project_id.message_post(body=Markup('%s %s') % (
            self.env._('Desvío de producción en %s (Solo alerta):', self.name),
            self._analysis_versus_html(rows)))

    def _analysis_set_approved(self, approver, rows, reason=None, channel='view'):
        """``channel``: dónde se aprobó el desvío, la vista o Aprobaciones."""
        self.ensure_one()
        self.write({'analysis_state': 'approved', 'analysis_approved_by': approver.id,
                    'analysis_approved_date': fields.Datetime.now(),
                    'analysis_approved_in': channel if rows else False})
        # Paquete 1.31, M131-02: una aprobación para las dos partes.
        for stage in self._analysis_stages():
            for line in self._stage_lines(stage):
                line.qty_approved = line.qty
        self._log_analysis_excess(rows, approver, reason)
        versus = self.get_versus()
        count = versus['all']['count']
        figures = [self.env._('1 material') if count == 1 else self.env._('%s materiales', count)]
        if rows:
            figures.append(self.env._('sobre la tolerancia: %s', self._analysis_rows_text(rows)))
        else:
            figures.append(self.env._('todo dentro de la tolerancia'))
        self.message_post(body=Markup('%s<br/>%s%s') % (
            self.env._('%s aprobó el requerimiento.', approver.name), ' · '.join(figures),
            Markup('<br/>%s') % escape(reason) if reason else ''))
        # Paquete 1.28, M128-03: la aprobación es un evento de la línea de tiempo.
        if not rows:
            name = self.env._('Aprobó el requerimiento')
        elif channel == 'approvals':
            name = self.env._('Aprobó el desvío en Aprobaciones')
        else:
            name = self.env._('Aprobó el desvío')
        self._add_event(name, role=self._event_role(approver),
                        rows=self._event_rows(rows) if rows else None)
        self.activity_feedback([ACTIVITY % 'analysis_approval'])

    def _log_analysis_excess(self, rows, approver, reason=None):
        """Lo aprobado sobre la tolerancia, en «Excesos autorizados»."""
        plan_sudo = self.plan_id
        if rows:
            self.env['construction.exceed.log']._log([{
                'kind': 'excess', 'plan_id': plan_sudo.id, 'project_id': plan_sudo.project_id.id,
                'company_id': self.company_id.id, 'product_id': product.id,
                'qty': qty - plan, 'uom_id': product.uom_id.id, 'user_id': approver.id,
                'reason': reason or self.analysis_comment or False, 'document': self.name,
                'res_model': self._name, 'res_id': self.id,
            } for product, qty, plan in rows])

    def action_analysis_approve_deviation(self, reason=None):
        """La jefatura aprueba el desvío en la vista (sin Aprobaciones)."""
        self._check_deviation_head()
        if self.analysis_state != 'pending':
            raise UserError(self.env._('%s no tiene un desvío por aprobar.', self.name))
        request = self.sudo()
        request._analysis_set_approved(self.env.user, request._analysis_excess(), reason)
        return True

    def _check_deviation_head(self):
        self.ensure_one()
        if not self.env.user.has_group(PROJECT_HEAD):
            raise AccessError(self.env._('El desvío lo aprueba la jefatura de proyectos.'))
        self.check_access('read')
        if self._analysis_open_approval():
            raise UserError(self.env._('El desvío se aprueba en la aplicación Aprobaciones.'))

    def _analysis_open_approval(self):
        """Gancho: la solicitud abierta en Aprobaciones, si hay."""
        return False

    def _analysis_cancel_approval(self):
        """Gancho: cancela la solicitud abierta al volver a analizar."""
        return False

    def _analysis_cleared_values(self):
        """El requerimiento vuelve al análisis sin ninguna aprobación."""
        return {'analysis_state': 'analysis', 'analysis_approved_by': False,
                'analysis_approved_date': False, 'analysis_approved_in': False,
                'analysis_alert': False}

    def action_analysis_reopen(self):
        """«Volver a analizar» mientras no se haya pedido para corte."""
        self.ensure_one()
        self._check_analysis(states=('pending', 'approved'))
        request = self.sudo()
        request._analysis_cancel_approval()
        request.write(self._analysis_cleared_values())
        for stage in request._analysis_stages():
            request._stage_lines(stage).write({'qty_approved': 0.0})
        request.activity_unlink([ACTIVITY % 'analysis_approval'])
        self._log_event(self.env._('Volvió a analizar el requerimiento: se anuló la aprobación.'))
        return True

    # ------------------------------------------------------------------
    # El pedido para corte después de aprobar
    # ------------------------------------------------------------------
    def _check_stage_editable(self, stage):
        super()._check_stage_editable(stage)
        if self.analysis_state == 'pending' and stage in self._analysis_stages():
            raise UserError(self.env._(
                'El requerimiento espera la aprobación del desvío: vuelve a analizar para '
                'cambiar el material.'))

    def action_material_set(self, line_id, qty, known_qty=None):
        stage = self.material_ids.filtered(lambda m: m.id == line_id).stage
        result = super().action_material_set(line_id, qty, known_qty)
        self._analysis_material_changed(stage)
        return result

    def action_material_add(self, stage, product_id, qty, task_id=False):
        result = super().action_material_add(stage, product_id, qty, task_id)
        self._analysis_material_changed(stage)
        return result

    def action_material_remove(self, line_id):
        stage = self.material_ids.filtered(lambda m: m.id == line_id).stage
        result = super().action_material_remove(line_id)
        self._analysis_material_changed(stage)
        return result

    def _analysis_material_changed(self, stage='cut'):
        """Paquete 1.33, M133-08: lo escrito en el corte es lo real desde que
        se guarda. Cambiar el material para corte después de aprobar lo
        devuelve al análisis: la aprobación era por ese material."""
        request = self.sudo()
        if stage == 'cut' and self.is_global:
            if request.real_source == 'breakdown':
                self.message_post(body='%s: %s' % (self.env.user.name, self.env._(
                    'Registró a mano el material real; reemplaza al despiece.')))
            request.write({'real_source': 'manual', 'real_date': fields.Datetime.now()})
        if request.analysis_state == 'approved' and request.company_id.construction_block_analysis \
                and not request.cut_requested_date and request.analysis_approved_date \
                and any(line.product_uom_id.compare(line.qty, line.qty_approved) > 0
                        for line in request._stage_lines('cut')):
            request._analysis_cancel_approval()
            request.write(self._analysis_cleared_values())
            self._log_event(self.env._(
                'Cambió el material para corte después de aprobar: vuelve a análisis.'))

    def action_request_cut(self, date=None):
        self._check_stage_manager('cut')
        if self.is_global and self.analysis_state in ('analysis', 'pending'):
            raise UserError(self.env._(
                'Primero aprueba el requerimiento: «Pedir material para corte» se habilita '
                'con el requerimiento aprobado.'))
        return super().action_request_cut(date)

    def _cut_excess_preapproved(self):
        """M127-05, punto 1: lo aprobado en el análisis no vuelve a pedir
        aprobación al pedir para corte; solo lo que subió después."""
        self.ensure_one()
        if not self.analysis_approved_date:
            return super()._cut_excess_preapproved()
        return all(line.product_uom_id.compare(line.qty, line.qty_approved) <= 0
                   for line in self._stage_lines('cut'))

    def _cut_dialog_excess(self, rows):
        """Paquete 1.28, M128-03: con el desvío aprobado en el análisis, una
        línea con quién, cuándo y dónde lo aprobó; se avisa solo lo que subió
        después."""
        rows, approved = super()._cut_dialog_excess(rows)
        if not self.analysis_approved_date or not rows:
            return rows, approved
        approved_qty = self._stage_approved_qty('cut')
        pending = [row for row in rows
                   if row[0].uom_id.compare(row[1], approved_qty.get(row[0], 0.0)) > 0]
        covered = len(rows) - len(pending)
        if not covered:
            return pending, approved
        where = self.env._('en Aprobaciones') if self.analysis_approved_in == 'approvals' \
            else self.env._('en la vista')
        count = self.env._('1 material sobre la tolerancia') if covered == 1 else self.env._(
            '%s materiales sobre la tolerancia', covered)
        moment = self._moment_label(self.analysis_approved_date)
        if fields.Datetime.context_timestamp(self, self.analysis_approved_date).date() \
                != fields.Date.context_today(self):
            moment = self.env._('el %s', moment)
        return pending, {
            'who': self.analysis_approved_by.name or '',
            'text': '%s %s · %s' % (moment, where, count),
        }

    # ------------------------------------------------------------------
    # Datos de la vista de trabajo
    # ------------------------------------------------------------------
    def get_work_data(self):
        data = super().get_work_data()
        manager = self.env.user.has_group(PLANT_MANAGER_GROUP)
        state = self.analysis_state or 'approved'
        in_analysis = state in ('analysis', 'pending') and not self.cut_requested_date
        data['analysis'] = {
            'state': state, 'active': in_analysis,
            'label': dict(ANALYSIS_STATES).get(state, ''),
            'notice': self._analysis_notice() if state == 'analysis' else '',
            'can_approve': bool(manager and state == 'analysis' and in_analysis),
            'can_reopen': bool(manager and state in ('pending', 'approved')
                               and not self.cut_requested_date
                               and self.company_id.construction_block_analysis),
            'can_approve_deviation': bool(
                state == 'pending' and self.env.user.has_group(PROJECT_HEAD)
                and not self._analysis_open_approval()),
            'pending_info': self._analysis_pending_info() if state == 'pending' else False,
            'approved': self.env._('Aprobado por %(user)s %(moment)s', user=(
                self.analysis_approved_by.name), moment=self._moment_label(
                self.analysis_approved_date)) if self.analysis_approved_date else '',
            # M127-03: registro manual desde la orden impresa, en análisis.
            'can_manual': bool(manager and state == 'analysis' and in_analysis),
            'button': self.env._('Enviar a aprobación')
            if state == 'analysis' and self._analysis_excess()
            and self._analysis_policy()[0] == 'approval'
            else self.env._('Aprobar requerimiento'),
        }
        return data

    def _home_card(self, step):
        card = super()._home_card(step)
        if step == 0 and self._in_analysis():
            card['button'] = self.env._('Analizar y aprobar')
            if self.analysis_state == 'pending':
                card['alerts'].insert(0, self.env._('Desvío por aprobar'))
        return card

    # ------------------------------------------------------------------
    # M127-03 · Registro manual del material real
    # ------------------------------------------------------------------
    def _real_snapshot(self):
        """{código o nombre: cantidad} del bloque de corte, para el historial."""
        return {str(line.product_id.id): line.qty for line in self._stage_lines('cut')
                if not line.task_id}

    def _real_previous_html(self, snapshot):
        if not snapshot:
            return Markup('')
        products = self.env['product.product'].browse([int(k) for k in snapshot]).exists()
        items = Markup('').join(Markup('<li>%s: %s</li>') % (
            product.construction_plant_name or product.name,
            formatLang(self.env, snapshot[str(product.id)], digits=2)) for product in products)
        return Markup('<p>%s</p><ul>%s</ul>') % (self.env._('Versión anterior:'), items)

    def action_manual_start(self):
        """«Registrar a mano»: guarda la versión anterior del bloque."""
        self.ensure_one()
        self._check_analysis()
        self.sudo().real_previous = self._real_snapshot()
        return True

    def action_manual_finish(self, filename=None, content=None):
        """«Terminar registro»: lo escrito queda como real registrado a mano;
        la orden impresa (opcional) va al historial con la versión anterior."""
        self.ensure_one()
        self._check_analysis()
        request = self.sudo()
        previous = request.real_previous or {}
        replaced = request.real_source or ('breakdown' if request.breakdown_date else False)
        request.write({'real_source': 'manual', 'real_date': fields.Datetime.now()})
        attachments = self.env['ir.attachment']
        if content:
            attachments = self.env['ir.attachment'].sudo().create({
                'name': filename or self.env._('Orden de corte impresa'), 'datas': content,
                'res_model': self._name, 'res_id': self.id})
        text = self.env._('Registró a mano el material real desde la orden impresa.')
        if replaced == 'breakdown':
            text = self.env._('Registró a mano el material real; reemplaza al despiece.')
        self.message_post(body=Markup('%s: %s%s') % (
            self.env.user.name, text, request._real_previous_html(previous)),
            attachment_ids=attachments.ids)
        request.real_previous = False
        return True

    def breakdown_apply(self, load_id):
        previous = self._real_snapshot()
        manual = self.real_source == 'manual'
        result = super().breakdown_apply(load_id)
        request = self.sudo()
        request.write({'real_source': 'breakdown', 'real_date': request.breakdown_date})
        if manual:
            self.message_post(body=Markup('%s%s') % (
                self.env._('El despiece reemplaza lo registrado a mano.'),
                request._real_previous_html(previous)))
        return result
