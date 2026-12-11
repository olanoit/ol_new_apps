/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.27, M127-03: registro manual desde la orden impresa. */
registry.category("web_tour.tours").add("al_construction_package127_manual", {
    steps: () => [
        { trigger: ".o_main_navbar", run: async () => {
            const { menu } = odoo.__WOWL_DEBUG__.root.env.services;
            await menu.selectMenu(menu.getApps().find((app) => app.xmlid === "mrp.menu_mrp_root"));
        } },
        { trigger: "[data-column=analysis] .o_rw_card:contains(Piso 3) button:contains(Analizar y aprobar)", run: "click" },
        { content: "Sin despiece en la compañía: botón propio", trigger: ".o_rw_go button.o_rw_manual:contains(Registrar a mano)", run: "click" },
        { trigger: ".o_rw_manual_bar:contains(Registrando el material real desde la orden impresa de OptiPlanning)" },
        { trigger: ".o_rw_panel_seg button[data-tab=material].o_rw_on" },
        { trigger: ".o_rw_row:contains(Melamina blanca) .o_rw_stepper input", run: "edit 8 && press Enter" },
        { trigger: ".o_rw_row:contains(Melamina blanca) .o_rw_stepper input:value(8.00)" },
        { trigger: ".o_rw_manual_done", run: "click" },
        { trigger: ".o_rw:not(:has(.o_rw_manual_bar))" },
        { trigger: ".o_rw_panel_seg button[data-tab=versus]", run: "click" },
        { trigger: ".o_rw_tagok:contains(Real: registrado a mano hoy)" },
        { trigger: ".o_rw_vs:contains(Melamina blanca) .o_rw_red:contains(+14.3 %)" },
    ],
});
