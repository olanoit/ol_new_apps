/**
 * Paquete 23 de CREVAL: pantalla Obras (CR-175 a CR-177) a 1280 × 720 con la
 * cartera ficticia ZZ (`home_portfolio_data.js`, comprobada contra el servidor
 * en `test_package_23_portfolio.py`).
 */
import { beforeEach, describe, expect, test } from "@odoo/hoot";
import { click, queryAll, queryAllTexts, queryOne, resize, waitFor } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { mockService, mountWithCleanup, onRpc, serverState } from "@web/../tests/web_test_helpers";
import { ConstructionPlannerHome } from "@al_construction_planner/home/home";
import { countLines } from "@al_construction_planner/home/pending_strip";
import { indicatorClass } from "@al_construction_planner/core/indicator_blocks";
import { ConstructionIndicatorSheet } from "@al_construction_planner_sale/indicator_sheet/indicator_sheet";
import { HOME_DATA } from "./home_portfolio_data";

describe.current.tags("desktop");
defineMailModels();

const OFFICE = "SO41-26-ZZA Oficina 306";
const TRIAL = "SO54-26-ZZB Oficina de prueba";
const LIGHTS = "SO57-26-ZZC Cambio de luminarias";
const ROOM = "SO58-26-ZZC Sala de reuniones";
const NAMES = [OFFICE, TRIAL, LIGHTS, ROOM];
const TOTAL = ".o_cp_home_total";
/** Alto que deja la barra de menús en una pantalla de 720. */
const HEIGHT = 720 - 46;

const clone = (value) => JSON.parse(JSON.stringify(value));
const text = (el) => el.textContent.replace(/\s+/g, " ").trim();
const texts = (selector, root) => [...(root || document).querySelectorAll(selector)].map(text);
const row = (name) => queryAll(".o_cp_home_row").find((el) => text(el).includes(name));
const cell = (tr, item, key = "executed") => tr.querySelector(`[data-item=${item}] .o_cp_home_${key}`);
const tone = (el) => ["red", "amber", "green"].find((name) => el.classList.contains(`o_cp_light_${name}`)) || "";
const light = (tr) => ["red", "amber", "green", "none"].find((name) => tr.querySelector(`.o_cp_dot_${name}`));
const signals = (tr) => texts(".o_cp_home_signal", tr);
const scroller = () => queryOne(".o_cp_home");

const AREAS = { site: "Obra", planning: "Planificación", purchase: "Compras", contracts: "Contratas", revenue: "Ingresos", other: "Otros" };
const pendingItems = (rows) =>
    rows.map(([area, label, count], index) => ({
        key: `zz_${index}`, area, label, count, area_label: AREAS[area], where: AREAS[area],
        role: "Plan: planificador + Ejecución: valida", action: { name: label },
    }));
const PENDING = [
    ["revenue", "Valorizaciones confirmadas por facturar", 2],
    ["site", "Avances reportados por validar", 0],
    ["planning", "Etapas sin contrata que empiezan en 2 semanas", 1],
    ["planning", "Líneas sin costo en planes en borrador", 0],
    ["planning", "Partidas propuestas por resolver", 0],
    ["purchase", "Necesidades sin OC en menos de 7 días", 1],
    ["purchase", "Último precio sobre el costo del plan", 0],
    ["contracts", "Liquidaciones por validar", 0],
    ["revenue", "Entregas semanales por confirmar", 0],
];

/** Monta Obras con los datos del servidor, cambiados por `change`. */
async function mountHome({ change = () => {}, pending = [], bands = {}, onMonth = () => {}, width = 1280 } = {}) {
    onRpc("construction.planner.home", "get_home_data", ({ kwargs }) => {
        const data = clone(HOME_DATA);
        data.month = kwargs.month || data.month;
        data.works.forEach((work) => (work.currency_symbol = "S/"));
        onMonth(data);
        change(data);
        return data;
    });
    onRpc("construction.planner.home", "get_home_pending", () => pendingItems(typeof pending === "function" ? pending() : pending));
    onRpc("construction.planner.home", "get_home_bands", () => bands);
    onRpc("construction.planner.home", "action_open_plan", ({ args }) => ({ tag: `plan ${args[0]}` }));
    onRpc("project.project", "action_construction_open_schedule", ({ args }) => ({ tag: `schedule ${args[0][0]}` }));
    await resize({ width, height: HEIGHT });
    await mountWithCleanup(ConstructionPlannerHome);
    await animationFrame();
    await animationFrame();
}

function expectVisible(el) {
    const view = scroller().getBoundingClientRect();
    const box = el.getBoundingClientRect();
    expect(box.top).toBeGreaterThan(view.top - 1);
    expect(box.bottom).toBeLessThan(view.bottom + 1);
    expect(box.left).toBeGreaterThan(view.left - 1);
    expect(box.right).toBeLessThan(view.right + 1);
}

beforeEach(() => {
    serverState.lang = "es_PE";
});

test("CR-175: total de la cartera y una fila por obra, todo a la vista", async () => {
    await mountHome({ pending: PENDING });
    expect(".o_cp_home_unit").toHaveText(
        "Miles de S/, sin IGV. En cada celda, arriba lo ejecutado y debajo, en gris, lo presupuestado para el mismo periodo."
    );
    expect(texts(".o_cp_home_total_count")).toEqual(["4 obras en ejecución"]);
    expect(texts(`${TOTAL} .o_cp_home_executed`)).toEqual(
        ["0.0", "0.0", "0.0", "—", "0.2 %", "0.3 %", "adelantado 0.5", "1.1", "0.0", "1.1", "334.4", "21.5 %"]
    );
    expect(texts(`${TOTAL} .o_cp_home_budget`)).toEqual(
        ["287.9", "4.7", "283.2", "98.4 %", "1.8 %", "86.1 %", "adelantado 281.9", "18.2", "12.5", "5.6", "", "21.5 %"]
    );
    expect(texts(".o_cp_home_bt")).toEqual(
        ["A hoy · venta, costo y margen", "Avance y valorización", "Mes · diciembre de 2026", "Al cierre", "Índices"]
    );
    expect(texts(".o_cp_home_period")).toEqual(
        ["Acumulado de la obra al 14/12/2026", "Acumulado de la obra al 14/12/2026", "Solo lo de ese mes", "Obra completa", "A hoy"]
    );
    // Sin barra horizontal; el total, las obras y los bloques, a la vista.
    expect(scroller().scrollWidth).toBe(scroller().clientWidth);
    expect(".o_cp_home_row").toHaveCount(4);
    for (const el of queryAll(`${TOTAL}, .o_cp_home_bh, .o_cp_home_row`)) {
        expectVisible(el);
    }
    const work = queryOne(`${TOTAL} .o_cp_home_work_cell`).getBoundingClientRect().width;
    expect(work).toBeGreaterThan(270);
    expect(work).toBeLessThan(290);
    // Ninguna cifra se corta.
    for (const el of queryAll(".o_cp_home_executed, .o_cp_home_budget")) {
        expect(el.scrollWidth).toBeLessThan(el.clientWidth + 1);
    }
    expect(getComputedStyle(row(OFFICE).querySelector(".o_cp_home_sep")).borderLeftWidth).toBe("2px");
    expect(row(OFFICE).querySelector("a.o_cp_home_work").title).toInclude("Residente de obra: ");
});

test("CR-175: la ayuda de una columna se abre al enfocarla con el teclado", async () => {
    await mountHome();
    const help = queryOne(".o_cp_home_labels [data-item=physical] .o_cp_home_help");
    const box = help.querySelector(".o_cp_home_help_text");
    expect(getComputedStyle(box).display).toBe("none");
    help.focus();
    expect(getComputedStyle(box).display).toBe("block");
    expect(text(box)).toInclude("avance programado a hoy");
    expect(".o_cp_home_labels .o_cp_home_help").toHaveCount(14);
});

test("CR-177: señales, semáforo y colores de cada obra", async () => {
    await mountHome();
    expect(NAMES.map((name) => light(row(name)))).toEqual(["amber", "red", "red", "none"]);
    expect(NAMES.map((name) => signals(row(name)))).toEqual([
        ["Vencida hace 161 d", "Sin costo programado"], [], ["Fin estimado +69 d"], ["Plan aprobado, sin avance"],
    ]);
    expect(text(row(OFFICE).querySelector(".o_cp_home_signals"))).toBe("En ejecución Vencida hace 161 d · Sin costo programado");
    const figure = (name, item) => [text(cell(row(name), item)), tone(cell(row(name), item))];
    expect(figure(OFFICE, "valued")).toEqual(["0.0 %", "red"]);
    expect(text(cell(row(OFFICE), "to_value", "budget"))).toBe("adelantado 287.9");
    expect(figure(TRIAL, "spi")).toEqual(["0.00", "red"]);
    expect(figure(LIGHTS, "physical")).toEqual(["13.4 %", "red"]);
    expect(figure(LIGHTS, "valued")).toEqual(["13.4 %", ""]);
    expect(figure(ROOM, "to_value")).toEqual(["adelantado 0.5", "amber"]);
    expect(cell(row(ROOM), "to_value").title).toBe("Se valorizó más que el avance físico.");
    expect(row(LIGHTS).querySelector(".o_cp_signal_late").title).toBe(
        "Proyección: inicio + duración ÷ SPI. Fin de contrato 18/12/2026, fin estimado 25/02/2027."
    );
    for (const tr of [queryOne(TOTAL), ...NAMES.map(row)]) {
        for (const item of ["sale", "cost", "margin", "margin_pct", "month_margin", "close_sale"]) {
            expect(tone(cell(tr, item))).toBe("");
        }
    }
    expect(["physical", "valued", "to_value", "month_valuation", "close_margin_pct"].map((item) => tone(cell(queryOne(TOTAL), item)))).toEqual(
        ["red", "red", "amber", "red", ""]
    );
    expect(".o_cp_home_footer").toHaveText(
        "Rojo: lo ejecutado queda bajo el umbral frente a lo presupuestado (Ajustes). La ayuda de cada encabezado explica de dónde sale la cifra."
    );
});

test("CR-177: con el umbral ámbar en 0.10, luminarias pasa a ámbar", async () => {
    await mountHome({
        change: (data) => {
            for (const work of data.works) {
                work.indicators.thresholds.index_amber = 0.1;
            }
        },
    });
    expect(tone(cell(row(LIGHTS), "physical"))).toBe("amber");
    expect(tone(cell(row(TRIAL), "physical"))).toBe("red");
});

test("CR-177: regla de color de cada columna", () => {
    const thresholds = { index_green: 0.95, index_amber: 0.9, margin_green: 10, margin_amber: 5 };
    const cases = [
        [{ rule: "ratio" }, 100, 95, ""],
        [{ rule: "ratio" }, 100, 92, "amber"],
        [{ rule: "ratio" }, 100, 89, "red"],
        [{ rule: "ratio" }, 0, 50, ""],
        [{ rule: "ratio" }, false, 50, ""],
        [{ rule: "cost" }, 100, 0, ""],
        [{ rule: "cost" }, 100, 80, ""],
        [{ rule: "cost" }, 92, 100, "amber"],
        [{ rule: "cost" }, 50, 100, "red"],
        [{ rule: "margin" }, 0.2, 0.12, ""],
        [{ rule: "margin" }, 0.2, 0.07, "amber"],
        [{ rule: "margin" }, 0.2, -0.1, "red"],
        [{ rule: "margin" }, 0.2, false, ""],
        [{}, 100, 1, ""],
        [{ advance: true }, 0, -500, "amber"],
        [{ advance: true }, 0, -20, ""],
    ];
    for (const [item, budget, executed, expected] of cases) {
        expect(indicatorClass(item, budget, executed, thresholds)).toBe(expected && `o_cp_light_${expected}`);
    }
});

test("CR-175 y CR-177: «En rojo», orden y mes", async () => {
    await mountHome({
        onMonth: (data) => {
            if (data.month === "2026-11-01") {
                for (const { indicators } of data.works) {
                    indicators.executed.month_valuation = 2000;
                }
            }
        },
    });
    await click(".o_cp_home_f_red");
    await animationFrame();
    expect(texts(".o_cp_home_row a.o_cp_home_work")).toEqual([TRIAL, LIGHTS]);
    expect(text(cell(queryOne(TOTAL), "close_sale"))).toBe("38.9");
    expect(texts(".o_cp_home_total_count")).toEqual(["2 obras en ejecución"]);
    await click(".o_cp_home_f_red");
    await animationFrame();
    await click(".o_cp_home_sort_late");
    await animationFrame();
    expect(texts(".o_cp_home_row a.o_cp_home_work")).toEqual([OFFICE, LIGHTS, TRIAL, ROOM]);

    const others = () =>
        queryAll(`${TOTAL} [data-item], .o_cp_home_row [data-item]`)
            .filter((el) => !el.dataset.item.startsWith("month")).map(text);
    const before = others();
    await click(".o_cp_home_month");
    await animationFrame();
    expect(".o_cp_home_year").toHaveText("2026");
    await click(".o_cp_home_months [data-month='2026-11']");
    await animationFrame();
    await animationFrame();
    expect(texts(".o_cp_home_month")).toEqual(["Mes · noviembre de 2026"]);
    expect(text(cell(queryOne(TOTAL), "month_valuation"))).toBe("8.0");
    expect(others()).toEqual(before);
});

test("CR-175: con 30 obras, el encabezado y el total quedan fijos; franja y «Ver»", async () => {
    mockService("action", { doAction: async (action) => expect.step(action.name) });
    await mountHome({
        change: (data) => {
            for (let number = 5; number <= 30; number++) {
                data.works.push({ ...clone(data.works[1]), project_id: number, project_name: `ZZ Obra ${number}` });
            }
        },
        bands: {
            1: [{ key: "zz", label: "Producción", chips: ["1 Corte"], tone: "green", text: "Sin desvíos", action: { name: "Franja" } }],
        },
    });
    const band = queryOne(".o_cp_home_row_band");
    expect(band.previousElementSibling).toBe(row(OFFICE));
    expect(Math.round(band.getBoundingClientRect().width)).toBe(Math.round(queryOne(TOTAL).getBoundingClientRect().width));
    await click(".o_cp_home_band_open");
    expect.verifySteps(["Franja"]);
    expect(scroller().scrollWidth).toBe(scroller().clientWidth);
    scroller().scrollTop = scroller().scrollHeight;
    await animationFrame();
    expect(scroller().scrollTop).toBeGreaterThan(500);
    expectVisible(queryOne(TOTAL));
    expectVisible(queryOne(".o_cp_home_bh_month"));
    expectVisible(queryOne(".o_cp_home_footer"));
});

test("CR-175: con menos ancho se desplazan los bloques y «Obra» queda fija", async () => {
    await mountHome({ width: 1000, pending: PENDING });
    expect(scroller().scrollWidth).toBeGreaterThan(scroller().clientWidth);
    const left = () => row(OFFICE).querySelector(".o_cp_home_work_cell").getBoundingClientRect().left;
    scroller().scrollLeft = 200;
    await animationFrame();
    expect(Math.round(left() - scroller().getBoundingClientRect().left)).toBe(0);
    // La barra y los pendientes no se van con la tabla.
    expect(Math.round(queryOne(".o_cp_home_pending").getBoundingClientRect().left - scroller().getBoundingClientRect().left)).toBe(0);
});

test("CR-175: sin «Ve montos» no hay columnas en soles ni franja de pendientes", async () => {
    await mountHome({
        change: (data) => {
            data.show_amounts = false;
            data.has_pending = false;
        },
    });
    expect(queryAll(".o_cp_home_labels [data-item]").map((el) => el.dataset.item)).toEqual(
        ["margin_pct", "physical", "valued", "close_margin_pct", "cpi", "spi"]
    );
    expect(".o_cp_home_unit").toHaveText(
        "En cada celda, arriba lo ejecutado y debajo, en gris, lo presupuestado para el mismo periodo."
    );
    expect(".o_cp_home_pending").toHaveCount(0);
    expect(scroller().scrollWidth).toBe(scroller().clientWidth);
});

test("CR-175: el menú «⋯» abre cada pantalla, según el acceso", async () => {
    mockService("action", {
        doAction: async (action) => expect.step([action.tag, action.context?.construction_project_id].filter(Boolean).join(" ")),
    });
    let access = true;
    await mountHome({ change: (data) => Object.assign(data, { has_schedule: access, has_schedule_report: access }) });
    const labels = ["Ficha de la obra", "Cronograma de la obra", "Cronograma valorizado", "Plan de recursos"];
    for (const label of labels) {
        await click(row(OFFICE).querySelector(".o_cp_home_more"));
        await animationFrame();
        expect(queryAllTexts(".o_cp_home_work_menu .dropdown-item")).toEqual(labels);
        await click(`.o_cp_home_work_menu .dropdown-item:contains("${label}")`);
        await animationFrame();
    }
    expect.verifySteps([
        "al_construction_planner_sale.indicator_sheet 1", "schedule 1", "al_construction_planner.schedule_report 1", "plan 1",
    ]);
    access = false;
    await click(".o_cp_home_bar .btn-link");
    await animationFrame();
    await click(row(OFFICE).querySelector(".o_cp_home_more"));
    await animationFrame();
    expect(queryAllTexts(".o_cp_home_work_menu .dropdown-item")).toEqual([labels[0], labels[3]]);
});

test("CR-176: un botón por tipo con casos y los tipos sin casos al final", async () => {
    await mountHome({ pending: PENDING });
    expect(".o_cp_home_pending_total").toHaveText("4");
    expect(texts(".o_cp_home_item:not(.d-none)")).toEqual([
        "Planificación · 1 · Etapas sin contrata que empiezan en 2 semanas",
        "Compras · 1 · Necesidades sin OC en menos de 7 días",
        "Ingresos · 2 · Valorizaciones confirmadas por facturar",
    ]);
    expect(queryAll(".o_cp_home_item")[0].title).toBe("Planificación. Lo atiende: Plan: planificador + Ejecución: valida");
    expect(".o_cp_pending_more").not.toBeVisible();
    expect(texts(".o_cp_home_zero")).toEqual(["6 tipos sin casos"]);
    await click(".o_cp_home_zero");
    await waitFor(".o_cp_home_zero_list");
    expect(queryAll(".o_cp_home_zero_list [data-area]").map((el) => el.dataset.area)).toEqual(
        ["site", "planning", "purchase", "contracts", "revenue"]
    );
    expect(".o_cp_home_zero_list .o_cp_home_item_zero").toHaveCount(6);
});

test("CR-176: nueve tipos con casos caben en dos líneas con «Ver ‹n› más»", async () => {
    await mountHome({ pending: PENDING.map(([area, label], index) => [area, label, 10 + index]) });
    const lines = () => new Set(
        queryAll(".o_cp_home_pending > *").filter((el) => el.offsetParent).map((el) => {
            const box = el.getBoundingClientRect();
            return Math.round((box.top + box.bottom) / 20);
        })
    ).size;
    const shown = queryAll(".o_cp_home_item:not(.d-none)").length;
    expect(shown).toBeLessThan(9);
    expect(".o_cp_pending_more").toHaveText(`Ver ${9 - shown} más`);
    expect(lines()).toBe(2);
    expect(text(queryAll(".o_cp_home_item")[0])).toInclude("Obra · 11 · Avances");
    await click(".o_cp_pending_more");
    await animationFrame();
    expect(".o_cp_home_item:not(.d-none)").toHaveCount(9);
    await click(".o_cp_pending_more");
    await animationFrame();
    expect(".o_cp_home_item:not(.d-none)").toHaveCount(shown);
});

test("CR-176: al volver de atender un pendiente baja su número, sin mover la tabla", async () => {
    let count = 2;
    let onClose;
    mockService("action", {
        doAction: async (action, options) => {
            expect.step(action.name);
            onClose = options.onClose;
        },
    });
    await mountHome({ pending: () => [["revenue", "Valorizaciones confirmadas por facturar", count]] });
    const top = () => queryOne(".o_cp_home_portfolio").getBoundingClientRect().top;
    const before = top();
    await click(".o_cp_home_item");
    expect.verifySteps(["Valorizaciones confirmadas por facturar"]);
    count = 1;
    onClose();
    await animationFrame();
    expect(top()).toBe(before);
    await animationFrame();
    await animationFrame();
    expect(texts(".o_cp_home_item")).toEqual(["Ingresos · 1 · Valorizaciones confirmadas por facturar"]);
    expect(top()).toBe(before);
});

test("CR-176: sin casos dice «Sin pendientes para hoy»", async () => {
    await mountHome({ pending: [["site", "Avances reportados por validar", 0]] });
    expect(".o_cp_home_pending_none").toHaveText("Sin pendientes para hoy");
    expect(texts(".o_cp_home_zero")).toEqual(["1 tipo sin casos"]);
});

test("CR-176: líneas que ocupan los botones", () => {
    expect(countLines([100, 100, 100], 320, 10)).toBe(1);
    expect(countLines([100, 100, 100], 319, 10)).toBe(2);
    expect(countLines([500, 100], 320, 10)).toBe(2);
    expect(countLines([], 320, 10)).toBe(1);
});

test("CR-177: la ficha muestra las señales, textos y colores de la fila", async () => {
    const work = clone(HOME_DATA.works.find((item) => item.project_name === OFFICE));
    onRpc("construction.project.indicators", "get_indicator_sheet", () => ({
        ...work.indicators,
        project_id: work.project_id, name: work.project_name, partner: work.partner, stage: work.stage,
        month: "2026-12-01", currency_symbol: "S/", show_amounts: true, close: { bac: 235440, eac: 235440 },
        schedule: { start: false, end: false, estimated_end: false, today: false }, charts: {},
        tracking: {}, valuations: [], specialties: [], changes: [],
    }));
    await mountWithCleanup(ConstructionIndicatorSheet, {
        props: { action: { context: { construction_project_id: work.project_id } } },
    });
    expect(".o_cp_is_signals").toHaveText("Vencida hace 161 d · Sin costo programado");
    expect(".o_cp_is_late").toHaveText("· Vencida hace 161 d");
    expect(".o_cp_is_header .o_cp_dot_amber").toHaveCount(1);
    expect(".o_cp_ind_valued .o_cp_ind_card_value").toHaveClass("o_cp_light_red");
    expect(".o_cp_ind_to_value .o_cp_ind_card_budget").toHaveText("presup. adelantado 287.9");
    expect(".o_cp_ind_month_margin .o_cp_ind_card_label").toHaveText("Valoriz. − costo");
    expect(".o_cp_ind_block_month .o_cp_ind_block_title").toHaveText(/mes · diciembre de 2026/i);
    for (const item of ["sale", "cost", "margin"]) {
        expect(tone(queryOne(`.o_cp_ind_${item} .o_cp_ind_card_value`))).toBe("");
    }
});
