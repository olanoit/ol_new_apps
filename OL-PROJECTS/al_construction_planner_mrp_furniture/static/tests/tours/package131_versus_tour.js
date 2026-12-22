/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.31, M131-02: versus de dos bloques y el armado a aprobación. */
registry.category("web_tour.tours").add("al_construction_package131_versus", {
    steps: () => [
        { trigger: ".o_main_navbar", run: async () => {
            const { menu } = odoo.__WOWL_DEBUG__.root.env.services;
            await menu.selectMenu(menu.getApps().find((app) => app.xmlid === "mrp.menu_mrp_root"));
        } },
        { trigger: ".o_rw_card:contains(Piso 3) button", run: "click" },
        { content: "El armado, su material", trigger: ".o_rw_work [data-tab=assembly]", run: "click" },
        { trigger: ".o_rw_mainbtn:disabled" },
        { trigger: ".o_rw_mainwhy:contains(Primero se aprueba el requerimiento)" },
        { trigger: ".o_rw_tr:contains(Bisagra) .o_rw_qty_input", run: "edit 20 && press Enter" },
        { trigger: ".o_rw_isover:contains(Bisagra) .o_rw_more_qty:contains(+4)" },
        { content: "Al plan", trigger: ".o_rw_tr:contains(Bisagra) .o_rw_toplan", run: "click" },
        { trigger: ".o_rw_tr:contains(Bisagra) .o_rw_remove" },
        { trigger: "[data-tab=cut]", run: "click" },
        { trigger: ".o_rw_mainbtn[data-action=approve]", run: "click" },
        { trigger: ".o_rp .o_rp_confirm:contains(Aprobar y pedir):enabled", run: "click" },
        { trigger: "body:not(:has(.o_rp)) .o_rw_mainbtn[data-action=delivery]" },
        { content: "Cambiar los accesorios después", trigger: "[data-tab=assembly]", run: "click" },
        { trigger: ".o_rw_tr:contains(Bisagra) .o_rw_qty_input", run: "edit 24 && press Enter" },
        { trigger: ".o_rw_mainbtn:contains(Enviar a aprobación)", run: "click" },
        { trigger: ".o_rp .o_rp_excess:contains(Bisagra)" },
        { trigger: ".o_rp select", run: "selectByLabel Contrata A (test)" },
        { trigger: ".o_rp .o_rp_confirm:disabled" },
        { trigger: ".o_rp #o_rp_reason", run: "edit Cambió el herraje" },
        { trigger: ".o_rp .o_rp_confirm:enabled:contains(Enviar a aprobación)", run: "click" },
        { trigger: "body:not(:has(.o_rp)) .o_rw_mainbtn[data-action=approval]:contains(Ver solicitud)" },
        { trigger: ".o_rw_work:not(:has(.o_rw_qty_input))" },
        { trigger: ".o_rw_morebtn", run: "click" },
        { trigger: ".o_rw_menu [data-key=withdraw_assembly]:contains(Retirar la solicitud del armado)" },
    ],
});
