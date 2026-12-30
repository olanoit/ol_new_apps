/**
 * Paquete 1.35: el tablero y la lista a 1280 × 720, con las vistas del módulo.
 * M135-02 (tarjeta del cancelado), M135-03 (sin resultados), M135-04 (lista) y
 * M135-05 (orden y fechas).
 */
import { beforeEach, describe, expect, test } from "@odoo/hoot";
import { click, queryAll, queryAllTexts, queryOne, resize, waitFor } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import {
    defineParams,
    MockServer, contains, defineActions, defineModels, editSearch, fields, getService, models, mountWithCleanup, onRpc, patchWithCleanup,
    serverState, validateSearch,
} from "@web/../tests/web_test_helpers";
import { WebClient } from "@web/webclient/webclient";
import { boardInfo } from "@al_construction_planner_mrp_furniture/request_board/board";
import { DATA } from "./request_135_data";

describe.current.tags("desktop");
defineMailModels();

const REQUEST = "construction.manufacturing.request";
const FIELDS = { char: "Char", boolean: "Boolean", date: "Date", integer: "Integer", float: "Float", monetary: "Monetary" };

class RequestStage extends models.Model {
    _name = "construction.request.stage";
    name = fields.Char();
    fold = fields.Boolean();
    _records = [
        { id: 1, name: "Por aprobar" }, { id: 2, name: "Corte" }, { id: 9, name: "Cerrado", fold: true },
    ];
}
class SiteTask extends models.Model {
    _name = "construction.test.task";
    name = fields.Char();
    construction_floor_task_id = fields.Many2one({ relation: "construction.test.task" });
}
const cancelled = {
    board_stage: "closed", board_stage_id: 9, state: "cancel", board_approval: "cancel",
    board_plan_status: false, board_can_priority: false, board_plant: false, board_head_id: false,
};
const REQUESTS = [
    { id: 1, name: "RQF/2026/00041", date_needed: "2026-12-23", board_date: "2026-12-23",
        board_date_text: "para el 23/12", board_plan_date_text: "plan 14/08", board_plan_late: true,
        board_plan_qty: 61, board_real_qty: 67, board_plan: 6100, board_real: 6710, board_pct: 10,
        board_plan_status: "over", board_over_names: "Exceden: Melamina blanca, Tapacanto 22 mm",
        board_title: "TORRE OCHO EDIFICIO DE VIVIENDAS · Torre A · Pisos 2 y 3 · Cocinas y closets",
        board_next: "Falta tu aprobación: revisa el exceso de material" },
    { id: 2, name: "RQF/2026/00042", board_plan_status: "none", board_real_qty: 12, board_real: 1200 },
    { id: 3, name: "RQF/2026/00039", date_needed: "2026-12-23", board_date: "2026-12-23",
        board_date_text: "para el 23/12", board_plan_qty: 20, board_real_qty: 18, board_plan: 2000,
        board_real: 1800, board_pct: -10 },
    { id: 4, name: "RQF/2026/00044", date_needed: "2027-02-03", board_date: "2027-02-03",
        board_date_text: "para el 03/02/27", priority: "3", board_plan_qty: 7, board_real_qty: 7,
        board_plan: 700, board_real: 700, board_stage: "cut", board_stage_id: 2 },
    { id: 5, name: "RQF/2026/00043", ...cancelled, board_target_id: 1, board_content: "Piso 2 · 3 muebles" },
    { id: 6, name: "RQF/2026/00050", ...cancelled, project_id: "TORRE NORTE", board_site: "TORRE NORTE" },
];

/** Los campos de las vistas, tal como los declara el servidor. */
function viewFields() {
    const make = {
        selection: ({ string, selection }) => fields.Selection({ string, selection }),
        many2one: ({ string, relation }) => fields.Many2one({ string, relation }),
        one2many: ({ string, relation }) => fields.Many2many({ string, relation }),
        monetary: ({ string }) => fields.Monetary({ string, currency_field: "currency_id" }),
    };
    return Object.fromEntries(Object.entries(DATA.fields).map(([name, field]) => [
        // El servidor simulado no busca texto en una relación: la obra va como texto.
        name, name !== "project_id" && make[field.type]?.(field)
            || fields[FIELDS[field.type] || "Char"]({ string: field.string })]));
}

class ManufacturingRequest extends models.Model {
    _name = REQUEST;
    constructor() {
        super(...arguments);
        Object.assign(this, viewFields());
    }
    is_global = fields.Boolean({ default: true });
    board_stage = fields.Char({ default: "analysis" });
    date_needed = fields.Date();
    analysis_state = fields.Char();
    board_over = fields.Boolean();
    board_mine = fields.Boolean();
    // Los que lee el reloj de actividades de la tarjeta.
    activity_exception_decoration = fields.Char();
    activity_exception_icon = fields.Char();
    activity_state = fields.Char();
    activity_summary = fields.Char();
    activity_type_icon = fields.Char();
    activity_type_id = fields.Many2one({ relation: "mail.activity.type" });
    space_task_ids = fields.Many2many({ relation: "construction.test.task" });
    _records = REQUESTS.map((record) => ({
        state: "draft", priority: "0", project_id: "TORRE OCHO", board_site: "TORRE OCHO", currency_id: 1,
        board_title: "TORRE OCHO · Piso 2", board_content: "Piso 2 · 21 muebles", board_furniture: 21,
        board_stage_id: 1, board_plan_status: "in", board_approval: "pending", board_plant: "Planta Norte",
        board_head_id: serverState.userId, board_can_priority: true, board_see_amounts: true,
        board_next: "Falta tu aprobación", board_progress_text: "Por aprobar", ...record,
    }));
    _views = {
        kanban: DATA.archs.kanban, list: DATA.archs.list,
        // El servidor simulado no busca a través de los muebles; el número basta.
        search: DATA.archs.search.replace(/filter_domain="[^"]*"/, `filter_domain="[('name', 'ilike', self)]"`),
    };
}
defineModels([RequestStage, SiteTask, ManufacturingRequest]);
defineParams({ lang_parameters: { date_format: "%d/%m/%Y" } });
defineActions([{
    id: 135, name: "Requerimientos de fabricación", res_model: REQUEST, type: "ir.actions.act_window",
    views: [[false, "kanban"], [false, "list"]], domain: [["is_global", "=", true]],
    context: { search_default_open: 1 }, search_view_id: [false, "search"],
    help: "<p class='o_view_nocontent_smiling_face'>Aún no hay requerimientos en bloque</p>",
}]);

let closed;
beforeEach(async () => {
    await resize({ width: 1280, height: 720 });
    patchWithCleanup(boardInfo, { measure: "qty", unfoldClosed: false });
    onRpc(REQUEST, "get_board_columns", () => ({
        see_amounts: true, columns: {
            1: { title: "Por aprobar", subtitle: "Planta", kind: "control", closed: false },
            2: { title: "Corte", subtitle: "Planta Norte", kind: "production", closed: false },
            9: { title: "Cerrado", subtitle: "", kind: "control", closed: true },
        } }));
    onRpc("res.users", "review_user_count", () => []);
    closed = [];
    onRpc(REQUEST, "get_board_closed", ({ args }) => {
        const requests = MockServer.env[REQUEST];
        const records = requests.search_read([...args[0], ["board_stage", "=", "closed"]]);
        closed.push(args[0]);
        return {
            exists: requests.length > 0, count: records.length,
            text: records.length === 1 ? `${records[0].name} · ${records[0].board_site} · Cancelado` : "",
        };
    });
});

async function open(viewType) {
    await mountWithCleanup(WebClient);
    await getService("action").doAction(135, { viewType });
    await animationFrame();
}
async function search(text) {
    await editSearch(text);
    await validateSearch();
    await animationFrame();
    await animationFrame();
}
const card = (number) => queryAll(".o_kanban_record:not(.o_kanban_ghost)").find((el) => el.textContent.includes(number));
const row = (number) => queryAll(".o_data_row").find((el) => el.textContent.includes(number));
const figures = (number) => queryAll(".o_cr_figure", { root: row(number) }).map((el) => el.textContent.trim());
const removeOpen = () => contains(".o_searchview_facet:contains(Abiertos) .o_facet_remove").click();

test("tablero: orden, dos fechas y año", async () => {
    await open("kanban");
    // Misma fecha: el número menor; sin fecha, al final.
    expect(queryAllTexts(".o_kanban_group:eq(0) .o_cr_number")).toEqual(
        ["RQF/2026/00039", "RQF/2026/00041", "RQF/2026/00042"]);
    const two = card("00041").querySelector(".o_cr_content");
    expect(two).toHaveText("Piso 2 · 21 muebles · para el 23/12 · plan 14/08");
    expect(two.querySelector(".o_cr_late")).toHaveText("plan 14/08");
    expect(two.querySelector(".o_cr_late")).toHaveStyle({ color: "rgb(168, 42, 31)", fontWeight: "600" });
    expect(card("00039").querySelector(".o_cr_content")).toHaveText("Piso 2 · 21 muebles · para el 23/12");
    expect(card("00044").querySelector(".o_cr_content")).toHaveText("Piso 2 · 21 muebles · para el 03/02/27");
});

test("tarjeta del cancelado: una etiqueta y a dónde pasó", async () => {
    await open("kanban");
    await removeOpen();
    await animationFrame();
    // Quitar el filtro a mano no despliega «Cerrado», que nace plegada.
    await contains(".o_kanban_group.o_column_folded").click();
    await animationFrame();
    const own = card("00043");
    expect(own.querySelector(".o_cr_content")).toHaveText("Piso 2 · 3 muebles");
    expect(queryAllTexts(".o_cr_status", { root: own })).toEqual(["Cancelado"]);
    expect(own.querySelector(".o_cr_status")).toHaveStyle({
        backgroundColor: "rgb(231, 233, 237)", color: "rgb(65, 72, 83)" });
    expect(queryAll(".o_cr_plant, .o_cr_foot, .o_cr_late, .o_cr_priority", { root: own })).toHaveCount(0);
    expect(own.querySelector(".o_cr_merged")).toHaveText("Se fusionó con RQF/2026/00041");
    const link = own.querySelector("a.o_cr_target");
    expect(link).toHaveStyle({ color: "rgb(1, 126, 132)", fontSize: "12.5px" });
    onRpc("/web/dataset/call_button/*", async (request) => {
        const { params } = await request.json();
        expect.step([params.method, params.args[0]]);
        return false;
    });
    await click(link);
    await animationFrame();
    expect.verifySteps([["action_open_target", [5]]]);
    expect(card("00050").querySelector(".o_cr_merged")).toBe(null);
});

test("lista: cifras en planchas, sin desplazamiento a 1280 px", async () => {
    await open("list");
    await removeOpen();
    await animationFrame();
    expect(queryAllTexts(".o_list_table thead th").filter(Boolean)).toEqual([
        "Número", "Prioridad", "Obra · piso", "Etapa", "Muebles", "Para el", "Plan (planchas)",
        "Real (planchas)", "Desvío", "Plan de material", "Aprobación", "Siguiente paso"]);
    expect(figures("00041")).toEqual(["61", "67", "+6"]);
    expect(figures("00039")).toEqual(["20", "18", "−2"]);
    expect(figures("00044")).toEqual(["7", "7", "0"]);
    expect(figures("00042")).toEqual(["–", "12", "–"]);
    expect(figures("00043")).toEqual(["–", "–", "–"]);
    expect(".o_list_view").not.toHaveText(/Sin real/);
    expect(row("00041").querySelector(".o_cr_more")).toHaveStyle({ color: "rgb(168, 42, 31)", fontWeight: "600" });
    expect(row("00039").querySelector(".o_cr_more")).toBe(null);
    expect(row("00041").querySelector("[data-status=over]")).toHaveAttribute(
        "title", "Exceden: Melamina blanca, Tapacanto 22 mm");

    // El cancelado: «Cancelado» en Aprobación, vacío en Plan de material, sin estrellas.
    expect(queryAllTexts(".o_cr_status", { root: row("00043") })).toEqual(["Cancelado"]);
    expect(row("00043").querySelector(".o_cr_priority")).toBe(null);

    // Anchos: el número entero y sin desplazamiento horizontal.
    const box = queryOne(".o_list_renderer");
    expect(box.scrollWidth).not.toBeGreaterThan(box.clientWidth);
    const width = (name) => queryOne(`th[data-name=${name}]`).getBoundingClientRect().width;
    // Con la barra de desplazamiento vertical (15 px) siguen quedando 210.
    expect(width("board_title")).not.toBeLessThan(225);
    expect(width("board_next")).not.toBeLessThan(140);
    for (const cell of queryAll("td[name=name]")) {
        expect(cell.scrollWidth).not.toBeGreaterThan(cell.clientWidth);
        expect(cell.textContent).toMatch(/RQF\/2026\/000\d\d/);
    }
    for (const head of queryAll("th[data-name]")) {
        expect(head.scrollWidth).not.toBeGreaterThan(Math.ceil(head.getBoundingClientRect().width));
    }
    // La fecha con su año (en español, dd/mm/aaaa) y la etapa se leen completas.
    const dates = queryAll("td[name=board_date]").filter((cell) => cell.textContent.trim());
    expect(dates.some((cell) => /^\d\d\/\d\d\/\d{4}$/.test(cell.textContent.trim()))).toBe(true);
    for (const cell of [...dates, ...queryAll("td[name=board_stage_id]")]) {
        expect(cell.scrollWidth).not.toBeGreaterThan(cell.clientWidth);
    }
    const lines = (name) => {
        const el = row("00041").querySelector(`td[name=${name}] .o_cr_clamp`);
        return Math.round(el.clientHeight / parseFloat(getComputedStyle(el).lineHeight));
    };
    expect(lines("board_title")).toBe(3);
    expect(lines("board_next")).toBe(2);
});

test("lista en soles: el desvío va en porcentaje", async () => {
    boardInfo.measure = "amount";
    await open("list");
    expect(queryAllTexts("th[data-name=board_plan], th[data-name=board_real]")).toEqual(["Plan", "Real"]);
    expect(figures("00041")[2]).toBe("+10.0 %");
    expect(figures("00042")[2]).toBe("–");
    const box = queryOne(".o_list_renderer");
    expect(box.scrollWidth).not.toBeGreaterThan(box.clientWidth);
});

for (const viewType of ["kanban", "list"]) {
    test(`sin resultados en ${viewType}: dice el cerrado y lo muestra`, async () => {
        await open(viewType);
        await search("00043");
        await waitFor(".o_cr_nothing");
        expect(".o_cr_nothing h2").toHaveText("Ningún requerimiento abierto con «00043»");
        expect(".o_cr_nothing h2").toHaveStyle({ fontSize: "19px", fontWeight: "600" });
        expect(".o_cr_nothing p").toHaveText("Hay 1 cerrado: RQF/2026/00043 · TORRE OCHO · Cancelado");
        expect(".o_cr_showclosed").toHaveStyle({ backgroundColor: "rgb(113, 75, 103)", height: "40px" });
        expect(JSON.stringify(closed.at(-1))).not.toMatch(/board_stage/);
        await click(".o_cr_showclosed");
        await animationFrame();
        await animationFrame();
        expect(".o_cr_nothing").toHaveCount(0);
        expect(queryAllTexts(".o_facet_value")).toEqual(["00043"]);
        const found = viewType === "kanban" ? card("00043") : row("00043");
        expect(found).toBeVisible();
    });
}

test("sin resultados: varios cerrados, ninguno y sin requerimientos", async () => {
    await open("list");
    await search("RQF/2026/0005");
    expect(".o_cr_nothing p").toHaveText(/Hay 1 cerrado/);
    await contains(".o_searchview_facet:contains(0005) .o_facet_remove").click();
    await search("99999");
    await waitFor(".o_cr_nothing");
    expect(".o_cr_nothing h2").toHaveText("Ningún requerimiento abierto con «99999»");
    expect(".o_cr_nothing p, .o_cr_showclosed").toHaveCount(0);
    onRpc(REQUEST, "get_board_closed", () => ({ exists: true, count: 4, text: "" }));
    await search("88888");
    expect(".o_cr_nothing p").toHaveText("Hay 4 cerrados");
    onRpc(REQUEST, "get_board_closed", () => ({ exists: false, count: 0, text: "" }));
    await search("77777");
    expect(".o_view_nocontent").toHaveText(/Aún no hay requerimientos en bloque/);
    expect(".o_cr_nothing").toHaveCount(0);
});
