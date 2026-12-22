/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.31, M131-01: el encargado de armado ve el corte en lectura y
 * pide lo suyo. */
registry.category("web_tour.tours").add("al_construction_package131_heads", {
    steps: () => [
        { trigger: ".o_main_navbar", run: async () => {
            const { menu } = odoo.__WOWL_DEBUG__.root.env.services;
            await menu.selectMenu(menu.getApps().find((app) => app.xmlid === "mrp.menu_mrp_root"));
        } },
        { trigger: ".o_rw_card:contains(Piso 3) .o_rw_part:contains(Tu parte: Armado)" },
        { trigger: ".o_rw_card:contains(Piso 3) button", run: "click" },
        { content: "Abre en su parte", trigger: "[data-tab=assembly].o_rw_on" },
        { trigger: "[data-tab=cut]", run: "click" },
        { trigger: ".o_rw_readonly" },
        { content: "Sin botones de corte", trigger: ".o_rw_work:not(:has(.o_rw_mainbtn)):not(:has(.o_rw_qty_input))" },
        { trigger: "[data-tab=assembly]", run: "click" },
        { trigger: ".o_rw_mainpanel:not(:has(.o_rw_readonly))" },
        { trigger: ".o_rw_mainbtn[data-action=assembly]", run: "click" },
        { trigger: ".o_rp select", run: "selectByLabel Contrata A (test)" },
        { trigger: ".o_rp .o_rp_confirm:enabled", run: "click" },
        { trigger: "body:not(:has(.o_rp)) .o_rw_work:not(:has(.o_rw_mainbtn[data-action=assembly]))" },
    ],
});
