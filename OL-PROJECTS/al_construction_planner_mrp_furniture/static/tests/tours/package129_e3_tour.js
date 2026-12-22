/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.29, M129-04: el jefe de planta ve el aviso de los muebles sin
 * lista de fabricación por etapa, los filtra en el árbol y pide el corte. */
const openWork = { content: "Abrir la vista de trabajo", trigger: ".o_main_navbar", run: async () => {
            const { orm, action } = odoo.__WOWL_DEBUG__.root.env.services;
            const [requestId] = await orm.search("construction.manufacturing.request",
                [["is_global", "=", true]], { limit: 1, order: "id desc" });
            await action.doAction({ type: "ir.actions.client", tag: "al_construction_request_work",
                params: { request_id: requestId } }, { clearBreadcrumbs: true });
        } };

registry.category("web_tour.tours").add("al_construction_package129_manual", {
    steps: () => [
        openWork,
        { content: "El aviso sobre la tabla",
          trigger: ".o_rw_manual_warning:contains(1 mueble sin lista de fabricación por etapa (1 closet)):contains(Los 2 restantes se piden con su lista)" },
        { trigger: ".o_rw_expand", run: "click" },
        { content: "La marca en el árbol", trigger: ".o_rw_navitem:contains(Closet) .o_rw_t_manual:contains(A mano)" },
        { content: "Ver el mueble", trigger: ".o_rw_manual_warning button:contains(Ver el mueble)", run: "click" },
        { content: "Solo el closet", trigger: ".o_rw_navlist:not(:has(.o_rw_navitem:contains(Cocina))):has(.o_rw_navitem:contains(Closet))" },
        { content: "Volver a todos", trigger: ".o_rw_manual_warning button:contains(Ver todos los muebles)", run: "click" },
        { trigger: ".o_rw_expand:contains(Desplegar todo)", run: "click" },
        { trigger: ".o_rw_navitem:contains(Cocina)" },
        { content: "Sin errores", trigger: "body:not(:has(.o_error_dialog))" },
    ],
});

/** Pedido el corte: el aviso se va y la marca «A mano» queda junto al avance. */
registry.category("web_tour.tours").add("al_construction_package129_manual_ordered", {
    steps: () => [
        openWork,
        { content: "La marca sigue", trigger: ".o_rw_navitem:contains(Closet) .o_rw_t_manual:contains(A mano)" },
        { content: "Sin aviso", trigger: ".o_rw_mainpanel:not(:has(.o_rw_manual_warning))" },
    ],
});
