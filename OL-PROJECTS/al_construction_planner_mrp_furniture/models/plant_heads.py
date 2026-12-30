# -*- coding: utf-8 -*-
"""Paquete 1.31, M131-01: un encargado de producción por planta.

El encargado se guarda en el almacén de la planta y se configura en
Manufactura › Configuración › «Plantas de producción». Cada parte del
requerimiento de fabricación (corte y armado) es del encargado de la planta
donde se hace: recibe sus avisos y la opera. Mientras ninguna planta tenga
encargado, todo va al jefe de producción de la compañía, como antes."""
from odoo import Command, api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

from .global_order_config import PLANT_MANAGER_GROUP
from .request_flow import ASSEMBLY_GROUP

PLANT_HEAD_FIELD = 'construction_production_manager_id'
PLANT_REVIEW = 'al_construction_planner_mrp.mail_activity_manufacturing_request_review'
STAGES = ('cut', 'assembly')


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    construction_production_manager_id = fields.Many2one(
        'res.users', string='Encargado de producción', domain=[('share', '=', False)],
        help='Recibe los avisos y trabaja la parte del requerimiento de fabricación que se hace '
             'en esta planta. Vacío: el jefe de producción de la compañía.')
    construction_plant_work = fields.Char(
        string='Hace', compute='_compute_construction_plant_work',
        help='Las etapas de producción que el catálogo de etapas hace en esta planta y sus '
             'centros de trabajo.')
    construction_is_plant = fields.Boolean(
        compute='_compute_construction_plant_work', search='_search_construction_is_plant')

    @api.model
    def _construction_plant_types(self):
        """{tipo de operación: etapas} donde se fabrica mobiliario: los del
        catálogo de etapas y los de las listas de fabricación."""
        result = {}
        companies = self.env.companies
        for company in companies:
            # sudo: catálogo técnico; solo se leen el tipo y el nombre.
            for stage_sudo in self.env['construction.stage'].sudo().with_company(company).search([]):
                picking_type = stage_sudo.production_picking_type_id
                if picking_type:
                    result.setdefault(picking_type, []).append(stage_sudo.name)
            # Las urgencias y las reposiciones también se hacen en una planta.
            for picking_type in (company.construction_urgent_picking_type_id
                                 | company.construction_replacement_type_id).sudo():
                result.setdefault(picking_type, [])
        Bom_sudo = self.env['mrp.bom'].sudo()
        for (picking_type,) in Bom_sudo._read_group(
                [('picking_type_id', '!=', False), ('company_id', 'in', [*companies.ids, False])],
                ['picking_type_id']):
            result.setdefault(picking_type, [])
        return result

    def _compute_construction_plant_work(self):
        types = self._construction_plant_types()
        centers = {}
        for bom, workcenter in self.env['mrp.routing.workcenter'].sudo()._read_group(
                [('bom_id.picking_type_id', 'in', [t.id for t in types])],
                ['bom_id', 'workcenter_id']):
            centers.setdefault(bom.picking_type_id, set()).add(workcenter.name)
        for warehouse in self:
            parts = []
            own = [t for t in types if t.warehouse_id == warehouse]
            for picking_type in own:
                name = ', '.join(dict.fromkeys(types[picking_type])) or picking_type.name
                names = ', '.join(sorted(centers.get(picking_type, ())))
                parts.append('%s (%s)' % (name, names) if names else name)
            warehouse.construction_plant_work = ' · '.join(dict.fromkeys(parts))
            warehouse.construction_is_plant = bool(own)

    def _search_construction_is_plant(self, operator, value):
        if operator != 'in':
            return NotImplemented
        return Domain('id', 'in', [t.warehouse_id.id for t in self._construction_plant_types()])

    def write(self, vals):
        # Los administradores de Fabricación tienen escritura en el almacén solo
        # para el encargado de la planta; lo demás sigue siendo de Inventario.
        if not self.env.su and set(vals) - {PLANT_HEAD_FIELD} \
                and not self.env.user.has_group('stock.group_stock_manager'):
            raise AccessError(self.env._(
                'De la planta solo se cambia el encargado de producción: el almacén lo '
                'configura Inventario.'))
        res = super().write(vals)
        if PLANT_HEAD_FIELD in vals:
            # sudo: los requerimientos abiertos toman el encargado nuevo.
            self.env['construction.manufacturing.request'].sudo().search([
                ('is_global', '=', True), ('state', 'not in', ('done', 'cancel')),
                ('company_id', 'in', self.company_id.ids)])._refresh_stage_heads()
        return res

    def _construction_plant_heads(self):
        """El encargado de la planta o, sin él, quien manda en la compañía."""
        self.ensure_one()
        return self.construction_production_manager_id \
            or self.company_id._construction_production_heads()


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    cut_head_id = fields.Many2one(
        'res.users', string='Encargado de corte', readonly=True, copy=False,
        help='El encargado de producción de la planta donde se corta. Vacío: la planta no tiene.')
    assembly_head_id = fields.Many2one(
        'res.users', string='Encargado de armado', readonly=True, copy=False,
        help='El encargado de producción de la planta donde se arma. Vacío: la planta no tiene.')

    @api.model
    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {'cut_head_id', 'assembly_head_id'}

    # ------------------------------------------------------------------
    # Quién tiene cada parte
    # ------------------------------------------------------------------
    def _stage_warehouse(self, stage):
        """Almacén donde se hace la parte; vacío si el requerimiento no la
        tiene."""
        self.ensure_one()
        # sudo (M129-03): el almacén de la otra parte puede no ser el del usuario.
        request_sudo = self.sudo()
        if stage == 'cut':
            return request_sudo._cut_picking_type().sudo().warehouse_id
        return request_sudo._assembly_orders()[:1].picking_type_id.warehouse_id

    def _refresh_stage_heads(self):
        """Encargado de cada parte, según la planta de cada una. «Jefe de
        producción» queda con los dos. Sin encargados no se toca nada."""
        for request_sudo in self.sudo().filtered('is_global'):
            heads = {stage: request_sudo._stage_warehouse(stage).construction_production_manager_id
                     for stage in STAGES}
            before = request_sudo.cut_head_id | request_sudo.assembly_head_id
            if not before and not any(heads.values()):
                continue
            request_sudo.write({'cut_head_id': heads['cut'].id,
                                'assembly_head_id': heads['assembly'].id})
            request_sudo.production_head_ids = [Command.set(
                (request_sudo._stage_heads('cut') | request_sudo._stage_heads('assembly')).ids)]

    def _stage_heads(self, stage):
        """Encargados de una parte: el de su planta o el de la compañía. Un
        requerimiento sin armado tiene solo la parte de corte."""
        self.ensure_one()
        if stage == 'assembly' and not self.sudo()._assembly_spaces():
            stage = 'cut'
        head = self.cut_head_id if stage == 'cut' else self.assembly_head_id
        if head:
            return head
        return self.company_id._construction_production_heads() or self.user_id

    def _stages_split(self):
        """Las dos partes tienen encargados distintos."""
        self.ensure_one()
        return bool((self.cut_head_id or self.assembly_head_id)
                    and self._stage_heads('cut') != self._stage_heads('assembly'))

    def _plant_managers(self, stage='cut'):
        """Los avisos van al encargado de la parte; sin encargados, como antes."""
        self.ensure_one()
        if self.cut_head_id or self.assembly_head_id:
            return self._stage_heads(stage)
        return super()._plant_managers(stage)

    # ------------------------------------------------------------------
    # Quién opera cada parte
    # ------------------------------------------------------------------
    def _is_backup_head(self):
        """Cubren ausencias: el jefe de producción de la compañía y los
        administradores de Fabricación."""
        return self.env.user == self.company_id.construction_production_head_id \
            or self.env.user.has_group('mrp.group_mrp_manager')

    def _can_operate_stage(self, stage, strict=True):
        """``strict``: solo el encargado. Sin él, todos menos el encargado de
        la otra parte (el almacenero y el supervisor de armado siguen igual)."""
        self.ensure_one()
        if self.env.su or not self._stages_split() or self._is_backup_head():
            return True
        user = self.env.user
        if user in self._stage_heads(stage):
            return True
        other = STAGES[stage == 'cut']
        return not strict and user not in self._stage_heads(other)

    def _stage_foreign_text(self, stage):
        return self.env._(
            'Esta parte la trabaja el encargado de producción de %s. La ves sin poder cambiarla.',
            self._warehouse_label(stage))

    def _check_stage_operator(self, stage, strict=True):
        super()._check_stage_operator(stage, strict)
        for request in self:
            if not request._can_operate_stage(stage, strict):
                raise AccessError(request._stage_foreign_text(stage))

    def _head_keeps_warehouse(self, stage):
        """Sin almacenero en la planta, los avisos del almacén van a su
        encargado: puede hacer lo que le avisan."""
        super()._head_keeps_warehouse(stage)
        warehouse_sudo = self._stage_warehouse(stage)
        keeper = warehouse_sudo.construction_keeper_id
        if stage == 'cut':
            keeper = warehouse_sudo.construction_pieces_keeper_id or keeper
        head = self.cut_head_id if stage == 'cut' else self.assembly_head_id
        return not keeper and self.env.user == head

    def _check_assembly_role(self):
        super()._check_assembly_role()
        self._check_stage_operator(
            'assembly', strict=not self.env.user.has_group(ASSEMBLY_GROUP))

    # ------------------------------------------------------------------
    # Avisos al emitir y al pedir
    # ------------------------------------------------------------------
    def _construction_schedule_review(self):
        self._refresh_stage_heads()
        split = self.filtered(lambda r: r._stages_split())
        res = super(ConstructionManufacturingRequest, self - split)._construction_schedule_review()
        for request in split:
            # «Revisar y pedir material» de siempre, solo al encargado de corte.
            both = request.production_head_ids
            request.sudo().production_head_ids = [Command.set(request._stage_heads('cut').ids)]
            super(ConstructionManufacturingRequest, request)._construction_schedule_review()
            request.sudo().production_head_ids = [Command.set(both.ids)]
            request._schedule_assembly_review()
        return res

    def _construction_close_review(self):
        """Las órdenes de armado se confirman con el corte: el aviso del
        encargado de armado sigue abierto hasta que pida lo suyo."""
        waiting = self.filtered(lambda r: r.state != 'cancel' and r._stages_split()
                                and not r._stage_requested('assembly'))
        for request in waiting.filtered(lambda r: r._stage_requested('cut')):
            request._close_stage_review('cut')
        return super(ConstructionManufacturingRequest, self - waiting)._construction_close_review()

    def _schedule_assembly_review(self):
        """El aviso del armado, cuando el requerimiento se emite."""
        if self._stage_requested('assembly') \
                or not self.company_id.construction_production_date_review:
            return
        pending = self._review_activities('assembly').user_id
        for user in self._stage_heads('assembly') - pending:
            # sudo: el aviso es del sistema, quien emite no asigna actividades.
            self.sudo().activity_schedule(
                PLANT_REVIEW, user_id=user.id, date_deadline=fields.Date.context_today(self),
                note=self.env._('Registra los accesorios en «Para armado» y pide el material '
                                'para armado en %s.', self._warehouse_label('assembly')))

    def _review_activities(self, stage):
        review = self.env.ref(PLANT_REVIEW)
        return self.sudo().activity_ids.filtered(
            lambda a: a.activity_type_id == review and a.user_id in self._stage_heads(stage))

    def _close_stage_review(self, stage):
        """Cada encargado cierra su aviso al pedir su parte."""
        if self._stages_split():
            self._review_activities(stage).action_feedback()

    def _after_assembly_request(self, orders):
        super()._after_assembly_request(orders)
        self._close_stage_review('assembly')

    # ------------------------------------------------------------------
    # Pantallas
    # ------------------------------------------------------------------
    def _home_card(self, step):
        card = super()._home_card(step)
        card['part'] = ''
        if self._stages_split():
            own = [label for stage, label in (('cut', self.env._('Corte')),
                                              ('assembly', self.env._('Armado')))
                   if self.env.user in self._stage_heads(stage)]
            # Paquete 1.33, M133-01: en su propia línea.
            card['part'] = self.env._('Tu parte: Corte y armado') if len(own) > 1 else \
                self.env._('Tu parte: %s', own[0]) if own else ''
        return card

    def _stage_head_text(self, stage):
        if not (self.cut_head_id or self.assembly_head_id):
            return super()._stage_head_text(stage)
        return ', '.join(self.sudo()._stage_heads(stage).mapped('name'))

    def get_work_data(self):
        data = super().get_work_data()
        split = self._stages_split()
        for stage, stage_data in data['stages'].items():
            # Quien no es jefe de planta ya ve toda la pantalla en lectura.
            foreign = split and data['can_edit'] and not self._can_operate_stage(stage)
            stage_data['foreign'] = bool(foreign)
            stage_data['foreign_text'] = self._stage_foreign_text(stage) if foreign else ''
            head = self._stage_head_text(stage)
            stage_data['head'] = self.env._('A cargo de %s', head) if head else ''
        if data['stages']['cut']['foreign']:
            data['can_cancel'] = False
            data['analysis'].update(can_approve=False, can_reopen=False, can_manual=False)
        if data['stages'].get('assembly', {}).get('foreign'):
            data['analysis']['can_withdraw'] = False
        return data


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    def _construction_schedule_date_review(self):
        """«Revisar y confirmar fecha» de una orden suelta del plan, al
        encargado de la planta de la orden. Las de un requerimiento siguen en
        él."""
        # sudo: la planta puede no ser la del usuario que emite.
        loose = self.filtered(lambda p: not p.construction_mrp_request_id
                              and p.sudo().picking_type_id.warehouse_id[PLANT_HEAD_FIELD])
        super(MrpProduction, self - loose)._construction_schedule_date_review()
        for production in loose:
            head_sudo = production.sudo().picking_type_id.warehouse_id[PLANT_HEAD_FIELD]
            super(MrpProduction, production.with_context(
                construction_plant_head_id=head_sudo.id))._construction_schedule_date_review()


class ConstructionReplacementRequest(models.Model):
    _inherit = 'construction.replacement.request'

    def _construction_replacement_heads(self):
        """La reposición la aprueba el encargado de la planta que la hace; sin
        él, el jefe de producción de la compañía."""
        self.ensure_one()
        head_sudo = self._construction_replacement_warehouse()[PLANT_HEAD_FIELD]
        return head_sudo.sudo(False) or super()._construction_replacement_heads()

    def _construction_approver_label(self):
        warehouse_sudo = self._construction_replacement_warehouse()
        if warehouse_sudo[PLANT_HEAD_FIELD]:
            return self.env._('el encargado de producción de %s', warehouse_sudo.name)
        return super()._construction_approver_label()


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _construction_production_heads(self):
        head = self.env.context.get('construction_plant_head_id')
        if head:
            return self.env['res.users'].browse(head)
        return super()._construction_production_heads()
