# -*- coding: utf-8 -*-
"""Portal de obra: tareo de obra, consumo del mes y conteo físico (paquete 9,
CR-86 y CR-76, con el CR-83 punto 7).

Los gobierna la función «Cierre del devengado» del perfil de la obra, sumada
a las funciones del portal. Como el resto del portal: la persona es un
usuario de portal sin permisos internos; cada servicio comprueba que está en
el portal de la obra con el papel que corresponde y llama a los métodos de
los documentos, que vuelven a comprobar el papel y escriben con sudo. Cada
envío lleva su identificador y Odoo no lo repite si el celular lo reenvía."""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

ACCRUAL_FEATURES = {'accrual': 'feature_accrual'}


class ConstructionPortalService(models.AbstractModel):
    _inherit = 'construction.portal.service'

    @api.model
    def _portal_feature_fields(self):
        return dict(super()._portal_feature_fields(), **ACCRUAL_FEATURES)

    @api.model
    def _portal_features(self, project):
        """Sin perfil, el portal enciende todas las funciones; el cierre del
        devengado nace apagado: solo cuenta con el perfil de la obra (o el de
        su compañía) que lo tenga encendido."""
        features = super()._portal_features(project)
        if 'accrual' in features:
            company = project.company_id or project.construction_sale_order_id.company_id \
                or self.env.company
            profile = project.construction_profile_id or company.construction_profile_id
            if not (profile and profile.feature_accrual):
                features = set(features) - {'accrual'}
        return features

    @api.model
    def _portal_feature_messages(self):
        return dict(super()._portal_feature_messages(), accrual=self.env._(
            'La obra no usa el cierre del devengado.'))

    # ------------------------------------------------------------------
    # Sincronización
    # ------------------------------------------------------------------
    @api.model
    def sync(self, project_id):
        data = super().sync(project_id)
        if 'accrual' not in set(data.get('features') or []):
            return data
        project, members = self._project(project_id)
        roles = self._roles(members)
        accrual = {}
        if roles & {'foreman', 'resident'}:
            accrual['timesheet'] = self._accrual_timesheet_data(project)
        if 'resident' in roles:
            accrual['consumption'] = self._accrual_consumption_data(project)
        data['accrual'] = accrual
        counters = data.setdefault('counters', {})
        timesheet = accrual.get('timesheet') or {}
        counters['accrual_timesheets'] = 1 if (
            ('resident' in roles and timesheet.get('state') == 'sent')
            or ('foreman' in roles and timesheet.get('state') == 'draft'
                and 'resident' not in roles)) else 0
        consumption = accrual.get('consumption') or {}
        counters['accrual_consumption'] = 1 if consumption.get('state') == 'draft' else 0
        counters['accrual_count'] = 1 if consumption.get('count_requested') and \
            consumption.get('state') == 'draft' else 0
        return data

    def _accrual_timesheet_data(self, project):
        """El tareo del periodo de planilla en curso, para trabajar sin señal."""
        today = fields.Date.context_today(self)
        # sudo: el tareo lo arma el sistema; la persona ya está en el portal.
        timesheet = self.env['construction.site.timesheet'].sudo()._accrual_get_or_create(
            project, today)
        people = {}
        for line in timesheet.line_ids.sorted(lambda l: (l.employee_id.name or '', l.date)):
            person = people.setdefault(line.employee_id.id, {
                'id': line.employee_id.id, 'name': line.employee_id.name, 'days': [],
                'hours': 0.0, 'he25': 0.0, 'he35': 0.0, 'absences': 0, 'partidas': []})
            person['days'].append({
                'id': line.id, 'date': fields.Date.to_string(line.date), 'hours': line.hours,
                'he25': line.he25, 'he35': line.he35, 'absence': line.absence,
                'reason': line.reason or '', 'alert': line.alert or ''})
            person['hours'] += line.hours
            person['he25'] += line.he25
            person['he35'] += line.he35
            person['absences'] += 1 if line.absence else 0
        for part in timesheet.partida_ids:
            if part.employee_id.id in people:
                people[part.employee_id.id]['partidas'].append(
                    [part.task_id.display_name or part.plan_line_id.display_name, part.hours])
        return {
            'id': timesheet.id, 'state': timesheet.state,
            'state_label': dict(timesheet._fields['state'].selection)[timesheet.state],
            'date_from': fields.Date.to_string(timesheet.date_from),
            'date_to': fields.Date.to_string(timesheet.date_to),
            'deadline': fields.Date.to_string(timesheet.date_deadline)
            if timesheet.date_deadline else False,
            'return_reason': timesheet.return_reason or '',
            'people': list(people.values()),
        }

    def _accrual_consumption_data(self, project):
        """El reporte de consumo del periodo en curso (si el cierre lo armó)."""
        period = self.env['construction.accrual.period'].sudo().search([
            ('company_id', '=', (project.company_id or self.env.company).id),
            ('state', '!=', 'closed')], order='month', limit=1)
        report = self.env['construction.accrual.consumption'].sudo().search([
            ('period_id', '=', period.id), ('project_id', '=', project.id)], limit=1) \
            if period else self.env['construction.accrual.consumption']
        if not report:
            return {}
        show_amounts = bool(project.company_id.construction_portal_show_amounts) \
            if 'construction_portal_show_amounts' in project.company_id._fields else False
        plan_lines = project.sudo()._construction_current_plan().line_ids.filtered(
            lambda l: l.resource_type == 'material')
        return {
            'id': report.id, 'state': report.state, 'period': period.name,
            'cutoff': fields.Date.to_string(report.cutoff_date), 'tolerance': report.tolerance,
            'count_requested': report.count_requested,
            'return_reason': report.return_reason or '',
            'amount': report.amount_reported if show_amounts else False,
            'lines': [{
                'id': line.id, 'task': line.task_id.display_name or '',
                'task_id': line.task_id.id, 'product': line.product_id.display_name,
                'uom': line.uom_id.name or '', 'planned': line.qty_planned,
                'progress': line.progress, 'previous': line.qty_previous,
                'calculated': line.qty_calculated, 'reported': line.qty_reported,
                'stock': line.qty_stock, 'reason': line.reason or '',
                'unplanned': line.unplanned, 'treatment': line.treatment or '',
                'replaced_id': line.replaced_plan_line_id.id or False,
                'counted': line.qty_counted, 'by_count': line.qty_by_count,
            } for line in report.line_ids],
            'partidas': [[task.id, task.display_name] for task in plan_lines.task_id],
            'materials': [[line.id, '%s · %s' % (line.product_id.display_name,
                                                 line.task_id.display_name)]
                          for line in plan_lines],
        }

    # ------------------------------------------------------------------
    # Envíos
    # ------------------------------------------------------------------
    def _accrual_project(self, values):
        project, members = self._project(values.get('project_id'))
        self._portal_require(project, 'accrual')
        return project, members

    def accrual_timesheet(self, values):
        """Tareo de obra: «correct» (maestro o residente, con motivo),
        «send» (maestro), «approve» y «return» (residente, con motivo)."""
        project, _members = self._accrual_project(values)
        uuid = values.get('uuid')
        if self._submission('accrual_timesheet', uuid):
            return {'ok': True, 'repeated': True}
        timesheet = self.env['construction.site.timesheet'].browse(int(values.get('timesheet_id')))
        if timesheet.sudo().project_id != project:
            raise AccessError(self.env._('El tareo no es de esta obra.'))
        action = values.get('action')
        if action == 'correct':
            changes = values.get('changes') or []
            Line = self.env['construction.site.timesheet.line']
            for change in changes:
                line = Line.browse(int(change.get('id')))
                if line.sudo().timesheet_id != timesheet.sudo():
                    raise AccessError(self.env._('El día no es de este tareo.'))
                line._accrual_correct(change, values.get('reason'))
        elif action == 'send':
            timesheet.action_send()
        elif action == 'approve':
            timesheet.action_resident_approve()
        elif action == 'return':
            timesheet.action_resident_return(values.get('reason'))
        else:
            raise UserError(self.env._('Acción desconocida.'))
        self._portal_register('accrual_timesheet', uuid, timesheet.sudo())
        return {'ok': True}

    def accrual_consumption(self, values):
        """Consumo del mes: guarda lo reportado y, con «send», da la
        conformidad y envía."""
        project, members = self._accrual_project(values)
        if 'resident' not in self._roles(members):
            raise AccessError(self.env._('El consumo lo reporta el residente.'))
        uuid = values.get('uuid')
        if self._submission('accrual_consumption', uuid):
            return {'ok': True, 'repeated': True}
        report = self.env['construction.accrual.consumption'].browse(int(values.get('report_id')))
        if report.sudo().project_id != project:
            raise AccessError(self.env._('El reporte no es de esta obra.'))
        Line = self.env['construction.accrual.consumption.line']
        for row in values.get('lines') or []:
            line = Line.browse(int(row.get('id')))
            if line.sudo().consumption_id != report.sudo():
                raise AccessError(self.env._('La línea no es de este reporte.'))
            clean = {}
            for key in ('qty_reported', 'qty_counted'):
                if key in row and row[key] not in (None, ''):
                    clean[key] = float(row[key])
            for key in ('reason', 'treatment'):
                if key in row:
                    clean[key] = row[key] or False
            for key in ('task_id', 'replaced_plan_line_id'):
                if row.get(key):
                    clean[key] = int(row[key])
            line._accrual_report(clean)
        if values.get('send'):
            report.action_send()
        self._portal_register('accrual_consumption', uuid, report.sudo())
        return {'ok': True}
