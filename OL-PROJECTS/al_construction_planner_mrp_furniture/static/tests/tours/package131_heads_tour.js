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
        { trigger: ".o_rw_card:contains(Piso 3) .o_rw_part:contains(Armado)" },
        { trigger: ".o_rw_card:contains(Piso 3) button", run: "click" },
        { trigger: ".o_rw_head_name:contains(Encargado de corte)" },
        { trigger: ".o_rw_tab[data-stage=cut] .o_rw_stage_head:contains(A cargo de Encargado de corte)" },
        { trigger: ".o_rw_tab[data-stage=cut]", run: "click" },
        { trigger: ".o_rw_foreign:contains(Esta parte la trabaja el encargado de producción de)" },
        { content: "Sin botones de corte", trigger: ".o_rw_work:not(:has(.o_rw_main))" },
        { trigger: ".o_rw_tab[data-stage=assembly]", run: "click" },
        { trigger: ".o_rw_panel:not(:has(.o_rw_foreign))" },
        { trigger: ".o_rw_go .o_rw_main:contains(Pedir material para armado)", run: "click" },
        { trigger: ".modal .o_rw_contract select", run: "selectByLabel Contrata A (test)" },
        { trigger: ".modal .o_rw_confirm:enabled", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_rw_go:contains(Ya se pidió)" },
    ],
});
