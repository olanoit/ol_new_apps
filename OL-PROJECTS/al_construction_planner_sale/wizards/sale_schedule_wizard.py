# -*- coding: utf-8 -*-
"""El asistente del cronograma de Project y el del calendario, abiertos desde la
cotización (paquete 20, CR-162 y CR-163)."""
from odoo import api, fields, models
from odoo.exceptions import UserError


class ConstructionProjectScheduleWizard(models.TransientModel):
    _inherit = 'construction.project.schedule.wizard'

    sale_order_id = fields.Many2one('sale.order', string='Cotización', readonly=True)
    order_note = fields.Text(compute='_compute_order_note')
    has_quotation = fields.Boolean(compute='_compute_has_quotation')

    def _construction_target(self):
        return self.sale_order_id or super()._construction_target()

    def _construction_offers_template(self):
        return bool(self.sale_order_id) or super()._construction_offers_template()

    @api.depends('sale_order_id')
    def _compute_template_note(self):
        return super()._compute_template_note()

    def _construction_template_name(self):
        order = self.sale_order_id
        return (order.construction_site_name or '').strip() or order.name if order \
            else super()._construction_template_name()

    def _construction_template_start(self):
        return self.sale_order_id.construction_date_start or super()._construction_template_start()

    def _construction_where(self):
        if self.sale_order_id:
            return self.env._(
                'En la pestaña «CRONOGRAMA DE PROJECT» de la hoja de presupuesto; pasa a la obra '
                'al confirmar la venta.')
        return super()._construction_where()

    @api.depends('sale_order_id.construction_work_week',
                 'sale_order_id.construction_holiday_mode',
                 'sale_order_id.construction_day_off_ids',
                 'sale_order_id.construction_contract_days')
    def _compute_report_html(self):
        return super()._compute_report_html()

    @api.depends('sale_order_id', 'data')
    def _compute_order_note(self):
        for wizard in self:
            order, lines = wizard.sale_order_id, []
            if order.construction_schedule_data:
                lines.append(self.env._(
                    'La cotización ya tiene un cronograma: %s. El nuevo lo reemplaza.',
                    order.construction_schedule_text))
            if order and wizard.can_load:
                lines += order._construction_schedule_dates(wizard.data)[1]
            wizard.order_note = '\n'.join(lines)

    @api.depends('project_id')
    def _compute_has_quotation(self):
        for wizard in self:
            # sudo: el planificador puede no leer la venta de la obra; solo se
            # pregunta si guarda un cronograma.
            wizard.has_quotation = bool(
                wizard.project_id.sudo().construction_sale_order_id.construction_schedule_data)

    def action_use_quotation(self):
        """«Usar el de la cotización»: las filas que guarda la venta de la obra."""
        self.ensure_one()
        self._construction_check_planner()
        self.project_id.check_access('read')
        # sudo: solo se leen el cronograma guardado y su archivo.
        order_sudo = self.project_id.sudo().construction_sale_order_id
        if not order_sudo.construction_schedule_data:
            raise UserError(self.env._('La venta de la obra no guarda un cronograma.'))
        self.write({'file': False, 'filename': order_sudo.construction_schedule_filename})
        self.write({'data': order_sudo.construction_schedule_data, 'can_load': True})
        return self._reopen()

    def _construction_calendar_target_vals(self):
        if self.sale_order_id:
            return {'sale_order_id': self.sale_order_id.id}
        return super()._construction_calendar_target_vals()

    def action_load(self):
        self.ensure_one()
        if not self.sale_order_id:
            return super().action_load()
        self._construction_check_planner()
        if not self.can_load:
            raise UserError(self.env._('Elija un archivo de Project sin errores.'))
        order = self.sale_order_id
        order._construction_store_schedule(
            self.data, self.filename, self.with_context(bin_size=False).file)
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'message': self.env._(
                'Cronograma cargado. Está en la hoja de presupuesto, pestaña «CRONOGRAMA DE '
                'PROJECT».'),
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}


class ConstructionScheduleFile(models.AbstractModel):
    _inherit = 'construction.schedule.file'

    @api.model
    def _other_book_message(self, names):
        """El libro de APU no es un cronograma: dice dónde se carga."""
        if {'APU_DETALLE', 'PRESUPUESTO'} <= set(names):
            return self.env._(
                'Este es el libro de APU y presupuesto: se carga en la cotización con «Importar '
                'libro de APU y presupuesto».')
        return super()._other_book_message(names)


class ConstructionSiteCalendarWizard(models.TransientModel):
    _inherit = 'construction.site.calendar.wizard'

    sale_order_id = fields.Many2one('sale.order', string='Cotización', readonly=True)

    def _construction_target(self):
        return self.sale_order_id or super()._construction_target()
