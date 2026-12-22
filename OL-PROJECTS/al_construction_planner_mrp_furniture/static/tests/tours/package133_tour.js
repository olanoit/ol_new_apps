/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.33, M133-09: partir un requerimiento y volver a unirlo. */
registry.category("web_tour.tours").add("al_construction_package133_restructure", {
    steps: () => [
        { trigger: ".o_main_navbar", run: async () => {
            const { orm, action } = odoo.__WOWL_DEBUG__.root.env.services;
            const [id] = await orm.search("construction.manufacturing.request",
                [["is_global", "=", true]], { limit: 1, order: "id desc" });
            await action.doAction({ type: "ir.actions.client", tag: "al_construction_request_work",
                params: { request_id: id } }, { clearBreadcrumbs: true });
        } },
        { trigger: ".o_rw_work .o_rw_morebtn", run: "click" },
        { trigger: ".o_rw_menu [data-key=split]", run: "click" },
        { trigger: ".o_rp .o_rp_confirm:disabled" },
        { content: "Un mueble", trigger: ".o_rp_group:contains(Dpto 301) .o_rp_grouphead button", run: "click" },
        { trigger: ".o_rp_item:contains(Closet) input", run: "click" },
        { trigger: ".o_rp_new b:contains(1)" },
        { trigger: ".o_rp_group:contains(Dpto 302) .o_rp_grouphead input", run: "click" },
        { trigger: ".o_rp_new b:contains(2)" },
        { trigger: ".o_rp_stay b:contains(1)" },
        { content: "Todo no se parte", trigger: ".o_rp_group:contains(Dpto 301) .o_rp_grouphead input", run: "click" },
        { trigger: ".o_rp_stay b:contains(0)" },
        { trigger: ".o_rp #o_rp_reason", run: "edit El metrado cambió" },
        { trigger: ".o_rp .o_rp_confirm:disabled" },
        { trigger: ".o_rp_group:contains(Dpto 301) .o_rp_grouphead input", run: "click" },
        { trigger: ".o_rp_new b:contains(1)" },
        { trigger: ".o_rp .o_rp_confirm:enabled", run: "click" },
        { trigger: ".o_notification:contains(Se creó RQF)" },
        { trigger: "body:not(:has(.o_rp)) .o_rw_navroot:contains(2)" },
        { trigger: ".o_rw_morebtn", run: "click" },
        { trigger: ".o_rw_menu [data-key=merge]", run: "click" },
        { trigger: ".o_rp_merged:contains(3 muebles):contains(se cancela y enlaza aquí)" },
        { trigger: ".o_rp .o_rp_confirm:disabled" },
        { trigger: ".o_rp #o_rp_reason", run: "edit Se cortan juntos" },
        { trigger: ".o_rp .o_rp_confirm:enabled", run: "click" },
        { trigger: "body:not(:has(.o_rp)) .o_rw_navroot:contains(3)" },
        { trigger: "body:not(:has(.o_error_dialog))" },
    ],
});
