/** @odoo-module **/

import { registry } from "@web/core/registry";

const row = (text) => `.o_data_row:contains(${text})`;

/** Paquete 14 de CREVAL, CR-121, CR-124 y CR-125: desde «Por aprobar» abre el
 * cambio de otra obra, lo valida y vuelve a su bandeja, ya sin él. */
registry.category("web_tour.tours").add("al_planner_creval14_inbox", {
    steps: () => [
        { trigger: `${row("Obra MOMEN")} td[name=construction_document_type]`, run: "click" },
        { trigger: ".o_form_view button[name=validate_tier]", run: "click" },
        { trigger: `.o_list_view:not(:has(${row("Obra MOMEN")})), .o_view_nocontent` },
    ],
});

/** CR-121: «Solicitar aprobación» en el formulario del cambio. */
registry.category("web_tour.tours").add("al_planner_creval14_request", {
    steps: () => [
        {
            trigger: ".o_form_view button[name=action_construction_request_approval]",
            run: "click",
        },
        { trigger: ".o_form_view:contains(Pendiente de aprobación por)" },
        {
            trigger:
                ".o_form_view:not(:has(button[name=action_construction_request_approval])):not(:has(button[name=action_approve]))",
        },
    ],
});
