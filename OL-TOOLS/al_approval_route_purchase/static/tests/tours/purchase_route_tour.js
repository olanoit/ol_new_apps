/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.32, M132-03: aprobar el primer tramo desde la orden y abrir la
 * solicitud; luego, rechazar con motivo. */
registry.category("web_tour.tours").add("al_approval_route_purchase_approve", {
    steps: () => [
        { trigger: ".o_statusbar_buttons:not(:has(button[name=button_approve]))" },
        { trigger: "button[name=action_view_construction_approvals]:contains(Tramo 1 de 2)" },
        { trigger: ".o_statusbar_buttons button[name=action_construction_approve]", run: "click" },
        { trigger: "button[name=action_view_construction_approvals]:contains(Tramo 2 de 2)", run: "click" },
        { trigger: "button[name=action_open_construction_origin]" },
        { trigger: ".o_field_widget[name=construction_amount_shown]" },
        { trigger: "td[name=route_subtotal]" },
    ],
});

registry.category("web_tour.tours").add("al_approval_route_purchase_refuse", {
    steps: () => [
        { trigger: ".o_statusbar_buttons button[name=action_construction_refuse]", run: "click" },
        { trigger: ".modal .o_field_widget[name=reason] textarea", run: "edit Precio sobre el mercado" },
        { trigger: ".modal button[name=action_refuse]", run: "click" },
        { trigger: "body:not(:has(.modal)) .o_statusbar_status .o_arrow_button_current[data-value=draft]" },
    ],
});
