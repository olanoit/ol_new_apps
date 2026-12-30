/**
 * Paquete 14 de CREVAL, CR-112 y CR-113: «Traer de Odoo» (hoja de presupuesto)
 * y «Traer la venta» (hoja de planificación) en la plantilla 6. El servidor
 * compara la hoja con Odoo y dice qué filas escribir; aquí se muestran en la
 * vista previa con huella y se escriben: PRESUPUESTO y CRONOGRAMA en el orden
 * de sus ítems, y los APU por bloques en ARMAR APU.
 */
import { _t } from "@web/core/l10n/translation";
import {
    BringDialog,
    readTrace,
    writeTrace,
} from "@al_construction_planner_spreadsheet/bring_preview";
import {
    bringHooks,
    collectSheets,
    deferEvaluation,
    resumeEvaluation,
    validate,
    writeProducts,
} from "@al_construction_planner_spreadsheet/send_to_planner";
import { byCards, freeCard, writeCard } from "@al_construction_planner_spreadsheet/sheet_cards";
import { ARMAR, RowWriter, withoutHelp } from "@al_construction_planner_spreadsheet/sheet_rows";

/** Orden de dos ítems: «01.02» antes que «01.10» y que «01.02.01». */
export function compareItems(one, other) {
    const left = String(one).split(".");
    const right = String(other).split(".");
    for (let index = 0; index < Math.max(left.length, right.length); index++) {
        if (left[index] === undefined || right[index] === undefined) {
            return left[index] === undefined ? -1 : 1;
        }
        const order = Number(left[index]) - Number(right[index]) || left[index].localeCompare(right[index]);
        if (order) {
            return order;
        }
    }
    return 0;
}

function writeRecord(writer, sheetId, columns, row, record) {
    for (const [key, value] of Object.entries(record)) {
        writer.write(sheetId, columns[key], row, String(value ?? ""));
    }
}

function addRows(model, sheetId, after, quantity) {
    model.dispatch("ADD_COLUMNS_ROWS", {
        sheetId, sheetName: model.getters.getSheetName(sheetId), dimension: "ROW", base: after, quantity,
        position: "after",
    });
}

function applyObra(writer, tab, sheetId) {
    let last = tab.last;
    for (const item of tab.items.filter((entry) => entry.marked)) {
        writeRecord(writer, sheetId, { label: 0, value: 1 }, item.row ?? last++, item.rows[0]);
    }
}

/** Filas por clave: las que cambian en su sitio, las que sobran se quitan y las nuevas van en orden. */
function applyRows(model, writer, tab, sheetId, ordered) {
    let marks = writer.marks[tab.name];
    const rows = tab.items.filter((item) => item.row !== null).map((item) => ({ id: item.code || item.id, row: item.row }));
    for (const item of tab.items.filter((entry) => entry.marked && entry.kind === "change")) {
        writeRecord(writer, sheetId, marks.columns, item.row, item.rows[0]);
    }
    const extra = tab.items.filter((item) => item.marked && item.kind === "extra").map((item) => item.row);
    if (extra.length) {
        model.dispatch("REMOVE_COLUMNS_ROWS", {
            sheetId, sheetName: tab.name, dimension: "ROW", elements: extra,
        });
        for (const entry of rows) {
            entry.gone = extra.includes(entry.row);
            entry.row -= extra.filter((row) => row < entry.row).length;
        }
    }
    let last = tab.last - 1;
    const kept = rows.filter((entry) => !entry.gone).sort((a, b) => a.row - b.row);
    for (const item of tab.items.filter((entry) => entry.marked && entry.kind === "new")) {
        // Sin orden (INSUMOS), después del último.
        const code = item.code || item.id;
        const before = ordered
            ? kept.filter((entry) => compareItems(entry.id, code) < 0).pop()
            : { row: last++ };
        const row = before ? before.row + 1 : marks.header + 1;
        if (ordered && kept.some((entry) => entry.row >= row)) {
            // Entre dos filas: se inserta (con las fórmulas de la pestaña).
            if (before) {
                addRows(model, sheetId, before.row, 1);
            } else {
                model.dispatch("ADD_COLUMNS_ROWS", {
                    sheetId, sheetName: tab.name, dimension: "ROW", base: row, quantity: 1, position: "before",
                });
            }
            kept.filter((entry) => entry.row >= row).forEach((entry) => entry.row++);
        } else {
            writer.marks = new RowWriter(model.getters, model.dispatch).marks;
            marks = writer.marks[tab.name];
            if (marks.templates.row !== undefined && row >= marks.templates.row - 9) {
                addRows(model, sheetId, row - 1, 50);
            }
        }
        writeRecord(writer, sheetId, marks.columns, row, item.rows[0]);
        if (ordered) {
            writer.indent(sheetId, marks, row, code);
        }
        kept.splice(kept.indexOf(before) + 1, 0, { id: code, row });
    }
}

function writeBlock(writer, sheetId, marks, row, rows) {
    const [blue, ...lines] = rows;
    writer.toBlue(sheetId, marks, row, blue);
    writer.write(sheetId, marks.columns.title, row, blue.title);
    lines.forEach((record, index) => writeRecord(writer, sheetId, marks.columns, row + index + 1, record));
}

function applyBlocks(model, writer, tab, sheetId) {
    const fresh = () => new RowWriter(model.getters, model.dispatch).marks[ARMAR];
    // De abajo arriba: un bloque que crece no mueve los que faltan.
    const changes = tab.items.filter((item) => item.marked && item.kind === "change" && item.clear);
    changes.sort((a, b) => b.clear[0] - a.clear[0]);
    let last = tab.last;
    for (const item of changes) {
        const [top, bottom] = item.clear;
        const missing = item.rows.length + 1 - (bottom - top + 1);
        if (missing > 0) {
            addRows(model, sheetId, bottom, missing);
            last += missing;
        }
        const marks = fresh();
        for (let row = top; row <= bottom; row++) {
            writer.toRow(sheetId, marks, row);
        }
        writeBlock(writer, sheetId, marks, top, item.rows);
    }
    for (const item of tab.items.filter((entry) => entry.marked && entry.kind === "new")) {
        if (last + item.rows.length + 2 >= Math.min(...Object.values(fresh().templates)) - 9) {
            addRows(model, sheetId, last, item.rows.length + 50);
        }
        writeBlock(writer, sheetId, fresh(), last, item.rows);
        last += item.rows.length + 1;
    }
}

/** Las fichas de la plantilla 10 (paquete 32): la que cambia, en su sitio. */
function applyCards(writer, tab, sheetId) {
    const marked = tab.items.filter((item) => item.marked && item.card);
    // De abajo arriba: una ficha que crece no mueve las que faltan.
    const changes = marked.filter((item) => item.kind === "change" && item.row !== null);
    changes.sort((a, b) => b.row - a.row);
    for (const item of changes) {
        writeCard(writer, sheetId, item.row, item.card);
    }
    for (const item of marked.filter((entry) => entry.kind === "new")) {
        writeCard(writer, sheetId, freeCard(writer, sheetId), item.card);
    }
}

/** Escribe lo marcado en la vista previa y guarda la huella. */
export function applySheetBring(model, tabs, lists) {
    const traced = {};
    const counts = { new: 0, change: 0, extra: 0 };
    deferEvaluation(model);
    try {
        withoutHelp(model, () => {
            for (const tab of tabs) {
                for (const item of tab.items) {
                    // Lo que viene del plan no es lo que se trajo de la venta.
                    if (!item.code) {
                        traced[`${tab.name}|${item.id}`] = item.record;
                    }
                    if (item.marked && item.kind !== "same") {
                        counts[item.kind]++;
                    }
                }
                const sheetId = model.getters.getSheetIdByName(tab.name);
                if (!sheetId || !tab.items.some((item) => item.marked && item.kind !== "same")) {
                    continue;
                }
                const writer = new RowWriter(model.getters, model.dispatch);
                if (tab.name === "OBRA") {
                    applyObra(writer, tab, sheetId);
                } else if (tab.name === ARMAR && byCards(writer.marks[ARMAR])) {
                    applyCards(writer, tab, sheetId);
                } else if (tab.name === ARMAR) {
                    applyBlocks(model, writer, tab, sheetId);
                } else {
                    applyRows(model, writer, tab, sheetId, tab.name !== "INSUMOS");
                }
            }
            writeTrace(model, traced);
            for (const list of lists) {
                writeProducts(model, list);
            }
        });
    } finally {
        resumeEvaluation(model);
    }
    return counts;
}

/** Las pestañas de la respuesta del servidor, como las muestra la vista previa. */
export function previewTabs(data) {
    return data.tabs.map((tab) => ({
        ...tab,
        open: Boolean(tab.table),
        spec: { keys: ["item", "name"], table: tab.table || undefined, labels: tab.labels || {} },
    }));
}

export async function bringSheet(env, { title, reason, names }) {
    const data = await env.constructionCall(
        "construction_sheet_bring", collectSheets(env.model, names), readTrace(env.model)
    );
    env.constructionDialog(BringDialog, {
        title,
        tabs: previewTabs(data),
        warnings: data.warnings,
        apply: async (selected) => {
            await env.constructionCall("construction_version_before", reason);
            const counts = applySheetBring(env.model, selected, data.lists);
            await validate(env, { quiet: true });
            env.constructionNotify(
                _t("%(title)s (versión anterior guardada): %(new)s filas nuevas, %(change)s cambiadas, %(extra)s quitadas.", {
                    title, ...counts,
                })
            );
        },
    });
}
bringHooks.sheet = bringSheet;
