/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.30, M130-04: «Fabricación por tipo de mueble» en Ajustes. */
registry.category("web_tour.tours").add("al_construction_package130_family_stages", {
    steps: () => [
        { content: "Manufactura", trigger: ".settings_tab .tab[data-key='mrp']", run: "click" },
        { content: "Tabla", trigger: ".o_cp_family_stages tr:contains(Baño) .o_cp_fs_result:contains(Corte y armado)" },
        { content: "Apagar el armado del baño", trigger: ".o_cp_family_stages tr:contains(Baño) td:eq(2) .o_cp_fs_chip", run: "click" },
        { content: "Solo corte", trigger: ".o_cp_family_stages tr:contains(Baño) .o_cp_fs_result:contains(Solo corte)" },
        { content: "Etiqueta apagada", trigger: ".o_cp_family_stages tr:contains(Baño) td:eq(2) .o_cp_fs_off" },
        { content: "Sin errores", trigger: "body:not(:has(.o_error_dialog))" },
    ],
});
