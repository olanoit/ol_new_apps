/** @odoo-module **/

import { expect, test } from "@odoo/hoot";
import { click, edit, press, queryAll, queryAllTexts, queryFirst, queryRect, queryText, waitFor } from "@odoo/hoot-dom";
import { defineScheduleModels, openSchedule, row, settle, visible } from "./schedule_helpers";

defineScheduleModels();

const menu = (name) => `.algantt-menu-${name} > .dropdown-toggle`;
const heads = () => queryAll(".gantt_grid_head_cell").map((node) => node.dataset.columnId);

test("CR-178, 1: ZZ-TALLER a 1280 × 720, seis semanas y 15 filas", async () => {
    await openSchedule("taller");
    expect(heads()).toEqual([
        "al_select", "cp_number", "text", "cp_days", "start_date", "end_date", "cp_preds", "cp_progress"]);
    const area = queryRect(".gantt_task");
    for (const week of ["13–19/7", "20–26/7", "27/7–2/8", "3–9/8", "10–16/8", "17–23/8"]) {
        const cell = queryAll(".gantt_scale_cell.o_cp_week").find((node) => node.textContent.includes(week));
        const rect = cell?.getBoundingClientRect();
        expect(Boolean(rect && rect.left >= area.left - 1 && rect.right <= area.right + 1)).toBe(true, {
            message: `la semana ${week} se ve completa` });
    }
    expect(queryAll(".gantt_scale_cell.o_cp_week").find((node) => node.textContent.includes("13–19/7")).textContent)
        .toInclude("Sem 1");
    const rows = queryAll(".gantt_grid_data .gantt_row").filter((node) => visible(node, queryRect(".gantt_grid_data")));
    expect(rows.length).toBeGreaterThan(14);
    expect(queryRect(".algantt-menubar").height).toBeLessThan(50);
    expect(".o_cp_term").toHaveText(/Fin contractual 16\/08\/2026 · 35 días/);
    expect(".o_cp_legend").toHaveText(/Línea base/);
});

test("CR-178, 2: a 1225 × 631 se ven barras al abrir", async () => {
    await openSchedule("taller", { size: [1225, 631] });
    const bars = queryAll(".gantt_task_line").filter((node) => visible(node, queryRect(".gantt_task")));
    expect(bars.length).toBeGreaterThan(5);
});

test("CR-178, 3, 6, 7 y 8: acciones con filas marcadas y paneles debajo", async () => {
    await openSchedule("carga");
    expect(heads()).toEqual([
        "al_select", "text", "cp_days", "start_date", "end_date", "cp_amount", "cp_progress", "cp_partner"]);
    expect(row("1.2 Armado").querySelector(".o_cp_unassigned").textContent).toBe("Por asignar");
    expect(queryRect(".gantt_task").width / queryRect(".algantt-container").width).toBeGreaterThan(0.39);
    expect(".algantt-actionbar").toHaveCount(0);
    await click(row("1.2 Armado").querySelector(".algantt-check"));
    await settle();
    expect(".algantt-selection-clear").toHaveText("1 fila marcada ×");
    expect(queryAllTexts(".algantt-actionbar-label")).toEqual(["Programar", "Ejecutar"]);
    expect(queryAllTexts(".algantt-extra-button")).toEqual([
        "Compra masiva", "Requerimiento de materiales", "Asignar contrata", "Registrar avance", "Desplazar fechas"]);
    expect(".algantt-extra-button:first").toHaveAttribute("title", "Programar compra masiva");
    // Con la primera fila se abren sus recursos; la carga, al lado.
    expect(".o_cp_selection_title").toHaveText("1.2 Armado");
    await click(".o_cp_toggle_load");
    await settle();
    expect(Math.round(queryRect(".o_cp_schedule_panel").width)).toBe(250);
    expect(".gantt_grid_head_al_select .algantt-check").toHaveAttribute("aria-checked", "mixed");
    // Cerrado por el usuario, no se vuelve a abrir en la sesión.
    await click(".o_cp_panel_close");
    await click(".algantt-selection-clear");
    await settle();
    expect(".algantt-actionbar").toHaveCount(0);
    await click(row("2.1 Instalación").querySelector(".algantt-check"));
    await settle();
    expect(".o_cp_schedule_panel").toHaveCount(0);
});

test("CR-178, 4: la casilla del encabezado marca toda la obra o lo filtrado", async () => {
    await openSchedule("carga");
    queryFirst(".gantt_grid_head_al_select .algantt-check").focus();
    await press("Space");
    await settle();
    expect(row("2.1 Instalación").querySelector(".algantt-check-on")).not.toBe(null);
    expect(".gantt_grid_head_al_select .algantt-check").toHaveAttribute("aria-checked", "true");
    await click(".algantt-selection-clear");
    await click(menu("filters"));
    await click('.o_cp_stage_node[data-code="assembly"]');
    await settle();
    expect(row("2.1 Instalación")).toBe(undefined);
    expect(menu("filters")).toHaveText("Filtros (1)");
    await click(".gantt_grid_head_al_select .algantt-check");
    await settle();
    expect(row("1.2 Armado").querySelector(".algantt-check-on")).not.toBe(null);
    await click(".algantt-filters-clear");
    await settle();
    expect(row("2.1 Instalación")).not.toBe(undefined);
});

test("CR-178, 5: carga semanal de ZZ-CARGA al 14/12/2026", async () => {
    await openSchedule("carga", { view: { load: true } });
    expect(queryAllTexts(".o_cp_load_table thead tr:first-child th")).toEqual([
        "Etapa y quién la hace", "Por semana · soles", "Acumulado · soles"]);
    expect(queryText(".o_cp_load_table thead tr:last-child th:first-child")).toMatch(/Sem 1\s+14–20\/12/);
    const cells = queryAllTexts(".o_cp_load_total td").map((text) => text.replace(/\s+/g, " "));
    expect(cells).toEqual(["Total", "0 de 5,850", "1,950", "—", "—", "—", "4,794", "1,598", "14,192", "0", "0", "—"]);
    expect(".o_cp_load_diff").toHaveCount(0);
    expect(queryFirst(".o_cp_load_total td:eq(1)").title).toInclude("Diferencia ejecutado − plan");
});

test("CR-178, 6 y 9: plan a hoy en la barra inferior", async () => {
    await openSchedule("carga", { today: "2026-12-18" });
    expect(queryText(".o_cp_bottom_summary").replace(/\s+/g, " "))
        .toBe("Plan S/ 14,192 · Plan a hoy S/ 3,900 · Ejecutado S/ 0");
    await click(".o_cp_toggle_load");
    await settle();
    expect(".o_cp_bottom_summary").toHaveCount(0);
    expect(queryText(".o_cp_load_total td:last-child")).toBe("0 %");
});

test("CR-178, 8: «Mostrar» se guarda y «Restablecer la vista» lo devuelve", async () => {
    const { saved } = await openSchedule("carga");
    await click(menu("show"));
    await click('[data-key="stages.current"]');
    await settle();
    expect(heads()).toInclude("cp_current");
    expect(saved.columns.stages.current).toBe(true);
    await click('.algantt-menu-show [data-key="reset"]');
    await waitFor(".gantt_grid_head_cp_partner");
    await settle();
    expect(heads()).not.toInclude("cp_current");
    expect(saved).toEqual({});
});

test("CR-178, 8: al volver, la columna sigue", async () => {
    await openSchedule("carga", { view: { columns: { stages: { current: true } } } });
    expect(heads()).toInclude("cp_current");
});

test("CR-178, 9: sin «Ve montos» no hay soles", async () => {
    await openSchedule("carga", { amounts: false });
    expect(heads()).not.toInclude("cp_amount");
    expect(".o_cp_bottom_summary, .o_cp_toggle_load").toHaveCount(0);
    await click(menu("show"));
    expect('[data-key="stages.amount"]').toHaveCount(0);
});

test("CR-178, 10 y 13: obra sin plan de recursos", async () => {
    await openSchedule("taller");
    await click(row("Tarea 05").querySelector(".algantt-check"));
    await settle();
    expect(row("Tarea 05").querySelector(".algantt-check-on")).not.toBe(null);
    expect(".algantt-actionbar").toHaveCount(0);
    expect(".o_cp_toggle_resources").not.toBeEnabled();
    expect(".o_cp_toggle_load").not.toBeEnabled();
    expect(".o_cp_open_io").not.toBeEnabled();
    expect(".o_cp_bottombar").toHaveText(/La obra no tiene plan de recursos: sin recursos ni carga semanal/);
});

test("CR-178, 11: búsqueda, EDT, líneas base y exportar", async () => {
    await openSchedule("taller");
    await click(menu("show"));
    await click('.algantt-menu-show [data-key="wbs"]');
    await waitFor(".gantt_grid_head_wbs");
    await click(menu("export"));
    expect('.algantt-menu-export [data-key="xlsx"]').toBeVisible();
    expect('.algantt-menu-export [data-key="pdf"]').toBeVisible();
    await click(menu("baseline"));
    expect(".algantt-baseline-none").toBeVisible();
    expect(".algantt-baseline-save").toHaveText("Guardar la planificación de hoy…");
});

test("CR-178: el selector lista la obra sin plan y la abre en «Tareas»", async () => {
    const calls = [];
    const plan = { id: 1, label: "PLR/2026/00001 · v1 · Aprobado", title: "ZZ-CARGA · PLR/2026/00001 · v1 · Aprobado", project_id: [1, "ZZ-CARGA"] };
    const site = { id: false, label: "Sin plan de recursos", title: "ZZ-TALLER · Sin plan de recursos", project_id: [2, "ZZ-TALLER"] };
    const { screen } = await openSchedule("carga", { answers: {
        get_schedule_plans: () => ({ plan_id: 1, project_label: "Obra", groups: [
            { project: "ZZ-CARGA", plans: [plan] }, { project: "ZZ-TALLER", plans: [site] }] }),
        remember_schedule_plan: ({ args }) => calls.push(args[0]),
    } });
    await click("#o_cp_schedule_plan");
    await settle();
    expect(queryAllTexts(".o_cp_plan_option.active")).toEqual(["PLR/2026/00001 · v1 · Aprobado"]);
    await click(".o_cp_plan_search");
    await edit("taller");
    await settle();
    expect(queryAllTexts(".o_cp_plan_project")).toEqual(["ZZ-TALLER"]);
    await click(".o_cp_plan_option");
    await settle();
    expect("#o_cp_schedule_plan").toHaveText("ZZ-TALLER · Sin plan de recursos");
    expect(".o_cp_rows_tasks").toHaveClass("active");
    expect(".o_cp_rows_stages").not.toBeEnabled();
    expect([screen.siteId, screen.schedule.planId, screen.state.selectedIds]).toEqual([2, null, [2]]);
    // Vuelve al plan; la obra sin plan no se recuerda como plan.
    await click("#o_cp_schedule_plan");
    await settle();
    expect(queryAllTexts(".o_cp_plan_option.active")).toEqual(["Sin plan de recursos"]);
    await click(".o_cp_plan_option:first");
    await settle();
    expect(screen.schedule.planId).toBe(1);
    expect(calls).toEqual([1, 1]);
});
