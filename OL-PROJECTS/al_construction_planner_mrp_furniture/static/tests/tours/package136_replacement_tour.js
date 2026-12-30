/** @odoo-module **/

/** Paquete 1.36, M136-01: pedir piezas del despiece y aprobarlas. */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

/** Nada sale de la pantalla a lo ancho. */
const fits = (trigger) => ({
    trigger,
    run() {
        const box = document.querySelector(trigger).getBoundingClientRect();
        if (box.right > window.innerWidth + 1 || document.documentElement.scrollWidth > window.innerWidth + 1) {
            throw new Error(`${trigger} no entra en ${window.innerWidth} px`);
        }
    },
});

tours.add("package136_replacement_ask", {
    steps: () => [
        { trigger: "button[name=action_open_breakdown]", run: "click" },
        { trigger: ".modal .modal-title:contains(Elegir piezas)" },
        { trigger: ".modal .o_crr_add_pieces:disabled" },
        { trigger: ".modal input[aria-label^='Buscar']", run: "edit zzz" },
        { trigger: ".modal td:contains(Sin resultados)" },
        { trigger: ".modal input[aria-label^='Buscar']", run: "clear" },
        { trigger: ".modal tbody tr:eq(0) input[type=checkbox]", run: "click" },
        { trigger: ".modal tbody .o_crr_qty", run: "edit 2 && press Tab" },
        { trigger: ".modal .o_crr_add_pieces:contains(Agregar 2 piezas)", run: "click" },
        { trigger: ".o_field_widget[name=piece_ids] .o_crr_from:contains(del despiece)" },
        { trigger: ".nav-link[name=pieces][data-count='1']" },
        { trigger: ".o_field_widget[name=piece_ids] .o_field_x2many_list_row_add a:contains(Escribir una pieza)", run: "click" },
        { trigger: ".modal div[name=name] input", run: "edit Zócalo" },
        { trigger: ".modal .o_form_button_save", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_data_row:contains(Zócalo)" },
        fits(".o_field_widget[name=piece_ids]"),
        { trigger: ".nav-link[name=photos]", run: "click" },
        { trigger: ".o_field_widget[name=photo_ids]" },
        { trigger: "button[name=action_submit]", run: "click" },
        { trigger: ".o_crr_strip:contains(La aprueba el encargado de producción de)" },
        { trigger: ".o_arrow_button_current:contains(Por aprobar)" },
        { trigger: ".o_form_view:not(:has(button[name=action_open_approval])) button[name=action_cancel]" },
    ],
});

tours.add("package136_replacement_approve", {
    steps: () => [
        { trigger: "button[name=action_open_reject]", run: "click" },
        { trigger: ".modal .o_crr_reject:disabled" },
        { trigger: ".modal .btn-secondary:contains(Volver)", run: "click" },
        { trigger: "body:not(:has(.modal)) button[name=action_open_approval]", run: "click" },
        { trigger: ".modal .o_crr_row .o_crr_stock:contains(Hay 12 en)" },
        { trigger: ".modal .o_crr_row button", run: "click" },
        { trigger: ".modal .o_crr_confirm:disabled" },
        { trigger: ".modal .o_crr_add", run: "click" },
        { trigger: ".modal input[aria-label='Buscar material']", run: "edit melamina blanca (test v110)" },
        { trigger: ".modal .o_crr_found button:first", run: "click" },
        fits(".modal-content"),
        { trigger: ".modal .o_crr_foot:contains(Crea una orden de reposición)" },
        { trigger: ".modal .o_crr_confirm:enabled", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_arrow_button_current:contains(Pedida a planta)" },
        { trigger: "div[name=production_name]" },
    ],
});
