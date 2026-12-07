# -*- coding: utf-8 -*-
"""Paquete 1.27, M127-08: la fabricación en bloque (paquete 1.26) pasa del
puente a «Planificación de obra: fabricación en bloque (mobiliario)»
(al_construction_planner_mrp_furniture).

Antes de cargar el puente sin ese código:

1. si la base tiene la vertical de mobiliario (al_construction_planner_furniture),
   el módulo nuevo queda «por instalar» y Odoo lo instala en la misma
   actualización;
2. los identificadores de datos de lo movido (modelos, campos, valores de
   selección, vistas, menús, acciones, grupos, accesos, reglas, actividades y
   datos) pasan al módulo nuevo. Así, al terminar, Odoo no borra los modelos ni
   las columnas que el puente ya no declara: los requerimientos, órdenes,
   despieces, piezas y costos quedan como están. Las vistas movidas, que ya no
   son del puente, no se combinan con las suyas hasta que el módulo nuevo las
   carga.

Sin la vertical de mobiliario (construcción por partidas) no se hace nada: esa
base no usó el 1.26."""
from odoo.tools import SQL

OLD = 'al_construction_planner_mrp'
NEW = 'al_construction_planner_mrp_furniture'

#: Modelos propios del código movido.
MODELS = (
    'construction.breakdown.assignment', 'construction.breakdown.column',
    'construction.breakdown.equivalence', 'construction.breakdown.load',
    'construction.breakdown.piece', 'construction.manufacturing.request.contract',
    'construction.manufacturing.request.event', 'construction.manufacturing.request.material',
    'construction.manufacturing.request.unit', 'construction.material.family',
)
#: Campos que el código movido agrega a modelos de otros módulos.
FIELDS = {
    'construction.manufacturing.request': ('assembly_requested_by', 'assembly_requested_date', 'breakdown_date', 'breakdown_remnants', 'breakdown_waste_pct', 'complement_ids', 'contract_ids', 'currency_id', 'cut_by_piece', 'cut_cost_difference', 'cut_requested_by', 'cut_requested_date', 'cut_rule', 'date_assembly', 'date_cut', 'event_ids', 'global_cut_id', 'has_incident', 'is_global', 'material_ids', 'piece_ids', 'unit_ids'),
    'mrp.production': ('construction_absorbed_by_id', 'construction_complement_reason', 'construction_complement_unit_ids', 'construction_cut_started', 'construction_is_complement', 'construction_is_global_cut'),
    'product.template': ('construction_plant_detail', 'construction_plant_name', 'construction_swatch_color'),
    'res.company': ('construction_breakdown_categ_id', 'construction_breakdown_min', 'construction_breakdown_required', 'construction_breakdown_suggest', 'construction_global_order', 'construction_urgent_picking_type_id', 'construction_use_breakdown'),
    'res.config.settings': ('construction_breakdown_categ_id', 'construction_breakdown_min', 'construction_breakdown_required', 'construction_breakdown_suggest', 'construction_global_order', 'construction_urgent_picking_type_id', 'construction_use_breakdown'),
    'stock.location': ('construction_short_name'),
    'stock.move': ('construction_request_unit_id', 'construction_source_production_id', 'construction_supply_hold', 'construction_supply_stage'),
    'stock.picking': ('construction_is_cut_delivery'),
    'stock.warehouse': ('construction_keeper_id', 'construction_pieces_keeper_id', 'construction_pieces_location_id'),
}
#: Registros de datos (XML y CSV) del código movido.
NAMES = (
    'access_construction_breakdown_assignment_manager',
    'access_construction_breakdown_assignment_planner',
    'access_construction_breakdown_assignment_stock',
    'access_construction_breakdown_assignment_viewer',
    'access_construction_breakdown_column_manager', 'access_construction_breakdown_column_user',
    'access_construction_breakdown_equivalence_manager',
    'access_construction_breakdown_equivalence_planner',
    'access_construction_breakdown_equivalence_stock',
    'access_construction_breakdown_equivalence_viewer',
    'access_construction_breakdown_piece_planner', 'access_construction_breakdown_piece_stock',
    'access_construction_breakdown_piece_viewer',
    'access_construction_manufacturing_request_event_planner',
    'access_construction_manufacturing_request_event_stock',
    'access_construction_manufacturing_request_event_viewer',
    'access_construction_manufacturing_request_unit_planner',
    'access_construction_manufacturing_request_unit_stock',
    'access_construction_manufacturing_request_unit_viewer',
    'access_construction_material_family_manager', 'access_construction_material_family_stock',
    'access_construction_mrp_request_contract_planner',
    'access_construction_mrp_request_contract_stock',
    'access_construction_mrp_request_contract_viewer',
    'access_construction_mrp_request_material_planner',
    'access_construction_mrp_request_material_stock',
    'access_construction_mrp_request_material_viewer', 'action_construction_breakdown_column',
    'action_construction_breakdown_equivalence', 'action_construction_cut_cost',
    'action_construction_material_family', 'action_construction_request_arrival',
    'action_construction_request_assembly', 'action_construction_request_cut',
    'action_construction_request_finished', 'action_construction_request_home',
    'action_construction_request_pieces', 'action_construction_request_prepare',
    'action_report_contract_sheet', 'action_report_package_label', 'action_report_prepare_list',
    'breakdown_column_materials_area', 'breakdown_column_materials_code',
    'breakdown_column_materials_cut_time', 'breakdown_column_materials_description',
    'breakdown_column_materials_length', 'breakdown_column_materials_order',
    'breakdown_column_materials_qty', 'breakdown_column_materials_site',
    'breakdown_column_materials_thickness', 'breakdown_column_materials_type',
    'breakdown_column_materials_unit', 'breakdown_column_materials_waste',
    'breakdown_column_materials_waste_pct', 'breakdown_column_materials_width',
    'breakdown_column_pieces_apartment', 'breakdown_column_pieces_area',
    'breakdown_column_pieces_drilling', 'breakdown_column_pieces_edge_a1',
    'breakdown_column_pieces_edge_a2', 'breakdown_column_pieces_edge_l1',
    'breakdown_column_pieces_edge_l2', 'breakdown_column_pieces_floor',
    'breakdown_column_pieces_furniture', 'breakdown_column_pieces_groove',
    'breakdown_column_pieces_length', 'breakdown_column_pieces_material',
    'breakdown_column_pieces_module', 'breakdown_column_pieces_opti_code',
    'breakdown_column_pieces_order', 'breakdown_column_pieces_piece_ref',
    'breakdown_column_pieces_piece_type', 'breakdown_column_pieces_qty',
    'breakdown_column_pieces_site', 'breakdown_column_pieces_thickness',
    'breakdown_column_pieces_width', 'construction_breakdown_assignment_company_rule',
    'construction_breakdown_column_view_list', 'construction_breakdown_equivalence_company_rule',
    'construction_breakdown_piece_company_rule',
    'construction_manufacturing_request_event_company_rule',
    'construction_manufacturing_request_unit_company_rule',
    'construction_manufacturing_request_view_form_global',
    'construction_material_family_view_list', 'construction_mrp_request_contract_company_rule',
    'construction_mrp_request_material_company_rule', 'construction_request_unit_view_list',
    'construction_request_unit_view_search', 'group_assembly_supervisor', 'group_plant_manager',
    'mail_activity_load_breakdown', 'mail_activity_material_short',
    'mail_activity_piece_incident', 'mail_activity_pieces_to_site',
    'mail_activity_prepare_accessories', 'mail_activity_prepare_material',
    'mail_activity_program_dispatch', 'mail_activity_receive_cut_pieces',
    'mail_activity_receive_pieces', 'mail_activity_request_excess', 'mail_activity_start_cut',
    'material_family_accessory', 'material_family_board', 'material_family_edge',
    'menu_mrp_breakdown_column', 'menu_mrp_breakdown_equivalence', 'menu_mrp_cut_cost',
    'menu_mrp_material_families', 'menu_mrp_request_assembly', 'menu_mrp_request_cut',
    'menu_stock_prepare_material', 'menu_stock_request_arrival', 'menu_stock_request_finished',
    'menu_stock_request_pieces', 'paperformat_package_label', 'product_template_view_form_plant',
    'project_project_view_form_production', 'report_contract_sheet', 'report_package_label',
    'report_prepare_list', 'res_config_settings_view_form_global_order',
    'stock_location_view_form_plant', 'stock_picking_view_form_prepare',
    'stock_warehouse_view_form_plant',
)


def _dotted(model):
    return model.replace('.', '_')


def migrate(cr, version):
    if not version:
        return
    cr.execute(SQL("SELECT state FROM ir_module_module WHERE name = %s",
                   'al_construction_planner_furniture'))
    row = cr.fetchone()
    if not row or row[0] not in ('installed', 'to upgrade'):
        return
    cr.execute(SQL("UPDATE ir_module_module SET state = 'to install' "
                   "WHERE name = %s AND state = 'uninstalled'", NEW))
    names = set(NAMES)
    prefixes = []
    for model in MODELS:
        names.add('model_' + _dotted(model))
        prefixes += ['field_%s__' % _dotted(model), 'selection__%s__' % _dotted(model),
                     'constraint_%s_' % _dotted(model)]
    for model, fnames in FIELDS.items():
        for fname in fnames:
            names.add('field_%s__%s' % (_dotted(model), fname))
            prefixes.append('selection__%s__%s__' % (_dotted(model), fname))
    like = SQL(' OR ').join(SQL("name LIKE %s", prefix.replace('_', r'\_') + '%')
                            for prefix in prefixes)
    cr.execute(SQL(
        "UPDATE ir_model_data SET module = %s WHERE module = %s AND (name IN %s OR %s)",
        NEW, OLD, tuple(names), like))
    # Las restricciones y las tablas de relación también dicen su módulo.
    cr.execute(SQL("SELECT id FROM ir_module_module WHERE name = %s", NEW))
    new_id = cr.fetchone()
    if new_id:
        for table in ('ir_model_constraint', 'ir_model_relation'):
            cr.execute(SQL(
                "UPDATE %s SET module = %s WHERE module = "
                "(SELECT id FROM ir_module_module WHERE name = %s) "
                "AND model IN (SELECT id FROM ir_model WHERE model IN %s)",
                SQL.identifier(table), new_id[0], OLD,
                tuple(model for model in MODELS)))
