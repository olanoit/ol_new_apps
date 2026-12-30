# -*- coding: utf-8 -*-
"""Catálogo de APU (paquete 32 de CREVAL, CR-236).

La receta de la compañía, sin obra ni cotización, es el APU del catálogo. Aquí
está lo que su lista y su ficha muestran: los dos rendimientos, el costo a
precios de hoy, de dónde salió y la partida que lo usa. Si la compañía trabaja
con catálogo de APU o con «Recetas» lo dice ``_construction_apu_catalog`` de la
compañía, que responde el puente de la hoja de trabajo según el perfil."""
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from .construction_apu_report import APU_GROUPS
from .construction_recipe_calc import PCT_METHODS

#: Los mismos grupos del análisis impreso, con la clave que lee la ficha.
GROUP_KEYS = ('mo', 'mat', 'eq', 'sub')
GROUP_OF = {behavior: key for key, (behaviors, _label) in zip(GROUP_KEYS, APU_GROUPS)
            for behavior in behaviors}


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _construction_apu_catalog(self):
        """¿Las recetas de la compañía se presentan como «Catálogo de APU»?"""
        self.ensure_one()
        return False


class ConstructionExecutionTemplate(models.Model):
    _inherit = 'construction.execution.template'

    construction_partida_ids = fields.One2many(
        'construction.partida', 'recipe_id', string='Partidas que lo usan')
    construction_partida_id = fields.Many2one(
        'construction.partida', string='Partida', compute='_compute_construction_partida_id',
        store=True, readonly=False, check_company=True, index='btree_not_null',
        ondelete='set null', falsy_value_label='Sin partida',
        help='La partida del catálogo que tiene este APU como «Análisis de precios unitarios '
             'base». Si ninguna lo tiene, la que se elija aquí: solo ordena el catálogo.')
    construction_specialty_id = fields.Many2one(
        related='construction_partida_id.specialty_account_id', string='Especialidad')
    labor_productivity = fields.Float(
        string='Rend. mano de obra por día', digits=(16, 2), compute='_compute_construction_rates',
        help='Unidades por jornada de la cuadrilla, leídas de las líneas de mano de obra.')
    equipment_productivity = fields.Float(
        string='Rend. equipos por día', digits=(16, 2), compute='_compute_construction_rates',
        help='Unidades por jornada de los equipos. Sin equipos con rendimiento propio, el de la '
             'mano de obra.')
    construction_hours = fields.Float(
        string='Horas por jornada', compute='_compute_construction_rates')
    labor_hours_unit = fields.Float(
        string='Horas-hombre por unidad', digits=(16, 2), compute='_compute_construction_rates')
    construction_origin = fields.Char(
        string='Origen del APU', compute='_compute_construction_origin',
        help='«Catálogo», el número de la cotización o el código de la obra.')

    @api.depends('construction_partida_ids', 'construction_partida_ids.recipe_id')
    def _compute_construction_partida_id(self):
        for template in self:
            template.construction_partida_id = \
                template.construction_partida_ids[:1] or template.construction_partida_id

    @api.depends('line_ids.crew_size', 'line_ids.productivity', 'line_ids.qty',
                 'line_ids.calc_method', 'line_ids.resource_type', 'line_ids.product_uom_id',
                 'company_id.construction_workday_hours')
    def _compute_construction_rates(self):
        hour = self.env.ref('uom.product_uom_hour', raise_if_not_found=False)
        for template in self:
            hours = template.company_id.construction_workday_hours or 8.0
            rate, machine_rate, _crews = template._construction_recipe_rates(hours)
            template.construction_hours = hours
            template.labor_productivity = rate
            template.equipment_productivity = machine_rate
            template.labor_hours_unit = sum(
                line.qty for line in template.line_ids if line.resource_type == 'labor'
                and line.calc_method not in PCT_METHODS and line.product_uom_id == hour)

    @api.depends('project_id.name')
    def _compute_construction_origin(self):
        for template in self:
            # sudo: solo el código de la obra, aunque la persona no la siga.
            project_sudo = template.project_id.sudo()
            template.construction_origin = (
                project_sudo._construction_own_code() or project_sudo.name) if project_sudo \
                else self.env._('Catálogo')

    # ------------------------------------------------------------------
    # Comparar y guardar
    # ------------------------------------------------------------------
    @api.model
    def _construction_next_code(self, company, like=''):
        """El siguiente código libre del catálogo, con la forma de ``like``
        («APU-007» → «APU-008»)."""
        stem = (like or '').rstrip('0123456789')
        digits = (like or '')[len(stem):]
        if not digits:
            stem, digits = 'APU-', '000'
        # También los archivados: su código sigue ocupado.
        codes = self.with_context(active_test=False).search(
            self._construction_catalog_domain(company) + [('code', '=like', stem + '%')]
        ).mapped('code')
        used = [int(code[len(stem):]) for code in codes if code[len(stem):].isdigit()]
        return '%s%0*d' % (stem, len(digits), max(used or [0]) + 1)

    @api.model
    def _construction_catalog_domain(self, company):
        """Los APU de la compañía: sin obra (y, en Ventas, sin cotización)."""
        return [('company_id', '=', company.id), ('project_id', '=', False)]

    def _construction_differences(self, base):
        """``[(dato, en base, aquí)]``: lo que este APU tiene distinto de
        ``base``. El precio no cuenta: los dos se comparan a precios de hoy."""
        self.ensure_one()
        _ = self.env._
        rows = []
        rates = [(one.labor_productivity, one.equipment_productivity) for one in (base, self)]
        names = [_('Rendimiento de mano de obra'), _('Rendimiento de equipos')]
        different = [bool(float_compare(rates[0][index], rates[1][index], precision_digits=2))
                     for index in (0, 1)]
        if all(different) and all(one == other for one, other in rates):
            rows.append((_('Rendimiento de mano de obra y equipos'),
                         '%.2f' % rates[0][0], '%.2f' % rates[1][0]))
        else:
            rows += [(names[index], '%.2f' % rates[0][index], '%.2f' % rates[1][index])
                     for index in (0, 1) if different[index]]

        def measures(template):
            """{(recurso, vez): (medida, valor, unidad, nombre)}."""
            crews = template._construction_recipe_rates(template.construction_hours or 8.0)[2]
            seen, result = defaultdict(int), {}
            for line in template.line_ids:
                item = line.activity_id or line.product_id
                seen[item] += 1
                if line in crews:
                    measure = ('crew', crews[line][0], _('de cuadrilla'))
                elif line.calc_method in PCT_METHODS:
                    measure = ('pct', line.calc_pct, _('% MO'))
                else:
                    measure = ('qty', line.qty, line.product_uom_id.name)
                result[item, seen[item]] = (*measure, item.name or line.note or '')
            return result
        ours, theirs = measures(self), measures(base)

        def text(entry):
            return '%.4f %s' % entry[1:3] if entry else _('No está')
        for key in [*theirs, *(key for key in ours if key not in theirs)]:
            one, other = theirs.get(key), ours.get(key)
            if not one or not other or one[0] != other[0] or \
                    float_compare(one[1], other[1], precision_digits=4):
                rows.append(((one or other)[3], text(one), text(other)))
        return rows

    # ------------------------------------------------------------------
    # Archivar, no eliminar
    # ------------------------------------------------------------------
    def _construction_used(self):
        """Los APU que usa una partida, una tarea u otro APU. Los puentes
        suman lo suyo."""
        # sudo: el uso cuenta aunque la persona no vea la obra.
        self_sudo = self.sudo()
        used = self_sudo.construction_partida_ids.recipe_id
        for model, field in self._construction_use_fields():
            used |= self_sudo.env[model].with_context(active_test=False).search(
                [(field, 'in', self.ids)]).mapped(field)
        return self.filtered(lambda template: template.id in used.ids)

    @api.model
    def _construction_use_fields(self):
        return [('project.task', 'construction_execution_template_id'),
                ('construction.execution.template', 'construction_base_id')]

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        used = self.filtered(
            lambda template: template.company_id._construction_apu_catalog())._construction_used()
        if used:
            raise UserError(self.env._(
                'Estos APU están en uso y no se eliminan; archívelos: %s.',
                ', '.join(used.mapped('display_name'))))


class ConstructionExecutionTemplateLine(models.Model):
    _inherit = 'construction.execution.template.line'

    apu_group = fields.Selection(
        [(key, label) for key, (_behaviors, label) in zip(GROUP_KEYS, APU_GROUPS)],
        string='Grupo del APU', compute='_compute_apu_group')
    resource_code = fields.Char(string='Código', compute='_compute_resource_code')
    price_today = fields.Float(
        string='Precio', digits='Product Price', compute='_compute_price_today',
        help='El precio propio de la línea o, si está vacío, el costo vigente.')

    @api.depends('resource_type')
    def _compute_apu_group(self):
        for line in self:
            line.apu_group = GROUP_OF.get(line.resource_type, 'sub')

    @api.depends('product_id.default_code', 'activity_id.code')
    def _compute_resource_code(self):
        for line in self:
            line.resource_code = line.activity_id.code or line.product_id.default_code

    @api.depends('price_unit', 'product_id.standard_price', 'line_currency_id', 'calc_method',
                 'product_id.construction_internal_rate')
    def _compute_price_today(self):
        for line in self:
            line.price_today = 0.0 if line.calc_method in PCT_METHODS else \
                line._construction_to_company(line.price_unit or line._construction_default_cost())
