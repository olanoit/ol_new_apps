/** @odoo-module **/

import { getFixture } from "@odoo/hoot";
import { animationFrame, queryAll, waitFor } from "@odoo/hoot-dom";
import { mockDate } from "@odoo/hoot-mock";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { makeMockEnv, mountWithCleanup, onRpc, patchWithCleanup } from "@web/../tests/web_test_helpers";
import { user } from "@web/core/user";
import { ConstructionScheduleAction } from "@al_construction_planner/schedule/schedule_action";
import { GANTT_LIB } from "@al_project_gantt_base/js/gantt_adapter";
import { cargaLoad, cargaPayload, tallerPayload } from "./schedule_data";

export const defineScheduleModels = defineMailModels;

/** Fila de la grilla por su nombre. */
export const row = (name) =>
    queryAll(".gantt_grid_data .gantt_row").find((node) => node.textContent.includes(name));
export const visible = (node, area) => {
    const rect = node.getBoundingClientRect();
    return rect.width > 0 && rect.right > area.left && rect.left < area.right &&
        rect.top >= area.top - 1 && rect.bottom <= area.bottom + 1;
};

/** Espera a que la pantalla se vuelva a dibujar. */
export async function settle() {
    await animationFrame();
    await animationFrame();
}

const BUTTONS = [
    ["al_construction_planner_purchase.action_plan_purchase_wizard", "Programar compra masiva", "program", "Programar"],
    ["al_construction_planner_purchase.action_plan_request_wizard", "Requerimiento de materiales para obra", "program", "Programar"],
    ["al_construction_planner_subcontract.action_plan_contract_wizard", "Asignar contrata", "execute", "Ejecutar"],
    ["al_construction_planner.action_plan_progress_wizard", "Registrar avance", "execute", "Ejecutar"],
    ["al_construction_planner.action_plan_reschedule_wizard", "Cambiar fechas", "execute", "Ejecutar"],
];

/**
 * Monta el Cronograma de ZZ-CARGA o de ZZ-TALLER con el tamaño de pantalla
 * pedido (menos la barra de Odoo) y espera a que se dibuje.
 */
export async function openSchedule(site, {
    today = "2026-12-14", amounts = true, view = {}, size = [1280, 720], calls = [], answers = {}, changes = {}, context: extra = {},
} = {}) {
    mockDate(`${today} 12:00:00`, -5);
    patchWithCleanup(user, { hasGroup: async () => true });
    const taller = site === "taller";
    const saved = { ...view };
    const plan = { id: 1, label: "PLR/2026/00001 · v1 · Aprobado", title: "ZZ-CARGA · PLR/2026/00001 · v1 · Aprobado", project_id: [1, "ZZ-CARGA"] };
    const server = {
        get_schedule_plans: () => ({ plan_id: 1, project_label: "Obra", groups: [{ project: "ZZ-CARGA", plans: [plan] }] }),
        get_tree_actions: () => BUTTONS.map(([xmlid, name, group, group_label]) => ({ xmlid, name, group, group_label, icon: "" })),
        get_tree_terms: () => ({ detail: "Módulo", details: "Módulos", show_ml: false }),
        remember_schedule_plan: () => true,
        get_gantt_view: () => saved,
        set_gantt_view: ({ args }) => {
            if (args[1] === null) {
                Object.keys(saved).forEach((key) => delete saved[key]);
            } else {
                Object.assign(saved, args[1]);
            }
            return saved;
        },
        get_gantt_data: ({ args }) => {
            const data = taller ? tallerPayload(changes) : cargaPayload(args[1]);
            data.construction.show_amounts = amounts;
            data.construction.baseline = { id: false, reference_id: false, can_save: true, change: false };
            changes.edit?.(data, args[1]);
            return data;
        },
        get_schedule_load: () => cargaLoad(today),
        get_selection_summary: () => ({
            empty: false, modules: 1, ml: 0, progress: 0, total: 7800,
            groups: [{ type_id: 1, name: "Contratas", resource_type: "contract", qty: 1, amount: 7800, stages: [], resources: [
                { name: "Armado", partners: "", resource_type: "contract", qty: 1, uom: "Unidades", amount: 7800, executed: 0, amount_executed: 0, amount_balance: 7800 }] }],
        }),
        ...answers,
    };
    onRpc(({ method, args, kwargs }) => {
        if (server[method]) {
            calls.push([method, args]);
            return server[method]({ args, kwargs });
        }
    });
    const env = await makeMockEnv({ config: { breadcrumbs: [], setDisplayName() {}, getDisplayName: () => "" } });
    const holder = document.createElement("div");
    holder.style.cssText = `position:fixed;top:0;left:0;width:${size[0]}px;height:${size[1] - 46}px;background:#fff;`;
    holder.className = "o_cp_test_screen";
    getFixture().appendChild(holder);
    // Hoot quita del documento lo que agregó la prueba anterior, y Odoo no
    // vuelve a pedir una hoja de estilos ya cargada: va con cada pantalla.
    const styles = document.createElement("link");
    Object.assign(styles, { rel: "stylesheet", href: GANTT_LIB.css });
    const loaded = new Promise((resolve) => styles.addEventListener("load", resolve));
    holder.appendChild(styles);
    await loaded;
    const context = taller ? { construction_schedule_project_id: 2, ...extra } : { construction_plan_id: 1, ...extra };
    const screen = await mountWithCleanup(ConstructionScheduleAction, {
        env, target: holder, props: { action: { context }, actionId: 1, className: "o_action" },
    });
    await waitFor(".gantt_grid_data .gantt_row", { timeout: 10000 });
    await settle();
    return { screen, calls, saved };
}
