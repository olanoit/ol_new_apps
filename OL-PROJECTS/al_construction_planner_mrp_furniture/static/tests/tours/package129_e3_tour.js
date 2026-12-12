/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.29, M129-04: el jefe de planta ve el aviso de los muebles sin
 * lista de fabricación por etapa, los filtra en el árbol y pide el corte. */
registry.category("web_tour.tours").add("al_construction_package129_manual", {
    steps: () => [
        { content: "Abrir la vista de trabajo", trigger: ".o_main_navbar", run: async () => {
            const { orm, action } = odoo.__WOWL_DEBUG__.root.env.services;
            const [requestId] = await orm.search("construction.manufacturing.request",
                [["is_global", "=", true]], { limit: 1, order: "id desc" });
            await action.doAction({ type: "ir.actions.client", tag: "al_construction_request_work",
                params: { request_id: requestId } }, { clearBreadcrumbs: true });
        } },
        { content: "El aviso sobre el panel",
          trigger: ".o_rw_panel .o_rw_manual_warning:contains(1 mueble sin lista de fabricación por etapa (1 closet)):contains(Los 2 restantes se piden con su lista)" },
        { content: "La marca en el árbol",
          trigger: ".o_rw_tree .o_rw_node:contains(Closet):contains(sin lista de fabricación) .o_rw_t_manual:contains(A mano)" },
        { content: "Ver el mueble", trigger: ".o_rw_manual_warning button:contains(Ver el mueble)", run: "click" },
        { content: "Solo el closet y sus niveles",
          trigger: ".o_rw_tree:not(:has(.o_rw_node:contains(Cocina))):has(.o_rw_node:contains(Closet))" },
        { content: "Volver a todos", trigger: ".o_rw_manual_warning button:contains(Ver todos los muebles)", run: "click" },
        { trigger: ".o_rw_tree .o_rw_node:contains(Cocina)" },
        { content: "Sin errores", trigger: "body:not(:has(.o_error_dialog))" },
    ],
});
