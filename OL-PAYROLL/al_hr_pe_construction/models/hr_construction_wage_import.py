# -*- coding: utf-8 -*-
"""Importación de la tabla salarial del convenio desde su PDF.

La tabla se crea **archivada**: un error de lectura cambiaría el jornal de
toda la planilla, así que la activa una persona tras revisarla. Antes de
crearla se recalculan, con las mismas fórmulas de la boleta, los importes
semanales que publica el propio convenio (CONAFOVICER, pensión y neto de
cada categoría); si uno solo no coincide al céntimo, no se importa nada.
"""
from decimal import Decimal
from urllib.parse import unquote, urljoin, urlparse

import requests
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command

from odoo.addons.al_hr_pe.tools import custom_round

from ..tools import wage_table_pdf
from .hr_construction_masters import round_percent

URLS_PARAM = 'al_hr_pe_construction.wage_table_urls'
PAGES_PARAM = 'al_hr_pe_construction.wage_table_pages'
NO_ADDRESSES = '# Sin direcciones'
CATEGORY_XMLIDS = {
    'operario': 'al_hr_pe_construction.category_operario',
    'oficial': 'al_hr_pe_construction.category_oficial',
    'peon': 'al_hr_pe_construction.category_peon',
}
# Páginas que se revisan para encontrar el convenio nuevo. {year} es el año que
# se busca: CAPECO publica cada convenio en una página propia con ese nombre.
DEFAULT_PAGES = (
    'https://www.ftccperu.com/index.php/es/formacion/biblioteca',
    'https://www.ftccperu.com/index.php/es/campanas/negociacion-colectiva',
    'https://www.capeco.org/',
    'https://capeco.org/documentos-de-la-convencion-colectiva-{year}-del-sector-construccion/',
)
# Respaldo: la tabla 2026. Llevan el año en la ruta, así que no encontrarán la
# siguiente; la encuentran las páginas de arriba.
DEFAULT_URLS = (
    'https://www.capeco.org/descargas/CC2026/CAPECO_FTCCP_Remuneraciones%202026_%20FV.pdf',
    'https://www.ftccperu.com/media/attachments/2025/12/30/tablas-salariales-2026-construccion-civil.pdf',
)
# El PDF de CAPECO pesa unos 8 MB.
MAX_PDF_SIZE = 30 * 1024 * 1024
# Una página de CAPECO o de la FTCCP pesa menos de 200 KB.
MAX_PAGE_SIZE = 5 * 1024 * 1024
MAX_REDIRECTS = 5
# Solo se descarga de estos dominios (y sus subdominios): la dirección la
# escribe un usuario y la acción planificada la visita como superusuario,
# así que sin lista cerrada serviría para sondear la red interna (SSRF).
# El administrador puede añadir otros, uno por línea, en el parámetro
# del sistema ALLOWED_HOSTS_PARAM.
ALLOWED_HOSTS_PARAM = 'al_hr_pe_construction.wage_table_hosts'
DEFAULT_ALLOWED_HOSTS = ('capeco.org', 'ftccperu.com', 'gob.pe')
WEEK_DAYS = 6


class WageTablePageNotFound(UserError):
    """La página no existe (404): en una dirección con {year}, aún no se publica."""


def same_url(first, second):
    """¿La misma dirección? Una con espacios escapados o sin ``www`` también lo es."""
    def key(url):
        parts = urlparse(unquote(url))
        return ((parts.hostname or '').lower().removeprefix('www.'), parts.path.rstrip('/'),
                parts.query)
    return key(first) == key(second)


class L10nPeHrConstructionWageTable(models.Model):
    _inherit = 'l10n_pe.hr.construction.wage.table'

    # ------------------------------------------------------------------
    # Fuente
    # ------------------------------------------------------------------
    @api.model
    def _l10n_pe_watched_urls(self):
        """Direcciones que revisa la acción planificada, una por línea."""
        value = self.env['ir.config_parameter'].sudo().get_str(URLS_PARAM, default=False)
        if value is False:
            # Nunca configurado: las direcciones conocidas. Si el usuario las
            # quitó todas, el parámetro guarda NO_ADDRESSES.
            return list(DEFAULT_URLS)
        return [line.strip() for line in value.splitlines()
                if line.strip() and not line.strip().startswith('#')]

    @api.model
    def _l10n_pe_watched_pages(self, year=None):
        """Páginas que revisa la acción planificada, con {year} ya resuelto."""
        value = self.env['ir.config_parameter'].sudo().get_param(PAGES_PARAM)
        pages = DEFAULT_PAGES if value is False else value.splitlines()
        pages = [line.strip() for line in pages
                 if line.strip() and not line.strip().startswith('#')]
        return [page.replace('{year}', str(year)) for page in pages] if year else pages

    @api.model
    def _l10n_pe_target_year(self):
        """El año siguiente al último que cubre una tabla nacional, activa o no."""
        latest = self.with_context(active_test=False).search(
            [('company_id', '=', False)], order='date_to desc', limit=1)
        return latest.date_to.year + 1 if latest else fields.Date.context_today(self).year

    @api.model
    def _l10n_pe_allowed_hosts(self):
        """Dominios de los que se acepta descargar la tabla."""
        extra = self.env['ir.config_parameter'].sudo().get_str(
            ALLOWED_HOSTS_PARAM) or ''
        hosts = {host.strip().lower().lstrip('.')
                 for host in extra.replace(',', '\n').splitlines()
                 if host.strip()}
        return hosts | set(DEFAULT_ALLOWED_HOSTS)

    @api.model
    def _l10n_pe_check_url(self, url):
        """Solo https y solo dominios de la lista (ver ALLOWED_HOSTS_PARAM)."""
        parsed = urlparse(url or '')
        host = (parsed.hostname or '').lower()
        if parsed.scheme != 'https' or not host:
            raise UserError(_(
                'La dirección %(url)s no es válida: debe empezar por https://.',
                url=url))
        allowed = self._l10n_pe_allowed_hosts()
        if not any(host == domain or host.endswith('.' + domain)
                   for domain in allowed):
            raise UserError(_(
                'No se descargan tablas de %(host)s. Dominios permitidos: '
                '%(allowed)s. El administrador puede añadir otros en el '
                'parámetro del sistema %(param)s.',
                host=host, allowed=', '.join(sorted(allowed)),
                param=ALLOWED_HOSTS_PARAM))
        return url

    @api.model
    def _l10n_pe_download_pdf(self, url):
        return self._l10n_pe_download(url, MAX_PDF_SIZE)

    @api.model
    def _l10n_pe_download_page(self, url):
        return self._l10n_pe_download(url, MAX_PAGE_SIZE)

    @api.model
    def _l10n_pe_download(self, url, max_size):
        current = url
        try:
            # Las redirecciones se siguen a mano para validar cada salto:
            # si no, un dominio permitido podría reenviar a la red interna.
            for _hop in range(MAX_REDIRECTS + 1):
                self._l10n_pe_check_url(current)
                # Sin un User-Agent de navegador, CAPECO responde 406.
                with requests.get(current, timeout=60, stream=True,
                                  allow_redirects=False, headers={
                                      'User-Agent': 'Mozilla/5.0 (compatible; Odoo)'}
                                  ) as response:
                    if response.is_redirect:
                        current = urljoin(current, response.headers['Location'])
                        continue
                    if response.status_code == 404:
                        raise WageTablePageNotFound(_('%(url)s no existe.', url=url))
                    response.raise_for_status()
                    content = bytearray()
                    for chunk in response.iter_content(chunk_size=65536):
                        content.extend(chunk)
                        if len(content) > max_size:
                            raise UserError(_('%(url)s supera los %(size)s MB.', url=url,
                                              size=max_size // (1024 * 1024)))
                    return bytes(content)
        except requests.RequestException as error:
            raise UserError(_('No se pudo descargar %(url)s: %(error)s',
                              url=url, error=error)) from error
        raise UserError(_('Demasiadas redirecciones al descargar %(url)s.',
                          url=url))

    # ------------------------------------------------------------------
    # Lectura y comprobación
    # ------------------------------------------------------------------
    @api.model
    def _l10n_pe_check_parsed(self, data):
        """Errores entre lo que publica el convenio y lo que calcula Odoo."""
        Line = self.env['l10n_pe.hr.construction.wage.line']
        errors = []
        for key, values in data['categories'].items():
            category = self.env.ref(CATEGORY_XMLIDS[key])
            line = Line.new({
                'category_id': category.id,
                'daily_wage': values['daily_wage'],
                'mobility_amount': values['mobility'],
                'buc_percent': values['buc_percent'],
            })
            amounts = line._period_amounts(WEEK_DAYS)
            conafovicer = round_percent(amounts['jornal'] + amounts['dso'],
                                        values['conafovicer_rate'])
            pension = round_percent(
                amounts['jornal'] + amounts['dso'] + amounts['buc'],
                values['pension_rate'])
            net = self._l10n_pe_published_net(values)
            for label, computed, published in (
                    (_('CONAFOVICER'), conafovicer, values['conafovicer']),
                    (_('pensión'), pension, values['pension']),
                    (_('neto semanal'), net, values['net'])):
                if abs(computed - published) > 0.005:
                    errors.append(_(
                        '%(category)s: %(label)s calculado %(computed).2f, '
                        'el convenio publica %(published).2f.',
                        category=category.name, label=label,
                        computed=computed, published=published))
        return errors

    @api.model
    def _l10n_pe_published_net(self, values):
        """Neto semanal como lo calcula el convenio.

        El convenio redondea el neto **una sola vez**, sobre los componentes
        sin redondear: con las líneas ya redondeadas el operario 2026 daría
        732.11 y el peón 523.61, y la tabla publica 732.10 y 523.60.
        """
        base = Decimal(str(values['daily_wage'])) * WEEK_DAYS
        dso = base / WEEK_DAYS
        buc = base * Decimal(str(values['buc_percent'])) / 100
        mobility = Decimal(str(values['mobility'])) * WEEK_DAYS
        conafovicer = (base + dso) * Decimal(str(values['conafovicer_rate'])) / 100
        pension = (base + dso + buc) * Decimal(str(values['pension_rate'])) / 100
        return custom_round(base + dso + buc + mobility - conafovicer - pension)

    @api.model
    def _l10n_pe_read_pdf(self, content, source):
        """Datos del PDF, ya comprobados contra los cálculos del módulo."""
        try:
            data = wage_table_pdf.parse_pdf(content)
        except wage_table_pdf.WageTablePdfError as error:
            raise UserError(_('%(source)s no trae una tabla salarial '
                              'reconocible: %(error)s',
                              source=source, error=error)) from error
        errors = self._l10n_pe_check_parsed(data)
        if errors:
            raise UserError(_(
                'La tabla de %(source)s no cuadra con los cálculos del '
                'módulo; no se importó:\n%(errors)s',
                source=source, errors='\n'.join(errors)))
        return data

    @api.model
    def _l10n_pe_find_existing(self, data):
        """Tabla nacional con la misma vigencia, activa o archivada."""
        return self.with_context(active_test=False).search([
            ('company_id', '=', False),
            ('date_from', '=', data['date_from']),
            ('date_to', '=', data['date_to']),
        ], limit=1)

    @api.model
    def _l10n_pe_line_values(self, category, values):
        return {
            'daily_wage': values['daily_wage'],
            'mobility_amount': values['mobility'],
            # Vacío = el de la categoría; solo se fija si el convenio lo
            # cambia.
            'buc_percent': (0.0 if values['buc_percent'] == category.buc_percent
                            else values['buc_percent']),
        }

    @api.model
    def _l10n_pe_create_from_pdf(self, content, source):
        """Crea la tabla archivada desde el PDF.

        Devuelve ``(tabla, creada)``. Si ya hay una tabla nacional con la
        misma vigencia —activa o archivada— la devuelve sin tocarla.
        """
        data = self._l10n_pe_read_pdf(content, source)
        existing = self._l10n_pe_find_existing(data)
        if existing:
            # La tabla cargada antes de existir este campo se queda con su fuente.
            if not existing.source_url:
                existing.source_url = source
            return existing, False
        return self._l10n_pe_create_from_data(data, source), True

    @api.model
    def _l10n_pe_create_from_data(self, data, source):
        years = sorted({data['date_from'].year, data['date_to'].year})
        lines = []
        for key, values in data['categories'].items():
            category = self.env.ref(CATEGORY_XMLIDS[key])
            lines.append(Command.create({
                'category_id': category.id,
                **self._l10n_pe_line_values(category, values),
            }))
        table = self.create({
            'name': _('Convención colectiva %s', '-'.join(map(str, years))),
            'resolution': data['resolution'],
            'date_from': data['date_from'],
            'date_to': data['date_to'],
            'source_url': source,
            'active': False,
            'line_ids': lines,
            'note': _('Importada del PDF del convenio. Revise los jornales '
                      'y active la tabla para que la planilla la use.'),
        })
        table._l10n_pe_post_import_message(data)
        return table

    # ------------------------------------------------------------------
    # Actualización de una tabla existente
    # ------------------------------------------------------------------
    def _l10n_pe_diff(self, data):
        """Cambios que el PDF haría en esta tabla.

        Lista de ``(categoría, concepto, valor actual, valor nuevo)``; una
        categoría que la tabla no tiene sale con valor actual vacío.
        """
        self.ensure_one()
        labels = {
            'daily_wage': _('Jornal básico'),
            'mobility_amount': _('Movilidad'),
            'buc_percent': _('BUC %'),
        }
        changes = []
        for key, values in data['categories'].items():
            category = self.env.ref(CATEGORY_XMLIDS[key])
            line = self.line_ids.filtered(lambda l: l.category_id == category)[:1]
            for field, new in self._l10n_pe_line_values(category, values).items():
                current = line[field] if line else None
                if field == 'buc_percent':
                    # Vacío y el de la categoría son lo mismo.
                    current = (current or category.buc_percent) if line else None
                    new = new or category.buc_percent
                if current is None or abs(current - new) > 0.001:
                    changes.append((category.name, labels[field], current, new))
        if data['resolution'] and data['resolution'] != self.resolution:
            changes.append(('', _('Resolución'), self.resolution or '', data['resolution']))
        return changes

    def _l10n_pe_update_from_data(self, data, source):
        """Aplica el PDF a esta tabla sin cambiar si está activa o archivada.

        Las boletas en borrador que usan una línea cambiada toman el jornal
        nuevo, salvo que se hubiera ajustado a mano; las confirmadas no se
        tocan: su jornal quedó congelado al calcularse.
        """
        self.ensure_one()
        changes = self._l10n_pe_diff(data)
        Payslip = self.env['hr.payslip']
        for key, values in data['categories'].items():
            category = self.env.ref(CATEGORY_XMLIDS[key])
            vals = self._l10n_pe_line_values(category, values)
            line = self.line_ids.filtered(lambda l: l.category_id == category)[:1]
            if not line:
                self.write({'line_ids': [Command.create({'category_id': category.id, **vals})]})
                continue
            old_wage = line.daily_wage
            line.write(vals)
            if abs(old_wage - line.daily_wage) > 0.001:
                Payslip.search([
                    ('l10n_pe_wage_line_id', '=', line.id),
                    ('state', '=', 'draft'),
                    ('l10n_pe_daily_wage', '=', old_wage),
                ]).write({'l10n_pe_daily_wage': line.daily_wage})
        vals = {'source_url': source}
        if data['resolution']:
            vals['resolution'] = data['resolution']
        self.write(vals)

        if changes:
            rows = Markup('').join(
                Markup('<li>%s %s: %s → %s</li>') % (
                    category, label,
                    '—' if current in (None, '') else current, new)
                for category, label, current, new in changes)
            body = Markup('<p>%s</p><ul>%s</ul>') % (
                _('Tabla actualizada desde %s. Las boletas confirmadas '
                  'conservan su jornal.', source), rows)
        else:
            body = Markup('<p>%s</p>') % _(
                'Tabla contrastada con %s: sin cambios.', source)
        self.message_post(body=body)
        return changes

    def _l10n_pe_post_import_message(self, data):
        self.ensure_one()
        rate = data['categories']['operario']['conafovicer_rate']
        rows = Markup('').join(
            Markup('<li>%s: jornal %.2f, movilidad %.2f, BUC %s %%</li>') % (
                self.env.ref(CATEGORY_XMLIDS[key]).name, values['daily_wage'],
                values['mobility'], values['buc_percent'])
            for key, values in data['categories'].items())
        body = Markup('<p>%s</p><ul>%s</ul>') % (
            _('Tabla importada de %s. Los importes semanales del convenio '
              'cuadran con los del módulo.', self.source_url), rows)
        companies = self.env['res.company'].sudo().search([
            ('partner_id.country_id.code', '=', 'PE')])
        different = companies.filtered(
            lambda company: abs(company.l10n_pe_conafovicer_rate - rate) > 0.001)
        if different:
            body += Markup('<p><strong>%s</strong></p>') % _(
                'El convenio aplica un CONAFOVICER de %(rate)s %% y estas '
                'compañías tienen otra tasa: %(companies)s.',
                rate=rate, companies=', '.join(different.mapped('name')))
        self.message_post(body=body)

    # ------------------------------------------------------------------
    # Acción planificada
    # ------------------------------------------------------------------
    def _l10n_pe_schedule_review(self):
        group = self.env.ref('hr_payroll.group_hr_payroll_manager')
        managers = self.env['res.users'].search([
            ('all_group_ids', 'in', group.id), ('share', '=', False)])
        for table in self:
            for user in managers:
                table.activity_schedule(
                    'mail.mail_activity_data_todo', user_id=user.id,
                    summary=_('Revisar y activar la tabla salarial'),
                    note=escape(_('Se importó %(table)s desde %(source)s. '
                                  'Compruebe los jornales y actívela.',
                                  table=table.name, source=table.source_url)))

    @api.model
    def _l10n_pe_check_watched_urls(self):
        """Busca ahora, sin mirar la fecha; devuelve las tablas nuevas."""
        check = self.env['l10n_pe.hr.construction.wage.check']._l10n_pe_run()
        return check.line_ids.filtered(lambda line: line.result == 'imported').table_id

    @api.model
    def _cron_l10n_pe_check_wage_tables(self):
        """A diario: la búsqueda, si le toca (ver ``_l10n_pe_is_due``), y la alerta."""
        Check = self.env['l10n_pe.hr.construction.wage.check']
        if Check._l10n_pe_is_due():
            Check._l10n_pe_run()
        Check._l10n_pe_check_coverage()
