# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-219: la contrata que se sugiere en «Asignar
contrata…» de las hojas de presupuesto y de planificación."""
from odoo import models

from odoo.addons.al_construction_planner.models.common import norm

# Cuántas partidas anteriores se miran para sugerir.
HISTORY_LIMIT = 2000


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    def construction_contract_choices(self, partidas):
        """Las contratas que se pueden elegir y la sugerida para cada partida.

        :param partidas: ``[{'item', 'catalog', 'specialty'}]``: el código de la
            partida del catálogo y el nombre de su especialidad en la hoja.
        :return: ``{'services': ['servicio · código'], 'suggested': {ítem:
            {'service', 'origin': 'partida' | 'specialty'}}}``.
        """
        self.ensure_one()
        self.check_access('read')
        order = self._construction_order()
        order.check_access('read')
        # sudo: quien cotiza ve qué contrata usó la compañía en otras obras, sin
        # abrir esas cotizaciones ni sus planes; solo sale el servicio.
        order_sudo = order.sudo()
        company = order_sudo.company_id or self.env.company
        Project_sudo = self.env['project.project'].sudo().with_company(company)
        services = [row[0] for row in Project_sudo._construction_service_rows(
            company.sudo(), Project_sudo._construction_resource_rows(company.sudo(), {}))]
        by_code = {service.split(' · ')[-1]: service for service in services}
        by_partida, by_specialty = {}, {}
        history = self._construction_contract_history(company)
        if company._construction_contract_codes() is None:
            # Sin categoría, también las que la compañía ya usó: una contrata sin
            # análisis de precios unitarios no figura entre los servicios.
            used = {code for code, _partida, _specialty in history} - set(by_code)
            for code, name in Project_sudo._construction_contract_names(company, used).items():
                by_code[code] = '%s · %s' % (name, code)
                services.append(by_code[code])
        for code, partida, specialty in history:
            if code not in by_code:
                continue
            if partida:
                by_partida.setdefault(partida, by_code[code])
            for name in specialty:
                by_specialty.setdefault(name, by_code[code])
        suggested = {}
        for partida in partidas:
            service = by_partida.get(partida.get('catalog') or False)
            origin = 'partida'
            if not service:
                service, origin = by_specialty.get(norm(partida.get('specialty') or '')), \
                    'specialty'
            if service:
                suggested[partida['item']] = {'service': service, 'origin': origin}
        return {'services': services, 'suggested': suggested}

    def _construction_contract_history(self, company):
        """[(código de la contrata, código de la partida del catálogo,
        {especialidades})] de las cotizaciones y los planes de la compañía, de lo
        último a lo primero."""
        # sudo: ver ``construction_contract_choices``.
        lines_sudo = self.env['sale.order.line'].sudo().search([
            ('construction_contract_code', '!=', False), ('company_id', '=', company.id),
            ('order_id.state', '!=', 'cancel')], order='write_date desc, id desc',
            limit=HISTORY_LIMIT)
        used = []
        for line in lines_sudo:
            partida = line.construction_catalog_partida_id
            path = line.construction_budget_path or []
            used.append((line.write_date, line.construction_contract_code, partida.code,
                         {norm(name) for name in (partida.specialty_account_id.name,
                                                  path[0][1] if path else '') if name}))
        # Lo que se asignó después, en la planificación de la obra.
        plans_sudo = self.env['construction.resource.plan.line'].sudo().search([
            ('resource_type', '=', 'contract'), ('activity_id', '!=', False),
            ('task_id.sale_line_id', '!=', False), ('plan_id.company_id', '=', company.id)],
            order='create_date desc, id desc', limit=HISTORY_LIMIT)
        for line in plans_sudo:
            sold = line.task_id.sale_line_id
            partida = sold.construction_catalog_partida_id
            path = sold.construction_budget_path or []
            used.append((line.create_date, line.activity_id.code, partida.code,
                         {norm(name) for name in (partida.specialty_account_id.name,
                                                  path[0][1] if path else '') if name}))
        used.sort(key=lambda entry: entry[0], reverse=True)
        return [entry[1:] for entry in used]
