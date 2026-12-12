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
