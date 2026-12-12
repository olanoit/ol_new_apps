/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.29, M129-02: la entrega de accesorios de armado del piso 3.
 * Franja «Atiende», columnas por mueble y líneas agrupadas por departamento;
 * luego la lista de transferencias con la columna «Atiende». */
registry.category("web_tour.tours").add("al_construction_package129_serves", {
    steps: () => [
        { content: "La franja sobre las pestañas", trigger: ".o_form_sheet .o_cp_serves:contains(Atiende:):contains(Piso 3)" },
        { trigger: ".o_cp_serves:contains(Dptos 301 y 302):contains(2 muebles (2 cocinas)):contains(1 orden de armado)" },
        { content: "Primeras columnas: Departamento, Ambiente, Mueble",
          trigger: ".o_field_widget[name=move_ids] thead th[data-name=construction_serve_apartment]" },
        { trigger: ".o_field_widget[name=move_ids] thead th[data-name=construction_serve_furniture]" },
        { content: "Fila de grupo por departamento",
          trigger: ".o_field_widget[name=move_ids] tr.o_cp_move_group:contains(Piso 3 · Varios departamentos · 2 muebles)" },
        { content: "Varios muebles: la lista al pasar el ratón",
          trigger: ".o_field_widget[name=move_ids] td[name=construction_serve_furniture] .o_cp_serve_char[data-tooltip*='Dpto 302']:contains(Varios (2))" },
        { content: "Ir a la lista", trigger: ".o_breadcrumb .breadcrumb-item a", run: "click" },
        { content: "Columna «Atiende» entre origen y estado",
          trigger: ".o_list_view thead th[data-name=origin] + th[data-name=construction_serves_short] + th[data-name=state]" },
        { trigger: ".o_list_view td[name=construction_serves_short]:contains(Piso 3 · Dptos 301 y 302)" },
        { content: "Sin errores", trigger: "body:not(:has(.o_error_dialog))" },
    ],
});
