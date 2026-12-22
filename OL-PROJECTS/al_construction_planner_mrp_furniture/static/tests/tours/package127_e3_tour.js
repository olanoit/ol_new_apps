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
        { content: "Se escribe en la tabla", trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_qty_input", run: "edit 8 && press Enter" },
        { trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_more_qty:contains(+1)" },
        { trigger: ".o_rw_label:contains(Excede el plan)" },
    ],
});
