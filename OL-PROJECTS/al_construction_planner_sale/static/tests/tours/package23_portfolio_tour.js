/** @odoo-module **/

import { registry } from "@web/core/registry";

const OFFICE = "SO41-26-ZZA Oficina 306";
const ROW = `.o_cp_home_portfolio tbody tr.o_cp_home_row:contains("${OFFICE}")`;
const openOption = (key) => [
    { trigger: `${ROW} .o_cp_home_more`, run: "click" },
    { trigger: `.o_cp_home_open_${key}`, run: "click" },
];
const goBack = (trigger) => [
    { trigger, run: () => window.history.back() },
    { trigger: ROW },
];

/**
 * Paquete 23 de CREVAL, CR-175 a CR-177, en el cliente web: la cartera, la
 * ficha con las mismas señales, cada pantalla del menú «⋯» y el pendiente que
 * abre su lista. Las cifras se comprueban en `home_portfolio.test.js`.
 */
registry.category("web_tour.tours").add("al_planner_p23_portfolio", {
    steps: () => [
        { trigger: '.o_cp_home_total:contains("4 obras en ejecución")' },
        { trigger: `${ROW}:contains("Vencida hace 161 d · Sin costo programado")` },
        { trigger: `${ROW} a.o_cp_home_work`, run: "click" },
        { trigger: '.o_cp_is_signals:contains("Vencida hace 161 d · Sin costo programado")' },
        ...goBack(".o_cp_is_header .o_cp_dot_amber"),
        ...openOption("sheet"),
        ...goBack(`.o_cp_indicator_sheet h4:contains("${OFFICE}")`),
        ...openOption("report"),
        ...goBack("body:not(:has(.o_cp_home)) .o_action"),
        ...openOption("plan"),
        ...goBack(".o_form_view .o_field_widget[name=project_id]"),
        ...openOption("schedule"),
        ...goBack("body:not(:has(.o_cp_home)) .o_action"),
        { trigger: ".o_cp_home_item[data-area=revenue]", run: "click" },
        { trigger: ".o_list_view, .o_kanban_view" },
    ],
});
