/**
 * Hojas de la obra ZZ-SEDE sin cliente web: el modelo de la hoja de cálculo con
 * los datos que arma el servidor. La prueba de Python deja el documento creado y
 * dice su nombre en la dirección; sin ella, la prueba no tiene nada que revisar.
 */
import { globals } from "@odoo/hoot";
import { Model, registries } from "@odoo/o-spreadsheet";
import { OdooDataProvider } from "@spreadsheet/data_sources/odoo_data_provider";
import { makeMockEnv } from "@web/../tests/web_test_helpers";
import { collectSheets } from "@al_construction_planner_spreadsheet/send_to_planner";
import { RowWriter, sheetMarks } from "@al_construction_planner_spreadsheet/sheet_rows";
import { cardAt, cardBars } from "@al_construction_planner_spreadsheet/sheet_cards";
import { guardSchedule, schedulePlace, scheduleRows } from "@al_construction_planner_spreadsheet/schedule_rows";

/** Llamada al servidor de verdad (la prueba corre con la sesión de Python). */
export async function call(model, method, args, kwargs = {}) {
    const response = await globals.fetch(`/web/dataset/call_kw/${model}/${method}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", method: "call", params: { model, method, args, kwargs } }),
    });
    const { result, error } = await response.json();
    if (error) {
        throw Object.assign(new Error(error.data?.message || error.message), { data: error.data });
    }
    return result;
}

/** El documento ``name`` abierto, armado si nacía por armar (``opened``: el que se vuelve a abrir): {id, model, book, said}. */
export async function openSheet(name, opened) {
    const [sheet] = await call("documents.document", "search_read", [[["name", "=", name]], ["id"]], { limit: 1 });
    if (!sheet) {
        return null;
    }
    const env = opened?.env || await makeMockEnv();
    const join = async () => (await globals.fetch(`/spreadsheet/data/documents.document/${sheet.id}`)).json();
    const build = (joined) => new Model(
        joined.data, { custom: { env, odooDataProvider: new OdooDataProvider(env) } }, joined.revisions || []
    );
    let joined = await join();
    let model = build(joined);
    if (joined.construction_plan_setup) {
        await call("documents.document", "construction_plan_sheet_setup", [
            [sheet.id], model.exportData(), collectSheets(model, joined.construction_send_sheets),
        ]);
        joined = await join();
        model = build(joined);
    }
    // Lo que la acción de la hoja agrega al abrirla.
    const said = [];
    const asked = [];
    guardSchedule(model, {
        notify: (message) => said.push(String(message)),
        confirm: (message, accept) => asked.push([String(message), accept]),
    });
    env.model = model;
    return { id: sheet.id, env, model, joined, said, asked, ...book(model) };
}

/** Lectura y escritura por ítem y clave de columna. */
export function book(model) {
    const { getters } = model;
    const columns = (name) => sheetMarks(getters)[name].columns;
    const rowOf = (name, item, key = "item") => {
        const sheetId = getters.getSheetIdByName(name);
        const col = columns(name)[key];
        for (let row = 0; row < getters.getNumberRows(sheetId); row++) {
            if (getters.getEvaluatedCell({ sheetId, col, row }).value === item) {
                return row;
            }
        }
        throw new Error(`${name} no tiene ${item}`);
    };
    const at = (name, item, key) => ({
        sheetId: getters.getSheetIdByName(name), col: columns(name)[key], row: rowOf(name, item),
    });
    const day = (value) => typeof value === "number"
        ? new Date(Date.UTC(1899, 11, 30) + value * 86400000).toISOString().slice(0, 10) : value;
    return {
        getters, rowOf, columns, at,
        marks: (name) => sheetMarks(getters)[name],
        get: (item, key, name = "CRONOGRAMA", by = "item") => getters.getEvaluatedCell({
            sheetId: getters.getSheetIdByName(name), col: columns(name)[key], row: rowOf(name, item, by),
        }).value,
        shown: (item, key, name = "CRONOGRAMA") => getters.getEvaluatedCell(at(name, item, key)).formattedValue,
        raw: (item, key, name = "CRONOGRAMA") => getters.getCell(at(name, item, key))?.content || "",
        dates: (item) => ["start", "end"].map((key) =>
            day(getters.getEvaluatedCell(at("CRONOGRAMA", item, key)).value)),
        set: (item, values, name = "CRONOGRAMA") => {
            for (const [key, content] of Object.entries(values)) {
                model.dispatch("UPDATE_CELL", { ...at(name, item, key), content });
            }
        },
        select: (item, key = "name") => {
            const { sheetId, col, row } = at("CRONOGRAMA", item, key);
            if (getters.getActiveSheetId() !== sheetId) {
                model.dispatch("ACTIVATE_SHEET", { sheetIdFrom: getters.getActiveSheetId(), sheetIdTo: sheetId });
            }
            model.selection.selectCell(col, row);
        },
        items: () => scheduleRows(getters, schedulePlace(getters)).map((entry) => entry.item),
        /** {row, lines}: la primera ficha libre de ARMAR APU y las filas de un grupo. */
        freeCard: (group) => {
            const sheetId = getters.getSheetIdByName("ARMAR APU");
            const writer = new RowWriter(getters, model.dispatch);
            const marks = writer.marks["ARMAR APU"];
            const row = cardBars(writer, sheetId, marks).find(
                (bar) => !writer.content(sheetId, marks.columns.pick, bar));
            return { row, lines: cardAt(writer, sheetId, marks, row).groups[group] };
        },
        undo: () => model.dispatch("REQUEST_UNDO"),
    };
}

/** Elige una opción de un menú, como el clic: falla si no se ofrece. */
export async function pick(env, id, registry = "cellMenuRegistry") {
    const item = registries[registry].getMenuItems().find((entry) => entry.id === id);
    if (!item?.isVisible(env) || !item.isEnabled(env)) {
        throw new Error(`No se ofrece ${id}`);
    }
    return item.execute(env);
}

/** Nombres de las opciones propias que se ofrecen en la fila elegida. */
export const offered = (env, registry = "cellMenuRegistry") =>
    registries[registry].getMenuItems()
        .filter((item) => item.id.startsWith("construction_schedule") && item.isVisible(env))
        .map((item) => item.name(env));

/** El archivo que dejó la prueba de Python, en base64. */
export async function bookFile(name) {
    const [file] = await call("ir.attachment", "search_read", [[["name", "=", name]], ["datas"]]);
    return file.datas;
}

/** {env, replaced}: el entorno de la acción de la hoja y la promesa de que se rehizo. */
export function bookEnv(sheet, role) {
    const { id, joined, model } = sheet;
    const done = Promise.withResolvers();
    const run = (method, ...args) => call("documents.document", method, [[id], ...args]);
    const env = Object.assign(Object.create(sheet.env), {
        model,
        constructionSendSheets: () => joined.construction_send_sheets,
        constructionMetadata: (key) => joined[key] ?? { construction_budget_role: role }[key],
        constructionOfferLocked: () => false,
        constructionNotify: () => {},
        constructionDialog: (component, props) => sheet.env.services.dialog.add(component, props),
        constructionCall: run,
        constructionReplace: (...args) => run(...args).catch((error) => {
            done.reject(error);
            throw error;
        }),
        constructionDoAction: async () => done.resolve(),
    });
    return { env, replaced: done.promise };
}
