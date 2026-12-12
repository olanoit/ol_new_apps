/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.32, M132-01: la tabla de rutas desde Aprobaciones. */
registry.category("web_tour.tours").add("al_approval_route_menu", {
    steps: () => [
        { trigger: "button[data-menu-xmlid='approvals.approvals_menu_config']", run: "click" },
        { trigger: ".dropdown-item[data-menu-xmlid='al_approval_route.menu_approval_routes']", run: "click" },
        { trigger: ".o_breadcrumb:contains(Rutas de aprobación)" },
        { trigger: ".o_group_header:contains(Plan de recursos)", run: "click" },
        { trigger: ".o_data_row td[name=name]:contains(Plan: jefatura)", run: "click" },
        { trigger: ".o_form_view .o_field_widget[name=replaces_previous]" },
    ],
});
