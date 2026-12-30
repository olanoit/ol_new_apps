/** @odoo-module **/

/** Paquete 1.36, M136-02: pedir una reposición de un ambiente ya pedido. */
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("package136_type", {
    steps: () => [
        { trigger: ".modal .o_cp_segment .o_selection_badge.active:contains(Fabricación)" },
        { trigger: ".modal .o_cp_busy_orders" },
        { trigger: ".modal .o_cp_segment .o_selection_badge:contains(Reposición)", run: "click" },
        { trigger: ".modal .o_cp_replacement_note:contains(No se mide contra el)" },
        { trigger: ".modal .o_cp_replacement_plant:contains(corte y armado)" },
        { trigger: ".modal .o_field_widget[name=line_ids] .o_data_row" },
        {
            trigger: ".modal .modal-footer",
            run() {
                const box = document.querySelector(".modal .modal-content").getBoundingClientRect();
                if (box.right > window.innerWidth || this.anchor.getBoundingClientRect().bottom > window.innerHeight + 1) {
                    throw new Error("El asistente no entra en 1280 × 720");
                }
            },
        },
        { trigger: ".modal .o_field_widget[name=reason_id] input", run: "edit Falla de fabricación (test v136)" },
        { trigger: ".o-autocomplete--dropdown-item:contains(Falla de fabricación (test v136))", run: "click" },
        { trigger: ".modal button[name=action_create]:contains(/^Crear requerimiento$/)", run: "click" },
        { trigger: "body:not(:has(.modal))" },
    ],
});
