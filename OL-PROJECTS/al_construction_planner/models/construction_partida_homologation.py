# -*- coding: utf-8 -*-
"""Homologar una partida antes de crearla (paquete 30 de CREVAL, CR-226).

Un nombre que el catálogo no reconoce se compara por palabras clave con las
partidas y sus alias. Quien presupuesta responde si es una de ellas o si es
nueva; solo entonces nace la propuesta, con lo que hace falta para decidir
sobre ella. Quién la resuelve lo dice ``_construction_resolvers``: aquí, quien
administra el catálogo; con la aplicación Aprobaciones, su ruta."""
import math
import re
from operator import mul

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

from .construction_partida import normalize_name, same_unit

#: Palabras que no distinguen una partida de otra.
STOP_WORDS = frozenset(
    'a al ante con de del desde e el en entre hasta incluye inc la las lo los o para por segun '
    'sin sobre su sus tipo u un una y '
    # Lo que se hace con casi cualquier partida: no dice cuál es.
    'colocacion ejecucion habilitacion implementacion instalacion instalaciones suministro '
    'suministros trabajo trabajos zona'.split())
#: El nombre empieza por lo que la partida es («Demolición de tabiquería»).
HEAD_WEIGHT = 1.35
SUGGESTIONS = 5
SEARCH_RESULTS = 8
#: Parecido mínimo para sugerir una partida.
MIN_SCORE = 0.2


def keywords(name):
    """Las palabras que distinguen a un nombre, sin plural."""
    words = []
    for word in re.split(r'[\s/%]+', normalize_name(name)):
        if not word or word in STOP_WORDS or (len(word) == 1 and not word.isdigit()):
            continue
        if len(word) > 5 and word.endswith('es') and word[-3] not in 'aeiou':
            word = word[:-2]
        elif len(word) > 3 and word.endswith('s'):
            word = word[:-1]
        if word not in words:
            words.append(word)
    return words


def word_match(first, second):
    """1 si son la misma palabra; 0.8 si solo cambia su terminación
    («nivelado» y «nivelación»)."""
    if first == second:
        return 1.0
    if first.isdigit() or second.isdigit():
        return 0.0
    shared = 0
    for one, other in zip(first, second):
        if one != other:
            break
        shared += 1
    return 0.8 if shared >= 5 and shared >= 0.65 * min(len(first), len(second)) else 0.0


class KeywordIndex:
    """Los nombres del catálogo preparados para comparar muchos a la vez."""

    def __init__(self, texts):
        #: [(id de la partida base, palabras)]
        self.entries = [(base, keywords(text)) for base, text in texts]
        self.entries = [entry for entry in self.entries if entry[1]]
        # Cuántas partidas usan cada palabra: la que usan muchas dice poco.
        used = {}
        for base, words in self.entries:
            for word in words:
                used.setdefault(word, set()).add(base)
        total = len({base for base, _words in self.entries}) or 1
        self.weights = {word: math.log(1 + total / len(bases)) for word, bases in used.items()}
        self.unknown = math.log(1 + total)

    def weights_of(self, words):
        return [self.weights.get(word, self.unknown) * (1.0 if position else HEAD_WEIGHT)
                for position, word in enumerate(words)]

    def scores(self, name):
        """{id de la partida base: parecido de 0 a 1}."""
        wanted = keywords(name)
        if not wanted:
            return {}
        asked = self.weights_of(wanted)
        near = {word: {other: match for other in self.weights
                       if (match := word_match(word, other))} for word in wanted}
        result = {}
        for base, words in self.entries:
            found = [max((near[word].get(other, 0.0) for other in words), default=0.0)
                     for word in wanted]
            if not any(found):
                continue
            covered = sum(map(mul, asked, found)) / sum(asked)
            own = self.weights_of(words)
            explained = sum(map(mul, own, (
                max(near[word].get(other, 0.0) for word in wanted) for other in words))) / sum(own)
            score = 0.6 * covered + 0.4 * explained
            result[base] = max(result.get(base, 0.0), score)
        return result


class ConstructionPartida(models.Model):
    _inherit = 'construction.partida'

    # Lo que ve quien decide: la fila de la hoja o del libro que la propuso.
    proposed_item = fields.Char(string='Ítem de origen', readonly=True, copy=False)
    proposed_qty = fields.Float(string='Metrado de origen', digits='Product Unit',
                                readonly=True, copy=False)
    proposed_unit_cost = fields.Float(
        string='Costo unitario de origen', digits='Product Price', readonly=True, copy=False,
        groups='al_construction_planner.group_planner_amounts')
    proposed_currency_id = fields.Many2one('res.currency', readonly=True, copy=False)
    # La unidad con que se propuso: si quien aprueba la corrige, la fila se
    # sigue reconociendo y toma la nueva.
    proposed_uom_id = fields.Many2one('uom.uom', string='Unidad propuesta', readonly=True,
                                      copy=False)
    proposed_amounts = fields.Char(string='Metrado y costo', compute='_compute_proposed_amounts')
    similar_ids = fields.Many2many(
        'construction.partida', string='Parecidas en el catálogo', compute='_compute_similar_ids')
    can_resolve = fields.Boolean(compute='_compute_can_resolve')

    # ------------------------------------------------------------------
    # Quién resuelve una propuesta
    # ------------------------------------------------------------------
    def _construction_resolvers(self):
        """Gancho: las personas que tienen el turno de resolverla."""
        self.ensure_one()
        return self._construction_admin_users()

    def _construction_can_resolve(self):
        """Gancho: ¿puede resolverla el usuario?"""
        self.ensure_one()
        return self.env.su or self._construction_is_admin()

    @api.depends_context('uid')
    @api.depends('state')
    def _compute_can_resolve(self):
        for partida in self:
            partida.can_resolve = bool(partida.id) and partida.state == 'proposed' \
                and partida._construction_can_resolve()

    def _construction_pending_text(self):
        """Gancho: qué le falta a la propuesta («Segunda aprobación»)."""
        self.ensure_one()
        return self.env._('Aprobación')

    @api.model
    def _construction_approval_people(self, company):
        """Gancho: quiénes aprueban una partida nueva, en orden; vacío, nadie."""
        return [self.env._('quien administra el catálogo')]

    @api.model
    def _construction_approval_text(self, company):
        """Lo que lee quien propone, antes de proponer."""
        people = self._construction_approval_people(company) \
            if company.construction_catalog_approve_new else []
        if not people:
            return self.env._('Entra aprobada al continuar.')
        after = self.env._('Mientras tanto, siga con su metrado, APU y costo.')
        if len(people) == 1:
            return self.env._('La aprueba %s.', people[0]) + ' ' + after
        return self.env._('La aprueban %(first)s y %(last)s.', first=', '.join(people[:-1]),
                          last=people[-1]) + ' ' + after

    def _construction_pending_who(self):
        """A quién le toca, para leerlo en la hoja."""
        self.ensure_one()
        users = self._construction_resolvers()
        if not users:
            return self.env._('Quien administra el catálogo')
        # sudo: solo los nombres de quien tiene que aprobar.
        return ', '.join(users.sudo().mapped('name'))

    @api.depends_context('uid')
    @api.depends('state', 'proposed_qty', 'uom_id')
    def _compute_proposed_amounts(self):
        amounts = self.env.user.has_group('al_construction_planner.group_planner_amounts')
        for partida in self:
            # sudo: el costo lo ve quien decide sobre la partida, aunque no vea
            # los montos de las obras.
            partida_sudo = partida.sudo()
            uom = partida.uom_id.name or ''
            parts = ['%s %s' % (self.env['ir.qweb.field.float'].value_to_html(
                partida.proposed_qty, {'precision': 2}), uom)] if partida.proposed_qty else []
            if partida_sudo.proposed_unit_cost and (amounts or partida.can_resolve):
                currency = partida_sudo.proposed_currency_id or partida.company_id.currency_id
                parts.append(self.env._('%(cost)s por %(uom)s', cost=currency.format(
                    partida_sudo.proposed_unit_cost), uom=uom))
            partida.proposed_amounts = ' · '.join(parts)

    def _compute_similar_ids(self):
        for company, partidas in self.grouped('company_id').items():
            proposed = partidas.filtered(lambda p: p.state == 'proposed')
            (partidas - proposed).similar_ids = False
            if not proposed:
                continue
            index = self._construction_keyword_index(company)
            for partida in proposed:
                partida.similar_ids = self._construction_suggest(
                    partida.name, partida.uom_id, company, index=index) - partida

    # ------------------------------------------------------------------
    # Sugerencias por palabras clave
    # ------------------------------------------------------------------
    @api.model
    def _construction_homologation_applies(self, company):
        """¿La compañía presupuesta con el catálogo? Con la función encendida
        para otra, la que no tiene partidas (mobiliario) sigue como siempre."""
        return self._construction_catalog_active() and bool(
            self.search_count(self._construction_catalog_domain(company), limit=1))

    @api.model
    def _construction_catalog_domain(self, company):
        return [('company_id', '=', company.id), ('state', '=', 'approved'),
                ('merged_into_id', '=', False)]

    @api.model
    def _construction_keyword_index(self, company, partner=None):
        partidas = self.search_fetch(self._construction_catalog_domain(company),
                                     ['name', 'base_id'])
        texts = [((partida.base_id or partida).id, partida.name) for partida in partidas]
        commercial = partner.commercial_partner_id if partner else self.env['res.partner']
        aliases = self.env['construction.partida.alias'].search_fetch([
            ('partida_id', 'in', partidas.ids), ('partner_id', 'in', [False] + commercial.ids)],
            ['name', 'partida_id'])
        texts += [((alias.partida_id.base_id or alias.partida_id).id, alias.name)
                  for alias in aliases]
        return KeywordIndex(texts)

    @api.model
    def _construction_suggest(self, name, uom=None, company=None, partner=None,
                              limit=SUGGESTIONS, index=None):
        """Las partidas aprobadas más parecidas a ``name`` por sus palabras; las
        variantes por unidad de una misma partida cuentan como una y se ofrece
        la de ``uom``."""
        company = company or self.env.company
        index = index or self._construction_keyword_index(company, partner)
        ranked = []
        for base_id, score in index.scores(name).items():
            if score < MIN_SCORE:
                continue
            base = self.browse(base_id)
            partida = base._construction_variant(uom, create=False) if uom else base
            # La misma unidad solo desempata.
            ranked.append((score + (0.03 if partida and uom else 0.0), base_id, partida or base))
        ranked.sort(key=lambda entry: (-entry[0], entry[1]))
        found = self.browse()
        for _score, _base_id, partida in ranked:
            if partida.state == 'approved':
                found |= partida
            if len(found) == limit:
                break
        return found

    @api.model
    def _construction_search_words(self, term, company, partner=None, limit=SEARCH_RESULTS):
        """Las partidas aprobadas con todas las palabras de ``term`` en su
        nombre, su código o un alias, con sus variantes por unidad."""
        words = normalize_name(term).split() or (term or '').lower().split()
        partidas = self.search(self._construction_catalog_domain(company))
        commercial = partner.commercial_partner_id if partner else self.env['res.partner']
        aliases = {}
        for alias in self.env['construction.partida.alias'].search([
                ('partida_id', 'in', partidas.ids),
                ('partner_id', 'in', [False] + commercial.ids)]):
            aliases.setdefault(alias.partida_id.id, []).append(normalize_name(alias.name))
        found = []
        for partida in partidas:
            texts = [partida.normalized_name or '', *aliases.get(partida.id, []),
                     (partida.code or '').lower()]
            if any(all(word in text for word in words) for text in texts):
                found.append((not (partida.normalized_name or '').startswith(words[0] if words
                              else ''), partida.name, partida.id))
        return self.browse([entry[2] for entry in sorted(found)[:limit]])

    def _construction_options(self):
        """Cada partida como la muestra la lista: la unidad primero y, debajo,
        su código y su sub-especialidad."""
        return [{
            'id': partida.id, 'name': partida.name, 'uom': partida.uom_id.name or '',
            'code': partida.code or '',
            'detail': ' · '.join(filter(None, [
                partida.code, partida.group_id.name or partida.specialty_account_id.name])),
            # Solo si le falta: las que se le pueden poner.
            'groups': [] if partida.group_id else partida._construction_group_choices(),
            'specialty': partida.specialty_account_id.name or '',
        } for partida in self]

    def _construction_group_choices(self):
        """Las sub-especialidades de su especialidad."""
        self.ensure_one()
        return [{'value': group.id, 'label': group.name}
                for group in self.env['construction.partida.group'].search([
                    ('company_id', '=', self.company_id.id),
                    ('specialty_account_id', '=', self.specialty_account_id.id)])]

    def _construction_complete_group(self, group, source):
        """Pone la sub-especialidad que falta; la que ya tiene no cambia.

        :param source: desde dónde, para el historial.
        """
        self.ensure_one()
        # sudo: quien presupuesta completa el dato sin administrar el catálogo.
        partida_sudo = self.sudo()
        self.env.cr.execute(SQL(
            'SELECT id FROM construction_partida WHERE id = %s FOR UPDATE', self.id))
        partida_sudo.invalidate_recordset(['group_id'])
        if partida_sudo.group_id:
            return False
        if group.id not in {choice['value'] for choice in self._construction_group_choices()}:
            raise UserError(self.env._(
                '«%s»: elija una sub-especialidad de su especialidad.', self.name))
        partida_sudo.write({'group_id': group.id})
        partida_sudo.message_post(body=self.env._(
            'Sub-especialidad «%(group)s» elegida desde %(origin)s.', group=group.name,
            origin=source))
        return True

    # ------------------------------------------------------------------
    # Alias
    # ------------------------------------------------------------------
    def _construction_add_alias(self, name, partner=None, origin='manual'):
        """Otro nombre de la partida, si aún no la nombra."""
        self.ensure_one()
        key = normalize_name(name)
        if not key or key == self.normalized_name:
            return self.env['construction.partida.alias']
        commercial = partner.commercial_partner_id if partner else self.env['res.partner']
        known = self.alias_ids.filtered(
            lambda a: normalize_name(a.name) == key
            and (not a.partner_id or a.partner_id == commercial))
        # sudo: quien cotiza guarda alias sin administrar el catálogo.
        return known[:1] or self.env['construction.partida.alias'].sudo().create({
            'partida_id': self.id, 'name': name.strip(), 'partner_id': commercial.id,
            'origin': origin}).sudo(False)

    # ------------------------------------------------------------------
    # La propuesta mientras se resuelve
    # ------------------------------------------------------------------
    def _construction_names(self):
        """Los nombres, ya normalizados, con que una fila la reconoce."""
        self.ensure_one()
        return {self.normalized_name} | {normalize_name(a.name) for a in self.alias_ids}

    def _construction_update_origin(self, item, qty, unit_cost):
        """El metrado y el costo que hoy tiene la fila que la propuso."""
        self.ensure_one()
        # sudo: lo escribe el sistema al validar la hoja de quien cotiza.
        partida_sudo = self.sudo()
        values = {'proposed_item': item or False, 'proposed_qty': qty or 0.0,
                  'proposed_unit_cost': unit_cost or 0.0}
        values = {key: value for key, value in values.items() if partida_sudo[key] != value}
        if values:
            partida_sudo.write(values)

    def _construction_correct(self, values):
        """Quien aprueba corrige nombre, unidad o especialidad: el nombre con
        que se propuso queda como alias y la fila se sigue reconociendo."""
        self.ensure_one()
        if self.state != 'proposed' or not self._construction_can_resolve():
            raise UserError(self.env._('Solo se corrige una partida por aprobar, en su turno.'))
        previous = self.name
        # sudo: corrige quien aprueba, aunque no administre el catálogo.
        self.sudo().write(values)
        if normalize_name(previous) != self.normalized_name:
            self._construction_add_alias(previous, self._construction_origin_partner(), 'sheet')

    @api.model
    def _construction_origin_proposals(self, origin):
        """Las propuestas que nacieron de esa cotización o de esa obra."""
        # sudo: quien cotiza mira las suyas, no las administra.
        return self.sudo().search([
            ('proposed_ref', '=', '%s,%s' % (origin._name, origin.id))],
            order='id desc').sudo(False)

    def _construction_is_for(self, name, uom):
        """¿Es la propuesta de una fila con ese nombre y esa unidad? Vale la
        unidad con que se propuso, aunque quien aprueba la haya corregido."""
        self.ensure_one()
        return normalize_name(name) in self._construction_names() and (
            not uom or same_unit(self.uom_id, uom)
            or bool(self.proposed_uom_id) and same_unit(self.proposed_uom_id, uom))

    def _construction_withdraw(self, reason):
        """Quien la propuso cambió su nombre o su unidad: ya no se pide."""
        for partida in self.filtered(lambda p: p.state == 'proposed'):
            # sudo: retira su propuesta quien cotiza, sin administrar el catálogo.
            partida.sudo().write({'state': 'archived'})
            partida._construction_close_activities(reason)
            partida.sudo().message_post(body=reason)

    def _construction_remind(self):
        """«Recordar a quien aprueba»: renueva la actividad de quien tiene el
        turno; no crea otra."""
        today = fields.Date.context_today(self)
        for partida in self.filtered(lambda p: p.state == 'proposed'):
            # sudo: la actividad es de quien aprueba.
            activities_sudo = partida._construction_turn_activities().sudo()
            activities_sudo.write({'date_deadline': today})
            activities_sudo.action_notify()
            partida.sudo().message_post(body=self.env._(
                'Recordatorio enviado a %s.', partida._construction_pending_who()))
        return True

    def _construction_turn_activities(self):
        """Gancho: las actividades de quien tiene el turno."""
        self.ensure_one()
        if not self.sudo().activity_ids:
            self._construction_notify_admins(self.env._(
                'Resolver la partida propuesta %s', self.name))
        return self.sudo().activity_ids

    # ------------------------------------------------------------------
    # Botones
    # ------------------------------------------------------------------
    def action_merge_here(self):
        """«Unir a esta», en la lista de parecidas de una propuesta."""
        self.ensure_one()
        proposal = self.browse(self.env.context.get('construction_merge_from')).exists()
        if not proposal:
            raise UserError(self.env._('Abra la partida propuesta para unirla.'))
        proposal.action_merge(self)
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': proposal.id,
                'view_mode': 'form', 'views': [(False, 'form')]}

    def action_open_proposed_origin(self):
        """La cotización o la obra que la propuso, con el permiso de quien la
        abre."""
        self.ensure_one()
        # sudo: solo para saber cuál es; se abre con el permiso del usuario.
        ref = self.sudo().proposed_ref
        if not ref:
            raise UserError(self.env._('La partida no viene de una cotización ni de una obra.'))
        self.env[ref._name].browse(ref.id).check_access('read')
        return {'type': 'ir.actions.act_window', 'res_model': ref._name, 'res_id': ref.id,
                'view_mode': 'form', 'views': [(False, 'form')]}


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_budget_chief_id = fields.Many2one(
        'res.users', string='Jefe de presupuestos', domain=[('share', '=', False)],
        help='Aprueba primero las partidas nuevas del catálogo. Puede corregir su nombre, su '
             'unidad y su especialidad.')
