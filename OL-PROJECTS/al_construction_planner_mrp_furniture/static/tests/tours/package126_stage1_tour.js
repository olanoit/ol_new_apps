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
        { trigger: ".o_rw_work .o_rw_site:contains(Piso 3)" },
        { trigger: ".o_rw_mainbtn[data-action=request]:contains(Pedir material)" },
        { content: "Un mueble: solo lectura", trigger: ".o_rw_navitem:contains(Cocina):first", run: "click" },
        { trigger: ".o_rw_level:contains(Cocina)" },
        { trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_ask:contains(3)" },
        { trigger: ".o_rw_table:not(:has(.o_rw_qty_input))" },
        { content: "Volver a todo", trigger: ".o_rw_navroot", run: "click" },
        { content: "Más que el plan", trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_qty_input", run: "edit 8 && press Enter" },
        { trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_more_qty:contains(+1)" },
        { trigger: ".o_rw_label:contains(Excede el plan)" },
        { content: "Al plan", trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_toplan", run: "click" },
        { trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_remove" },
        { content: "Quitar y deshacer", trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_remove", run: "click" },
        { trigger: ".o_rw_undo:contains(Quitaste) button", run: "click" },
        { trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_qty_input" },
        { content: "Con decimales sube a la plancha", trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_qty_input", run: "edit 7.20 && press Enter" },
        { trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_more_qty:contains(+1)" },
        { content: "Buscar", trigger: ".o_rw_search_input", run: "edit melamina blanca (test v110)" },
        { trigger: ".o_rw_option.o_rw_on" },
        { content: "Esc cierra la lista", trigger: ".o_rw_search_input", run: key("Escape") },
        { trigger: ".o_rw_addbar:not(:has(.o_rw_sug))" },
        { content: "Pestaña de armado", trigger: "[data-tab=assembly]", run: "click" },
        { trigger: ".o_rw_family:contains(Accesorios y herrajes):contains(2 materiales)" },
        { trigger: ".o_rw_mainbtn[data-action=assembly]:contains(Pedir para armado)", run: "click" },
        { content: "Sin contrata no se pide", trigger: ".o_rp .o_rp_confirm:disabled" },
        { trigger: ".o_rp select", run: "selectByLabel Contrata A (test)" },
        { trigger: ".o_rp .o_rp_confirm:enabled", run: "click" },
        { trigger: "body:not(:has(.o_rp)) .o_rw_work:not(:has(.o_rw_qty_input))" },
        { content: "Pestaña de corte", trigger: "[data-tab=cut]", run: "click" },
        { trigger: ".o_rw_mainbtn[data-action=request]", run: "click" },
        { content: "Cerrar el panel", trigger: ".o_rp .o_rp_close", run: "click" },
        { trigger: "body:not(:has(.o_rp)) .o_rw_mainbtn", run: "click" },
        { trigger: ".o_rp .o_rp_effect:contains(Se crea)" },
        { trigger: ".o_rp .o_rp_confirm:enabled", run: "click" },
        { trigger: "body:not(:has(.o_rp)) .o_rw_mainbtn[data-action=delivery]:contains(Ver entrega)" },
        { content: "Anular", trigger: ".o_rw_morebtn", run: "click" },
        { trigger: ".o_rw_menu [data-key=cancel_cut]", run: "click" },
        { trigger: ".modal .o_rw_confirm:contains(Anular pedido)", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_rw_mainbtn[data-action=request]", run: "click" },
        { trigger: ".o_rp .o_rp_confirm:enabled", run: "click" },
        { trigger: "body:not(:has(.o_rp)) .o_rw_mainbtn[data-action=delivery]" },
        { content: "Ver en Odoo", trigger: ".o_rw_morebtn", run: "click" },
        { trigger: ".o_rw_menu [data-key=native]", run: "click" },
        { trigger: ".o_form_view button[name=action_open_work]", run: "click" },
        { trigger: ".o_rw_work .o_rw_site:contains(Piso 3)" },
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
        { trigger: ".o_rw_label:contains(Sin plan)" },
        { trigger: ".o_rw_nothing:contains(Todavía no hay material)" },
        { trigger: ".o_rw_navgroup:contains(Dpto 301) .o_rw_navname", run: "click" },
        { trigger: ".o_rw_target:contains(Dpto 301)" },
        { trigger: ".o_rw_search_input", run: "edit melamina blanca (test v110)" },
        { trigger: ".o_rw_option.o_rw_on" },
        { trigger: ".o_rw_search_input", run: key("ArrowDown") },
        { trigger: ".o_rw_search_input", run: key("Enter") },
        { trigger: ".o_rw_addqty", run: "edit 2 && press Enter" },
        { trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_ask:contains(2)" },
        { trigger: ".o_rw_navroot", run: "click" },
        { trigger: ".o_rw_tr:contains(Melamina blanca) .o_rw_remove", run: "click" },
        { trigger: ".o_rw_nothing:contains(Todavía no hay material)" },
    ],
});
