# -*- coding: utf-8 -*-
"""Paquete 32 de CREVAL, CR-236: guardar la ficha de la hoja como un APU nuevo
del catálogo, y lo que el Presupuestador ve de él.

La ficha se lee como la lee el envío, con lo que vale en ese momento: si el
simulador está en uso, con lo simulado. La vista previa arma el APU de verdad y
lo deshace, así dice lo mismo que se va a guardar."""
from odoo import api, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.al_construction_planner.models.common import AMOUNTS_GROUP

from .documents_document import COLUMNS
from .sheet_keys import key_marks
from .sheet_work import keyed_rows, text_of

BUDGETER_GROUP = 'al_construction_planner_spreadsheet.group_construction_budgeter'
#: Hasta aquí se muestran los motivos de un rechazo.
SHOWN = 5


class _Undo(Exception):
    """Deshace la vista previa."""


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _construction_apu_catalog(self):
        """Tiene catálogo de APU la compañía cuyo perfil abre la hoja de
        presupuesto y plan."""
        self.ensure_one()
        # sudo: quien presupuesta no lee los perfiles; solo qué hoja abren.
        profile_sudo = self.sudo().construction_profile_id
        return (profile_sudo.construction_spreadsheet_kind or 'budget') == 'budget'


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    def _construction_apu_menus(self):
        return super()._construction_apu_menus() + [
            'al_construction_planner_spreadsheet.menu_sale_apu_catalog']

    @api.model
    def _construction_feature_menus(self):
        return super()._construction_feature_menus() + [
            ('al_construction_planner_spreadsheet.menu_sale_apu_catalog',
             'al_construction_planner.group_planner_feature_recipes')]


class ConstructionExecutionTemplate(models.Model):
    _inherit = 'construction.execution.template'

    @api.model
    def _construction_hidden_amounts(self):
        """El Presupuestador ve el costo de los APU, como en su hoja."""
        if self.env.user.has_group(BUDGETER_GROUP):
            return set()
        return super()._construction_hidden_amounts()

    def _construction_set_amount_group(self, node):
        super()._construction_set_amount_group(node)
        _open_to_budgeter(node)


class ConstructionExecutionTemplateLine(models.Model):
    _inherit = 'construction.execution.template.line'

    @api.model
    def _construction_hidden_amounts(self):
        if self.env.user.has_group(BUDGETER_GROUP):
            return set()
        return super()._construction_hidden_amounts()

    def _construction_set_amount_group(self, node):
        super()._construction_set_amount_group(node)
        _open_to_budgeter(node)


def _open_to_budgeter(node):
    """El grupo de montos o el Presupuestador, en el nodo o en el que lo
    envuelve."""
    for place in (node, node.getparent()):
        if place is not None and place.get('groups') == AMOUNTS_GROUP:
            place.set('groups', '%s,%s' % (AMOUNTS_GROUP, BUDGETER_GROUP))
            return


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    def _construction_catalog_document(self):
        """La hoja con el permiso de guardar en el catálogo."""
        self.ensure_one()
        self.check_access('read')
        user = self.env.user
        if self.construction_sheet_kind != 'budget':
            raise UserError(self.env._('Esta hoja no tiene fichas de APU.'))
        if self.env['construction.execution.template'].has_access('create'):
            return self
        if not user.has_group(BUDGETER_GROUP):
            raise AccessError(self.env._(
                'Guardar un APU en el catálogo es de quien presupuesta o planifica.'))
        self._construction_order().check_access('read')
        # sudo: el presupuestador agrega un APU nuevo desde su hoja; no puede
        # crearlo, cambiarlo ni archivarlo por otra vía.
        return self.sudo()

    def _construction_catalog_card(self, sheets, code):
        """``(asistente, libro, ficha)`` de la ficha ``code``: solo ella, para
        que un error de otra no impida guardarla."""
        marks = key_marks(sheets)

        def own(name, key):
            first = marks.get((name, 'first:block'), 0)
            rows = [row for row in keyed_rows(sheets, name) if text_of(row.get(key)) == code]
            # Con el mismo código manda la ficha, no el del catálogo (CR-233).
            return [row for row in rows if row['_row'] >= first] or rows
        apus, lines = own('APU', 'code')[:1], own('APU_DETALLE', 'apu')
        used = {text_of(line.get('code')) for line in lines} - {''}
        supplies = {text_of(row.get('code')): row for row in keyed_rows(sheets, 'INSUMOS')
                    if text_of(row.get('code')) in used}
        card = next((row for row in keyed_rows(sheets, 'ARMAR APU')
                     if text_of(row.get('code')) == code), {})
        if not apus or not used:
            raise UserError(self.env._(
                'La ficha no tiene recursos: complétela antes de guardarla en el catálogo.'))

        def table(name, rows):
            keys = [key for key, _aliases, _required in COLUMNS[name]]
            return [keys] + [[row.get(key, '') for key in keys] for row in rows]
        order = self._construction_order()
        wizard = self.env['construction.budget.book.wizard'].new({'sale_order_id': order.id})
        book, errors, _warnings = wizard._parse(sheets={
            'APU': table('APU', apus), 'APU_DETALLE': table('APU_DETALLE', lines),
            'INSUMOS': table('INSUMOS', supplies.values()), 'PRESUPUESTO': table('PRESUPUESTO', [])})
        if errors:
            raise UserError(self.env._(
                'Corrija la ficha antes de guardarla:\n%s',
                '\n'.join(message for _sheet, _row, _column, message in errors[:SHOWN])))
        sold = next((row for row in keyed_rows(sheets, 'PRESUPUESTO')
                     if text_of(row.get('apu')) == code), {})
        return wizard, book, dict(
            book['apus'][code], own_name=text_of(card.get('apu_name')),
            partida=text_of(sold.get('partida_catalog')))

    def _construction_catalog_defaults(self, wizard, apu):
        """Código, nombre y partida que se proponen, y el APU base."""
        Template = self.env['construction.execution.template']
        Partida = self.env['construction.partida']
        company = wizard.company_id
        base = wizard._library_recipe(apu.get('base'))
        partida = Partida
        if apu['partida']:
            code = apu['partida'].split(' · ')[-1].strip()
            partida = Partida.search([
                ('company_id', '=', company.id), ('code', '=', code)], limit=1)
        return base, {
            'code': Template._construction_next_code(company, base.code),
            'name': apu['own_name'] or base.name or apu['name'],
            'partida_id': (partida or base.construction_partida_id).id}

    def _construction_catalog_create(self, wizard, book, apu, base, values):
        Template = self.env['construction.execution.template']
        company = wizard.company_id
        code, name = (values.get('code') or '').strip(), (values.get('name') or '').strip()
        if not code or not name:
            raise UserError(self.env._('Escriba el código y el nombre del APU.'))
        if Template.with_context(active_test=False).search_count(
                Template._construction_catalog_domain(company) + [('code', '=', code)], limit=1):
            raise UserError(self.env._(
                'Ya hay un APU %s en el catálogo: elija otro código.', code))
        products, activities = wizard._apply_insumos(book)
        lines = wizard._recipe_line_vals(book, apu, products, activities)
        template = Template.create({
            'code': code, 'name': name, 'company_id': company.id,
            'uom_id': (apu['uom'] or base.uom_id).id or Template._fields['uom_id'].default(
                Template).id,
            'construction_base_id': base.id, 'execution_mode': apu['mode'],
            'construction_partida_id': values.get('partida_id') or False,
            'source_ref': self.name,
            'line_ids': [(0, 0, line) for line in lines]})
        # El catálogo usa el costo vigente. Un recurso sin costo en Odoo
        # conserva el precio de la ficha: sin él, el APU valdría de menos.
        for line in template.line_ids:
            if line.price_unit and line._construction_default_cost():
                line.write({'price_unit': 0.0, 'line_currency_id': False})
        return template

    def construction_catalog_preview(self, sheets, code):
        """Lo que muestra «Guardar APU en el catálogo…»; no escribe nada."""
        document = self._construction_catalog_document()
        wizard, book, apu = document._construction_catalog_card(sheets, text_of(code))
        base, values = document._construction_catalog_defaults(wizard, apu)
        result = dict(values, company_id=wizard.company_id.id, base=base.code or '')
        try:
            with self.env.cr.savepoint():
                template = document._construction_catalog_create(wizard, book, apu, base, values)
                currency = template.currency_id
                result.update(
                    uom=template.uom_id.name,
                    cost=currency.format(template.amount_unit),
                    base_cost=currency.format(base.amount_unit) if base else '',
                    rows=template._construction_differences(base) if base else [])
                raise _Undo
        except _Undo:
            pass
        return result

    def construction_catalog_save(self, sheets, code, values):
        """Crea el APU nuevo. El base y la ficha no cambian."""
        document = self._construction_catalog_document()
        wizard, book, apu = document._construction_catalog_card(sheets, text_of(code))
        base, _values = document._construction_catalog_defaults(wizard, apu)
        template = document._construction_catalog_create(wizard, book, apu, base, values)
        template.message_post(body=self.env._(
            'Guardado desde la hoja «%(sheet)s» (ficha %(code)s).', sheet=self.name, code=code))
        return {'id': template.id, 'name': template.display_name}
