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
        { content: "Origen del material en la raíz", trigger: ".o_rw_node[data-key=root] small:contains(material del plan)" },
        { trigger: ".o_rw_tab[data-stage=cut]:contains(material del plan)" },
        { trigger: ".o_rw_tab[data-stage=assembly]", run: "click" },
        { trigger: ".o_rw_quick input[aria-label='Buscar material']", run: "edit bisagra (test v110)" },
        { trigger: ".o_rw_sug button.o_rw_on", run: "click" },
        { trigger: ".o_rw_quick input[aria-label=Cantidad]", run: "edit 5 && press Enter" },
        { content: "La línea del reparto",
          trigger: ".o_rw_splitline:contains(Se reparte entre los 2 muebles por armar: 3 en 1 y 2 en 1)" },
        { trigger: ".o_rw_famhead:contains(1 producto)" },
        { trigger: ".o_rw_foot:contains(1 producto)" },
        { trigger: ".o_rw_split_btn:contains(Ver reparto)", run: "click" },
        { trigger: ".o_rw_split .o_rw_famhead:contains(5 unid.)" },
        { trigger: ".o_rw_splitrow:contains(Dpto 301):contains(3)" },
        { trigger: ".o_rw_splitrow:contains(Dpto 302):contains(2)" },
        { content: "Sin «Ve montos» no hay costo", trigger: ".o_rw_split:not(:contains(Costo))" },
        { trigger: ".o_rw_split_btn:contains(Ocultar reparto)", run: "click" },
        { trigger: ".o_rw_panel:not(:has(.o_rw_split))" },
        { content: "Desde el departamento se ve en la raíz", trigger: ".o_rw_node[data-key=root]", run: "click" },
        { trigger: ".o_rw_go .o_rw_main:contains(Pedir material para armado)", run: "click" },
        { trigger: ".modal .o_rw_huge:contains(1 producto para 2 muebles)" },
        { trigger: ".modal .o_rw_contract select", run: "selectByLabel Contrata A (test)" },
        { trigger: ".modal .o_rw_confirm:enabled", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_rw_tab[data-stage=assembly]:contains(pedido)" },
        { trigger: ".o_rw_splitline:contains(Repartido entre 2 muebles por armar)" },
    ],
});
