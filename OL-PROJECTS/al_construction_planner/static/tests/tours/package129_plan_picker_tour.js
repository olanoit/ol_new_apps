/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.29, M129-06: el selector «Plan:» con la obra y la búsqueda. */
registry.category("web_tour.tours").add("al_construction_package129_plan_picker", {
    steps: () => [
        { content: "Cerrado dice la obra, el plan, la versión y el estado",
          trigger: ".o_cp_schedule_plan:contains(ALFA 129):contains( · v1 · Aprobado)" },
        { content: "Abrir la lista", trigger: ".o_cp_schedule_plan", run: "click" },
        { trigger: ".o_cp_plan_menu .o_cp_plan_project:contains(ZETA 129)" },
        { content: "La búsqueda recibe el foco", trigger: ".o_cp_plan_search:focus" },
        { content: "Buscar por obra", trigger: ".o_cp_plan_search", run: "edit zeta" },
        { trigger: ".o_cp_plan_menu:not(:has(.o_cp_plan_project:contains(ALFA 129)))" },
        { content: "Elegir el plan de la otra obra",
          trigger: ".o_cp_plan_menu .o_cp_plan_option", run: "click" },
        { trigger: ".o_cp_schedule_plan:contains(ZETA 129)" },
        { content: "Cerrada otra vez", trigger: ".o_cp_plan_picker:not(:has(.o_cp_plan_menu))" },
        { content: "Sin errores", trigger: "body:not(:has(.o_error_dialog))" },
    ],
});
