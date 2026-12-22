/** @odoo-module **/

import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");
const field = (name) => `.o_field_widget[name=${name}]`;

/** CR-160 y CR-161: el modo «Tareas» con un cronograma de Project cargado. */
tours.add("al_planner_creval20_schedule", {
    steps: () => [
        { trigger: ".o_cp_term:contains(Fin programado 14/08/2026)" },
        { trigger: ".gantt_grid_head_cp_preds" },
        { trigger: ".gantt_row:contains(Movilización)" },
        { trigger: ".gantt_task_link.algantt-link-0" },
        { trigger: ".o_cp_legend:contains(Movida por la última acción)" },
        { trigger: ".o_cp_view", run: "select levels" },
        { trigger: "body:not(:has(.gantt_row:contains(Movilización)))" },
    ],
});

/** CR-164: la abreviatura que falta se escribe en la cotización. */
tours.add("al_planner_creval21_code", {
    steps: () => [
        { trigger: `${field("construction_site_code")}:contains(-?)` },
        { trigger: `${field("construction_client_abbreviation")} input`, run: "edit zzt" },
        { trigger: ".o_form_button_save", run: "click" },
        { trigger: `${field("construction_site_code")}:contains(-ZZT)` },
        { trigger: `body:not(:has(${field("construction_client_abbreviation")} input))` },
    ],
});
