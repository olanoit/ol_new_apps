# -*- coding: utf-8 -*-
"""Packing de muebles armados y conformidad del almacén (paquete 1.34,
M134-04): producción embala y rotula; el almacén cuenta y da la conformidad,
que cierra la orden de armado."""
from odoo import Command, fields, models
from odoo.exceptions import AccessError, UserError


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_finished_conformity = fields.Boolean(
        string='Conformidad del almacén al terminar', default=True)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_finished_conformity = fields.Boolean(
        related='company_id.construction_finished_conformity', readonly=False)


class ConstructionManufacturingRequestUnit(models.Model):
    _inherit = 'construction.manufacturing.request.unit'

    finished_package_ids = fields.Many2many(
        'stock.package', 'construction_request_unit_package_rel', 'unit_id', 'package_id',
        string='Paquetes del mueble')
    packed_user_id = fields.Many2one('res.users', string='Embalado por')
    packed_date = fields.Datetime(string='Embalado el')
    conform_user_id = fields.Many2one('res.users', string='Conformidad de')
    observation = fields.Text(string='Qué falta corregir')
    observation_attachment_id = fields.Many2one('ir.attachment', string='Foto de la observación')

    def _set_packages(self, count):
        """Un paquete de Odoo por bulto."""
        self.ensure_one()
        packages = self.finished_package_ids
        packages[count:].filtered(lambda p: not p.quant_ids).unlink()
        packages = packages[:count]
        packages |= self.env['stock.package'].create([{} for _n in range(count - len(packages))])
        self.write({'finished_package_ids': [Command.set(packages.ids)], 'package_count': count})

    def _finished_label_values(self):
        labels = []
        for unit in self:
            task_sudo = unit.task_id.sudo()
            packages = unit.finished_package_ids.sorted('id')
            for number, package in enumerate(packages, start=1):
                labels.append({
                    'number': unit.request_id.name, 'title': unit.request_id._site_label(),
                    'content': task_sudo.name,
                    'pieces': task_sudo.construction_apartment_task_id.name or '',
                    'package': self.env._('%(n)s de %(total)s', n=number, total=len(packages)),
                    'route': self.env._('Obra'), 'code': package.name})
        return labels


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    def _finished_warehouse(self):
        # sudo: el almacén de armado puede no ser el del usuario.
        request_sudo = self.sudo()
        order_sudo = request_sudo._assembly_orders()[:1]
        return (order_sudo.picking_type_id or request_sudo._cut_picking_type()).warehouse_id

    def _finished_no_keeper(self):
        return not self._finished_warehouse().sudo().construction_keeper_id

    def _check_pack_role(self):
        """Embala el encargado de producción de la planta o el supervisor de
        armado."""
        self._check_assembly_role()
        self._check_stage_operator('assembly', strict=False)

    def _can_conform(self, unit):
        """La misma persona no embala y da la conformidad, salvo que la planta
        no tenga almacenero."""
        return unit.packed_user_id != self.env.user or self._finished_no_keeper()

    # ------------------------------------------------------------------
    # Embalar
    # ------------------------------------------------------------------
    def action_pack_finished(self, unit_id, packages):
        self._check_pack_role()
        self._check_global()
        self.lock_for_update()
        unit = self._units([unit_id])
        packages = int(packages or 0)
        if not unit or not unit.needs_assembly or unit.state != 'assembled':
            raise UserError(self.env._('Ese mueble no está por embalar.'))
        if not 1 <= packages <= 99:
            raise UserError(self.env._('Escribe cuántos bultos tiene el mueble.'))
        self._check_no_pending(unit)
        unit._set_packages(packages)
        unit.write({'packed_user_id': self.env.user.id, 'packed_date': fields.Datetime.now(),
                    'observation': False, 'observation_attachment_id': False})
        self._log_event(self.env._('Mueble embalado'), self.env._(
            '%(unit)s, %(count)s bultos', unit=unit.name, count=packages))
        if unit._state_packed() == 'packed':
            unit.state = 'packed'
            keeper = self._finished_warehouse().sudo().construction_keeper_id
            self._schedule_once('conform_finished', keeper or self.sudo()._plant_managers('assembly'))
        else:
            self._finish_units(unit)
        return True

    def _schedule_once(self, name, users):
        """Un solo aviso pendiente por persona."""
        xmlid = 'al_construction_planner_mrp_furniture.mail_activity_%s' % name
        for user in users:
            if not self.sudo().activity_search([xmlid], user_id=user.id):
                self._schedule(name, user)

    # ------------------------------------------------------------------
    # Conformidad
    # ------------------------------------------------------------------
    def action_conform_finished(self, unit_ids):
        """El almacén contó: se cierra la orden de armado por esos muebles."""
        self._check_warehouse_role('assembly')
        self._check_global()
        self.lock_for_update()
        units = self._units(unit_ids or [])
        if not units or units.filtered(lambda u: u.state != 'packed'):
            raise UserError(self.env._('Marca muebles por dar conformidad.'))
        own = units.filtered(lambda u: not self._can_conform(u))
        if own:
            raise AccessError(self.env._(
                'Tú embalaste %s: la conformidad la da otra persona.',
                ', '.join(own.mapped('name'))))
        units.conform_user_id = self.env.user
        self._finish_units(units)
        if not self.unit_ids.filtered(lambda u: u.state == 'packed'):
            self.sudo().activity_feedback(
                ['al_construction_planner_mrp_furniture.mail_activity_conform_finished'])
        return True

    def _finish_units(self, units):
        """Entran al almacén y quedan «Listo para despacho»."""
        request = self.sudo()
        self._check_no_pending(units)
        for order, own in units.filtered('needs_assembly').grouped('production_id').items():
            request._close_assembly(order, own)
        units.state = 'stock'
        self._schedule('program_dispatch', request.user_id, note=', '.join(units.mapped('name')))
        self._log_event(self.env._('Muebles listos para despacho'),
                        ', '.join(units.mapped('name')))

    def action_observe_finished(self, unit_id, note, photo=False, photo_name=False):
        """«Observar»: el mueble vuelve a «Por embalar» con lo que falta."""
        self._check_warehouse_role('assembly')
        self._check_global()
        unit = self._units([unit_id])
        note = (note or '').strip()
        if not unit or unit.state != 'packed':
            raise UserError(self.env._('Solo se observa un mueble por dar conformidad.'))
        if not note:
            raise UserError(self.env._('Escribe qué falta corregir.'))
        attachment = self.env['ir.attachment'].sudo().create({
            'name': photo_name or self.env._('Observación de %s', unit.name), 'datas': photo,
            'res_model': self._name, 'res_id': self.id}) if photo else False
        if unit.needs_assembly:
            unit.finished_package_ids.filtered(lambda p: not p.quant_ids).unlink()
        unit.write({
            # El de solo corte no se embala aquí: espera otra vez la conformidad.
            'state': 'assembled' if unit.needs_assembly else 'packed',
            'packed_user_id': False, 'packed_date': False, 'observation': note,
            'observation_attachment_id': attachment.id if attachment else False})
        self._schedule('finished_observed', self.sudo()._plant_managers('assembly'),
                       note='%s: %s' % (unit.name, note))
        self._log_event(self.env._('Mueble observado'), '%s: %s' % (unit.name, note))
        return True

    # ------------------------------------------------------------------
    # Pantalla «Packing y despacho»
    # ------------------------------------------------------------------
    def get_finished_screen(self):
        data = super().get_finished_screen()
        units = self.sudo().unit_ids
        can_pack = self._can('_check_pack_role')
        can_conform = self._can('_check_warehouse_role', 'assembly')
        stage = {
            'assembled': ('todo', self.env._('Por embalar')),
            'packed': ('conform', self.env._('Por dar conformidad')),
            'stock': ('ready', self.env._('Listo para despacho')),
            'to_site': ('road', self.env._('En camino a obra')),
            'site': ('site', self.env._('En obra'))}
        rows = []
        for unit in units.filtered(
                lambda u: u.needs_assembly or u.state in ('packed', 'stock', 'to_site', 'site')
                or u.destination != 'site' and u.state in ('arrived', 'incomplete', 'damaged')):
            key, label = stage.get(unit.state, ('making', self.env._('En armado')))
            rows.append(dict(
                self._unit_data(unit), stage=key, stage_label=label,
                packages=unit.package_count if key != 'todo' else 1,
                observation=unit.observation or '',
                can_pack=can_pack and key == 'todo',
                can_conform=can_conform and key == 'conform' and self._can_conform(unit),
                can_observe=can_conform and key == 'conform',
                own=key == 'conform' and not self._can_conform(unit)))
        order = ['making', 'todo', 'conform', 'ready', 'road', 'site']
        labels = {'making': self.env._('En armado'), **{k: label for k, label in stage.values()}}
        data.update(
            context=self.env._('Packing · %s', self._warehouse_name(self._finished_warehouse())),
            meta=[], units=rows, can_edit=can_pack or can_conform, can_pack=can_pack,
            can_conform=can_conform, can_dispatch=self._can('_check_site_dispatch_role'),
            conformity=self.company_id.construction_finished_conformity, why='',
            counts=[{'key': key, 'label': labels[key],
                     'count': sum(1 for r in rows if r['stage'] == key)} for key in order
                    if any(r['stage'] == key for r in rows)],
            site_dispatch=self._site_dispatch_rows())
        return data

    def action_print_finished(self, unit_ids):
        self._check_screen()
        units = self.unit_ids.filtered(lambda u: u.id in unit_ids)
        return self.env.ref('al_construction_planner_mrp_furniture.action_report_finished_pack') \
            .report_action(units, config=False)
