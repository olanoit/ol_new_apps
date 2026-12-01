import { registry } from "@web/core/registry";

// Paquete 10, CR-79: asignación de la venta a las partidas desde el contrato.
registry.category("web_tour.tours").add("al_construction_package10_sale_allocation", {
    steps: () => [
        {
            trigger: ".o_form_view button[name='action_open_sale_allocation']",
            content: "Asignar a partidas",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row .badge.text-bg-warning",
            content: "La línea sin partida está en ámbar",
        },
        {
            trigger: ".o_control_panel button[name='action_suggest']",
            content: "Sugerir por descripción",
            run: "click",
        },
        {
            trigger: ".o_list_view:not(:has(.o_data_row .badge.text-bg-warning)) .o_data_row .badge.text-bg-success",
            content: "Todas las líneas quedan en 100 %",
        },
        {
            trigger: ".o_control_panel button[name='action_confirm_allocation']",
            content: "Confirmar asignación",
            run: "click",
        },
        {
            trigger: ".o_list_view .o_data_row",
            content: "La lista sigue a la vista",
        },
    ],
});
