/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.29, M129-03: la vista de trabajo con un almacenero limitado a
 * su almacén (el del corte). Abre el último requerimiento en bloque. */
registry.category("web_tour.tours").add("al_construction_package129_limited_work", {
    steps: () => [
        { content: "Abrir la vista de trabajo", trigger: ".o_main_navbar", run: async () => {
            const { orm, action } = odoo.__WOWL_DEBUG__.root.env.services;
            const [requestId] = await orm.search("construction.manufacturing.request",
                [["is_global", "=", true]], { limit: 1, order: "id desc" });
            await action.doAction({ type: "ir.actions.client", tag: "al_construction_request_work",
                params: { request_id: requestId } }, { clearBreadcrumbs: true });
        } },
        { trigger: ".o_rw_work .o_rw_title:contains(Piso 3)" },
        { content: "Los dos almacenes, por su nombre", trigger: ".o_rw_work:contains(Corte en):contains(Armado en)" },
        { trigger: ".o_rw_steps .o_rw_now:contains(Entregar material)" },
        { content: "Pestaña Material", trigger: ".o_rw_panel .o_rw_seg button:contains(Material)", run: "click" },
        { trigger: ".o_rw_panel .o_rw_seg button.o_rw_on:contains(Material)" },
        { content: "Pestaña Avance", trigger: ".o_rw_panel .o_rw_seg button:contains(Avance)", run: "click" },
        { trigger: ".o_rw_panel .o_rw_seg button.o_rw_on:contains(Avance)" },
        { content: "Sin error de acceso", trigger: "body:not(:has(.o_error_dialog))" },
    ],
});
