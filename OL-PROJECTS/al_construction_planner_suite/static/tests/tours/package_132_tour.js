/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.32, M132-06: el metrado se aprueba desde su formulario. */
registry.category("web_tour.tours").add("al_planner_132_measurement", {
    steps: () => [
        { trigger: "td[name=excess_pct]:contains(15.0)" },
        { trigger: "td[name=excess_pct]:contains(5.0)" },
        { trigger: ".o_field_widget[name=construction_approval_todo]:contains(Tramo 1 de 1)" },
        { trigger: "button[name=action_view_construction_approvals]:contains(Tramo 1 de 1)", run: "click" },
        { trigger: "button[name=action_open_construction_origin]", run: "click" },
        { trigger: ".o_statusbar_buttons button[name=action_construction_approve]", run: "click" },
        { trigger: ".o_statusbar_status .o_arrow_button_current[data-value=approved]" },
    ],
});

/** M132-06: la meta se rechaza con motivo desde su formulario. */
registry.category("web_tour.tours").add("al_planner_132_target", {
    steps: () => [
        { trigger: "button[name=action_view_construction_approvals]:contains(Tramo 1 de 1)" },
        { trigger: ".o_field_widget[name=construction_approval_todo]:contains(Tramo 1 de 1)" },
        { trigger: ".o_statusbar_buttons button[name=action_construction_approve]" },
        { trigger: ".o_statusbar_buttons button[name=action_construction_refuse]", run: "click" },
        { trigger: ".modal .o_field_widget[name=reason] textarea", run: "edit Revisar el corte" },
        { trigger: ".modal button[name=action_refuse]", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_statusbar_status .o_arrow_button_current[data-value=draft]" },
    ],
});

/** M132-07: la bandeja abre el documento, aprueba y rechaza por fila, y
 * aprueba en bloque. */
const row = (text) => `.o_data_row:contains(${text})`;
registry.category("web_tour.tours").add("al_planner_132_inbox", {
    steps: () => [
        { trigger: ".o_group_header:contains(Aprobación de obra)", run: "click" },
        { trigger: `${row("11/2026")} td[name=construction_todo]:contains(Tramo 1 de 1)` },
        { trigger: `${row("11/2026")} td[name=construction_origin_name] a`, run: "click" },
        { trigger: ".o_form_view .o_field_widget[name=amount_proposed]" },
        { trigger: ".breadcrumb-item a:contains(Por revisar)", run: "click" },
        { trigger: `${row("11/2026")} button[name=action_approve]`, run: "click" },
        { trigger: `.o_list_view:not(:has(${row("11/2026")}))` },
        { trigger: `${row("12/2026")} button[name=action_construction_refuse]`, run: "click" },
        { trigger: ".modal .o_field_widget[name=reason] textarea", run: "edit Revisar" },
        { trigger: ".modal button[name=action_refuse]", run: "click" },
        { trigger: `body:not(:has(.modal)) .o_list_view:not(:has(${row("12/2026")}))` },
        { trigger: `${row("01/2027")} .o_list_record_selector input`, run: "click" },
        { trigger: ".o_cp_action_menus button:contains(Acciones), .o_cp_action_menus button:has(.fa-cog)", run: "click" },
        { trigger: ".o-dropdown-item:contains(/^Aprobar$/)", run: "click" },
        { trigger: ".o_nocontent_help, .o_view_nocontent" },
    ],
});
