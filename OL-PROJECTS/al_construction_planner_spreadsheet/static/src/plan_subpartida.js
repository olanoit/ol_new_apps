/**
 * Paquete 10 de CREVAL, CR-84, punto 11: clic derecho › «Insertar subpartida»
 * (y Planificación de obra › Insertar subpartida) en la pestaña PLAN de la
 * hoja de planificación de obra. Inserta una fila
 * debajo de la partida (o de su subpartida) con el ítem de la partida seguido
 * de «.nn» y las fórmulas de la fila; CONTROL recibe su fila. El envío crea
 * la subpartida de la obra con el análisis de precios unitarios de la partida.
 * Solo actúa en una hoja con la columna «Origen (calc.)» (las anteriores y
 * las de mobiliario no la tienen).
 */
import { registries } from "@odoo/o-spreadsheet";
import { _t } from "@web/core/l10n/translation";
// El menú «Planificación de obra» lo registra send_to_planner: va primero.
import "@al_construction_planner_spreadsheet/send_to_planner";
import { sheetMarks } from "@al_construction_planner_spreadsheet/sheet_rows";

const { cellMenuRegistry, rowMenuRegistry, topbarMenuRegistry } = registries;

export const ORIGIN_HEADER = "Origen (calc.)";
export const MOTHER_HEADER = "Partida madre (calc.)";

/** Columna (0…) del encabezado ``header`` en la fila 1, o -1. */
export function headerColumn(getters, sheetId, header) {
    for (let col = 0; col < getters.getNumberCols(sheetId); col++) {
        if (getters.getCell({ sheetId, col, row: 0 })?.content === header) {
            return col;
        }
    }
    return -1;
}

/**
 * La fórmula de una fila para otra fila: cambia cada referencia relativa a
 * la fila (``E12``, ``$A12``; no ``$A$2``) según ``rows`` = {de: a}.
 */
export function shiftFormulaRows(content, rows) {
    return content.replace(/(\$?[A-Z]{1,3})(\d+)(?![\d(])/g, (match, column, number) =>
        number in rows ? column + rows[number] : match
    );
}

/** Ítem siguiente de las subpartidas de ``parent`` («02.01.03»). */
export function nextSubpartidaItem(items, parent) {
    let last = 0;
    for (const item of items) {
        if (item.startsWith(parent + ".")) {
            const rest = item.slice(parent.length + 1);
            if (/^\d+$/.test(rest)) {
                last = Math.max(last, parseInt(rest, 10));
            }
        }
    }
    return `${parent}.${String(last + 1).padStart(2, "0")}`;
}

function planSheet(env) {
    const getters = env.model.getters;
    const sheetId = getters.getActiveSheetId();
    // CRONOGRAMA es el PLAN de la plantilla 6 (paquete 14, CR-113).
    if (!["PLAN", "CRONOGRAMA"].includes(getters.getSheetName(sheetId))) {
        return null;
    }
    if (env.constructionSheetKind && env.constructionSheetKind() !== "budget") {
        return null;
    }
    // Desde el paquete 24, CRONOGRAMA inserta con schedule_rows.js.
    if (sheetMarks(getters)[getters.getSheetName(sheetId)]?.columns.confirmed !== undefined) {
        return null;
    }
    return headerColumn(getters, sheetId, ORIGIN_HEADER) >= 0 ? sheetId : null;
}

/** Inserta una fila después de ``row`` y le escribe las fórmulas de ``row``. */
export function insertRowWithFormulas(model, sheetId, row, rows) {
    const getters = model.getters;
    const formulas = [];
    for (let col = 0; col < getters.getNumberCols(sheetId); col++) {
        const content = getters.getCell({ sheetId, col, row })?.content;
        if (content && content.startsWith("=")) {
            formulas.push([col, shiftFormulaRows(content, rows)]);
        }
    }
    model.dispatch("ADD_COLUMNS_ROWS", {
        sheetId,
        sheetName: getters.getSheetName(sheetId),
        dimension: "ROW",
        base: row,
        quantity: 1,
        position: "after",
    });
    for (const [col, content] of formulas) {
        model.dispatch("UPDATE_CELL", { sheetId, col, row: row + 1, content });
    }
}

/**
 * CR-113, punto 3: la subpartida nueva va debajo de las que ya tiene la partida
 * (o de la fila activa, si es una de ellas), con la modalidad de la partida. Las
 * fórmulas las pone sheet_rows.js y CONTROL la sigue sola.
 */
function insertScheduleRow(env, sheetId, row, parent, item) {
    const model = env.model;
    const getters = model.getters;
    const { columns } = sheetMarks(getters).CRONOGRAMA;
    const value = (key, at) =>
        String(getters.getEvaluatedCell({ sheetId, col: columns[key], row: at }).value ?? "").trim();
    while (value("item", row + 1).startsWith(parent + ".")) {
        row++;
    }
    let mother = row;
    while (mother > 0 && value("item", mother) !== parent) {
        mother--;
    }
    const mode = value("mode", mother);
    model.dispatch("ADD_COLUMNS_ROWS", {
        sheetId, sheetName: getters.getSheetName(sheetId), dimension: "ROW", base: row, quantity: 1,
        position: "after",
    });
    for (const [key, content] of [["item", item], ["mode", mode]]) {
        model.dispatch("UPDATE_CELL", { sheetId, col: columns[key], row: row + 1, content });
    }
    model.selection.selectCell(columns.name, row + 1);
}

export function insertSubpartida(env) {
    const model = env.model;
    const getters = model.getters;
    const sheetId = planSheet(env);
    if (!sheetId) {
        return;
    }
    const row = getters.getActivePosition().row;
    const text = (col) => String(getters.getEvaluatedCell({ sheetId, col, row }).value ?? "").trim();
    const item = text(0);
    if (!row || !item) {
        env.constructionNotify?.(_t("Elija la fila de una partida con su ítem."), "warning");
        return;
    }
    const mother = text(headerColumn(getters, sheetId, MOTHER_HEADER));
    const parent = mother || item;
    const items = [];
    for (let r = 1; r < getters.getNumberRows(sheetId); r++) {
        const value = getters.getEvaluatedCell({ sheetId, col: 0, row: r }).value;
        if (value) {
            items.push(String(value).trim());
        }
    }
    if (getters.getSheetName(sheetId) === "CRONOGRAMA") {
        return insertScheduleRow(env, sheetId, row, parent, nextSubpartidaItem(items, parent));
    }
    // PLAN: la fila nueva queda debajo de la activa, con sus fórmulas.
    insertRowWithFormulas(model, sheetId, row, { [row + 1]: row + 2 });
    // El ítem es texto: «01.01.01» no debe leerse como fecha.
    model.dispatch("SET_FORMATTING", {
        sheetId,
        target: [{ left: 0, right: 0, top: row + 1, bottom: row + 1 }],
        format: "@",
    });
    model.dispatch("UPDATE_CELL", {
        sheetId,
        col: 0,
        row: row + 1,
        content: nextSubpartidaItem(items, parent),
    });
    // CONTROL: una fila por fila de PLAN (la fila n de PLAN va en la n + 1).
    const controlId = getters.getSheetIdByName("CONTROL");
    if (controlId) {
        insertRowWithFormulas(model, controlId, row + 1, {
            [row + 2]: row + 3,
            [row + 1]: row + 2,
        });
    }
}

// Un objeto por registro: el registro escribe su identificador en el objeto.
const subpartidaItem = (sequence) => ({
    name: _t("Insertar subpartida"),
    sequence,
    isVisible: (env) => Boolean(planSheet(env)),
    execute: insertSubpartida,
    icon: "o-spreadsheet-Icon.INSERT_ROW_AFTER",
});
cellMenuRegistry.add("construction_insert_subpartida", subpartidaItem(5));
rowMenuRegistry.add("construction_insert_subpartida", subpartidaItem(5));
topbarMenuRegistry.addChild(
    "construction_plan_insert_subpartida",
    ["construction_partidas"],
    subpartidaItem(15)
);
