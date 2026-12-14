# -*- coding: utf-8 -*-
"""Las hojas de la plantilla 5 siguen en uso hasta que alguien las actualice: los
recorridos y pruebas anteriores al paquete 14 (CR-112 y CR-113) las cubren."""
import base64
import json


def plan_sheet_5(project):
    """La hoja de planificación de la obra, como nacía con la plantilla 5."""
    document = project.env['documents.document'].search(
        [('construction_project_id', '=', project.id), ('construction_budget_role', '=', 'plan')])
    data = project.with_context(
        construction_plan_sheet=True)._construction_budget_spreadsheet_data(
            project.construction_sale_order_id, project)
    document.sudo().write({
        'construction_sheet_layout': 5, 'construction_plan_setup': False,
        'datas': base64.b64encode(json.dumps(data).encode())})
    return document
