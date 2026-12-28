# -*- coding: utf-8 -*-
"""«Cargar cronograma de Project» (paquete 20, CR-160): lee el Excel, muestra lo
que trae, compara sus fechas con el calendario de la obra y crea las tareas."""
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .site_calendar_wizard import PLANNER_GROUP


class ConstructionProjectScheduleWizard(models.TransientModel):
    _name = 'construction.project.schedule.wizard'
    _description = 'Cargar cronograma de Project'

    project_id = fields.Many2one('project.project', string='Obra', readonly=True)
    file = fields.Binary(string='Archivo de Project')
    filename = fields.Char()
    data = fields.Json(compute='_compute_data', store=True)
    can_load = fields.Boolean(compute='_compute_data', store=True)
    report_html = fields.Html(compute='_compute_report_html', sanitize=False)
    previous_note = fields.Text(compute='_compute_previous')
    blocked_note = fields.Text(compute='_compute_previous')
    # Paquete 30, CR-224: la plantilla con el catálogo y lo que Odoo no guarda.
    template_note = fields.Char(compute='_compute_template_note')
    lost_note = fields.Text(compute='_compute_lost_note')
    replace = fields.Boolean(string='Reemplazar el cronograma cargado')
    # Paquete 23, CR-180: la línea base ante una segunda carga.
    baseline_note = fields.Char(compute='_compute_previous')
    baseline_choice = fields.Selection([
        ('keep', 'Conservarla'), ('replace', 'Reemplazarla por este cronograma'),
    ], string='Línea base', default='keep', required=True)

    def _construction_target(self):
        """De quién es el calendario: la obra (o, con Ventas, la cotización)."""
        self.ensure_one()
        return self.project_id

    def _construction_target_company(self):
        return self._construction_target().company_id or self.env.company

    def _construction_offers_template(self):
        """Gancho: ¿se ofrece armar la obra en Project con el catálogo?"""
        return False

    @api.depends('project_id')
    def _compute_template_note(self):
        for wizard in self:
            count = 0
            if wizard._construction_offers_template():
                Partida = self.env['construction.partida']
                if Partida._construction_catalog_active():
                    count = Partida.search_count(Partida._construction_catalog_domain(
                        wizard._construction_target_company()))
            wizard.template_note = self.env._(
                'con el catálogo de partidas: %(count)s partidas al %(day)s.', count=count,
                day=fields.Date.context_today(wizard).strftime('%d/%m/%Y')) if count else False

    @api.depends('data')
    def _compute_lost_note(self):
        Reader = self.env['construction.schedule.file']
        for wizard in self:
            data = wizard.data or {}
            wizard.lost_note = '\n'.join(filter(None, [
                Reader._lost_text(data) if not data.get('errors') else '',
                *(data.get('notes') or [])]))

    def action_download_template(self):
        """«Descargue la plantilla»: no pide un archivo."""
        self.ensure_one()
        if not self._construction_offers_template():
            raise UserError(self.env._('La plantilla se descarga desde una cotización.'))
        target = self._construction_target()
        Reader = self.env['construction.schedule.file']
        return Reader._template_action(Reader._template(
            self._construction_template_name(), self._construction_target_company(), target,
            self._construction_template_start()), self)

    def _construction_template_name(self):
        return self._construction_target().display_name

    def _construction_template_start(self):
        """Gancho: desde cuándo corre el calendario de la plantilla."""
        return False

    @api.depends('file')
    def _compute_data(self):
        Reader = self.env['construction.schedule.file']
        for wizard in self:
            wizard.data, wizard.can_load = False, False
            # Con bin_size el campo trae el tamaño, no el archivo.
            content = wizard.with_context(bin_size=False).file
            if not content:
                continue
            try:
                data = Reader._read_book(content)
                data['notes'] = Reader._resolve_partidas(
                    data, wizard._construction_target_company())
                wizard.data = data
            except UserError as error:
                wizard.data = {'rows': [], 'root': False, 'skipped_rows': 0, 'skipped_links': 0,
                               'errors': [{'row': 0, 'message': str(error)}]}
            wizard.can_load = not wizard.data['errors']

    @api.depends('data', 'filename', 'project_id.construction_work_week',
                 'project_id.construction_holiday_mode', 'project_id.construction_day_off_ids',
                 'project_id.construction_contract_days')
    def _compute_report_html(self):
        for wizard in self:
            wizard.report_html = wizard._render_report() if wizard.data else False

    def _render_report(self):
        self.ensure_one()
        Reader = self.env['construction.schedule.file']
        data = self.data
        values = {'data': data, 'errors': data['errors'], 'filename': self.filename,
                  'where': self._construction_where(),
                  'day': lambda text: date.fromisoformat(text).strftime('%d/%m/%Y')}
        target = self._construction_target()
        if not data['errors']:
            summary = Reader._summary(data)
            start, end = (date.fromisoformat(summary[key]) for key in ('start', 'end'))
            values.update(
                summary=summary, check=Reader._check(data, target._construction_work_days()),
                calendar=target._construction_calendar_summary(start, end),
                calendar_notes=Reader._calendar_notes(data, target, start, end),
                excess=target._construction_contract_excess(end))
        # sudo: la plantilla del resumen; los datos ya se leyeron con sus permisos.
        return self.env['ir.qweb'].sudo()._render(
            'al_construction_planner.project_schedule_report', values)

    def _construction_where(self):
        """Nota de «Dónde quedan»."""
        return self.env._('Sin costo ni líneas de plan.')

    @api.depends('project_id', 'data')
    def _compute_previous(self):
        for wizard in self:
            wizard.previous_note = wizard.blocked_note = wizard.baseline_note = False
            load = wizard.project_id._construction_schedule_load() if wizard.project_id else False
            reference = wizard.project_id and wizard.project_id._construction_reference('tasks')
            if reference:
                wizard.baseline_note = self.env._(
                    'La obra ya tiene la línea base «%s».', reference.name)
            if not load:
                continue
            note = self.env._(
                'La obra ya tiene un cronograma de Project cargado el %s. Cargarlo de nuevo '
                'reemplaza sus tareas y dependencias.', load._loaded_day())
            changed = len(load._changed_tasks())
            if changed:
                note += ' ' + self.env._(
                    '%s tareas cambiaron de fecha en Odoo desde esa carga; esos cambios se '
                    'pierden.', changed)
            wizard.previous_note = note
            try:
                load._check_replaceable()
            except UserError as error:
                wizard.blocked_note = str(error)

    # ------------------------------------------------------------------
    # Botones
    # ------------------------------------------------------------------
    def _construction_load_groups(self):
        return PLANNER_GROUP

    def _construction_check_planner(self):
        if not self.env.user.has_groups(self._construction_load_groups()):
            raise AccessError(self.env._('El cronograma de Project lo carga el planificador.'))

    @api.model
    def _construction_open(self, vals):
        wizard = self.create(vals)
        return wizard._reopen()

    def _reopen(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Cargar cronograma de Project'),
            'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
            'views': [(False, 'form')], 'target': 'new',
        }

    def action_change_file(self):
        self.write({'file': False, 'filename': False, 'replace': False,
                    'baseline_choice': 'keep'})
        return self._reopen()

    def action_calendar(self):
        self.ensure_one()
        target = self._construction_target()
        return self.env['construction.site.calendar.wizard']._construction_open(
            self._construction_calendar_target_vals(), target,
            construction_schedule_wizard_id=self.id)

    def _construction_calendar_target_vals(self):
        self.ensure_one()
        return {'project_id': self.project_id.id}

    def action_load(self):
        self.ensure_one()
        self._construction_check_planner()
        if not self.can_load:
            raise UserError(self.env._('Elija un archivo de Project sin errores.'))
        if self.previous_note and not self.replace:
            raise UserError(self.env._('Confirme que reemplaza el cronograma cargado.'))
        propose = self.baseline_note and self.baseline_choice == 'replace'
        if propose:
            # Antes de cargar: si no se puede proponer, se conserva o se corrige.
            self.env['construction.baseline.change']._construction_check_propose(
                self.project_id, 'tasks')
        load = self.env['construction.schedule.load']._load(
            self.project_id, self.data, self.filename,
            self.with_context(bin_size=False).file)
        change = load._construction_propose_baseline() if propose else False
        return {'type': 'ir.actions.act_window_close', 'infos': {
            'construction_loaded': True, 'baseline_change': change.name if change else '',
            'tasks': len(load.task_ids),
            'links': sum(len(row['links']) for row in self.data['rows'])}}


class ConstructionSiteCalendarWizard(models.TransientModel):
    _inherit = 'construction.site.calendar.wizard'

    def _construction_after_save(self, changes):
        """Abierto desde la carga del cronograma: vuelve a ella, con el archivo
        ya leído."""
        wizard = self.env['construction.project.schedule.wizard'].browse(
            self.env.context.get('construction_schedule_wizard_id')).exists()
        return wizard._reopen() if wizard else super()._construction_after_save(changes)

    def action_back(self):
        return self._construction_after_save([])
