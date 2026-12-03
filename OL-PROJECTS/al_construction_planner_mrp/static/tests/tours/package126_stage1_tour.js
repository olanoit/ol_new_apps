/** @odoo-module **/

import { registry } from "@web/core/registry";

const open = (tag, params = {}) => async () => {
    await odoo.__WOWL_DEBUG__.root.env.services.action.doAction(
        { type: "ir.actions.client", tag, params }, { clearBreadcrumbs: true });
};
const key = (k) => ({ anchor }) =>
    anchor.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true }));

/** Pantallas 1, 2, 4 y 5: el jefe de planta de producción. */
registry.category("web_tour.tours").add("al_construction_package126_manager", {
    steps: () => [
        { content: "Manufactura abre en los requerimientos", trigger: ".o_main_navbar", run: async () => {
            const { menu } = odoo.__WOWL_DEBUG__.root.env.services;
            await menu.selectMenu(menu.getApps().find((app) => app.xmlid === "mrp.menu_mrp_root"));
        } },
        { trigger: ".o_rw_home .o_rw_title:contains(Requerimientos de fabricación)" },
        { trigger: "[data-column=cut] .o_rw_empty:contains(Nada en este paso)" },
        { content: "Filtro «Abiertos» ida y vuelta", trigger: ".o_rw_chip:contains(Abiertos)", run: "click" },
        { trigger: ".o_rw_chip:contains(Abiertos):not(.o_rw_on)", run: "click" },
        { trigger: ".o_rw_chip.o_rw_on:contains(Abiertos)" },
        { trigger: "[data-column=order] .o_rw_card:contains(Piso 3) button:contains(Pedir para corte)", run: "click" },
        { trigger: ".o_rw_work .o_rw_title:contains(Piso 3)" },
        { trigger: ".o_rw_steps .o_rw_now:contains(Pedir para corte)" },
        { content: "Un mueble: solo lectura", trigger: ".o_rw_node:contains(Cocina):first", run: "click" },
        { trigger: ".o_rw_panel h4:contains(Cocina)" },
        { trigger: ".o_rw_panel .o_rw_q:contains(3.00)" },
        { trigger: ".o_rw_panel:not(:has(.o_rw_stepper))" },
        { content: "Volver al piso", trigger: ".o_rw_node:contains(Piso 3)", run: "click" },
        { trigger: ".o_rw_panel h4:contains(Todo el Piso 3)" },
        { content: "Más", trigger: ".o_rw_stepper button[aria-label='Más']", run: "click" },
        { trigger: ".o_rw_plan .o_rw_red:contains(sobre plan)" },
        { trigger: ".o_rw_foot:contains(Sobre el plan)" },
        { trigger: ".o_rw_why:contains(lo aprueba Jefatura)" },
        { content: "Menos", trigger: ".o_rw_stepper button[aria-label='Menos']", run: "click" },
        { trigger: ".o_rw_plan:contains(salen 7 planchas)" },
        { content: "Escribir", trigger: ".o_rw_stepper input", run: "edit 7.20 && press Enter" },
        { trigger: ".o_rw_plan:contains(salen 8 planchas)" },
        { content: "Agregar material", trigger: ".o_rw_add_material", run: "click" },
        { trigger: ".o_rw_quick input[aria-label='Buscar material']", run: "edit melamina blanca (test v110)" },
        { trigger: ".o_rw_sug button.o_rw_on" },
        { content: "Esc cierra la lista", trigger: ".o_rw_quick input[aria-label='Buscar material']", run: key("Escape") },
        { trigger: ".o_rw_quick:not(:has(.o_rw_sug))" },
        { content: "Pestaña de armado", trigger: ".o_rw_tab[data-stage=assembly]", run: "click" },
        { trigger: ".o_rw_fam:contains(Accesorios y herrajes):contains(2 productos)" },
        { trigger: ".o_rw_head .o_rw_main:contains(Pedir material para armado)", run: "click" },
        { trigger: ".modal .o_rw_huge:contains(2 productos para 2 muebles)" },
        { content: "Sin contrata no se pide", trigger: ".modal .o_rw_confirm:disabled" },
        { trigger: ".modal select", run: "selectByLabel Contrata A (test)" },
        { trigger: ".modal .o_rw_confirm:enabled", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_rw_tab[data-stage=assembly]:contains(pedido)" },
        { content: "Pestaña de corte", trigger: ".o_rw_tab[data-stage=cut]", run: "click" },
        { trigger: ".o_rw_head .o_rw_main:contains(Pedir material para corte)", run: "click" },
        { content: "Volver", trigger: ".modal .modal-footer button:contains(Volver)", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_rw_foot button", run: "click" },
        { trigger: ".modal .o_rw_huge:contains(8 planchas)" },
        { trigger: ".modal .o_rw_flow:contains(2 para armar):contains(1 solo corte)" },
        { trigger: ".modal .o_rw_confirm", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_rw_steps .o_rw_now:contains(Entregar material)" },
        { content: "Anular", trigger: ".o_rw_more", run: "click" },
        { trigger: ".o_rw_cancel_cut", run: "click" },
        { trigger: ".modal .o_rw_confirm:contains(Anular pedido)", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_rw_steps .o_rw_now:contains(Pedir para corte)" },
        { trigger: ".o_rw_head .o_rw_main", run: "click" },
        { trigger: ".modal .o_rw_confirm", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_rw_steps .o_rw_now:contains(Entregar material)" },
        { content: "Ver en Odoo", trigger: ".o_rw_head .o_rw_link:contains(Ver en Odoo)", run: "click" },
        { trigger: ".o_form_view button[name=action_open_work]", run: "click" },
        { trigger: ".o_rw_work .o_rw_title:contains(Piso 3)" },
    ],
});

/** Pantalla 6: el almacenero, en la tablet. */
registry.category("web_tour.tours").add("al_construction_package126_keeper", {
    steps: () => [
        { trigger: ".o_main_navbar", run: open("al_construction_request_prepare") },
        { trigger: ".o_rw_tablet .o_rw_node:contains(Piso 3)", run: "click" },
        { trigger: ".o_rw_prepare .o_rw_pbar:contains(0 de 1 listos)" },
        { trigger: ".o_rw_deliver:disabled" },
        { content: "Falta", trigger: ".o_rw_short_btn", run: "click" },
        { trigger: ".o_rw_pick .o_rw_stepper button[aria-label='Menos']", run: "click" },
        { trigger: ".o_rw_pick.o_rw_short .o_rw_stepper" },
        { content: "Cerrar «Falta»", trigger: ".o_rw_short_btn", run: "click" },
        { trigger: ".o_rw_pick .o_rw_big:contains(Entrega 7 de 8)" },
        { content: "Desmarcar", trigger: ".o_rw_check[aria-checked=true]", run: "click" },
        { trigger: ".o_rw_check[aria-checked=false]" },
        { trigger: ".o_rw_pick .o_rw_big:contains(8)" },
        { content: "Sin desplazamiento horizontal y objetivos de 44 px", trigger: ".o_rw_prepare", run: ({ anchor }) => {
            if (anchor.scrollWidth > anchor.clientWidth + 1) {
                throw new Error("La pantalla se desplaza en horizontal");
            }
            for (const el of anchor.querySelectorAll(".o_rw_panel button")) {
                const box = el.getBoundingClientRect();
                if (box.height < 43.5 || box.width < 43.5) {
                    throw new Error(`Objetivo de ${box.width}×${box.height}: ${el.className}`);
                }
            }
        } },
        { content: "Marcar", trigger: ".o_rw_check", run: "click" },
        { trigger: ".o_rw_pbar:contains(1 de 1 listos)" },
        { trigger: ".o_rw_deliver:enabled", run: "click" },
        { trigger: ".o_rw_why:contains(Material entregado)" },
        { trigger: ".o_rw_steps .o_rw_now:contains(Cortar)" },
    ],
});

/** Pantalla 3: sin receta en el plan, con el teclado. */
registry.category("web_tour.tours").add("al_construction_package126_load", {
    steps: () => [
        { trigger: ".o_main_navbar", run: open("al_construction_request_home") },
        { trigger: ".o_rw_card .o_rw_tag:contains(Sin plan)" },
        { trigger: ".o_rw_card:contains(Sin plan) button:contains(Cargar material)", run: "click" },
        { trigger: ".o_rw_tree:contains(Toca un nivel para cargar)" },
        { trigger: ".o_rw_node:contains(Dpto 301)", run: "click" },
        { trigger: ".o_rw_quick:contains(Agregar a Dpto 301)" },
        { trigger: ".o_rw_quick input[aria-label='Buscar material']", run: "edit melamina blanca (test v110)" },
        { trigger: ".o_rw_sug button.o_rw_on" },
        { trigger: ".o_rw_quick input[aria-label='Buscar material']", run: key("ArrowDown") },
        { trigger: ".o_rw_quick input[aria-label='Buscar material']", run: key("Enter") },
        { trigger: ".o_rw_quick input[aria-label=Cantidad]", run: "edit 1.50 && press Enter" },
        { trigger: ".o_rw_node:contains(Dpto 301):contains(1 mat.)" },
        { trigger: ".o_rw_foot:contains(Cargado en 1 niveles)" },
        { trigger: ".o_rw_row .o_rw_link:contains(Quitar)", run: "click" },
        { trigger: ".o_rw_node:contains(Dpto 301):contains(vacío)" },
    ],
});
