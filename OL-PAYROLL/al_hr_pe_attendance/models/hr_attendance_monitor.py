# -*- coding: utf-8 -*-
"""Monitor diario de asistencia: turno planificado vs. marcación real.

Port del ``hr_attendance_monitor.py`` v18 (vista SQL) recompuesto
sobre los modelos nativos v19:

* Turnos planificados: ``planning.slot`` publicados (antes el clon
  ``hr.assistance.planning.line``).
* Días de descanso del régimen atípico: derivados de
  ``l10n_pe.hr.shift.cycle.assignment`` (antes líneas con
  ``is_day_rest``; los descansos no generan slot).
* Marcaciones: ``hr.attendance`` agregadas por día local del empleado
  (el campo nativo ``hr.attendance.date`` ya se calcula en la zona
  horaria del empleado). Con 4 marcaciones (salida/retorno de
  refrigerio) la suma de ``worked_hours`` descuenta sola el
  refrigerio, por lo que desaparecen las columnas ``ref_*`` del v18.
* Ausencias: ``hr.leave`` validadas; vacaciones se distinguen con la
  bandera configurable ``l10n_pe_is_vacation`` del tipo de ausencia
  (el v18 hardcodeaba el código '23' de la T21).
* Feriados: ``resource.calendar.leaves`` globales (sin recurso) de un
  feriado PE, sin calendario o del calendario del trabajador (así los
  crea ``al_hr_pe_public_holidays``), filtrados por compañía.

Corrección TZ (plan §5): el v18 restaba el literal ``'5 hr'`` (Lima
UTC−5 cableado). Aquí toda conversión usa
``AT TIME ZONE 'UTC' AT TIME ZONE <tz del recurso>``, con el ``tz``
del ``resource.resource`` del empleado, así que la vista es correcta
para cualquier zona horaria y ante cambios normativos de hora.

Registro de control de asistencia: D.S. 004-2006-TR obliga al
empleador a registrar ingreso y salida del personal; este monitor es
la vista de fiscalización en tiempo real de ese registro.

Horario fijo: los trabajadores sin turnos publicados ni ciclo atípico
toman los días de su horario (``resource.calendar.attendance``) de los
últimos 92 días hasta hoy; los días sin horario son de descanso. El
turno nocturno partido por Odoo en 22-24 y 0-6 se lee como un turno
que entra a las 22:00 y sale a las 06:00 del día siguiente.
TODO(fase6-revisar): se eliminaron las columnas ``ref_*`` del régimen
de 4 marcaciones: con varias ``hr.attendance`` por día la suma de
``worked_hours`` ya descuenta el refrigerio; confirmar con el usuario
que no necesita ver el horario de refrigerio planificado por columna.
"""
from odoo import api, fields, models, tools
from odoo.addons.al_hr_pe.models.display_name import pe_join, pe_date
from odoo.tools import SQL


class HrWorkEntryType(models.Model):
    """Bandera configurable para clasificar vacaciones en el monitor.

    Odoo 20: el tipo de ausencia (hr.leave.type) es el tipo de entrada de
    trabajo."""
    _inherit = 'hr.work.entry.type'

    l10n_pe_is_vacation = fields.Boolean(
        string='Es vacaciones (Perú)',
        help='El monitor de asistencia clasifica las ausencias de este '
             'tipo como «Vacaciones» (D. Leg. 713); las demás ausencias '
             'validadas se muestran como «Justificada». Sustituye al '
             'código 23 de la Tabla 21 hardcodeado en v18.')


class L10nPeHrAttendanceMonitor(models.Model):
    """Vista SQL (``_auto = False``): una fila por empleado y día.

    Estados: ``ok``/``no_ok``/``descanso``/``feriado``/``vacaciones``/
    ``justificada``/``descansotrab``/``feriadotrab`` — mismas claves
    que en v18 para que el tareaje (Fase 6, otro módulo/archivo) pueda
    consumirlas sin traducción.
    """
    _name = 'l10n_pe.hr.attendance.monitor'
    _description = 'Monitor de asistencia (Perú)'
    _order = 'fecha desc, employee_id, hora_ing'
    _auto = False

    employee_id = fields.Many2one('hr.employee', string='Empleado')
    # Usuario del trabajador: lo usa la regla que limita al usuario de
    # Planning a sus propias filas (sin recorrer hr.employee, que no
    # puede leer).
    user_id = fields.Many2one('res.users', string='Usuario')
    company_id = fields.Many2one('res.company', string='Compañía')
    work_location_id = fields.Many2one(
        'hr.work.location', string='Establecimiento')
    # Documento de identidad: dato privado del trabajador (en hr.version
    # es de RR. HH.); el usuario de Planning no lo ve.
    identification_type_id = fields.Many2one(
        'l10n_pe.hr.document.type', string='Tipo doc.',
        groups='hr.group_hr_user')
    identification_id = fields.Char(
        string='N° documento', groups='hr.group_hr_user')
    fecha = fields.Date(string='Fecha')
    dia_semana = fields.Selection(
        selection=[
            ('1', 'Lunes'), ('2', 'Martes'), ('3', 'Miércoles'),
            ('4', 'Jueves'), ('5', 'Viernes'), ('6', 'Sábado'),
            ('7', 'Domingo'),
        ],
        string='Día')
    slot_id = fields.Many2one('planning.slot', string='Turno planificado')
    role_id = fields.Many2one('planning.role', string='Tipo de turno')
    cycle_assignment_id = fields.Many2one(
        'l10n_pe.hr.shift.cycle.assignment', string='Ciclo atípico')
    is_day_rest = fields.Boolean(string='Día de descanso')

    hora_ing = fields.Float(string='Ingreso plan.')
    hora_sal = fields.Float(string='Salida plan.')
    duration_asis = fields.Float(string='Duración plan.')
    mar_hora_ing = fields.Float(string='Marc. ingreso')
    mar_hora_sal = fields.Float(string='Marc. salida')
    mar_duration_asis = fields.Float(
        string='Horas marcadas',
        help='Suma de las horas trabajadas del día: con 4 marcaciones '
             'el refrigerio queda descontado automáticamente.')
    marc_count = fields.Integer(string='N° marcaciones')

    state = fields.Selection(
        selection=[
            ('ok', 'Asistió'),
            ('no_ok', 'Falta'),
            ('descanso', 'Día de descanso'),
            ('feriado', 'Día feriado'),
            ('vacaciones', 'Vacaciones'),
            ('justificada', 'Justificada'),
            ('descansotrab', 'Descanso trabajado'),
            ('feriadotrab', 'Feriado trabajado'),
        ],
        string='Estado')
    leave_id = fields.Many2one('hr.leave', string='Registro de ausencia')
    work_entry_type_id = fields.Many2one(
        'hr.work.entry.type', string='Tipo de entrada')

    def _get_monitor_sql(self):
        """SELECT que materializa la vista.

        Tres ramas UNION: (1) una fila por ``planning.slot`` publicado;
        (2) los días de descanso de cada asignación de ciclo atípico
        (que no tienen slot); (3) los días del horario fijo de quien no
        tiene turno ni ciclo ese día. Marcaciones, ausencias y feriados se
        cuelgan con LATERAL para no duplicar filas. «Asistió» se marca
        desde el check-in (monitoreo en tiempo real: no espera la
        marcación de salida como hacía el v18).
        """
        return """
WITH att AS (
    SELECT ha.employee_id,
           ha.date AS fecha,
           MIN(ha.check_in) AS check_in_utc,
           MAX(ha.check_out) AS check_out_utc,
           COALESCE(SUM(ha.worked_hours), 0) AS worked_hours,
           COUNT(*) AS marc_count
      FROM hr_attendance ha
      LEFT JOIN hr_time_rule tr ON tr.id = ha.time_rule_id
     -- Solo trabajo real (como hr.attendance._l10n_pe_real_work_domain):
     -- fuera la asistencia técnica del cron de ausencias, las salidas de
     -- déficit de las reglas de tiempo y las rechazadas. Las pendientes
     -- de aprobación sí se ven: el monitor es en tiempo real.
     WHERE ha.in_mode IS DISTINCT FROM 'technical'
       AND ha.state <> 'refused'
       AND tr.threshold_operator IS DISTINCT FROM 'less_than'
     GROUP BY ha.employee_id, ha.date
),
base AS (
    -- Rama 1: turnos planificados publicados (Odoo 20: un turno puede
    -- tener varios recursos; una fila por empleado del turno)
    SELECT hes.id AS employee_id,
           s.company_id,
           z.tz,
           (s.start_datetime AT TIME ZONE 'UTC' AT TIME ZONE z.tz)::date
               AS fecha,
           s.id AS slot_id,
           s.role_id,
           s.l10n_pe_cycle_assignment_id AS cycle_assignment_id,
           EXTRACT(EPOCH FROM (s.start_datetime AT TIME ZONE 'UTC'
                               AT TIME ZONE z.tz)::time) / 3600.0
               AS hora_ing,
           EXTRACT(EPOCH FROM (s.end_datetime AT TIME ZONE 'UTC'
                               AT TIME ZONE z.tz)::time) / 3600.0
               AS hora_sal,
           EXTRACT(EPOCH FROM (s.end_datetime - s.start_datetime))
               / 3600.0 AS duration_asis,
           FALSE AS is_day_rest
      FROM planning_slot s
      JOIN planning_slot_resource_resource_rel srel
        ON srel.planning_slot_id = s.id
      JOIN resource_resource rr ON rr.id = srel.resource_resource_id
      JOIN hr_employee hes ON hes.resource_id = rr.id
     CROSS JOIN LATERAL (
           SELECT COALESCE(NULLIF(rr.tz, ''), 'UTC') AS tz) z
     WHERE s.state = '2_published'

    UNION ALL

    -- Rama 2: descansos del ciclo atípico (sin slot planificado)
    SELECT a.employee_id,
           a.company_id,
           z.tz,
           d.fecha::date AS fecha,
           NULL::integer AS slot_id,
           NULL::integer AS role_id,
           a.id AS cycle_assignment_id,
           NULL::numeric AS hora_ing,
           NULL::numeric AS hora_sal,
           NULL::numeric AS duration_asis,
           TRUE AS is_day_rest
      FROM l10n_pe_hr_shift_cycle_assignment a
      JOIN l10n_pe_hr_shift_cycle c ON c.id = a.cycle_id
      JOIN hr_employee hea ON hea.id = a.employee_id
      LEFT JOIN resource_resource rra ON rra.id = hea.resource_id
     CROSS JOIN LATERAL (
           SELECT COALESCE(NULLIF(rra.tz, ''), 'UTC') AS tz) z
     CROSS JOIN LATERAL generate_series(
           a.date_start::timestamp, a.date_end::timestamp,
           interval '1 day') AS d(fecha)
     WHERE MOD((d.fecha::date - a.date_start),
               (c.days_work + c.days_rest)) >= c.days_work
       AND NOT EXISTS (
           SELECT 1
             FROM planning_slot s2
             JOIN planning_slot_resource_resource_rel srel2
               ON srel2.planning_slot_id = s2.id
             JOIN resource_resource rr2 ON rr2.id = srel2.resource_resource_id
             JOIN hr_employee hes2 ON hes2.resource_id = rr2.id
            WHERE hes2.id = a.employee_id
              AND s2.state = '2_published'
              AND (s2.start_datetime AT TIME ZONE 'UTC' AT TIME ZONE
                   COALESCE(NULLIF(rr2.tz, ''), 'UTC'))::date
                  = d.fecha::date)

    UNION ALL

    -- Rama 3: horario fijo (sin turno publicado ni ciclo atípico ese día)
    SELECT hef.id AS employee_id,
           hef.company_id,
           z.tz,
           d.fecha::date AS fecha,
           NULL::integer AS slot_id,
           NULL::integer AS role_id,
           NULL::integer AS cycle_assignment_id,
           h.hora_ing,
           h.hora_sal,
           h.duration_asis,
           h.duration_asis IS NULL AS is_day_rest
      FROM hr_employee hef
      JOIN hr_version vf ON vf.id = hef.current_version_id
      JOIN resource_calendar cal ON cal.id = vf.resource_calendar_id
      LEFT JOIN resource_resource rrf ON rrf.id = hef.resource_id
     CROSS JOIN LATERAL (
           SELECT COALESCE(NULLIF(rrf.tz, ''), 'UTC') AS tz) z
     CROSS JOIN LATERAL generate_series(
           GREATEST(COALESCE(vf.contract_date_start, CURRENT_DATE - 92),
                    CURRENT_DATE - 92)::timestamp,
           LEAST(COALESCE(vf.contract_date_end, CURRENT_DATE),
                 CURRENT_DATE)::timestamp,
           interval '1 day') AS d(fecha)
      LEFT JOIN LATERAL (
           SELECT CASE WHEN MAX(rca.hour_from) FILTER (
                              WHERE rca.hour_to >= 24 AND rca.hour_from > 0)
                            IS NOT NULL
                       THEN MAX(rca.hour_from) FILTER (
                              WHERE rca.hour_to >= 24 AND rca.hour_from > 0)
                       ELSE MIN(rca.hour_from) END AS hora_ing,
                  CASE WHEN MAX(rca.hour_from) FILTER (
                              WHERE rca.hour_to >= 24 AND rca.hour_from > 0)
                            IS NOT NULL
                       THEN COALESCE(MAX(rca.hour_to) FILTER (
                              WHERE rca.hour_from = 0), 0)
                       ELSE MAX(rca.hour_to) END AS hora_sal,
                  SUM(rca.hour_to - rca.hour_from) AS duration_asis
             FROM resource_calendar_attendance rca
            WHERE rca.calendar_id = cal.id
              AND COALESCE(rca.day_period, '') != 'lunch'
              -- Odoo 20: horario fijo = líneas semanales sin fecha; horario
              -- variable = líneas con fecha, sueltas o con recurrencia.
              AND (
                   (rca.date IS NULL
                    AND rca.dayofweek = (EXTRACT(ISODOW FROM d.fecha)::int - 1)::text)
                OR (rca.date IS NOT NULL AND NOT COALESCE(rca.recurrency, FALSE)
                    AND rca.date = d.fecha::date)
                OR (rca.date IS NOT NULL AND rca.recurrency
                    AND d.fecha::date >= rca.date
                    AND (rca.recurrency_end_type = 'forever'
                         OR rca.recurrency_until IS NULL
                         OR d.fecha::date <= rca.recurrency_until)
                    AND CASE WHEN rca.recurrency_type = 'days'
                             THEN MOD(d.fecha::date - rca.date, GREATEST(rca.recurrency_interval, 1)) = 0
                             ELSE MOD(d.fecha::date - rca.date, 7) = 0
                                  AND MOD((d.fecha::date - rca.date) / 7,
                                          GREATEST(rca.recurrency_interval, 1)) = 0
                        END
                    AND NOT COALESCE(rca.recurrency_excluded_occurences::jsonb, '[]'::jsonb)
                            ? to_char(d.fecha, 'YYYY-MM-DD')))
           HAVING COUNT(*) > 0) h ON TRUE
     WHERE hef.active
       AND NOT EXISTS (
           SELECT 1
             FROM planning_slot s3
             JOIN planning_slot_resource_resource_rel srel3
               ON srel3.planning_slot_id = s3.id
             JOIN resource_resource rr3 ON rr3.id = srel3.resource_resource_id
            WHERE rr3.id = hef.resource_id
              AND s3.state = '2_published'
              AND (s3.start_datetime AT TIME ZONE 'UTC' AT TIME ZONE
                   COALESCE(NULLIF(rr3.tz, ''), 'UTC'))::date
                  = d.fecha::date)
       AND NOT EXISTS (
           SELECT 1
             FROM l10n_pe_hr_shift_cycle_assignment a3
            WHERE a3.employee_id = hef.id
              AND d.fecha::date BETWEEN a3.date_start AND a3.date_end)
)
SELECT ROW_NUMBER() OVER (ORDER BY b.employee_id, b.fecha, b.hora_ing)
           AS id,
       b.employee_id,
       he.user_id,
       b.company_id,
       ver.work_location_id,
       he.l10n_pe_document_type_id AS identification_type_id,
       ver.identification_id,
       b.fecha,
       EXTRACT(ISODOW FROM b.fecha)::text AS dia_semana,
       b.slot_id,
       b.role_id,
       b.cycle_assignment_id,
       b.is_day_rest,
       COALESCE(b.hora_ing, 0) AS hora_ing,
       COALESCE(b.hora_sal, 0) AS hora_sal,
       COALESCE(b.duration_asis, 0) AS duration_asis,
       CASE WHEN att.check_in_utc IS NOT NULL THEN
            EXTRACT(EPOCH FROM (att.check_in_utc AT TIME ZONE 'UTC'
                                AT TIME ZONE b.tz)::time) / 3600.0
       ELSE 0 END AS mar_hora_ing,
       CASE WHEN att.check_out_utc IS NOT NULL THEN
            EXTRACT(EPOCH FROM (att.check_out_utc AT TIME ZONE 'UTC'
                                AT TIME ZONE b.tz)::time) / 3600.0
       ELSE 0 END AS mar_hora_sal,
       COALESCE(att.worked_hours, 0) AS mar_duration_asis,
       COALESCE(att.marc_count, 0) AS marc_count,
       lv.leave_id,
       lv.work_entry_type_id,
       CASE WHEN att.check_in_utc IS NOT NULL THEN
                CASE WHEN fe.feriado_id IS NOT NULL THEN 'feriadotrab'
                     WHEN b.is_day_rest THEN 'descansotrab'
                     ELSE 'ok' END
            WHEN lv.leave_id IS NOT NULL THEN
                CASE WHEN lv.l10n_pe_is_vacation THEN 'vacaciones'
                     ELSE 'justificada' END
            WHEN fe.feriado_id IS NOT NULL THEN 'feriado'
            WHEN b.is_day_rest THEN 'descanso'
            ELSE 'no_ok' END AS state
  FROM base b
  JOIN hr_employee he ON he.id = b.employee_id
  LEFT JOIN LATERAL (
       -- versión vigente del trabajador (documento y establecimiento
       -- viven en hr.version en v19)
       SELECT v.identification_id, v.work_location_id
         FROM hr_version v
        -- versión activa vigente en la fecha del día (no una archivada
        -- ni una futura)
        WHERE v.employee_id = b.employee_id
          AND v.active
          AND v.date_version <= b.fecha
        ORDER BY v.date_version DESC
        LIMIT 1) ver ON TRUE
  LEFT JOIN LATERAL (
       -- horario del día: el de la versión vigente o, sin ninguna, el de
       -- la primera (mismo criterio que hr.employee._get_version)
       SELECT v.resource_calendar_id
         FROM hr_version v
        WHERE v.employee_id = b.employee_id
          AND v.active
        ORDER BY (v.date_version <= b.fecha) DESC,
                 CASE WHEN v.date_version <= b.fecha
                      THEN v.date_version END DESC,
                 v.date_version
        LIMIT 1) cal ON TRUE
  LEFT JOIN att
         ON att.employee_id = b.employee_id AND att.fecha = b.fecha
  LEFT JOIN LATERAL (
       SELECT hl.id AS leave_id,
              hl.work_entry_type_id,
              wet.l10n_pe_is_vacation
         FROM hr_leave hl
         JOIN hr_work_entry_type wet ON wet.id = hl.work_entry_type_id
        WHERE hl.employee_id = b.employee_id
          AND hl.state = 'validate'
          AND b.fecha BETWEEN hl.request_date_from
                          AND hl.request_date_to
        ORDER BY hl.id
        LIMIT 1) lv ON TRUE
  LEFT JOIN LATERAL (
       -- feriados públicos: descansos globales (sin recurso) sin
       -- calendario o del calendario del trabajador, de la compañía o
       -- compartidos. Mismos filtros que el tareaje
       -- (hr.tareaje.manager._get_public_holidays): solo los que vienen
       -- de un feriado PE (un cierre de la compañía no es feriado) y de
       -- 20 h o más (el medio feriado no convierte el día).
       SELECT rcl.id AS feriado_id
         FROM resource_calendar_leaves rcl
        WHERE rcl.resource_id IS NULL
          AND (rcl.calendar_id IS NULL
               OR rcl.calendar_id = cal.resource_calendar_id)
          AND rcl.pe_public_holiday_id IS NOT NULL
          AND rcl.date_to - rcl.date_from >= interval '20 hours'
          AND (rcl.company_id IS NULL
               OR rcl.company_id = b.company_id)
          AND b.fecha BETWEEN (rcl.date_from AT TIME ZONE 'UTC'
                               AT TIME ZONE b.tz)::date
                          AND (rcl.date_to AT TIME ZONE 'UTC'
                               AT TIME ZONE b.tz)::date
        ORDER BY rcl.id
        LIMIT 1) fe ON TRUE
"""

    def init(self):
        """Crea/recrea la vista SQL al instalar o actualizar el módulo."""
        tools.drop_view_if_exists(self.env.cr, self._table)
        # El cuerpo es SQL estático del módulo (sin entrada de usuario).
        self.env.cr.execute(SQL(
            'CREATE OR REPLACE VIEW %s AS (%s)',
            SQL.identifier(self._table), SQL(self._get_monitor_sql())))

    def action_set_justificante(self):
        """Abre una ausencia nueva prellenada para justificar la falta."""
        self.ensure_one()
        return {
            'name': self.env._('Registrar ausencia'),
            'type': 'ir.actions.act_window',
            'res_model': 'hr.leave',
            'view_mode': 'form',
            'context': {
                'default_employee_id': self.employee_id.id,
                'default_request_date_from': self.fecha,
                'default_request_date_to': self.fecha,
            },
            'target': 'new',
        }

    def action_show_leave(self):
        """Muestra la ausencia que justifica el día."""
        self.ensure_one()
        return {
            'name': self.env._('Registro de ausencia'),
            'type': 'ir.actions.act_window',
            'res_model': 'hr.leave',
            'view_mode': 'form',
            'res_id': self.leave_id.id,
            'target': 'new',
        }

    @api.depends('employee_id', 'fecha')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = pe_join(rec.employee_id.name, pe_date(rec.env, rec.fecha))
