/**
 * Paquete 1.23, M123-13: con «Mostrar Confirmar solo con la venta aprobada»,
 * la cotización que espera aprobación muestra «Solicitar aprobación» y no
 * «Confirmar»; aprobada, «Confirmar» aparece.
 */
import { registry } from "@web/core/registry";

const confirmButtons = ".o_form_statusbar button[name='action_confirm']:visible";

registry.category("web_tour.tours").add("al_sale_approval_hide_confirm", {
    steps: () => [
        { trigger: ".o_form_view .o_form_statusbar button[name='action_request_sale_approval']" },
        {
            content: "Sin «Confirmar» mientras espera la aprobación",
            trigger: ".o_form_view .o_field_widget[name='sale_approval_state']",
            run: () => {
                if (document.querySelectorAll(".o_form_statusbar button[name='action_confirm']").length) {
                    throw new Error("«Confirmar» se ve sin la aprobación");
                }
            },
        },
    ],
});

registry.category("web_tour.tours").add("al_sale_approval_show_confirm", {
    steps: () => [
        { content: "«Confirmar» con la venta aprobada", trigger: confirmButtons },
    ],
});
