/** @odoo-module **/

import { registry } from "@web/core/registry";

const ROW = '.o_cp_home_portfolio tbody tr.o_cp_home_row:contains("Obra MOMEN ingresos")';

/**
 * Paquete 7 de CREVAL, CR-59 y CR-65: el Inicio abre en «En ejecución» con el
 * total de la cartera y una fila por obra (paquete 23, CR-175); la favorita queda primera con
 * cualquier orden; tocar la obra abre su ficha.
 */
registry.category("web_tour.tours").add("al_construction_planner_portfolio", {
    steps: () => [
        { trigger: ".o_cp_home_tab_execution.active" },
        { trigger: ".o_cp_home_total [data-item=sale] .o_cp_home_executed" },
        { trigger: ".o_cp_home_bh_month .o_cp_home_month" },
        { trigger: `${ROW} [data-item=physical] .o_cp_home_budget` },
        { trigger: ".o_cp_home_pending .o_cp_home_pending_total" },
        { trigger: `${ROW} .o_cp_home_star`, run: "click" },
        { trigger: `${ROW} .o_cp_home_star .fa-star.text-warning` },
        { trigger: '.o_cp_home_portfolio tbody tr:first-child:contains("Obra MOMEN ingresos")' },
        { trigger: ".o_cp_home_sort", run: "click" },
        { trigger: ".o_cp_home_sort_late", run: "click" },
        { trigger: '.o_cp_home_portfolio tbody tr:first-child:contains("Obra MOMEN ingresos")' },
        { trigger: ".o_cp_home_f_favorites", run: "click" },
        { trigger: '.o_cp_home_portfolio tbody:not(:has(tr.o_cp_home_row:not(:contains("Obra MOMEN ingresos"))))' },
        { trigger: `${ROW} a.o_cp_home_work`, run: "click" },
        { trigger: ".o_cp_indicator_sheet h4:contains(Obra MOMEN ingresos)" },
    ],
});
