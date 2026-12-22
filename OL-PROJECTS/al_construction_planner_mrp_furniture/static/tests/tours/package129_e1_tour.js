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
        { trigger: ".o_rw_work .o_rw_site:contains(Piso 3)" },
        { trigger: ".o_rw_stagetext" },
        { trigger: ".o_rw_table .o_rw_tr:contains(Melamina blanca)" },
        { content: "Pestaña Avance", trigger: "[data-tab=progress]", run: "click" },
        { trigger: "[data-tab=progress].o_rw_on" },
        { content: "Sin error de acceso", trigger: "body:not(:has(.o_error_dialog))" },
    ],
});
