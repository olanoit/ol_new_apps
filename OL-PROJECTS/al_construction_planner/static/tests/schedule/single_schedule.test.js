/** @odoo-module **/

import { expect, test } from "@odoo/hoot";
import { delay } from "@odoo/hoot-mock";
import { click, edit, press, queryAllTexts, waitFor } from "@odoo/hoot-dom";
import { defineScheduleModels, openSchedule, row, settle } from "./schedule_helpers";

defineScheduleModels();

const cell = (name, field) => row(name).querySelector(`[data-cp-cell="${field}"]`);
const HELD = "Alimentador tiene la orden P00123 emitida: su inicio no se cambia. El fin se puede ampliar.";
const QUESTION = {
    task_id: 1015, name: "02.05.01 Anaquel metálico", start: ["14/07/2026", "15/07/2026"], end: ["16/07/2026", "17/07/2026"],
    days: 3, earlier: ["14/07/2026"], earlier_count: 1, late: [], late_count: 0, needs_count: 1, needs: ["14/07", "15/07"],
    documents: [{ name: "RQO00045", date: "11/07/2026" }], documents_count: 1, finish: ["14/08/2026", "14/08/2026"], postponed: true,
};

/** ZZ-TALLER con un solo cronograma: los títulos 4 y 19 son partidas. */
function single(extra = {}) {
    return {
        edit(data) {
            const parents = new Set(data.tasks.map((task) => task.parent_id));
            for (const task of data.tasks) {
                task.schedule_kind = [4, 19].includes(task.number) ? "partida"
                    : parents.has(task.id) ? "title" : task.days ? "activity" : "milestone";
            }
            Object.assign(data.tasks.find((task) => task.number === 19), { start_lock: HELD });
            Object.assign(data.construction, { single_schedule: true, ...extra });
        },
    };
}

async function unfold(screen, number) {
    screen.gantt.open(1000 + number);
    screen.revealRow(String(1000 + number));
    await settle();
}

test("CR-222: partidas plegadas, sin «Ver» ni la carga del paquete 20", async () => {
    const { screen } = await openSchedule("taller", { changes: single() });
    expect(".o_cp_view").toHaveCount(0);
    expect(".o_cp_load_project").toHaveCount(0);
    expect(row("Tarea 04")).not.toBe(undefined);
    expect(row("Tarea 05")).toBe(undefined);
    expect('.gantt_task_line[data-task-id="1004"]').toHaveClass("o_cp_kind_partida");
    expect('.gantt_task_line[data-task-id="1003"]').toHaveClass("o_cp_kind_title");
    expect(queryAllTexts(".o_cp_legend span").join(" ")).toMatch(/Partida: del inicio de su primera actividad al fin de la última/);
    await unfold(screen, 4);
    expect(row("Tarea 05")).not.toBe(undefined);
    expect('.gantt_task_line[data-task-id="1005"]').toHaveClass("o_cp_kind_activity");
    // Lo desplegado sigue así después de guardar un cambio.
    await screen.reloadInPlace();
    await settle();
    expect(row("Tarea 05")).not.toBe(undefined);
    expect(row("Tarea 20")).toBe(undefined);
    expect(row("Tarea 19").querySelector(".o_cp_start_lock").title).toBe(HELD);
});

test("CR-222: con orden emitida, el motivo debajo de la barra", async () => {
    const { screen } = await openSchedule("taller", { changes: single(), answers: {
        edit_gantt_cell: () => ({ ok: false, held: { text: HELD, model: "purchase.order", id: 7 } }),
    } });
    await unfold(screen, 19);
    await click(cell("Tarea 20", "start"));
    await settle();
    await edit("22/07/2026");
    await press("Enter");
    await waitFor(".o_cp_kept");
    expect(".o_cp_kept").toHaveText(new RegExp("P00123 emitida"));
    expect(".o_cp_kept_order").toHaveText("Abrir la orden");
    expect(".o_dialog").toHaveCount(0);
    expect(cell("Tarea 20", "start")).toHaveText("20/07/2026");
});

test("CR-222: la partida empezada pregunta y pide un motivo", async () => {
    const asked = [];
    const { screen } = await openSchedule("taller", { changes: single(), answers: {
        edit_gantt_cell: ({ kwargs }) => {
            const reason = kwargs.context?.construction_start_reason;
            asked.push(reason || "");
            return reason ? { ok: true, rescheduled: [], warnings: [], chain: { text: "Listo", undo: null } } : { ok: false, question: QUESTION };
        },
    } });
    await unfold(screen, 4);
    const change = async () => {
        await click(cell("Tarea 05", "start"));
        await settle();
        await edit("15/07/2026");
        await press("Enter");
        await waitFor(".o_dialog .o_cp_start_effects");
        await settle();
    };
    await change();
    expect(".o_dialog .modal-title").toHaveText("Cambiar el inicio · 02.05.01 Anaquel metálico");
    expect(".o_cp_start_earlier").toHaveText(/14\/07\/2026/);
    expect(queryAllTexts(".o_cp_start_effects th")).toEqual(["Cambia", "Se avisa y conserva su fecha", "No cambia"]);
    expect(".o_cp_start_change").not.toBeEnabled();
    expect(".o_cp_start_keep").toBeFocused();
    await window.cpShot?.("222_cambiar_inicio");
    await click(".o_cp_start_keep");
    await waitFor(".o_cp_kept");
    expect(".o_cp_kept").toHaveText(/conserva su inicio/);
    expect(asked).toEqual([""]);
    await change();
    await click("#o_cp_start_reason");
    await edit("Llegó tarde el metal");
    await settle();
    await click(".o_cp_start_change");
    await waitFor(".algantt-chain-text");
    await delay(150);
    expect(asked).toEqual(["", "", "Llegó tarde el metal"]);
    expect(".o_cp_kept").toHaveCount(0);
    await press("Escape");
});

test("CR-222: mover todo el cronograma", async () => {
    let moved = 0;
    await openSchedule("taller", {
        changes: single({ move_to: "03/08/2026", contract_notice: "El cronograma empieza el 13/07/2026 y la obra el 03/08/2026." }),
        answers: {
            construction_move_gantt_schedule: () => {
                moved++;
                return { ok: true, rescheduled: [], warnings: [], chain: { text: "El cronograma se movió al 03/08/2026.", undo: [{ id: 1005 }] } };
            },
        },
    });
    expect(".o_cp_move_schedule").toHaveText("Mover todo el cronograma al 03/08/2026");
    await click(".o_cp_move_schedule");
    await waitFor(".algantt-chain-text");
    expect(moved).toBe(1);
    expect(".algantt-chain-text").toHaveText("El cronograma se movió al 03/08/2026.");
    expect(".algantt-undo").toHaveCount(1);
});
