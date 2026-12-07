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
        { trigger: ".o_rw_work .o_rw_title:contains(Piso 3)" },
        { content: "Por departamento: los closets juntos",
          trigger: ".o_rw_node.o_rw_type:contains(Closets):contains(2 modelos)" },
        { trigger: ".o_rw_node:not(.o_rw_type):contains(Closet 2):contains(modelo CL01B)" },
        { content: "Ver por tipo de ambiente", trigger: ".o_rw_viewby button[data-view=type]", run: "click" },
        { trigger: ".o_rw_node[data-key='type:kitchen']:contains(Cocinas):contains(en 2 departamentos)", run: "click" },
        { trigger: ".o_rw_panel h4:contains(Cocinas de todo el Piso 3)" },
        { trigger: ".o_rw_node:contains(Cocina · Dpto 302)" },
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
