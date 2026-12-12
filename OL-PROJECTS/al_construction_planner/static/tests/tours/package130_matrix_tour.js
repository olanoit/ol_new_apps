/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.30, M130-01 y M130-02: la matriz de la obra y «Operar con lo cargado». */
registry.category("web_tour.tours").add("al_construction_package130_matrix", {
    steps: () => [
        { content: "Pestaña Planificación", trigger: ".o_notebook a[name='construction_planning']", run: "click" },
        { content: "Veredicto", trigger: ".o_cp_matrix .o_cp_verdict:contains(No opera)" },
        { content: "Causa", trigger: ".o_cp_verdict_cause:contains(Faltan Costo y Materiales)" },
        { content: "Costo falta", trigger: ".o_cp_matrix_cell[data-part='cost'] .o_cp_missing_tag:contains(Falta)" },
        { content: "Dos pisos", trigger: ".o_cp_matrix_row:eq(1):contains(Piso 2)" },
        { content: "Solicitar", trigger: ".o_cp_request_operation", run: "click" },
        { content: "Diálogo", trigger: ".modal .o_cp_operation_wizard .o_cp_operation_part[data-part='cost']" },
        { content: "Motivo", trigger: ".modal .o_field_widget[name='reason'] input", run: "edit Obra en curso (tour)" },
        { content: "Enviar", trigger: ".modal button[name='action_send']", run: "click" },
        { content: "Autorizada", trigger: ".o_cp_matrix .o_cp_verdict:contains(Opera con autorización)" },
        { content: "Pisos autorizados", trigger: ".o_cp_matrix_row .o_cp_operates_authorized:contains(Autorizada)" },
        { content: "Sin errores", trigger: "body:not(:has(.o_error_dialog))" },
    ],
});
