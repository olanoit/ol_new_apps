/** @odoo-module **/

import { expect, test } from "@odoo/hoot";
import { click, queryAllAttributes, queryAllTexts, queryRect } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { contains, defineModels, fields, models, mountView, onRpc } from "@web/../tests/web_test_helpers";
import { defineScheduleModels } from "../schedule/schedule_helpers";
import "@al_construction_planner/planning_parts/planning_parts";

class Project extends models.Model {
    _name = "project.project";
    name = fields.Char();
    _records = [{ id: 7, name: "ZZ-SEDE" }];
}
class Plan extends models.Model {
    _name = "construction.resource.plan";
    project_id = fields.Many2one({ relation: "project.project" });
    _records = [{ id: 3, project_id: 7 }];
}
class Settings extends models.Model {
    _name = "res.config.settings";
    construction_send_parts = fields.Char({ default: "scope,time" });
}
defineScheduleModels();
defineModels([Project, Plan, Settings]);

const PART = [["scope", "Alcance", "fa-cubes"], ["time", "Tiempo", "fa-calendar"], ["cost", "Costo", "fa-money"],
    ["materials", "Materiales", "fa-archive"], ["labor", "Mano de obra", "fa-users"]];
const ITEMS = ["01.01.01", "01.02.01", "02.01.01", "02.02.01", "03.01.01", "04.01.01"];

/** Las seis partidas de la maqueta: fechas de presupuestos y 5 sin contratista. */
function content(extra = {}) {
    const partidas = ITEMS.map((item, index) => ({
        key: index + 1, item, name: `Partida ${index + 1}`, group: Number(item.slice(0, 2)), outside: false,
        parts: { scope: "ok", time: "pending", cost: "ok", materials: index % 2 ? "na" : "ok",
                 labor: index === 3 ? "ok" : "missing" },
    }));
    const issue = (p, part, state, text, field) => ({ part, state, key: p.key, root: p.key, item: p.item,
        name: p.name, group: p.group, field, text, mode_label: "Contrata a todo costo",
        start: "07/12/2026", end: "15/01/2027" });
    const texts = { scope: "Completo", time: "6 por confirmar", cost: "Completo", materials: "Completo", labor: "Faltan 5" };
    return {
        plan_state: "draft", plan_label: "Plan en preparación", partidas,
        cards: PART.map(([code, name, icon]) => {
            const count = (state) => partidas.filter((p) => p.parts[code] === state).length;
            const [missing, pending, na] = [count("missing"), count("pending"), count("na")];
            return { code, name, icon, text: texts[code], missing, pending, na, total: 6 - na, done: 6 - na - missing - pending,
                     state: missing ? "missing" : pending ? "pending" : "ok" };
        }),
        issues: [
            ...partidas.map((p) => issue(p, "time", "pending", "Fechas por confirmar", "confirmed")),
            ...partidas.filter((p) => p.parts.labor === "missing").map((p) => issue(p, "labor", "missing", "Falta contratista", "partner")),
        ],
        groups: [{ id: 1, name: "01 Arquitectura" }, { id: 2, name: "02 Eléctricas" }, { id: 3, name: "03 Sanitarias" }, { id: 4, name: "04 Incendio" }],
        sheet_changed: true, can_edit: true, can_confirm: true, ...extra,
    };
}

const matrix = (extra) => ({
    parts: PART.map(([code, name, icon]) => ({ code, name, icon, state: "loaded", missing: false, label: name })), rows: [],
    verdict: { code: "authorized", tone: "authorized", label: "Opera con autorización", cause: "" },
    can_request: false, can_restore: false, without_plan: false, content: content(extra),
});

async function mountProject(extra) {
    onRpc("project.project", "get_construction_planning_matrix", () => matrix(extra));
    await mountView({ type: "form", resModel: "project.project", resId: 7,
        arch: `<form><sheet><field name="name"/><widget name="construction_planning_matrix"/></sheet></form>` });
    await animationFrame();
}

test("CR-184: tarjetas, lista de la elegida y filtro por especialidad", async () => {
    await mountProject();
    expect(queryAllTexts(".o_cp_card_text")).toEqual(["Completo", "6 por confirmar", "Completo", "Completo", "Faltan 5"]);
    expect(queryAllTexts(".o_cp_card_count")).toEqual(["6 de 6 partidas", "0 de 6 completas", "6 de 6 partidas",
        "3 de 3 · 3 no aplican", "1 de 6 completas"]);
    expect(".o_cp_cards_summary").toHaveText("6 partidas · 5 datos que faltan · 6 por confirmar");
    expect(".o_cp_plan_state").toHaveText("Plan en preparación");
    expect(".o_cp_verdict").toHaveText("Opera con autorización");
    expect(".o_cp_sheet_changed").toHaveText("La hoja tiene cambios sin enviar");
    // Abre en la primera con faltantes; las cinco miden lo mismo.
    expect(".o_cp_card_on").toHaveAttribute("data-part", "labor");
    expect(".o_cp_list_title").toHaveText("Mano de obra · 5 partidas por completar");
    expect(".o_cp_cards_list tbody tr").toHaveCount(5);
    const widths = PART.map(([code]) => Math.round(queryRect(`.o_cp_card[data-part='${code}']`).width));
    expect(Math.max(...widths) - Math.min(...widths)).toBeLessThan(2);
    // La matriz por especialidad queda a un clic.
    expect(".o_cp_matrix_table").toHaveCount(0);
    await click(".o_cp_by_group");
    await animationFrame();
    expect(".o_cp_matrix_table").toHaveCount(1);
    await contains(".o_cp_group_filter").click();
    await contains(".o-dropdown-item:contains(02 Eléctricas)").click();
    expect(queryAllTexts(".o_cp_card_text")).toEqual(["Completo", "2 por confirmar", "Completo", "Completo", "Falta 1"]);
    expect(queryAllAttributes(".o_cp_cards_list tbody tr", "data-item")).toEqual(["02.01.01"]);
});

test("CR-184: confirmar las fechas pide confirmación", async () => {
    onRpc("project.project", "action_construction_confirm_dates", ({ args }) => {
        expect.step(args);
        return 6;
    });
    await mountProject();
    await click(".o_cp_card[data-part='time']");
    await animationFrame();
    expect(".o_cp_confirm_dates").toHaveText("Confirmar las 6 fechas");
    await contains(".o_cp_confirm_dates").click();
    expect.verifySteps([]);
    await contains(".modal .btn-primary").click();
    await animationFrame();
    expect.verifySteps([[[7], false]]);
});

test("CR-184: sin permiso se ve la lista, sin «Ir a la celda»", async () => {
    await mountProject({ can_edit: false, can_confirm: false });
    expect(".o_cp_cards_list tbody tr").toHaveCount(5);
    expect(".o_cp_go_cell").toHaveCount(0);
    await click(".o_cp_card[data-part='time']");
    await animationFrame();
    expect(".o_cp_confirm_dates").toHaveCount(0);
});

test("CR-184: otra vertical conserva su matriz", async () => {
    onRpc("project.project", "get_construction_planning_matrix", () => ({ ...matrix(), content: false }));
    await mountView({ type: "form", resModel: "project.project", resId: 7,
        arch: `<form><widget name="construction_planning_matrix"/></form>` });
    expect(".o_cp_matrix_table").toHaveCount(1);
    expect(".o_cp_cards").toHaveCount(0);
});

test("CR-185: el plan muestra lo de fuera de la venta y los tramos", async () => {
    onRpc("construction.resource.plan", "get_construction_plan_content", () => ({
        ...content(), plan_state: "to_approve", plan_label: "Plan por aprobar",
        outside: { title: "Partidas fuera de la venta · S/ 11,000.00 · 10.5 % del costo vendido", amounts: true,
            rows: [{ key: 9, item: "01.02.02", name: "Contrapiso", qty: "500.00 m²", unit: "22.00", cost: "11,000.00" }] },
        steps: [{ name: "1, Coordinador", user: "Coordinador ZZ", state: "pending", label: "Por revisar" }],
    }));
    await mountView({ type: "form", resModel: "construction.resource.plan", resId: 3,
        arch: `<form><field name="project_id"/><widget name="construction_plan_content"/></form>` });
    await animationFrame();
    expect(".o_cp_card").toHaveCount(5);
    expect(".o_cp_outside_title").toHaveText("Partidas fuera de la venta · S/ 11,000.00 · 10.5 % del costo vendido");
    expect(".o_cp_steps tbody tr").toHaveText("1, Coordinador Coordinador ZZ Por revisar");
});

test("CR-185: las partes que detienen el envío se apagan todas", async () => {
    await mountView({ type: "form", resModel: "res.config.settings",
        arch: `<form><field name="construction_send_parts" widget="construction_send_parts"/></form>` });
    const on = () => queryAllAttributes(".o_cp_required_on", "data-part");
    expect(on()).toEqual(["scope", "time"]);
    await click(".o_cp_required_tag[data-part='scope']");
    await animationFrame();
    await click(".o_cp_required_tag[data-part='time']");
    await animationFrame();
    expect(on()).toEqual([]);
});
