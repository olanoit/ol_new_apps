/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Paquete 1.27, M127-07: «Ver por» en la vista de trabajo (jefe de planta) y
 * el filtro «Tipo de ambiente» del árbol de recursos (jefatura de proyectos).
 */
registry.category("web_tour.tours").add("al_construction_package127_view_by", {
    steps: () => [
        { trigger: ".o_main_navbar", run: async () => {
            const { menu } = odoo.__WOWL_DEBUG__.root.env.services;
            await menu.selectMenu(menu.getApps().find((app) => app.xmlid === "mrp.menu_mrp_root"));
        } },
        { trigger: "[data-column=order] .o_rw_card:contains(Piso 3) button:contains(Pedir para corte)", run: "click" },
        { trigger: ".o_rw_work .o_rw_site:contains(Piso 3)" },
        { trigger: ".o_rw_expand:contains(Desplegar todo)", run: "click" },
        { trigger: ".o_rw_navitem:contains(Closet 2)" },
        { content: "Ver por tipo de ambiente", trigger: ".o_rw_viewby button[data-view=type]", run: "click" },
        { trigger: ".o_rw_navgroup[data-key='type:kitchen'] .o_rw_navname:contains(Cocinas)", run: "click" },
        { trigger: ".o_rw_level:contains(Cocinas)" },
        { trigger: ".o_rw_navgroup[data-key='type:kitchen'] .o_rw_caret", run: "click" },
        { trigger: ".o_rw_navitem:contains(Dpto 302)" },
        { content: "La elección se recuerda en la sesión", trigger: ".o_rw_viewby", run: async () => {
            const { action } = odoo.__WOWL_DEBUG__.root.env.services;
            await action.doAction("al_construction_planner_mrp_furniture.action_construction_request_home",
                { clearBreadcrumbs: true });
        } },
        { trigger: "[data-column=order] .o_rw_card:contains(Piso 3) button:contains(Pedir para corte)", run: "click" },
        { trigger: ".o_rw_viewby button[data-view=type].o_rw_on" },
    ],
});

registry.category("web_tour.tours").add("al_construction_package127_resource_filter", {
    steps: () => [
        { trigger: ".o_main_navbar", run: async () => {
            await odoo.__WOWL_DEBUG__.root.env.services.action.doAction(
                "al_construction_planner.action_construction_plan_tree", { clearBreadcrumbs: true });
        } },
        { trigger: ".o_cp_tree_row[data-name='Piso 3']" },
        { trigger: ".o_cp_toolbar .dropdown-toggle:contains(Filtros)", run: "click" },
        { trigger: ".o_cp_filters .o_cp_space_types:contains(Tipo de ambiente)" },
        { trigger: ".o_cp_filters label[data-type=kitchen] input", run: "click" },
        { trigger: ".o_cp_toolbar .dropdown-toggle .badge:contains(1)" },
        { trigger: ".o_cp_tree_row[data-name='Piso 3'] .o_cp_check", run: "click" },
        { content: "El resumen dice el tipo",
          trigger: ".o_cp_summary:contains(Piso 3 · Cocinas):contains(2 ambientes)" },
    ],
});
