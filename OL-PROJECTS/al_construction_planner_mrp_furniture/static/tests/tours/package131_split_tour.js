/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.31, M131-03 y M131-04: accesorios por nivel, reparto y contrata. */
registry.category("web_tour.tours").add("al_construction_package131_split", {
    steps: () => [
        { trigger: ".o_main_navbar", run: async () => {
            const { menu } = odoo.__WOWL_DEBUG__.root.env.services;
            await menu.selectMenu(menu.getApps().find((app) => app.xmlid === "mrp.menu_mrp_root"));
        } },
        { trigger: ".o_rw_card:contains(Piso 3) button", run: "click" },
        { trigger: ".o_rw_work [data-tab=assembly]", run: "click" },
        { trigger: ".o_rw_search_input", run: "edit bisagra (test v110)" },
        { trigger: ".o_rw_option.o_rw_on", run: "click" },
        { trigger: ".o_rw_addqty", run: "edit 5 && press Enter" },
        { content: "La línea del reparto", trigger: ".o_rw_shareline:contains(3 en 1 y 2 en 1)" },
        { trigger: ".o_rw_family:contains(1 material)" },
        { trigger: ".o_rw_split_btn:contains(Ver reparto)", run: "click" },
        { trigger: ".o_rw_sharetable .o_rw_sharefoot:contains(Total 5)" },
        { trigger: ".o_rw_sharerow:contains(Dpto 301):contains(3)" },
        { trigger: ".o_rw_sharerow:contains(Dpto 302):contains(2)" },
        { trigger: ".o_rw_split_btn:contains(Ocultar reparto)", run: "click" },
        { trigger: ".o_rw_mainpanel:not(:has(.o_rw_sharetable))" },
        { trigger: ".o_rw_mainbtn[data-action=assembly]", run: "click" },
        { trigger: ".o_rp select", run: "selectByLabel Contrata A (test)" },
        { trigger: ".o_rp .o_rp_confirm:enabled", run: "click" },
        { trigger: "body:not(:has(.o_rp)) .o_rw_shareline:contains(Bisagra), body:not(:has(.o_rp)) .o_rw_shareline" },
    ],
});
