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
        { trigger: ".o_rw_versus[data-stage=cut] .o_rw_famhead:contains(Para corte)" },
        { trigger: ".o_rw_versus[data-stage=assembly] .o_rw_famhead:contains(Para armado):contains(2 materiales)" },
        { trigger: ".o_rw_vsfoot:contains(Tolerancia de la obra 5 %):contains(Aprobación adicional)" },
        { content: "Al armado: su material", trigger: ".o_rw_tab[data-stage=assembly]", run: "click" },
        { trigger: ".o_rw_row:contains(Bisagra) .o_rw_stepper input", run: "edit 20 && press Enter" },
        { trigger: ".o_rw_splitline:contains(según la receta)" },
        { trigger: ".o_rw_panel_seg button[data-tab=versus]", run: "click" },
        { trigger: ".o_rw_versus[data-stage=assembly] .o_rw_vs:contains(Bisagra) .o_rw_red:contains(+25.0 %)" },
        { trigger: ".o_rw_vsover:contains(1 material sobre la tolerancia)" },
        { trigger: ".o_rw_vs_approve:contains(Enviar a aprobación)", run: "click" },
        { trigger: ".modal .o_rw_excess:contains(Bisagra)" },
        { trigger: ".modal .modal-footer button:contains(Volver)", run: "click" },
        { content: "Con la receta se aprueba", trigger: "body:not(:has(.modal)) .o_rw_panel_seg button[data-tab=material]", run: "click" },
        { trigger: ".o_rw_row:contains(Bisagra) .o_rw_stepper input", run: "edit 16 && press Enter" },
        { trigger: ".o_rw_plan:contains(plan 16)" },
        { trigger: ".o_rw_tab[data-stage=cut]", run: "click" },
        { content: "El corte sigue en su versus", trigger: ".o_rw_panel_seg button[data-tab=versus].o_rw_on" },
        { trigger: ".o_rw_go .o_rw_analysis_btn:contains(Aprobar requerimiento)", run: "click" },
        { trigger: ".modal .o_rw_confirm:contains(Aprobar requerimiento)", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_rw_go .o_rw_main:contains(Pedir material para corte)" },
        { content: "Cambiar los accesorios después", trigger: ".o_rw_tab[data-stage=assembly]", run: "click" },
        { trigger: ".o_rw_row:contains(Bisagra) .o_rw_stepper input", run: "edit 24 && press Enter" },
        { trigger: ".o_rw_splitline:contains(6):contains(18)" },
        { trigger: ".o_rw_go .o_rw_main:contains(Pedir material para armado)", run: "click" },
        { trigger: ".modal .o_rw_deviation[data-policy=approval]:contains(1 material sobre la tolerancia)" },
        { trigger: ".modal .o_rw_contract select", run: "selectByLabel Contrata A (test)" },
        { content: "Elegir la misma contrata junta los grupos", trigger: ".modal #o_rw_comment", run: "edit Cambió el herraje" },
        { trigger: ".modal .o_rw_confirm:enabled:contains(Enviar a aprobación)", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_rw_go .o_rw_main:disabled:contains(Por aprobar desvío)" },
        { trigger: ".o_rw_panel:not(:has(.o_rw_stepper))" },
        { trigger: ".o_rw_go .o_rw_more", run: "click" },
        { trigger: ".o_rw_withdraw:contains(Retirar la solicitud del armado)" },
    ],
});
