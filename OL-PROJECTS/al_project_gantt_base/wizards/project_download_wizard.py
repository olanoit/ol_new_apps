# -*- coding: utf-8 -*-
"""«Descargar para Project» (paquete 30, CR-223)."""
from odoo import _, api, fields, models
from odoo.exceptions import UserError

#: Tareas que se nombran en el aviso.
NAMED = 5


class GanttProjectDownload(models.TransientModel):
    _name = 'al.gantt.project.download'
    _description = 'Descargar para Project'

    project_id = fields.Many2one('project.project', string='Proyecto', required=True, readonly=True)
    date = fields.Date(string='Situación al', default=fields.Date.context_today, readonly=True)
    use = fields.Selection([('client', 'Enviar al cliente')], string='Para', required=True,
                           default='client')
    file_format = fields.Selection(
        [('xml', 'Project (.xml)'), ('xlsx', 'Excel (.xlsx)')], string='Formato', required=True,
        default='xml')
    include_progress = fields.Boolean(string='Avance', default=True)
    include_baseline = fields.Boolean(string='Línea base', default=True)
    include_milestones = fields.Boolean(string='Hitos', default=True)
    has_baseline = fields.Boolean(compute='_compute_has_baseline')
    summary = fields.Char(string='Contenido', compute='_compute_summary')
    warning = fields.Text(string='Aviso', compute='_compute_summary')
    note = fields.Text(string='Nota', compute='_compute_note')

    @api.model
    def action_open(self, project_ids):
        """La ventana, desde «Exportar» del Gantt."""
        self.env['al.gantt.data']._check_gantt_access()
        projects = self.env['project.project'].browse(project_ids).exists()
        if len(projects) != 1:
            raise UserError(_("Elija un solo proyecto para descargarlo."))
        projects.check_access('read')
        wizard = self.create(self._opening_values(projects))
        return {
            'type': 'ir.actions.act_window', 'name': _("Descargar para Project"),
            'res_model': self._name, 'res_id': wizard.id, 'views': [[False, 'form']],
            'target': 'new', 'context': {'dialog_size': 'medium'}}

    @api.model
    def _opening_values(self, project):
        return {'project_id': project.id}

    def _options(self):
        self.ensure_one()
        return {'use': self.use, 'format': self.file_format, 'progress': self.include_progress,
                'baseline': self.include_baseline and self.has_baseline,
                'milestones': self.include_milestones}

    @api.depends('project_id')
    def _compute_has_baseline(self):
        for wizard in self:
            wizard.has_baseline = wizard._has_baseline()

    def _has_baseline(self):
        # sudo: solo si hay una; las líneas base no tienen acceso directo.
        return bool(self.env['al.gantt.baseline'].sudo().search_count(
            [('project_id', '=', self.project_id.id)], limit=1))

    @api.depends('project_id', 'use', 'file_format', 'include_milestones')
    def _compute_summary(self):
        Data = self.env['al.gantt.data']
        for wizard in self:
            data = Data._project_file_data(
                wizard.project_id, dict(wizard._options(), preview=True))
            top, tasks = data['rows'][0], len(data['rows']) - 1
            parts = [
                _("1 tarea") if tasks == 1 else _("%s tareas", tasks),
                _("1 predecesora") if data['links'] == 1 else _("%s predecesoras", data['links']),
                _("del %(start)s al %(end)s", start=top['start'].strftime('%d/%m/%Y'),
                  end=top['end'].strftime('%d/%m/%Y'))]
            wizard.summary = '%s. %s' % (' · '.join(parts), wizard._content_text())
            wizard.warning = '\n'.join(wizard._warnings(data)) or False

    def _content_text(self):
        """Qué lleva el archivo."""
        self.ensure_one()
        return _("El archivo lleva el calendario del proyecto.") if self.file_format == 'xml' \
            else _("Lleva las columnas de Project.")

    def _warnings(self, data):
        self.ensure_one()
        lines, early = [], data['early']
        if early:
            names = ', '.join('«%s»' % row['name'] for row in early[:NAMED])
            if len(early) > NAMED:
                names = _("%(names)s y %(count)s más", names=names, count=len(early) - NAMED)
            lines.append(_(
                "1 tarea empieza antes de lo que piden sus predecesoras: Project la correría al "
                "recalcular. Es %s.", names) if len(early) == 1 else _(
                "%(count)s tareas empiezan antes de lo que piden sus predecesoras: Project las "
                "correría al recalcular. Son %(names)s.", count=len(early), names=names))
        if data['undated']:
            lines.append(_("1 tarea sin fechas no va en el archivo.") if data['undated'] == 1
                         else _("%s tareas sin fechas no van en el archivo.", data['undated']))
        return lines

    @api.depends('use', 'file_format')
    def _compute_note(self):
        for wizard in self:
            wizard.note = wizard._note_text()

    def _note_text(self):
        self.ensure_one()
        return _("Sin costos, horas ni nombres de responsables. Este archivo no se carga de regreso.")

    def action_download(self):
        self.ensure_one()
        name, content, mimetype = self.env['al.gantt.data']._project_file(
            self.project_id, self._options())
        # El adjunto es de esta ventana: solo lo lee quien lo pidió y se borra con
        # ella.
        attachment = self.env['ir.attachment'].create({
            'name': name, 'raw': content, 'mimetype': mimetype, 'res_model': self._name,
            'res_id': self.id})
        # El navegador baja el archivo, cierra la ventana y avisa; si falla, la
        # ventana sigue abierta (``project_download.js``).
        return {'type': 'ir.actions.client', 'tag': 'al_gantt_project_download',
                'params': {'url': '/web/content/%s?download=true' % attachment.id, 'name': name}}
