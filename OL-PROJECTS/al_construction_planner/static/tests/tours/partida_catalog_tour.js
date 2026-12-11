/** @odoo-module **/
/**
 * Pruebas de pantalla del paquete 10 de CREVAL: el catálogo de partidas
 * (CR-84) y el asistente «Pasar al catálogo» (CR-73).
 */
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("al_construction_partida_catalog", {
    steps: () => [
        { trigger: ".o_list_view .o_group_header:contains('Arquitectura')", content: "Agrupado por especialidad principal" },
        { trigger: ".o_list_view .o_group_header:contains('Arquitectura')", run: "click" },
        { trigger: ".o_list_view .o_group_header:contains('Tabiquería')", run: "click" },
        { trigger: ".o_data_row:contains('Tabique tipo 1') td:contains('ARQ-0001')", content: "Código del catálogo" },
        { trigger: ".o_data_row:contains('Tabique acústico doble placa') td[name='name']", run: "click" },
        { trigger: ".o_form_view .o_statusbar_status .o_arrow_button_current:contains('Propuesta')", content: "Propuesta" },
        { trigger: ".o_form_view .o_notebook button.nav-link:contains('Alias')", run: "click" },
        { trigger: ".o_form_view .o_notebook button.nav-link:contains('Usada en')", run: "click" },
        { trigger: ".o_form_view button[name='action_approve']", run: "click" },
        { trigger: ".o_form_view .o_statusbar_status .o_arrow_button_current:contains('Aprobada')", content: "Aprobada" },
        { trigger: ".o_form_view .o_field_widget[name='code'] input:value(ARQ-0003), .o_form_view .o_field_widget[name='code']:contains('ARQ-0003')", content: "Código definitivo" },
    ],
});

registry.category("web_tour.tours").add("al_construction_catalog_migration", {
    steps: () => [
        { trigger: ".o_form_view button[name='action_construction_catalog_migration']", run: "click" },
        { trigger: ".modal .o_construction_catalog_migration .o_field_one2many[name='level_ids'] .o_data_row", content: "Niveles" },
        { trigger: ".modal footer button[name='action_next']", run: "click" },
        { trigger: ".modal .o_field_one2many[name='group_review_ids'] .o_data_row", content: "Grupos por revisar" },
        { trigger: ".modal .o_field_one2many[name='group_review_ids'] .o_data_row button[name='action_confirm']", run: "click" },
        { trigger: ".modal .o_field_widget[name='review_count']:contains('0')", content: "Sin grupos por revisar" },
        { trigger: ".modal footer button[name='action_next']", run: "click" },
        { trigger: ".modal .o_field_widget[name='summary_html'] table", content: "Qué se actualiza" },
        { trigger: ".modal footer button[name='action_apply']", run: "click" },
        { trigger: ".modal-footer .btn-primary:contains('Aceptar'), .modal-footer .btn-primary:contains('Ok')", run: "click" },
        { trigger: "body:not(:has(.o_construction_catalog_migration))", content: "Paso hecho" },
    ],
});
