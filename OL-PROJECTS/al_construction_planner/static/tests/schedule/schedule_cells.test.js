/** @odoo-module **/

import { expect, test } from "@odoo/hoot";
import { delay } from "@odoo/hoot-mock";
import { click, edit, press, queryFirst, queryRect, queryText, waitFor } from "@odoo/hoot-dom";
import { readDay, readPredecessors } from "@al_construction_planner/schedule/schedule_cells";
import { defineScheduleModels, openSchedule, row, settle } from "./schedule_helpers";

defineScheduleModels();

const cell = (name, field) => row(name).querySelector(`[data-cp-cell="${field}"]`);
const input = ".o_cp_cell_input";
const TWENTY = "Encadenar movió 20 tareas y 8 títulos. Fin programado: 14/08/2026 → 18/08/2026.";

/** Responde como el servidor y guarda lo que se le pidió. */
function server(changes = {}, answer = {}) {
    const asked = [];
    return {
        asked,
        changes,
        answers: {
            edit_gantt_cell: ({ args }) => {
                const [id, field, value, seen, chain] = args;
                asked.push({ number: id - 1000, field, value, seen, chain });
                const result = typeof answer === "function" ? answer(asked.at(-1), changes) : answer;
                return { ok: true, rescheduled: [], warnings: [], ...result };
            },
        },
    };
}

test("la notación de Project", () => {
    expect(readPredecessors("20FC+12; 23cc, 7")).toEqual([
        { text: "20FC+12", number: 20, type: "FS", lag: 12 },
        { text: "23cc", number: 23, type: "SS", lag: 0 },
        { text: "7", number: 7, type: "FS", lag: 0 },
    ]);
    expect(readPredecessors("12FS-3d")[0].lag).toBe(-3);
    expect(readPredecessors("20X")[0].number).toBe(null);
});

test("CR-179, 1: Días con el ratón y Enter; baja a la fila siguiente", async () => {
    const mock = server({}, (asked, changes) => {
        changes.tasks = { 20: { days: 4, end: "2026-07-24T22:00:00Z" } };
        return {
            rescheduled: [{ id: 1020, start: "2026-07-20T13:00:00Z", end: "2026-07-24T22:00:00Z", days: 4, pushed: false }],
            chain: { text: TWENTY, tasks: 20, titles: 8, undo: [{ id: 1020 }] },
            construction_term: { start: "13/07/2026", finish: "18/08/2026", contract_end: "16/08/2026", contract_days: 35, excess: 2 },
        };
    });
    const { screen } = await openSchedule("taller", mock);
    screen.revealRow("1020");
    await settle();
    await click(cell("Tarea 20", "days"));
    await settle();
    expect(input).toHaveValue("2");
    expect(row("Tarea 20")).toHaveClass("o_cp_row_editing");
    expect(Math.round(queryRect(".o_cp_cell_help").width)).toBe(470);
    await edit("4");
    await press("Enter");
    await waitFor(".algantt-chain-text");
    // El mensaje le quita alto a la grilla: la fila siguiente vuelve a la vista.
    await delay(250);
    expect(mock.asked).toEqual([{
        number: 20, field: "days", value: "4", chain: true,
        seen: { start: "2026-07-20T13:00:00Z", end: "2026-07-21T22:00:00Z", preds: mock.asked[0].seen.preds },
    }]);
    expect(".algantt-chain-text").toHaveText(TWENTY);
    expect(cell("Tarea 20", "days")).toHaveText("4");
    expect(".o_cp_term_finish").toHaveText(/18\/08\/2026 · \+2 días/);
    // Enter guarda y baja a la siguiente que se edita.
    expect(row("Tarea 21")).toHaveClass("o_cp_row_editing");
    expect(input).toBeFocused();
    await press("Escape");
    await settle();
    expect(input).toHaveCount(0);
});

test("CR-179, 5 y 6: la ayuda traduce y el error no borra lo escrito", async () => {
    const mock = server({}, ({ value }) => value === "24"
        ? { error: "Esta dependencia forma un círculo: 20 → 24 → 20." }
        : value === "120FC" ? { error: "No existe la tarea N° 120 en este cronograma." } : {});
    const { screen } = await openSchedule("taller", mock);
    screen.revealRow("1024");
    await settle();
    await click(cell("Tarea 24", "preds"));
    await settle();
    expect(input).toHaveValue("20FC+12");
    expect(queryText(".o_cp_cell_help").replace(/\s+/g, " ")).toBe(
        "20FC+12 Tarea 20 · Fin a comienzo · 12 días hábiles de espera Tipos: FC, CC, FF y CF. " +
        "Separe varias con punto y coma: 20FC+12; 23CC. Enter guarda, Esc cancela.");
    await press("Escape");
    await settle();
    await click(cell("Tarea 20", "preds"));
    await settle();
    for (const [text, error] of [["24", "Esta dependencia forma un círculo: 20 → 24 → 20."],
        ["120FC", "No existe la tarea N° 120 en este cronograma."]]) {
        await edit(text);
        await settle();
        await press("Enter");
        await waitFor(".o_cp_cell_error");
        expect(".o_cp_cell_error").toHaveText(error);
        expect(input).toHaveValue(text);
        expect(input).toHaveAttribute("aria-invalid", "true");
    }
    await edit("19");
    await settle();
    expect(".o_cp_cell_error").toHaveCount(0);
});

test("CR-179, 9: Tab recorre las celdas de la fila", async () => {
    const mock = server();
    await openSchedule("taller", mock);
    await click(cell("Tarea 05", "days"));
    await settle();
    for (const label of ["Inicio", "Fin", "Predecesoras"]) {
        await press("Tab");
        await settle();
        expect(input).toHaveAttribute("aria-label", label);
    }
    await press("Tab");
    await settle();
    expect(row("Tarea 06")).toHaveClass("o_cp_row_editing");
    expect(input).toHaveAttribute("aria-label", "Días");
    await press(["Shift", "Tab"]);
    await settle();
    expect(row("Tarea 05")).toHaveClass("o_cp_row_editing");
    // Sin cambios, nada va al servidor.
    expect(mock.asked).toEqual([]);
});

test("CR-179, 10: un título dice por qué no se edita", async () => {
    await openSchedule("taller");
    await click(cell("Tarea 04", "start"));
    await settle();
    expect(input).toHaveCount(0);
    expect(".o_cp_cell_help").toHaveText("Las fechas de un título salen de sus tareas.");
    await click(".o_cp_schedule_title");
    await settle();
    expect(".o_cp_cell_help").toHaveCount(0);
});

test("CR-179, 7: sin «Encadenar», la celda muestra la alerta", async () => {
    const mock = server({}, (asked, changes) => {
        changes.preds = { 24: "20FC+14" };
        changes.tasks = { 24: { required_start: "2026-08-17" } };
        return { chain: { text: "La tarea conserva sus fechas: para cumplir debería empezar el 17/08/2026.", undo: [] } };
    });
    const { screen } = await openSchedule("taller", mock);
    screen.revealRow("1024");
    await click(".algantt-chain-toggle input");
    await click(cell("Tarea 24", "preds"));
    await settle();
    await edit("20FC+14");
    await press("Enter");
    await waitFor(".o_cp_required");
    expect(mock.asked[0].chain).toBe(false);
    expect(queryFirst(".o_cp_required").title).toBe("Para cumplir sus predecesoras debería empezar el 17/08/2026.");
    expect(cell("Tarea 24", "preds")).toHaveText("20FC+14");
});

test("CR-179, 12: otra persona cambió la tarea", async () => {
    const mock = server({}, (asked, changes) => {
        changes.tasks = { 5: { days: 3 } };
        return { conflict: "Otra persona cambió esta tarea después de abrir la pantalla." };
    });
    await openSchedule("taller", mock);
    await click(cell("Tarea 05", "days"));
    await settle();
    await edit("2");
    await press("Enter");
    await waitFor(".o_cp_cell_update");
    await click(".o_cp_cell_update");
    await settle();
    await settle();
    expect(input).toHaveCount(0);
    expect(cell("Tarea 05", "days")).toHaveText("3");
});

test("CR-179, 11: los días de una etapa", async () => {
    const asked = [];
    await openSchedule("carga", { answers: {
        action_gantt_edit_cell: ({ args, kwargs }) => {
            asked.push([...args, kwargs.chain]);
            return { lines: 1, notified: ["RQ/00001"], stages: [], notice: "" };
        },
    } });
    await click(cell("Piso 01", "days"));
    await settle();
    expect(".o_cp_cell_help").toHaveText("Las fechas de un nivel de la obra salen de sus etapas.");
    await click(cell("1.2 Armado", "days"));
    await settle();
    await edit("6");
    await press("Enter");
    await waitFor(".o_notification");
    expect(asked).toEqual([[[1], "days", "6", { start: "2026-12-17", end: "2026-12-21" }, true]]);
    expect(".o_notification").toHaveText(/Aviso a Logística: RQ\/00001/);
});

test("CR-179: la fecha se escribe día/mes/año, con o sin año", () => {
    for (const [text, day] of [
        ["24/07/2026", "2026-07-24"], ["24/7/26", "2026-07-24"], ["24-7", "2026-07-24"], ["2407", "2026-07-24"],
        ["24072026", "2026-07-24"], ["2026-07-24", "2026-07-24"], ["31/02/2026", null], ["mañana", null], ["", null],
    ]) {
        expect(readDay(text, "2026-07-20")).toBe(day);
    }
});

test("CR-179, 3: la fecha escrita se guarda con Enter y también desde el calendario", async () => {
    const mock = server({});
    const { screen } = await openSchedule("taller", mock);
    screen.revealRow("1040");
    await settle();
    await click(cell("Tarea 40", "start"));
    await settle();
    expect(input).toHaveValue("10/08/2026");
    expect(input).toBeFocused();
    expect(".o_datetime_picker").toHaveCount(1);
    await edit("ayer");
    await press("Enter");
    await settle();
    expect(".o_cp_cell_error").toHaveText("No se entiende «ayer». Ejemplo: 24/07/2026.");
    expect(mock.asked).toHaveLength(0);
    await edit("12/8");
    await press("Enter");
    await delay(250);
    expect(mock.asked[0]).toMatchObject({ number: 40, field: "start", value: "2026-08-12" });
    await press("Escape");
    await settle();
    await click(cell("Tarea 40", "end"));
    await settle();
    await click(".o_datetime_picker .o_date_item_cell:not(.o_out_of_range):contains(/^19$/)");
    await delay(250);
    expect(mock.asked[1]).toMatchObject({ number: 40, field: "end", value: "2026-08-19" });
    expect(".o_datetime_picker").toHaveCount(0);
});
