/** @odoo-module **/
/** Paquete 30 de CREVAL: ida y vuelta con Project (CR-223 y CR-225). */
import { expect, test } from "@odoo/hoot";
import { click, edit, queryAllTexts, queryOne, select, setInputFiles, waitFor } from "@odoo/hoot-dom";
import { registry } from "@web/core/registry";
import { mockService, patchWithCleanup } from "@web/../tests/web_test_helpers";
import { defineScheduleModels, openSchedule, settle } from "./schedule_helpers";

defineScheduleModels();

const single = { edit(data) { data.construction.single_schedule = true; } };
const base = {
    item: "", changes: [], notes: [], warnings: [], checkbox: false, checked: false, input: "", options: [],
    choice: "", remove: false, reason: "", similar: "", placed: false, left_out: false,
};
const line = (key, values) => ({ ...base, key, ids: [key], name: key, ...values });

/** Lo que devuelve el servidor, con ``changed`` por fila. */
function compared(changed = {}, extra = {}) {
    const rows = [
        line("Letrero", { kind: "new", what: "Partida nueva", changes: ["1.00 und", "11/08–12/08"], result: "Por homologar", color: "warning", checkbox: true, checked: true, input: "homologate", similar: "Letrero acrílico" }),
        line("Zonas", { ids: ["u1", "u2"], kind: "new", what: "2 subpartidas", changes: ["50.00 y 20.00 m²"], result: "Nuevas, con aviso", color: "warning", checkbox: true, checked: true, warnings: ["Suman 70.00 de 80.00: corríjalo en la hoja antes de enviar."] }),
        line("Puertas", { kind: "conflict", what: "Actividad", result: "Elija uno", color: "warning", input: "choose", options: [{ value: "file", label: "Project: 07/08–11/08" }, { value: "odoo", label: "Odoo: 11/08–13/08" }] }),
        line("Andamio", { kind: "place", what: "Partida nueva", result: "Por ubicar", color: "danger", input: "place" }),
        line("Igual", { kind: "same", what: "Actividad", result: "Sin cambios", color: "secondary" }),
    ].map((row) => ({ ...row, ...changed[row.key] }));
    const pending = !extra.can_apply;
    return {
        id: 5, editable: true, saved: false, title: "Cargar desde Project · ZZ-TALLER", stamp: "s1",
        file: "taller.xml · descargado el 28/12/2026 09:00",
        finish: { before: "14/08/2026", after: "18/08/2026", contract: "15/08/2026", late: 3 },
        counts: [{ key: "new", color: "success", count: 2, text: "2 nuevas" }, { key: "same", color: "secondary", count: 1, text: "1 sin cambios" }],
        notes: [], groups: [{ name: "Arquitectura", rows }], places: [{ id: 9, name: "Arquitectura › Pisos" }],
        pending: {}, pending_text: pending ? "Falta ubicar 1 fila, homologar 1 y elegir en 1." : "", blocking: "",
        can_apply: false, plan_text: "Crea la versión 2 del plan; la obra cambia al aprobarla.", ...extra,
    };
}

async function openLoad(answers = {}, start = {}) {
    const calls = [];
    const log = (name, give) => (params) => {
        calls.push([name, ...params.args.slice(1)]);
        return give(params);
    };
    await openSchedule("taller", { changes: single, answers: {
        open_site: () => ({ name: "ZZ-TALLER", saved: false, undo: false, history: [], ...start }),
        read_file: log("read", () => compared()),
        ...Object.fromEntries(Object.entries(answers).map(([name, give]) => [name, log(name, give)])),
    } });
    await settle();
    await click(".o_cp_return_project");
    await waitFor(".o_cp_project_load");
    return calls;
}

async function chooseFile() {
    await click(".o_cp_load_drop input[type=file]");
    await setInputFiles([new File(["<Project/>"], "taller.xml", { type: "text/xml" })]);
    await waitFor(".o_cp_load_table");
}

const line_ = (name) => `.o_cp_load_row[data-name="${name}"]`;

test("CR-223: «Project» en Exportar abre la descarga de la obra", async () => {
    const actions = [];
    mockService("action", { doAction: (action) => { actions.push(action); } });
    await openSchedule("taller", { changes: single, answers: {
        action_open: ({ args }) => ({ type: "ir.actions.act_window", res_model: "al.gantt.project.download", asked: args[0] }),
    } });
    await settle();
    await click(queryAllTexts("button").includes("Exportar") ? "button:contains(Exportar)" : ".algantt-export");
    await waitFor(".dropdown-item:contains(Project)");
    await click(".dropdown-item:contains(Project)");
    await settle();
    expect(actions.map((action) => action.res_model)).toEqual(["al.gantt.project.download"]);
    expect(actions[0].asked.length).toBe(1);
});

test("CR-225: la comparación y lo que falta responder", async () => {
    const calls = await openLoad({
        answer: ({ args }) => compared(
            args[1].Andamio ? { Andamio: { kind: "new", input: "", result: "Fuera de la venta", color: "outside" } } : {}),
    });
    expect(".o_cp_load_history").toHaveCount(0);
    await chooseFile();
    expect(calls[0].slice(0, 2)).toEqual(["read", "taller.xml"]);
    expect(".modal-title").toHaveText("Cargar desde Project · ZZ-TALLER");
    expect(".o_cp_load_finish").toHaveText(/14\/08\/2026 → 18\/08\/2026.*Plazo contractual: 15\/08\/2026.*pasa el plazo en 3 días/);
    // Lo que no cambia no se muestra de entrada.
    expect(".o_cp_load_row").toHaveCount(4);
    expect(line_("Igual")).toHaveCount(0);
    expect(".o_cp_load_apply").not.toBeEnabled();
    expect(".o_cp_load_foot").toHaveText(/Falta ubicar 1 fila.*Crea la versión 2/);
    await click(".o_cp_load_filter");
    await select("ask");
    await settle();
    expect(queryAllTexts(".o_cp_load_row td:nth-child(3)")).toEqual(["Letrero", "Puertas", "Andamio"]);
    await click(".o_cp_load_filter");
    await select("all");
    await settle();
    expect(".o_cp_load_row").toHaveCount(5);
    // Se ubica en una sub-especialidad.
    await click(".o_cp_load_place");
    await select("9");
    await settle();
    expect(calls.at(-1)).toEqual(["answer", { Andamio: { place: 9 } }]);
    expect(`${line_("Andamio")} .o_cp_load_outside`).toHaveText("Fuera de la venta");
    // Se elige qué queda.
    await click(`${line_("Puertas")} input[value=odoo]`);
    await settle();
    expect(calls.at(-1)).toEqual(["answer", { Puertas: { choose: "odoo" } }]);
    // Las subpartidas de una partida se marcan juntas.
    await click(`${line_("Zonas")} input[type=checkbox]`);
    await settle();
    expect(calls.at(-1)).toEqual(["answer", { u1: { apply: false }, u2: { apply: false } }]);
});

test("CR-225: homologar, aplicar y avisar si la obra cambió", async () => {
    let tries = 0;
    const ready = compared({ Letrero: { input: "" }, Puertas: { choice: "file" }, Andamio: { kind: "new", input: "" } }, { can_apply: true });
    const opened = [];
    const homologation = registry.category("construction_project_homologation");
    patchWithCleanup(homologation, {
        contains: () => true,
        get: () => async (_env, id, done) => { opened.push(id); done(ready); },
    });
    const calls = await openLoad({
        apply_load: () => (tries++ ? { done: true, text: "Se aplicaron 4 filas al Cronograma.", undo: 5 }
            : { ...ready, stamp: "s2", moved: "La obra cambió mientras revisaba: mire otra vez las filas." }),
    });
    await chooseFile();
    await click(".o_cp_load_homologate");
    await settle();
    expect(opened).toEqual([5]);
    expect(".o_cp_load_apply").toBeEnabled();
    await click(".o_cp_load_apply");
    await waitFor(".o_cp_project_load .alert-warning");
    expect(".o_cp_project_load .alert-warning").toHaveText(/La obra cambió/);
    await click(".o_cp_load_apply");
    await settle();
    await settle();
    expect(calls.filter(([name]) => name === "apply_load").map((call) => call[1])).toEqual(["s1", "s2"]);
    expect(".o_cp_project_load").toHaveCount(0);
});

test("CR-225: seguir la carga guardada y deshacer la última", async () => {
    const calls = await openLoad({ compare: () => compared(), undo_load: () => "Se deshizo la carga.", save_for_later: () => true }, {
        saved: { id: 5, text: "taller.xml, guardado por Residente el 28/12/2026 09:00." }, undo: 4,
        history: [{ id: 4, file: "antes.xml", state: "Aplicada", user: "Residente", date: "27/12/2026 10:00", count: 12 }],
    });
    expect(queryOne(".o_cp_load_history tbody").textContent).toMatch(/antes\.xml/);
    await click(".o_cp_load_undo");
    await settle();
    expect(calls.at(-1)[0]).toBe("undo_load");
    await click(".o_cp_load_saved button");
    await waitFor(".o_cp_load_table");
    await click(".o_cp_load_save");
    await settle();
    expect(calls.at(-1)[0]).toBe("save_for_later");
    expect(".o_cp_project_load").toHaveCount(0);
});

test("CR-225: la partida empezada pide el motivo", async () => {
    const start = { Puertas: { kind: "change", input: "start", result: "Conserva el inicio", options: [] } };
    const calls = await openLoad({
        compare: () => compared(),
        start_question: () => ({
            name: "Puertas", start: ["10/08/2026", "07/08/2026"], end: ["12/08/2026", "11/08/2026"], days: 3, earlier: [],
            earlier_count: 0, late: [], late_count: 0, needs_count: 0, needs: [], documents: [], documents_count: 0,
            finish: ["14/08/2026", "14/08/2026"], postponed: false,
        }),
        read_file: () => compared(start),
        answer: () => compared({ Puertas: { ...start.Puertas, reason: "Llegó el material", result: "Cambia el inicio" } }),
    });
    await chooseFile();
    await click(".o_cp_load_start");
    await waitFor("#o_cp_start_reason");
    await click("#o_cp_start_reason");
    await edit("Llegó el material");
    await settle();
    await click(".modal:last .modal-footer button:contains(Cambiar)");
    await settle();
    expect(calls.at(-1)).toEqual(["answer", { Puertas: { start: "Llegó el material" } }]);
    expect(line_("Puertas")).toHaveText(/Motivo: Llegó el material/);
});
