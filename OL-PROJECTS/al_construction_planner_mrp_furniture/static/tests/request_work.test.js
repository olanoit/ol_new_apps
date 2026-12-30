/**
 * Paquete 1.35: la vista de trabajo a 1280 × 720 en cada estado, la fusión
 * (M135-01) y el requerimiento cancelado (M135-02). Los datos son los del
 * servidor (`request_135_data.js`).
 */
import { beforeEach, describe, expect, test } from "@odoo/hoot";
import { click, edit, queryAll, queryAllTexts, queryFirst, queryOne, resize, waitFor } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { makeMockEnv, mockService, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";
import { RequestWork } from "@al_construction_planner_mrp_furniture/request_work/work";
import { DATA } from "./request_135_data";

describe.current.tags("desktop");
defineMailModels();

const REQUEST = "construction.manufacturing.request";
const clone = (value) => JSON.parse(JSON.stringify(value));
const press = async (selector) => {
    await click(selector);
    await animationFrame();
};

let actions;
beforeEach(async () => {
    actions = [];
    mockService("action", { doAction: (action) => void actions.push(action) });
    await resize({ width: 1280, height: 720 });
});

async function mountWork(screen, change = () => {}) {
    const data = clone(DATA.screens[screen]);
    change(data);
    onRpc(REQUEST, "get_work_data", () => clone(data));
    onRpc(REQUEST, "get_history", () => [
        { id: 1, author: "Jefatura", date: "mar 29/12 15:38", body: "<p>Se fusionó</p>", changes: [] }]);
    await makeMockEnv({ config: { breadcrumbs: [] } });
    await mountWithCleanup(RequestWork, {
        props: { action: { params: { request_id: 7 } } } });
    await waitFor(".o_rw_work");
}

/** Abre «Más» y elige. */
async function choose(key) {
    await press(".o_rw_morebtn");
    await press(`.o_rw_menu [data-key=${key}]`);
}

const options = (count) => Array.from({ length: count }, (_, index) => ({
    id: 40 + index, number: `RQF/2026/0004${index}`, detail: `Piso ${index} · ${index + 1} muebles`,
    result: `${index + 4} muebles · fecha 0${index + 1}/01, la más próxima`,
}));

async function openMerge(count) {
    onRpc(REQUEST, "get_merge_panel", () => ({ number: "RQF/2026/00001", options: options(count), notifies: true }));
    onRpc(REQUEST, "action_merge", ({ args }) => {
        expect.step(args);
        return { number: "RQF/2026/00041" };
    });
    await mountWork("analysis");
    await choose("merge");
    await waitFor(".o_rp_option");
}

// M135-01 -------------------------------------------------------------------
test("fusionar: con tres, ninguno marcado y se fusiona el segundo", async () => {
    await openMerge(3);
    expect(queryAllTexts(".o_rp_option b")).toEqual(["RQF/2026/00040", "RQF/2026/00041", "RQF/2026/00042"]);
    expect(".o_rp_option input:checked").toHaveCount(0);
    expect(".o_rp_merged").toHaveCount(0);
    await click(".o_rp #o_rp_reason");
    await edit("Se cortan juntos");
    await animationFrame();
    expect(".o_rp_confirm").not.toBeEnabled();

    await press(".o_rp_option:eq(1) input");
    expect(".o_rp_option.o_rp_on").toHaveCount(1);
    expect(".o_rp_option:eq(1)").toHaveClass("o_rp_on");
    expect(".o_rp_option:eq(1)").toHaveStyle({
        backgroundColor: "rgb(240, 230, 237)", borderColor: "rgb(113, 75, 103)" });
    expect(".o_rp_option:eq(0)").toHaveStyle({ borderColor: "rgb(216, 218, 221)" });
    expect(".o_rp_merged").toHaveText(/5 muebles · fecha 02\/01, la más próxima/);
    expect(".o_rp_merged small").toHaveText("RQF/2026/00041 se cancela y enlaza aquí");
    expect(queryOne(".o_rp").getBoundingClientRect().width).toBe(460);

    await click(".o_rp #o_rp_reason");
    await edit("  ");
    await animationFrame();
    expect(".o_rp_confirm").not.toBeEnabled();
    await click(".o_rp #o_rp_reason");
    await edit("Se cortan juntos");
    await animationFrame();
    await press(".o_rp_confirm:enabled");
    expect.verifySteps([[7, 41, "Se cortan juntos"]]);
});

test("fusionar: con uno, viene marcado", async () => {
    await openMerge(1);
    expect(".o_rp_option input").toBeChecked();
    expect(".o_rp_confirm").not.toBeEnabled();
    await click(".o_rp #o_rp_reason");
    await edit("Juntos");
    await animationFrame();
    await press(".o_rp_confirm:enabled");
    expect.verifySteps([[7, 40, "Juntos"]]);
});

// M135-02 -------------------------------------------------------------------
test("fusionado: abre en lectura y lleva al que quedó", async () => {
    await mountWork("merged");
    const data = DATA.screens.merged.cancelled;
    expect(".o_rw_top h1").toHaveText(`${data.number} ${data.title}`);
    expect(queryAllTexts(".o_rw_top .o_rw_label")).toEqual(["Cancelado"]);
    expect(".o_rw_l_cancel").toHaveStyle({ backgroundColor: "rgb(231, 233, 237)", color: "rgb(65, 72, 83)" });
    expect(".o_rw_stars, .o_rw_bars, .o_rw_addbar, .o_rw_table, .o_rw_qty_input").toHaveCount(0);
    expect(queryAllTexts(".o_rw_topdata > span")).toEqual(
        ["1 mueble", "Corte: Planta de corte", "Armado: Planta de armado"]);
    expect(queryAllTexts("[role=tab]")).toEqual(["Avance"]);
    expect(".o_rw_cancelnote").toHaveStyle({ backgroundColor: "rgb(231, 233, 237)", fontSize: "14px" });
    expect(".o_rw_cancelnote b").toHaveText(data.notice);
    expect(".o_rw_cancelnote").toHaveText(/siguen allí\.\s*Motivo: Todo el piso/);
    expect(".o_rw_event").toHaveCount(data.events.length);

    // Los muebles que pasaron, por departamento.
    expect(".o_rw_navhead").toHaveText("Muebles que pasaron");
    expect(queryAllTexts(".o_rw_navitem")).toEqual(["Cocina"]);
    await press(".o_rw_navgroup");
    expect(".o_rw_navitem").toHaveCount(0);
    await press(".o_rw_navgroup");
    expect(".o_rw_navitem").toHaveCount(1);

    // Entra en la pantalla y los dos botones miden 40 px.
    const screen = queryOne(".o_rw_work");
    expect(screen.getBoundingClientRect().width).not.toBeGreaterThan(1280);
    expect(screen.scrollWidth).not.toBeGreaterThan(screen.clientWidth);
    expect(queryOne(".o_rw_mainbtn").getBoundingClientRect().height).toBe(40);
    expect(queryOne(".o_rw_morebtn").getBoundingClientRect().height).toBe(40);

    await press(".o_rw_morebtn");
    expect(queryAllTexts(".o_rw_menu .o-dropdown-item")).toEqual(["Historial", "Ver en Odoo"]);
    await press(".o_rw_menu [data-key=history]");
    await waitFor(".o_rp");
    expect(".o_rp").toHaveText(/Se fusionó/);
    await press(".o_rp_close");
    expect(".o_rp").toHaveCount(0);
    onRpc(REQUEST, "get_native_action", ({ args }) => ({ native: args[0] }));
    await choose("native");
    expect(actions.pop()).toEqual({ native: 7 });

    expect(".o_rw_mainbtn").toHaveText(`Abrir ${data.target.number}`);
    await press(".o_rw_mainbtn");
    expect(actions.pop().params).toEqual({ request_id: data.target.id });
    await press(".o_rw_back");
    expect(actions.pop()).toBe("al_construction_planner_mrp_furniture.action_construction_request_home");
});

test("cancelado sin fusión: sin botón y con quién lo canceló", async () => {
    await mountWork("cancelled", (data) => {
        // Con muchos muebles la cabecera sigue a la vista.
        const [group] = data.cancelled.groups;
        group.items = Array.from({ length: 60 }, (_, index) => ({ key: `m${index}`, name: `Mueble ${index}` }));
    });
    expect(".o_rw_mainbtn").toHaveCount(0);
    expect(".o_rw_navhead").toHaveText("Muebles");
    expect(".o_rw_cancelnote b").toHaveText(/^Se canceló el /);
    expect(".o_rw_cancelwhy").toHaveText(/^Lo canceló /);
    const list = queryFirst(".o_rw_navlist");
    list.scrollTop = 1500;
    await animationFrame();
    expect(list.scrollTop).toBeGreaterThan(200);
    const top = queryOne(".o_rw_top").getBoundingClientRect();
    expect(top.top).not.toBeLessThan(0);
    expect(top.bottom).toBeLessThan(720);
});

// Lo ya corregido: cada estado abre, se elige un nivel y cambia una estrella ----
for (const screen of ["analysis", "pending", "requested"]) {
    test(`abre en «${screen}»: niveles, pestañas y estrellas`, async () => {
        onRpc(REQUEST, "action_set_priority", ({ args }) => {
            expect.step(args);
            return args[1];
        });
        await mountWork(screen);
        const { header, stages } = DATA.screens[screen].work;
        expect(queryAllTexts(".o_rw_topline .o_rw_label")).toEqual(header.labels.map((label) => label.text));
        const row = stages.cut.families[0].rows[0];
        expect(".o_rw_table").toHaveText(new RegExp(row.name));

        // Un nivel: el mueble y el departamento; siempre planchas enteras o su parte.
        await press(".o_rw_navitem:first");
        expect(".o_rw_level").toHaveCount(1);
        expect(".o_rw_navitem:first").toHaveClass("o_rw_on");
        await press(".o_rw_navgroup:first .o_rw_navname");
        expect(".o_rw_navgroup:first").toHaveClass("o_rw_on");
        await press(".o_rw_navroot");
        expect(".o_rw_level").toHaveCount(0);

        for (const key of queryAll("[role=tab]").map((el) => el.dataset.tab)) {
            await press(`[data-tab=${key}]`);
            expect(`[data-tab=${key}]`).toHaveAttribute("aria-selected", "true");
        }

        // Tres estrellas distintas: cada una hace lo suyo.
        await press(".o_rw_stars button:eq(1)");
        expect(".o_rw_stars .fa-star").toHaveCount(2);
        await press(".o_rw_stars button:eq(2)");
        expect(".o_rw_stars .fa-star").toHaveCount(3);
        await press(".o_rw_stars button:eq(2)");
        expect(".o_rw_stars .fa-star").toHaveCount(0);
        expect.verifySteps([[7, "2"], [7, "3"], [7, "0"]]);
    });
}

// M135-05 -------------------------------------------------------------------
test("la cabecera muestra las dos fechas", async () => {
    await mountWork("analysis", (data) => {
        Object.assign(data.work.header.data[1], {
            text: "Se necesita el mié 23/12", late: false, plan: "plan vie 14/08", plan_late: true });
    });
    expect(".o_rw_topdata > span:eq(1)").toHaveText("Se necesita el mié 23/12 · plan vie 14/08");
    expect(".o_rw_topdata > span:eq(1)").not.toHaveClass("o_rw_due");
    expect(".o_rw_plandate:last").toHaveStyle({ color: "rgb(168, 42, 31)", fontWeight: "600" });
});
