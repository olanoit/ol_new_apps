/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.27, entrega 2: pantallas 20 y 21 con el jefe de planta. */
registry.category("web_tour.tours").add("al_construction_package127_analysis", {
    steps: () => [
        { trigger: ".o_main_navbar", run: async () => {
            const { menu } = odoo.__WOWL_DEBUG__.root.env.services;
            await menu.selectMenu(menu.getApps().find((app) => app.xmlid === "mrp.menu_mrp_root"));
        } },
        { trigger: "[data-column=analysis] .o_rw_card:contains(Piso 3) button:contains(Analizar y aprobar)", run: "click" },
        { trigger: ".o_rw_label:contains(Excede el plan)" },
        { trigger: ".o_rw_label:contains(Por aprobar)" },
        { content: "Un solo botón: aprobar y pedir", trigger: ".o_rw_mainbtn[data-action=approve]:contains(Aprobar y pedir)" },
        { trigger: ".o_rw_tr.o_rw_isover:contains(Melamina blanca) .o_rw_more_qty:contains(+1)" },
        { content: "El filtro de los que exceden", trigger: "[data-filter=over]:contains(Exceden 1)", run: "click" },
        { trigger: "[data-filter=over].o_rw_on", run: "click" },
        { content: "En soles", trigger: ".o_rw_morebtn", run: "click" },
        { trigger: ".o_rw_menu [data-key=measure]:contains(Ver en soles)", run: "click" },
        { trigger: ".o_rw_table:not(:has(.o_rw_qty_input))" },
        { trigger: ".o_rw_morebtn", run: "click" },
        { trigger: ".o_rw_menu [data-key=measure]:contains(Ver en cantidad)", run: "click" },
        { content: "Un mueble tiene su parte", trigger: ".o_rw_navitem:contains(Cocina):first", run: "click" },
        { trigger: ".o_rw_tr:contains(Melamina blanca)" },
        { trigger: ".o_rw_navroot", run: "click" },
        { content: "Aprobar y pedir", trigger: ".o_rw_mainbtn", run: "click" },
        { trigger: ".o_rp .o_rp_excess:contains(Melamina blanca):contains(+1 plancha)" },
        { trigger: ".o_rp #o_rp_reason", run: "edit Merma de la optimización" },
        { trigger: ".o_rp .o_rp_confirm:contains(Aprobar y pedir)", run: "click" },
        { trigger: "body:not(:has(.o_rp)) .o_rw_mainbtn[data-action=delivery]" },
        { trigger: ".o_rw_label:contains(Aprobado)" },
    ],
});
