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
        { content: "Siete pasos; el primero es el actual",
          trigger: ".o_rw_steps li:first-child.o_rw_now:contains(Analizar y aprobar)" },
        { trigger: ".o_rw_steps li:nth-child(7):contains(En almacén)" },
        { trigger: ".o_rw_tab[data-stage=cut]:contains(en análisis)" },
        { content: "Sin «Pedir material para corte» antes de aprobar",
          trigger: ".o_rw_go:not(:has(button:contains(Pedir material para corte)))" },
        { trigger: ".o_rw_why:contains(1 material sobre la tolerancia del 5)" },
        { content: "Se abre en el versus", trigger: ".o_rw_panel_seg button[data-tab=versus].o_rw_on" },
        { trigger: ".o_rw_taggray:contains(Sin real)" },
        { trigger: ".o_rw_vs:contains(Melamina blanca) .o_rw_red:contains(+14.3 %)" },
        { trigger: ".o_rw_vstotal:contains(Total del material para corte)" },
        { trigger: ".o_rw_foot:contains(Desvío)" },
        { content: "En cantidad no hay total", trigger: ".o_rw_measure button[data-measure=qty]", run: "click" },
        { trigger: ".o_rw_versus:not(:has(.o_rw_vstotal))" },
        { trigger: ".o_rw_vs:contains(Melamina blanca):contains(+1.00)" },
        { trigger: ".o_rw_measure button[data-measure=amount]", run: "click" },
        { content: "Un mueble tiene su versus", trigger: ".o_rw_node:contains(Cocina):first", run: "click" },
        { trigger: ".o_rw_vs:contains(Melamina blanca)" },
        { trigger: ".o_rw_node[data-key=root]", run: "click" },
        { content: "Aprobar", trigger: ".o_rw_go .o_rw_analysis_btn:contains(Aprobar requerimiento)", run: "click" },
        { trigger: ".modal .o_rw_rule[data-policy=warn]:contains(Regla: «Solo alerta»)" },
        { trigger: ".modal:contains(Solo alerta):contains(del plan)" },
        { trigger: ".modal #o_rw_comment", run: "edit Merma de la optimización" },
        { trigger: ".modal .o_rw_confirm:contains(Aprobar requerimiento)", run: "click" },
        { content: "Aprobado: aparece el pedido", trigger: ".o_rw_go .o_rw_main:contains(Pedir material para corte)" },
        { trigger: ".o_rw_steps li:first-child.o_rw_done" },
        { trigger: ".o_rw_go .o_rw_more", run: "click" },
        { trigger: ".o_rw_go .o_rw_reopen:contains(Volver a analizar)" },
    ],
});
