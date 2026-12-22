/** @odoo-module **/

import { registry } from "@web/core/registry";

const open = (tag) => async () => {
    await odoo.__WOWL_DEBUG__.root.env.services.action.doAction(
        { type: "ir.actions.client", tag }, { clearBreadcrumbs: true });
};
/** Las pantallas de tablet caben en 1280 × 800 y todo se toca. */
const tablet = {
    content: "Sin desplazamiento horizontal y objetivos de 44 px",
    trigger: ".o_rw_tablet",
    run: ({ anchor }) => {
        if (anchor.scrollWidth > anchor.clientWidth + 1) {
            throw new Error("La pantalla se desplaza en horizontal");
        }
        for (const el of anchor.querySelectorAll(".o_rw_panel button, .o_rw_go button")) {
            const box = el.getBoundingClientRect();
            if (box.height < 43.5 || box.width < 43.5) {
                throw new Error(`Objetivo de ${box.width}×${box.height}: ${el.className}`);
            }
        }
    },
};
const first = (tag) => [
    { trigger: ".o_main_navbar", run: open(tag) },
    { trigger: ".o_rw_tablet .o_rw_panel .o_rw_node:contains(Piso 3)", run: "click" },
];
const openWork = { trigger: ".o_main_navbar", run: async () => {
        const { orm, action } = odoo.__WOWL_DEBUG__.root.env.services;
        const [id] = await orm.search("construction.manufacturing.request", [["is_global", "=", true], ["project_id.name", "ilike", "test v110"]], { limit: 1 });
        await action.doAction({ type: "ir.actions.client", tag: "al_construction_request_work", params: { request_id: id } });
    } };
const tours = registry.category("web_tour.tours");

tours.add("al_construction_package126_cut", { steps: () => [
    ...first("al_construction_request_cut"),
    { trigger: ".o_rw_cut .o_rw_start", run: "click" },
    { trigger: ".o_rw_pause:contains(Pausar)", run: "click" },
    { trigger: ".o_rw_pause:contains(Seguir)", run: "click" },
    { trigger: ".o_rw_pause:contains(Pausar)" },
    { trigger: ".o_rw_line .o_rw_now:contains(Cortando)" },
    { trigger: ".o_rw_tags:contains(Cocina)" },
    { trigger: ".o_rw_finish", run: "click" },
    { trigger: ".modal .o_rw_flow:contains(3 muebles en piezas)" },
    { trigger: ".modal button:contains(Volver)", run: "click" },
    { trigger: "body:not(:has(.modal)) .o_rw_finish", run: "click" },
    { trigger: ".modal .o_rw_add_remnant", run: "click" },
    { trigger: ".modal .o_rw_confirm:disabled" },
    { trigger: ".modal .o_rw_remnant .o_rw_link:contains(Quitar)", run: "click" },
    { trigger: ".modal .o_rw_confirm:enabled", run: "click" },
    { trigger: "body:not(:has(.modal)) .o_rw_why:contains(Corte terminado)" },
    { trigger: ".o_rw_steps .o_rw_now:contains(Packing)" },
] });

/** Paquete 1.34: sin despiece se escriben los bultos y las piezas de cada tipo. */
tours.add("al_construction_package126_pieces", { steps: () => [
    ...first("al_construction_request_pieces"),
    { trigger: ".o_rw_why:contains(Agrega los tipos de pieza)" },
    { trigger: ".o_rw_close_packing:disabled" },
    { trigger: ".o_rw_addtype", run: "click" },
    { trigger: "select[aria-label='Tipo de pieza']", run: "selectByLabel Lateral" },
    { trigger: "[data-type=Lateral] input[aria-label='Piezas de Lateral']", run: "edit 12 && press Tab" },
    { trigger: "[data-type=Lateral] input[aria-label='Bultos de Lateral']", run: "edit 2 && press Tab" },
    { trigger: "[data-type=Lateral] button:contains(Imprimir etiquetas)" },
    { trigger: ".o_rw_close_packing:enabled", run: "click" },
    { trigger: ".o_rw_dispatch:enabled", run: "click" },
    { trigger: ".modal .o_rw_tick", run: "click" },
    { trigger: ".modal .o_rw_confirm:disabled" },
    { trigger: ".modal .o_rw_tick", run: "click" },
    { trigger: ".modal input[aria-label='Vehículo']", run: "edit ABC-123" },
    { trigger: ".modal .o_rw_confirm:enabled", run: "click" },
    { trigger: "body:not(:has(.modal)) .o_rw_why:contains(Todo despachado)" },
] });

tours.add("al_construction_package126_arrival", { steps: () => [
    ...first("al_construction_request_arrival"),
    { trigger: ".o_rw_packmeta:contains(2 de 2)" },
    { trigger: ".o_rw_arrtype .o_rw_g_ok:contains(Completo)" },
    { trigger: ".o_rw_figures [data-figure]" },
    { trigger: ".o_rw_arrive:enabled", run: "click" },
    { trigger: ".o_rw_steps .o_rw_now:contains(Armado)" },
] });

tours.add("al_construction_package126_assembly", { steps: () => [
    ...first("al_construction_request_assembly"),
    { trigger: "[data-count=assembled]:contains(0)" },
    { trigger: ".o_rw_asm:first .o_rw_seg button:contains(Armando)", run: "click" },
    { trigger: ".o_rw_asm:first:contains(armando desde)" },
    { trigger: ".o_rw_asm:first .o_rw_seg button:contains(Armado)", run: "click" },
    { trigger: "[data-count=assembled]:contains(1)" },
    { content: "Deshacer", trigger: ".o_rw_asm:first .o_rw_seg button:contains(Por armar)", run: "click" },
    { trigger: "[data-count=assembled]:contains(0)" },
    { trigger: ".o_rw_asm:first .o_rw_seg button:contains(Armado)", run: "click" },
    { trigger: "[data-count=assembled]:contains(1)" },
    { trigger: ".o_rw_asm:last .o_rw_seg button:contains(Armado)", run: "click" },
    { trigger: "[data-count=assembled]:contains(2)" },
] });

tours.add("al_construction_package126_finished", { steps: () => [
    ...first("al_construction_request_finished"),
    { trigger: "[data-count=todo]:contains(2)" },
    { trigger: ".o_rw_pack_unit:first", run: "click" },
    { trigger: "[data-count=todo]:contains(1)" },
    { trigger: ".o_rw_pack_unit:first", run: "click" },
    { trigger: "body:not(:has(.o_rw_pack_unit))" },
    { trigger: ".o_rw_site:enabled:contains(Despachar a obra)" },
] });

/** Pantalla 14: la jefatura mira. */
tours.add("al_construction_package126_progress", { steps: () => [
    openWork,
    { trigger: "[data-tab=progress]:contains(Avance)", run: "click" },
    { trigger: ".o_rw_progress .o_rw_boxes:contains(3 / 3)" },
    { trigger: ".o_rw_line:contains(Corte terminado)" },
    { trigger: ".o_rw_nav .o_rw_badge" },
    { trigger: "[data-tab=cut]", run: "click" },
    { trigger: ".o_rw_table" },
    { trigger: ".o_rw_work:not(:has(.o_rw_mainbtn)):not(:has(.o_rw_qty_input))" },
] });

/** Pantallas 15 a 18: despiece. */
tours.add("al_construction_package126_breakdown", { steps: () => [
    { trigger: ".o_main_navbar", run: open("al_construction_request_home") },
    { trigger: ".o_rw_card:contains(Despiece por cargar) button", run: "click" },
    { trigger: ".o_rw_mainwhy:contains(Falta cargar el despiece)" },
    { trigger: ".o_rw_mainbtn:disabled" },
    { trigger: ".o_rw_morebtn", run: "click" },
    { trigger: ".o_rw_menu [data-key=breakdown]", run: "click" },
    { trigger: ".modal .o_rw_to_match:disabled" },
    { trigger: ".modal .o_rw_drop", run: async () => {
        const { orm } = odoo.__WOWL_DEBUG__.root.env.services;
        const [att] = await orm.searchRead("ir.attachment", [["name", "=", "m126_tour.xlsx"]], ["datas"]);
        const bytes = Uint8Array.from(atob(att.datas), (c) => c.charCodeAt(0));
        const input = document.querySelector(".modal .o_rw_drop input");
        const transfer = new DataTransfer();
        transfer.items.add(new File([bytes], "m126_tour.xlsx"));
        input.files = transfer.files;
        input.dispatchEvent(new Event("change", { bubbles: true }));
    } },
    { trigger: ".modal .o_rw_five:contains(en 4 filas)" },
    { trigger: ".modal .o_rw_warn:contains(largo × ancho) button:contains(Ver filas)", run: "click" },
    { trigger: ".modal .o_rw_warn:contains(3)" },
    { trigger: ".modal .o_rw_unmatched:contains(CL-04B) select", run: "selectByLabel Closet · Dpto 301" },
    { trigger: ".modal:not(:has(.o_rw_unmatched)) .o_rw_to_match:enabled", run: "click" },
    { trigger: ".modal .o_rw_to_review:disabled" },
    { trigger: ".modal .o_rw_chip:contains(Por resolver)", run: "click" },
    { trigger: ".modal .o_rw_chip:contains(Todos)", run: "click" },
    ...[["MELBL", "melamina blanca (test v110)"], ["D.BL", "canto blanco delgado 0.45x22"]].flatMap(([code, name]) => [
        { trigger: `.modal .o_rw_em[data-code='${code}'] .o_rw_pickbtn`, run: "click" },
        { trigger: ".modal .o_rw_sug input", run: `edit ${name}` },
        { trigger: ".modal .o_rw_sug .o_rw_found:first", run: "click" },
        { trigger: `.modal .o_rw_em[data-code='${code}']:contains(Confirmado)` },
    ]),
    { trigger: ".modal .o_rw_to_review:enabled", run: "click" },
    { trigger: ".modal .o_rw_flow:contains(6 piezas en 3 muebles)" },
    { trigger: ".modal button:contains(Atrás)", run: "click" },
    { trigger: ".modal .o_rw_to_review", run: "click" },
    { trigger: ".modal .o_rw_apply", run: "click" },
    { trigger: "body:not(:has(.modal)) .o_rw_mainbtn:enabled" },
    { trigger: ".o_rw_navitem:contains(Cocina):first", run: "click" },
    { trigger: "[data-tab=pieces]", run: "click" },
    { trigger: ".o_rw_piece:contains(Lateral):contains(1000 × 500)" },
    { trigger: ".o_rw_edges .o_rw_e_D" },
    { trigger: ".o_rw_cost:contains(% del corte):contains(Por área de sus piezas)" },
    { trigger: "[data-tab=cut]", run: "click" },
    { trigger: ".o_rw_navroot", run: "click" },
    { trigger: ".o_rw_qty_input" },
] });

/** Pantalla 19: complementario. */
tours.add("al_construction_package126_complement", { steps: () => [
    openWork,
    { trigger: ".o_rw_work .o_rw_morebtn", run: "click" },
    { trigger: ".o_rw_menu [data-key=complement]", run: "click" },
    { trigger: ".modal .o_rw_confirm:disabled" },
    { trigger: ".modal .o_rw_seg button:contains(Otro)", run: "click" },
    { trigger: ".modal select[aria-label='Agregar mueble']", run: "selectByLabel Cocina · Dpto 302" },
    { trigger: ".modal .o_rw_chosen:contains(Dpto 302) button", run: "click" },
    { trigger: ".modal:not(:has(.o_rw_chosen)) select[aria-label='Agregar mueble']", run: "selectByLabel Cocina · Dpto 302" },
    { trigger: ".modal .o_rw_add_complement", run: "click" },
    { trigger: ".modal input[aria-label='Buscar material']", run: "edit melamina blanca (test v110)" },
    { trigger: ".modal .o_rw_sug button:first", run: "click" },
    { trigger: ".modal .o_rw_remnant input", run: "edit 0.20 && press Enter" },
    { trigger: ".modal .o_rw_remnant:contains(sale 1 plancha)" },
    { trigger: ".modal .o_rw_confirm:disabled" },
    { trigger: ".modal .o_rw_seg button:contains(Pieza dañada)", run: "click" },
    { trigger: ".modal .o_rw_confirm:enabled", run: "click" },
    { trigger: "body:not(:has(.modal)) [data-tab=progress]", run: "click" },
    { trigger: ".o_rw_line:contains(Pedido complementario)" },
] });
