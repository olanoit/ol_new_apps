/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.30, M130-03: árbol y asistente de la obra sin plan de recursos. */
registry.category("web_tour.tours").add("al_construction_package130_without_plan", {
    steps: () => [
        { trigger: ".o_main_navbar", run: async () => {
            const { action, orm } = odoo.__WOWL_DEBUG__.root.env.services;
            const [site] = await orm.searchRead("project.project",
                [["name", "=", "Obra sin receta (test 1.30)"]], ["id"]);
            await action.doAction(await orm.call("project.project",
                "action_construction_open_tree", [[site.id]]), { clearBreadcrumbs: true });
        } },
        { content: "Selector sin plan", trigger: ".o_cp_plan_select:has(option[value=site]:contains(Sin plan de recursos))" },
        { content: "Veredicto", trigger: ".o_cp_site_verdict:contains(Opera con autorización)" },
        { trigger: ".o_cp_tree_row[data-name='Piso 3'] .o_cp_check", run: "click" },
        { content: "Muebles elegidos", trigger: ".o_cp_summary_site:contains(elegidos)" },
        { content: "Qué activa lo demás",
          trigger: ".o_cp_site_note:contains(Compra, contratas y avance se activan con un plan de recursos)" },
        { content: "Una sola acción",
          trigger: ".o_cp_action_rows:not(:has(button:not([data-xmlid='al_construction_planner_mrp.action_plan_production_wizard'])))" },
        { trigger: ".o_cp_action_rows button[data-xmlid='al_construction_planner_mrp.action_plan_production_wizard']", run: "click" },
        { content: "Resumen", trigger: ".modal .o_cp_fabrication_summary .o_cp_sum_total:contains(4)" },
        { content: "Corte y armado", trigger: ".modal .o_cp_fab_assembly:contains(2):contains(corte y armado)" },
        { content: "Solo corte", trigger: ".modal .o_cp_fab_cut:contains(2):contains(solo corte)" },
        { content: "Se crea al emitir", trigger: ".modal .o_data_row td:contains(Se crea al emitir)" },
        { content: "Fabricación", trigger: ".modal .o_data_row td:contains(Corte y armado)" },
        { content: "Fabricación", trigger: ".modal .o_data_row td:contains(Solo corte)" },
        { content: "Sin presupuesto", trigger: ".modal .o_cp_no_budget_note:contains(Sin presupuesto: el exceso solo avisa)" },
        { content: "Sin lista", trigger: ".modal .o_cp_fabrication_summary:contains(Sin lista de materiales: el material se registra a mano)" },
        { content: "Sin errores", trigger: "body:not(:has(.o_error_dialog))" },
    ],
});
