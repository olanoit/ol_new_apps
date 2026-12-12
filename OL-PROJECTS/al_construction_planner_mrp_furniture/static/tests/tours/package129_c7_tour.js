/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.29, M129-07: la entrega a armado del piso 3. «Operaciones»
 * estándar; «Detalle RQF» con una fila por mueble y el pie; volver a
 * «Operaciones» sin error ni pedir guardar. */
registry.category("web_tour.tours").add("al_construction_package129_detail_rqf", {
    steps: () => [
        { content: "La franja sigue", trigger: ".o_form_sheet .o_cp_serves:contains(Atiende:)" },
        { content: "Operaciones estándar",
          trigger: ".o_field_widget[name=move_ids] thead th[data-name=product_id]" },
        { trigger: ".o_field_widget[name=move_ids]:not(:has(tr.o_cp_move_group))" },
        { content: "La pestaña va después de Operaciones",
          trigger: ".o_notebook .nav-item:has(a[name=operations]) + .nav-item a[name=construction_detail_rqf]",
          run: "click" },
        { content: "Cuatro columnas",
          trigger: ".o_cp_detail_rqf thead:contains(Piso):contains(Departamento):contains(Ambiente):contains(Mueble)" },
        { trigger: ".o_cp_detail_rqf:not(:has(th:contains(Requerimiento)))" },
        { content: "Una fila por mueble", trigger: ".o_cp_detail_rqf tbody tr:nth-child(2):contains(Dpto 302)" },
        { trigger: ".o_cp_detail_rqf tbody tr:first-child:contains(Dpto 301)" },
        { trigger: ".o_cp_detail_rqf_count:contains(2 muebles)" },
        { content: "Sin enlaces ni botones", trigger: ".o_cp_detail_rqf:not(:has(a, button))" },
        { content: "Volver a Operaciones", trigger: ".o_notebook a[name=operations]", run: "click" },
        { trigger: ".o_field_widget[name=move_ids] thead th[data-name=product_id]" },
        { content: "Sin errores ni cambios por guardar",
          trigger: "body:not(:has(.o_error_dialog)):not(:has(.o_form_status_indicator_buttons:not(.invisible)))" },
    ],
});
