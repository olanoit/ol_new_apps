# -*- coding: utf-8 -*-
"""Feriados nacionales del Perú y su aplicación a los calendarios laborales.

Los feriados se materializan como **descansos globales** del calendario
(``resource.calendar.leaves`` sin recurso). De ahí los leen las dos capas
que los necesitan:

* el motor nativo de *work entries*, que genera la entrada del día con el
  ``work_entry_type_id`` que lleve el descanso, y
* el tareaje de ``al_hr_pe_attendance`` (``_get_public_holidays``), que
  clasifica el día como feriado y aplica la sobretasa del 100 % si se
  trabajó (D.Leg. 713, arts. 5-9).

Por eso el tipo de entrada del descanso importa: un feriado **no**
laborado es día de descanso remunerado (D.Leg. 713, arts. 1 y 5), así que
por defecto se marca con el concepto PE «DÍAS DE DESCANSO».
"""
import logging
from datetime import date, datetime, time

from pytz import UTC, timezone

from odoo import _, api, fields, models


_logger = logging.getLogger(__name__)

class PeruPublicHoliday(models.Model):
    _name = "pe.public.holiday"
    _description = "Feriado de Perú"
    _order = "date"

    name = fields.Char(string="Feriado", required=True, translate=True)
    date = fields.Date(string="Fecha", required=True, index=True)
    year = fields.Integer(string="Año", compute="_compute_year", store=True, index=True,
                          aggregator=False)
    holiday_type = fields.Selection(
        [
            ("national", "Nacional"),
            ("religious", "Religioso"),
            ("memorial", "Conmemorativo"),
            ("regime", "Régimen especial"),
        ],
        string="Tipo",
        default="national",
        required=True,
    )
    # Feriados que solo rigen para un régimen laboral (p. ej. el 25 de
    # octubre, Día del Trabajador de Construcción Civil, por convenio).
    labor_regime = fields.Selection(
        [("construccion", "Construcción civil")],
        string="Solo para el régimen",
        help="Vacío: feriado para todos. Con régimen: solo se aplica a los "
             "calendarios de los contratos vigentes de ese régimen (si el "
             "calendario lo comparten otros trabajadores, también ellos lo "
             "reciben: conviene un calendario propio de obra).")
    is_full_day = fields.Boolean(string="Día completo", default=True)
    # El descanso de medio día va de 00:00 hasta esta hora (ver
    # ``_holiday_datetime_range``): la etiqueta antigua, «Half Day Starts
    # At», decía justo lo contrario.
    half_day_starts_at = fields.Float(
        string="Medio día: descanso hasta", default=13.0,
        help="Hora hasta la que dura el descanso de medio día; el descanso "
             "empieza a las 00:00.")
    description = fields.Text(string="Descripción", translate=True)
    work_entry_type_id = fields.Many2one(
        "hr.work.entry.type",
        string="Tipo de entrada de trabajo",
        default=lambda self: self._default_work_entry_type_id(),
        help="Concepto con el que la nómina computa el día. Los descansos "
             "que se creen en los calendarios lo heredan, y de ahí lo toma "
             "el motor de work entries. Vacío = el día simplemente no "
             "genera jornada.",
    )
    leave_ids = fields.One2many(
        "resource.calendar.leaves",
        "pe_public_holiday_id",
        string="Descansos aplicados",
        readonly=True,
    )
    leave_count = fields.Integer(
        string="Calendarios aplicados", compute="_compute_leave_count")

    @api.model
    def _default_work_entry_type_id(self):
        """Concepto PE de descanso, si la nómina peruana está instalada.

        Dependencia blanda a propósito: el módulo se puede usar solo con
        ``hr_holidays`` y sin ``al_hr_pe``.
        """
        return self.env.ref("al_hr_pe.wd_DOM", raise_if_not_found=False)

    @api.depends("date")
    def _compute_year(self):
        for r in self:
            r.year = r.date.year if r.date else 0

    @api.depends("leave_ids")
    def _compute_leave_count(self):
        for holiday in self:
            holiday.leave_count = len(holiday.leave_ids)

    def _holiday_datetime_range(self, calendar):
        # Odoo 20: la zona horaria es de la compañía del calendario.
        tz_name = (calendar.company_id or self.env.company).tz or "UTC"
        tz = timezone(tz_name)
        local_start = tz.localize(datetime.combine(self.date, time(0, 0, 0)))
        if self.is_full_day:
            local_end = tz.localize(datetime.combine(self.date, time(23, 59, 59)))
        else:
            hour = int(self.half_day_starts_at)
            minute = int(round((self.half_day_starts_at - hour) * 60))
            local_end = tz.localize(datetime.combine(self.date, time(hour, minute, 0)))
        return (
            local_start.astimezone(UTC).replace(tzinfo=None),
            local_end.astimezone(UTC).replace(tzinfo=None),
        )

    def _target_calendars(self):
        """Calendarios de las compañías activas.

        Antes se escribía en **todos** los calendarios de la base: en
        multicompañía eso metía feriados en compañías ajenas a la sesión.
        Un feriado de régimen solo va a los calendarios de los contratos
        vigentes de ese régimen.
        """
        self.ensure_one()
        calendars = self._scope_calendars()
        if not self.labor_regime:
            return calendars
        if "l10n_pe_labor_regime" not in self.env["hr.version"]._fields:
            # Sin la planilla PE no se sabe quién es del régimen: antes se
            # devolvían todos los calendarios y el 25/10 de construcción
            # civil llegaba a los horarios de oficina.
            return calendars.browse()
        # Versión vigente de cada trabajador (no las históricas).
        employees = self.env["hr.employee"].search([
            ("company_id", "in", self.env.companies.ids),
        ]).filtered(
            lambda e: e.version_id.l10n_pe_labor_regime == self.labor_regime)
        return calendars & employees.resource_calendar_id

    def _scope_calendars(self):
        """Calendarios que se revisan: los de las compañías activas o, al
        crear un horario, solo los nuevos (contexto pe_holiday_calendar_ids)."""
        domain = [("company_id", "in", list(self.env.companies.ids) + [False])]
        only = self.env.context.get("pe_holiday_calendar_ids")
        if only:
            domain.append(("id", "in", only))
        return self.env["resource.calendar"].search(domain)

    def action_apply_to_calendars(self):
        Leaves = self.env["resource.calendar.leaves"]
        calendars = self.env["resource.calendar"]
        created = updated = 0
        # Feriados cargados antes de instalar la nómina peruana quedaron
        # sin tipo (dependencia blanda): sin él la nómina contaba el día
        # como laborado.
        default_type = self._default_work_entry_type_id()
        if default_type:
            self.filtered(lambda h: not h.work_entry_type_id).write(
                {"work_entry_type_id": default_type.id})
        removed = 0
        for holiday in self:
            holiday_calendars = holiday._target_calendars()
            calendars |= holiday_calendars
            # Descansos de este feriado en calendarios que ya no le tocan
            # (p. ej. un feriado de régimen aplicado antes a todos).
            stale = Leaves.search([
                ("pe_public_holiday_id", "=", holiday.id),
                ("calendar_id", "in", holiday._scope_calendars().ids),
                ("calendar_id", "not in", holiday_calendars.ids),
            ])
            removed += len(stale)
            stale.unlink()
            # Un feriado sin concepto (los del catálogo se cargaron antes de
            # que existiera el DOM de al_hr_pe) toma el de por defecto; sin
            # ninguno se deja el tipo nativo: un descanso sin tipo rompe el
            # cálculo de la boleta (worked_days.work_entry_type_id NOT NULL).
            work_entry_type = holiday.work_entry_type_id or holiday._default_work_entry_type_id()
            for cal in holiday_calendars:
                date_from, date_to = holiday._holiday_datetime_range(cal)
                # Calendario compartido (sin compañía): un descanso por
                # compañía. Con uno solo, cada pasada del cron (una por
                # compañía) le cambiaba la compañía y el feriado dejaba de
                # existir para las demás (el tareaje y la regla
                # multicompañía filtran por la compañía del descanso).
                company = cal.company_id or self.env.company
                vals = {
                    "name": holiday.name,
                    "calendar_id": cal.id,
                    "company_id": company.id,
                    "date_from": date_from,
                    "date_to": date_to,
                    "pe_public_holiday_id": holiday.id,
                }
                if work_entry_type:
                    vals["work_entry_type_id"] = work_entry_type.id
                # La clave es feriado+calendario+compañía, no las fechas
                # exactas: con fechas, cambiar la zona horaria del
                # calendario duplicaba el descanso en vez de corregirlo.
                existing = Leaves.search([
                    ("pe_public_holiday_id", "=", holiday.id),
                    ("calendar_id", "=", cal.id),
                    ("company_id", "=", company.id),
                ], limit=1)
                if existing:
                    existing.write(vals)
                    updated += 1
                elif Leaves.search_count([
                    ("resource_id", "=", False),
                    ("company_id", "=", vals["company_id"]),
                    ("calendar_id", "in", [cal.id, False]),
                    ("date_from", "<=", date_to),
                    ("date_to", ">=", date_from),
                ], limit=1):
                    # Ya hay un feriado cargado a mano ese día: Odoo no
                    # admite dos que se traslapen y el manual se respeta.
                    continue
                else:
                    create_vals = dict(vals)
                    if hasattr(Leaves, "_convert_timezone"):
                        # Se compensa de antemano esa reconversión (ver
                        # abajo): con las fechas corridas el control de
                        # traslape de hr_holidays chocaba con el feriado
                        # del día anterior (28 y 29 de julio).
                        user_tz = timezone(self.env.user.tz or "UTC")
                        cal_tz = timezone(cal.tz or "UTC")
                        if user_tz != cal_tz:
                            create_vals["date_from"] = Leaves._convert_timezone(
                                date_from, cal_tz, user_tz)
                            create_vals["date_to"] = Leaves._convert_timezone(
                                date_to, cal_tz, user_tz)
                    leave = Leaves.create(create_vals)
                    # hr_holidays (_prepare_public_holidays_values) supone
                    # que las fechas del create vienen en el huso del
                    # USUARIO y las reconvierte al del calendario. Como
                    # aquí ya llegan convertidas, esa segunda pasada las
                    # desplazaba (un feriado de Lima creado por un usuario
                    # sin zona horaria empezaba a las 05:00 y se comía las
                    # cinco primeras horas del día). El write no
                    # reinterpreta nada, así que se fijan de nuevo. Odoo 20
                    # además recalcula el tipo (feriado genérico) al crear:
                    # se vuelve a fijar el del feriado.
                    leave.write({
                        "date_from": date_from, "date_to": date_to,
                        **({"work_entry_type_id": work_entry_type.id} if work_entry_type else {}),
                    })
                    created += 1
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Feriados aplicados"),
                "message": _(
                    "%(created)d descansos creados, %(updated)d actualizados y "
                    "%(removed)d retirados en %(calendars)d calendario(s).",
                    created=created, updated=updated, removed=removed,
                    calendars=len(calendars)),
                "type": "success",
            },
        }

    def action_view_leaves(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Descansos de %s", self.name),
            "res_model": "resource.calendar.leaves",
            "view_mode": "list,form",
            "domain": [("pe_public_holiday_id", "=", self.id)],
        }

    @api.model
    def cron_apply_yearly_holidays(self):
        """Aplica los feriados del año en curso y del siguiente.

        Incluir el año siguiente evita el hueco de enero cuando el cron
        se salta o la planificación se hace en diciembre. Corre cada mes
        (es idempotente): un calendario creado durante el año, o un
        trabajador que pasa al régimen de construcción (feriado del 25 de
        octubre), los recibe sin esperar al 2 de enero.
        """
        this_year = date.today().year
        holidays = self.search([("year", "in", (this_year, this_year + 1))])
        if not holidays:
            return
        # El cron corre como el superusuario, cuyas compañías activas son
        # solo las suyas: una compañía creada después no recibía feriados.
        # Se aplica a cada compañía con su propio contexto.
        for company in self.env["res.company"].search([]):
            holidays.with_company(company).with_context(
                allowed_company_ids=company.ids).action_apply_to_calendars()


    @api.model
    def _apply_yearly_holidays_safely(self):
        """Como el cron, pero cada feriado en su savepoint: al instalar o
        actualizar, un error de configuración ajeno (p. ej. las hojas de
        horas de ``project_timesheet_holidays``) no debe abortar."""
        this_year = date.today().year
        holidays = self.search([("year", "in", (this_year, this_year + 1))])
        for company in self.env["res.company"].search([]):
            scoped = holidays.with_company(company).with_context(
                allowed_company_ids=company.ids)
            for holiday in scoped:
                try:
                    with self.env.cr.savepoint():
                        holiday.action_apply_to_calendars()
                except Exception as error:  # noqa: BLE001 - se registra
                    _logger.warning(
                        "Feriado %s (%s) no aplicado en %s: %s",
                        holiday.name, holiday.date, company.name, error)


class ResourceCalendarLeaves(models.Model):
    _inherit = "resource.calendar.leaves"

    @api.model
    def _prepare_public_holidays_data(self, start_date, end_date):
        """Odoo 20 genera los feriados de cada país desde su CSV
        (``hr_holidays/data/public_holidays``). En Perú, los días que cubre el
        catálogo ``pe.public.holiday`` los aplica este módulo, por calendario
        y con el concepto de descanso de la planilla: el nativo solo crea los
        que el catálogo no tiene (p. ej. años posteriores), sin duplicarlos."""
        data = super()._prepare_public_holidays_data(start_date, end_date)
        prepared = data.get('prepared_public_holidays') or {}
        Holiday = self.env['pe.public.holiday'].sudo()
        for company_id, values in list(prepared.items()):
            company = self.env['res.company'].browse(company_id)
            if company.country_code != 'PE':
                continue
            covered = set(Holiday.search([
                ('date', '>=', start_date), ('date', '<=', end_date)]).mapped('date'))
            # El inicio del descanso nativo cae en el día del feriado (UTC-5).
            kept = [vals for vals in values if vals['date_from'].date() not in covered]
            if kept:
                prepared[company_id] = kept
            else:
                prepared.pop(company_id)
        return data

    pe_public_holiday_id = fields.Many2one(
        "pe.public.holiday",
        string="Feriado (PE)",
        index="btree_not_null",
        ondelete="cascade",
        help="Feriado peruano que generó este descanso. Permite volver a "
             "aplicarlo sin duplicarlo y quitarlo al borrar el feriado.",
    )


class ResourceCalendar(models.Model):
    _inherit = "resource.calendar"

    @api.model_create_multi
    def create(self, vals_list):
        """Un horario nuevo recibe los feriados del año en curso y del
        siguiente: sin esto los horarios creados después del cron anual
        quedaban sin feriados y la nómina contaba esos días como laborados."""
        calendars = super().create(vals_list)
        this_year = fields.Date.context_today(self).year
        holidays = self.env["pe.public.holiday"].search(
            [("year", "in", (this_year, this_year + 1))])
        if holidays:
            for company in calendars.company_id:
                holidays.with_company(company).with_context(
                    allowed_company_ids=company.ids,
                    pe_holiday_calendar_ids=calendars.filtered(
                        lambda c, co=company: c.company_id == co).ids,
                ).action_apply_to_calendars()
        return calendars
