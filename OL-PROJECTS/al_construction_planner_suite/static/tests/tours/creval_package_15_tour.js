/** @odoo-module **/

import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");
const MODAL = ".modal:not(.o_inactive_modal)";
const OPTION = ".o-autocomplete--dropdown-item";
const line = (text) => `${MODAL} .o_field_widget[name=item_ids] .o_data_row:contains(${text})`;

/** CR-126: el vendedor ve el gerente propuesto y confirma sin escribir. */
tours.add("al_planner_creval15_quotation", {
    steps: () => [
        {
            trigger: ".o_field_widget[name=construction_site_manager_id] input:value(Gerente G)",
        },
        { trigger: ".o_statusbar_buttons button[name=action_confirm]:visible", run: "click" },
        { trigger: ".o_statusbar_status .o_arrow_button_current[data-value=sale]" },
    ],
});

/** CR-126 y CR-127: el borrador muestra el plan vigente; sin gerente en la
 * obra, «Solicitar aprobación» se detiene. */
tours.add("al_planner_creval15_stopped", {
    steps: () => [
        { trigger: ".o-mail-Message:contains(Ya puede traer los materiales del plan)" },
        { trigger: "button[name=action_construction_fetch_plan]:visible" },
        { trigger: ".o_field_widget[name=line_ids] .o_data_row:contains(Placa)" },
        { trigger: "button[name=action_request_approval]", run: "click" },
        {
            trigger: `${MODAL}:contains(La obra P15-OLD no tiene gerente de proyecto. Asígnelo en la obra para continuar.)`,
        },
        { trigger: `${MODAL} .modal-footer button`, run: "click" },
        { trigger: ".o_statusbar_status .o_arrow_button_current[data-value=draft]" },
    ],
});

/** CR-129: el texto del exceso dice quién lo verá. */
tours.add("al_planner_creval15_exceed", {
    steps: () => [
        {
            trigger:
                ".o_field_widget[name=line_ids] .o_data_row:contains(Placa) td[name=product_qty]",
            run: "click",
        },
        {
            trigger: ".o_field_widget[name=line_ids] .o_selected_row [name=product_qty] input",
            run: "edit 500",
        },
        { trigger: ".o_form_button_save", run: "click" },
        { trigger: ".o_form_saved, .o_form_status_indicator_buttons.invisible" },
        { trigger: "button[name=action_request_approval]", run: "click" },
        {
            trigger: `${MODAL} .alert-danger:contains(quien aprueba el requerimiento de obra verá el exceso y su justificación.)`,
        },
        {
            trigger: `${MODAL} .o_field_widget[name=reason] textarea`,
            run: "edit Merma por cortes",
        },
        { trigger: `${MODAL} button[name=action_confirm]`, run: "click" },
        { trigger: "body:not(:has(.modal))" },
        { trigger: ".o_statusbar_status .o_arrow_button_current:not([data-value=draft])" },
    ],
});

/** CR-128: dos proveedores, una cantidad menor y una línea sin proveedor. */
tours.add("al_planner_creval15_rfq", {
    steps: () => [
        {
            trigger: ".o_statusbar_buttons button:contains(Crear solicitud de presupuesto)",
            run: "click",
        },
        { trigger: `${line("Placa")} td[name=al_qty_requested]:contains(126)` },
        { trigger: `${line("Placa")} td[name=al_qty_pending]:contains(126)` },
        { trigger: `${MODAL} button[name=make_purchase_order]`, run: "click" },
        { trigger: `${MODAL}:contains(Falta el proveedor en 2 líneas con cantidad a comprar)` },
        {
            trigger: `${MODAL}:contains(Falta el proveedor en 2 líneas con cantidad) .modal-footer button`,
            run: "click",
        },
        {
            trigger: `${MODAL} .o_field_widget[name=al_apply_supplier_id] input`,
            run: "edit Aceros Beta",
        },
        { trigger: `${OPTION}:contains(Aceros Beta)`, run: "click" },
        { trigger: `${MODAL} button[name=action_al_apply_supplier]`, run: "click" },
        { trigger: `${MODAL}:contains(Aceros Beta (test) con 2 líneas)` },
        { trigger: `${line("Placa")} td[name=product_qty]`, run: "click" },
        {
            trigger: `${MODAL} .o_selected_row [name=product_qty] input`,
            run: "edit 50",
        },
        {
            trigger: `${MODAL} .o_selected_row [name=al_supplier_id] input`,
            run: "edit Proveedor (test)",
        },
        { trigger: `${OPTION}:contains(Proveedor (test))`, run: "click" },
        { trigger: `${MODAL} .alert-info:contains(2 solicitudes de presupuesto)` },
        { trigger: `${MODAL} button[name=make_purchase_order]`, run: "click" },
        { trigger: ".o_list_view .o_data_row:contains(Aceros Beta)" },
        { trigger: ".o_list_view .o_data_row:contains(Proveedor (test))" },
    ],
});

/** CR-128: la lista de líneas dice en qué orden está cada una y la abre. */
tours.add("al_planner_creval15_lines", {
    steps: () => [
        {
            trigger:
                ".o_data_row:contains(Placa):contains(76) td[name=al_order_links]:contains(Solicitud de presupuesto) a",
            run: "click",
        },
        { trigger: ".o_form_view .o_field_widget[name=partner_id]" },
    ],
});

/** CR-128: el asistente entra en la pantalla con cinco líneas. */
tours.add("al_planner_creval15_rfq_size", {
    steps: () => [
        {
            trigger: ".o_statusbar_buttons button:contains(Crear solicitud de presupuesto)",
            run: "click",
        },
        {
            trigger: `${MODAL} .o_field_widget[name=item_ids] .o_data_row:nth-child(5)`,
            async run() {
                await new Promise((resolve) => setTimeout(resolve, 500));
                const find = (selector) => document.querySelector(`${MODAL} ${selector}`);
                const box = find(".modal-content").getBoundingClientRect();
                const body = find(".modal-body");
                const list = find(".o_list_renderer");
                const cell = find("td[name=product_id]");
                const size = JSON.stringify({
                    window: [window.innerWidth, window.innerHeight],
                    box: [box.top, box.bottom],
                    body: [body.scrollHeight, body.clientHeight],
                    list: [list.scrollHeight, list.clientHeight],
                    cell: [cell.scrollWidth, cell.clientWidth, cell.offsetHeight],
                });
                console.log(`CR-128 ${size}`);
                const fits =
                    box.top >= 0 &&
                    box.bottom <= window.innerHeight &&
                    body.scrollHeight <= body.clientHeight + 1 &&
                    list.scrollHeight <= list.clientHeight + 1 &&
                    cell.scrollWidth <= cell.clientWidth;
                if (!fits) {
                    throw new Error(`El asistente no entra en la pantalla: ${size}`);
                }
            },
        },
    ],
});
