/** @odoo-module **/

import { expect, test } from "@odoo/hoot";
import { click, edit, queryAll, queryAllTexts, queryRect } from "@odoo/hoot-dom";
import { cargaBaseline, tallerBaseline } from "./schedule_data";
import { defineScheduleModels, openSchedule, row, settle } from "./schedule_helpers";

defineScheduleModels();

const menu = ".algantt-menu-baseline > .dropdown-toggle";
const cell = (name, column) => row(name).querySelector(`[data-column-name="${column}"]`).textContent.trim();
const bar = (id) => document.querySelector(`.gantt_task_line[data-task-id="${id}"] .algantt-baseline-bar`);

test("CR-180: Fin base y Desvío en Tareas", async () => {
    const { screen } = await openSchedule("taller", { changes: tallerBaseline() });
    expect(queryAllTexts(".gantt_grid_head_cell").slice(1, 8)).toEqual(
        ["N°", "Tarea", "Días", "Inicio", "Fin", "Fin base", "Desvío"]);
    expect(Math.round(queryRect(".gantt_grid_head_cp_base_end").width)).toBe(84);
    expect(cell("Tarea 05", "cp_variance")).toBe("−1 d");
    expect(row("Tarea 05").querySelector(".algantt-early")).not.toBe(null);
    expect(cell("Tarea 10", "cp_variance")).toBe("Nueva");
    expect(cell("Tarea 04", "cp_variance")).toBe("");
    screen.revealRow("1020");
    await settle();
    expect([cell("Tarea 20", "cp_base_end"), cell("Tarea 20", "cp_variance")]).toEqual(["21/07/2026", "+2 d"]);
    expect(row("Tarea 20").querySelector(".algantt-late")).not.toBe(null);
    // La barra base, de 4 px, debajo de la de hoy; ninguna en un hito.
    const today = document.querySelector('.gantt_task_line[data-task-id="1020"]').getBoundingClientRect();
    const base = bar(1020).getBoundingClientRect();
    expect(Math.round(base.height)).toBe(4);
    expect(base.top >= today.bottom).toBe(true);
    expect(base.width < today.width).toBe(true);
    expect(bar(1022)).toBe(null);
});

test("CR-180: etapas con su barra base", async () => {
    await openSchedule("carga", { changes: cargaBaseline() });
    expect(queryAllTexts(".gantt_grid_head_cell")).toInclude("Desvío");
    expect([cell("2.1 Instalación", "cp_base_end"), cell("2.1 Instalación", "cp_variance")]).toEqual(["25/01/2027", "+5 d"]);
    expect(cell("1.2 Armado", "cp_variance")).toBe("");
    for (const id of ["s1", "s2", "t3", "g3_16"]) {
        expect(bar(id)).not.toBe(null);
    }
    await click(menu);
    expect(".algantt-baseline-item .small").toHaveText("Referencia · 2 etapas · automática");
});

test("CR-180: elegir con cuál comparar", async () => {
    const changes = tallerBaseline();
    changes.view = {};
    const { saved } = await openSchedule("taller", { changes, view: changes.view });
    changes.view = saved;
    expect(menu).toHaveText("Línea base: Carga del 22/12/2026");
    expect(menu).toHaveClass("algantt-baseline-on");
    await click(menu);
    expect(queryAllTexts(".algantt-baseline-item .small")).toEqual(
        ["Referencia · 98 tareas · automática", "20/12/2026 · 98 tareas · guardada a mano"]);
    await click(".algantt-baseline-none");
    await settle();
    expect(saved.baselines).toEqual({ "2:tasks": 0 });
    expect(menu).toHaveText("Línea base: ninguna");
    expect(queryAll(".gantt_grid_head_cp_base_end, .algantt-baseline-bar")).toHaveLength(0);
    await click(menu);
    await click('.algantt-baseline-item[data-id="7"]');
    await settle();
    // La referencia no se guarda: si cambia, la pantalla la sigue.
    expect(saved.baselines).toEqual({});
    expect(".gantt_grid_head_cp_base_end").toHaveCount(1);
});

test("CR-180: guardar la de hoy y proponer otra referencia", async () => {
    const asked = [];
    await openSchedule("taller", { changes: tallerBaseline(), answers: {
        action_construction_save_baseline: ({ args }) => {
            asked.push(args);
            return { id: 10, name: args[2], count: 98, is_reference: false };
        },
        action_construction_propose_baseline: ({ args }) => {
            asked.push(args);
            return { id: 3, name: "CLB/2026/00003", state: "to_approve" };
        },
    } });
    await click(menu);
    await click(".algantt-baseline-save");
    await settle();
    expect("#o_cp_baseline_name").toHaveValue("Planificación del 14/12/2026");
    await edit("Tras la reunión");
    await click(".o_cp_baseline_save");
    await settle();
    await click(menu);
    expect(".o_cp_baseline_propose").toHaveText(/Con ella se mide el aviso de desvío/);
    await click(".o_cp_baseline_propose");
    await settle();
    expect(".o_cp_baseline_send").not.toBeEnabled();
    await click("#o_cp_baseline_reason");
    await edit("Terreno entregado tarde");
    await settle();
    await click(".o_cp_baseline_send");
    await settle();
    expect(asked).toEqual([[[2], "tasks", "Tras la reunión"], [[2], 8, "Terreno entregado tarde"]]);
    expect(".o_dialog").toHaveCount(0);
});

test("CR-180: con un cambio en curso no se propone otro; sin permiso, tampoco", async () => {
    const changes = tallerBaseline();
    const fill = changes.edit;
    changes.edit = (data, options) => {
        fill.call(changes, data, options);
        data.construction.baseline.change = { id: 3, name: "CLB/2026/00003" };
    };
    await openSchedule("taller", { changes });
    await click(menu);
    expect(".o_cp_baseline_change").toHaveText(/Cambio en curso: CLB\/2026\/00003/);
    expect(".o_cp_baseline_propose").toHaveCount(0);
});

test("CR-180: quien no planifica solo compara", async () => {
    const changes = tallerBaseline();
    const fill = changes.edit;
    changes.edit = (data, options) => {
        fill.call(changes, data, options);
        data.construction.baseline.can_save = false;
    };
    await openSchedule("taller", { changes, context: { construction_baseline_id: 8 } });
    expect(menu).toHaveText("Línea base: Planificación del 20/12/2026");
    await click(menu);
    expect(".algantt-baseline-item").toHaveCount(2);
    expect(queryAll(".algantt-baseline-save, .o_cp_baseline_propose")).toHaveLength(0);
});

test("CR-180: al editar una celda cambia el desvío sin recargar", async () => {
    const { screen, calls } = await openSchedule("taller", { changes: tallerBaseline(), answers: {
        edit_gantt_cell: () => ({
            ok: true, warnings: [], chain: { text: "Listo.", undo: null },
            rescheduled: [{ id: 1015, start: "2026-07-14T13:00:00Z", end: "2026-07-17T22:00:00Z", days: 4, pushed: false }],
            construction_baseline: { summary: { id: 7, deviation: 3, deviation_text: "+3 días hábiles" }, rows: { 1015: 1, 1014: 3 } },
        }),
    } });
    screen.revealRow("1015");
    await settle();
    const before = calls.filter(([method]) => method === "get_gantt_data").length;
    await click(row("Tarea 15").querySelector('[data-cp-cell="days"]'));
    await settle();
    await edit("4", { confirm: "enter" });
    await settle();
    await settle();
    expect(calls.filter(([method]) => method === "get_gantt_data").length - before).toBeWithin(0, 1);
    expect(screen.termFinishTitle).toMatch(/Desvío contra «Carga del 22\/12\/2026»: \+/);
});
