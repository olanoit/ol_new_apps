/**
 * Paquete 32 de CREVAL, CR-233: las fichas de ARMAR APU (plantilla 10). Cada
 * fila dice qué es en su columna oculta «Fila» («bar», «base», «mo», «g_mo»…) y
 * sus fórmulas están en la fila plantilla de ese nombre. Aquí:
 *
 * - una fila insertada en un grupo nace como las demás del grupo;
 * - elegir el APU base trae otra vez lo que se había quitado y abre las filas
 *   que ocupa su receta;
 * - borrar un recurso del APU base lo quita (la celda queda con ``=""``);
 * - escribir la cuadrilla vuelve a calcular la cantidad;
 * - al usar la última ficha libre se agrega otra.
 *
 * Todo recibe el ``RowWriter`` de ``sheet_rows.js``.
 */
import { helpers } from "@odoo/o-spreadsheet";

const { toXC } = helpers;

export const GROUPS = ["mo", "mat", "eq", "sub"];
export const NAME_HEADER = "Recurso (nombre · código)";
const ARMAR = "ARMAR APU";
const HEAD = ["bar", "base", "mode", "stage", "head"];
const GROUP_ROWS = 10;
const REMOVED = '=""';
// Datos de la cabecera: clave → [columna, filas debajo de la barra].
const HEAD_CELLS = {
    title: ["pick", 0], code: ["code", 0], apu_name: ["apu_name", 0],
    base: ["pick", 1], mode: ["pick", 2], stage: ["pick", 3],
    productivity: ["qty", 1], equipment_productivity: ["qty", 2], uom: ["partial", 1], hours: ["partial", 2],
    sim_output: ["sim_partial", 1], sim_output_eq: ["sim_partial", 2], use: ["sim_partial", 3],
};
const LINE_KEYS = ["pick", "uom", "crew", "qty", "price", "sim_crew", "client_supply", "stage", "note"];

/** ¿La pestaña está armada por fichas? */
export const byCards = (marks) => marks?.columns.row !== undefined && marks.templates.bar !== undefined;

/** Qué es la fila: «bar», «mo», «g_mo»… o "" si no es de una ficha. */
export function cardRow(writer, sheetId, marks, row) {
    return /^="(\w+)"$/.exec(writer.content(sheetId, marks.columns.row, row))?.[1] || "";
}

const lastRow = (marks) => Math.min(...Object.values(marks.templates));

/** La ficha de ``row``: {bar, end, groups: {mo: [filas]…}}, o null. */
export function cardAt(writer, sheetId, marks, row) {
    let bar = row;
    while (bar > marks.header && cardRow(writer, sheetId, marks, bar) !== "bar") {
        bar--;
    }
    if (bar <= marks.header) {
        return null;
    }
    const card = { bar, end: bar, groups: Object.fromEntries(GROUPS.map((group) => [group, []])) };
    for (let at = bar + 1; at < lastRow(marks); at++) {
        const kind = cardRow(writer, sheetId, marks, at);
        if (!kind || kind === "bar") {
            break;
        }
        card.end = at;
        card.groups[kind]?.push(at);
    }
    return row <= card.end + 1 ? card : null;
}

/** Las barras de todas las fichas. */
export function cardBars(writer, sheetId, marks) {
    const bars = [];
    for (let row = marks.header + 1; row < lastRow(marks); row++) {
        if (cardRow(writer, sheetId, marks, row) === "bar") {
            bars.push(row);
        }
    }
    return bars;
}

/** {grupo: cantidad de recursos} del APU base en la biblioteca de la hoja. */
function baseSizes(writer, base) {
    const sizes = Object.fromEntries(GROUPS.map((group) => [group, 0]));
    const sheetId = writer.getters.getSheetIdByName("APU_DETALLE");
    const col = writer.marks.APU_DETALLE?.columns.slot;
    const code = base.split(" · ").pop().trim();
    for (let row = 1; code && col !== undefined && row < writer.getters.getNumberRows(sheetId); row++) {
        const [apu, group, order] = writer.content(sheetId, col, row).split("|");
        if (apu === code && group in sizes) {
            sizes[group] = Math.max(sizes[group], Number(order));
        }
    }
    return sizes;
}

/** Copia el formato de ``from`` en ``to``, de las columnas que se ven. */
function copyLook(writer, sheetId, from, to) {
    const { getters } = writer;
    for (let col = 0; col < getters.getNumberCols(sheetId); col++) {
        const cell = getters.getCell({ sheetId, col, row: from });
        if (cell?.style || cell?.format) {
            writer.dispatch("SET_FORMATTING", {
                sheetId, target: [{ left: col, right: col, top: to, bottom: to }],
                style: cell.style || {}, format: cell.format || "",
            });
        }
    }
}

/** Las listas de ``from`` también en ``to`` (``pairs`` = [[from, to]…]). */
function copyLists(writer, sheetId, pairs) {
    const { getters } = writer;
    for (const rule of getters.getDataValidationRules(sheetId)) {
        const cols = new Set(rule.ranges.flatMap(({ zone }) => Array.from(
            { length: zone.right - zone.left + 1 }, (_x, index) => zone.left + index)));
        const has = (col, row) => rule.ranges.some(({ zone }) => zone.left <= col && col <= zone.right &&
            zone.top <= row && row <= zone.bottom);
        const added = [];
        for (const col of cols) {
            for (const [from, to] of pairs) {
                if (has(col, from) && !has(col, to)) {
                    added.push(toXC(col, to));
                }
            }
        }
        if (added.length) {
            const { ranges, ...own } = rule;
            writer.dispatch("ADD_DATA_VALIDATION_RULE", {
                sheetId, rule: own,
                ranges: [...ranges.map((range) => getters.getRangeData(range)),
                    ...added.map((xc) => getters.getRangeDataFromXc(sheetId, xc))],
            });
        }
    }
}

/** Pone en la fila todo lo de su fila plantilla: fórmulas y rótulos. */
function fillRow(writer, sheetId, marks, variant, row) {
    const from = marks.templates[variant];
    for (let col = 0; col < writer.getters.getNumberCols(sheetId); col++) {
        const template = writer.content(sheetId, col, from);
        if (template) {
            writer.write(sheetId, col, row,
                template.startsWith("=") ? writer.formula(sheetId, marks, variant, col, row) : template);
        }
    }
}

function insertRows(writer, sheetId, after, quantity) {
    writer.dispatch("ADD_COLUMNS_ROWS", {
        sheetId, sheetName: writer.getters.getSheetName(sheetId), dimension: "ROW", base: after,
        quantity, position: "after",
    });
    return writer.refresh();
}

/** Deja plegadas las filas libres de cada grupo desde la primera sin usar. */
export function foldFree(writer, sheetId, card, used) {
    const { getters } = writer;
    for (const group of GROUPS) {
        const rows = card.groups[group];
        if (!rows.length) {
            continue;
        }
        const [top, bottom] = [rows[0], rows[rows.length - 1]];
        for (const { start, end } of getters.getHeaderGroups(sheetId, "ROW")) {
            if (start >= top && end <= bottom) {
                writer.dispatch("UNGROUP_HEADERS", { sheetId, dimension: "ROW", start, end });
            }
        }
        const start = top + used[group];
        if (start <= bottom) {
            writer.dispatch("GROUP_HEADERS", { sheetId, dimension: "ROW", start, end: bottom });
            writer.dispatch("FOLD_HEADER_GROUP", { sheetId, dimension: "ROW", start, end: bottom });
        }
    }
}

/** Filas usadas de cada grupo: hasta el último recurso escrito o del APU base. */
function usedRows(writer, sheetId, marks, card, sizes) {
    const used = {};
    for (const group of GROUPS) {
        used[group] = card.groups[group].reduce((last, row, index) => {
            const content = writer.content(sheetId, marks.columns.pick, row);
            return content && !content.startsWith("=") ? index + 1 : last;
        }, sizes[group]);
    }
    return used;
}

/** Las filas que hacen falta en cada grupo, con su orden. Devuelve la ficha. */
function ensureRows(writer, sheetId, bar, sizes) {
    let marks = writer.marks[ARMAR];
    for (const group of GROUPS) {
        const rows = cardAt(writer, sheetId, marks, bar).groups[group];
        const slots = rows.filter((row) => writer.content(sheetId, marks.columns.slot, row));
        const missing = sizes[group] - slots.length;
        if (missing > 0) {
            const last = slots[slots.length - 1];
            marks = insertRows(writer, sheetId, last, missing)[ARMAR];
            for (let index = 1; index <= missing; index++) {
                fillRow(writer, sheetId, marks, group, last + index);
                copyLook(writer, sheetId, last, last + index);
                writer.write(sheetId, marks.columns.slot, last + index, String(slots.length + index));
            }
            copyLists(writer, sheetId, Array.from({ length: missing }, (_x, index) => [last, last + index + 1]));
        }
    }
    return cardAt(writer, sheetId, marks, bar);
}

/** Agrega una ficha libre debajo de la última. Devuelve su barra. */
export function addCard(writer, sheetId) {
    let marks = writer.marks[ARMAR];
    const model = cardAt(writer, sheetId, marks, cardBars(writer, sheetId, marks).pop());
    const layout = [...HEAD];
    for (const group of GROUPS) {
        layout.push(`g_${group}`, ...Array(GROUP_ROWS).fill(group));
    }
    const like = {};
    for (let row = model.bar; row <= model.end; row++) {
        like[cardRow(writer, sheetId, marks, row)] ??= row;
    }
    marks = insertRows(writer, sheetId, model.end, layout.length + 1)[ARMAR];
    const bar = model.end + 2;
    const pairs = [];
    let order = 0;
    layout.forEach((variant, index) => {
        fillRow(writer, sheetId, marks, variant, bar + index);
        copyLook(writer, sheetId, like[variant], bar + index);
        pairs.push([like[variant], bar + index]);
        order = GROUPS.includes(variant) ? order + 1 : 0;
        if (order) {
            writer.write(sheetId, marks.columns.slot, bar + index, String(order));
        }
    });
    // La fila que separa las fichas no toma el formato de la de arriba.
    const blank = { left: 0, right: writer.getters.getNumberCols(sheetId) - 1, top: bar - 1, bottom: bar - 1 };
    writer.dispatch("SET_FORMATTING", { sheetId, target: [blank], style: { fillColor: "", bold: false } });
    copyLists(writer, sheetId, pairs);
    writer.dispatch("RESIZE_COLUMNS_ROWS", {
        sheetId, dimension: "ROW", elements: [bar + HEAD.indexOf("head")], size: 38,
    });
    foldFree(writer, sheetId, cardAt(writer, sheetId, marks, bar), { mo: 1, mat: 1, eq: 1, sub: 0 });
    return bar;
}

/** Una fila insertada: del grupo de la de arriba (o de la de abajo). */
export function insertedRow(writer, sheetId, marks, row, end) {
    const above = cardRow(writer, sheetId, marks, row - 1);
    const group = GROUPS.includes(above.replace(/^g_/, "")) ? above.replace(/^g_/, "") : "";
    if (!group) {
        return;
    }
    fillRow(writer, sheetId, marks, group, row);
    const rows = cardAt(writer, sheetId, marks, row)?.groups[group] || [];
    const like = rows.find((at) => at < row) ?? rows.find((at) => at >= end);
    if (like !== undefined) {
        copyLook(writer, sheetId, like, row);
        copyLists(writer, sheetId, [[like, row]]);
    }
}

/** Lo escrito en una celda de ARMAR APU. ``pickResource`` agrega el insumo a la hoja. */
export function cardWritten(writer, sheetId, marks, row, col, content, { pickResource, picked }) {
    const { columns } = marks;
    const kind = cardRow(writer, sheetId, marks, row);
    const typed = content && !content.startsWith("=");
    const restore = (key) => {
        const formula = writer.formula(sheetId, marks, kind, columns[key], row);
        writer.write(sheetId, columns[key], row, formula || "");
    };
    if (kind === "bar" && col === columns.pick) {
        if (typed) {
            if (!writer.content(sheetId, columns.code, row)) {
                writer.write(sheetId, columns.code, row, writer.nextCode());
            }
            // Otra partida en la misma ficha: el nombre del APU es el suyo.
            writer.write(sheetId, columns.apu_name, row, "");
            const free = cardBars(writer, sheetId, marks).some(
                (bar) => bar !== row && !writer.content(sheetId, columns.pick, bar));
            if (!free) {
                addCard(writer, sheetId);
            }
            picked(content);
        } else if (!content) {
            writer.write(sheetId, columns.code, row, "");
            writer.write(sheetId, columns.apu_name, row, "");
        }
        return;
    }
    if (kind === "base" && col === columns.pick) {
        const sizes = baseSizes(writer, content);
        let card = cardAt(writer, sheetId, marks, row);
        for (const at of Object.values(card.groups).flat()) {
            if (writer.content(sheetId, columns.pick, at) === REMOVED) {
                writer.write(sheetId, columns.pick, at,
                    writer.formula(sheetId, marks, cardRow(writer, sheetId, marks, at), columns.pick, at));
            }
        }
        card = ensureRows(writer, sheetId, card.bar, sizes);
        const used = usedRows(writer, sheetId, writer.marks[ARMAR], card, sizes);
        for (const group of ["mo", "mat", "eq"]) {
            used[group] = Math.max(used[group], content ? 0 : 1);
        }
        foldFree(writer, sheetId, card, used);
        return;
    }
    if (GROUPS.includes(kind)) {
        if (col === columns.pick && typed) {
            pickResource(content);
            return;
        }
        if (col === columns.pick && !content) {
            const { bar } = cardAt(writer, sheetId, marks, row);
            const slot = Number(writer.content(sheetId, columns.slot, row) || 0);
            const own = slot && slot <= baseSizes(writer, writer.content(sheetId, columns.pick, bar + 1))[kind];
            for (const key of LINE_KEYS) {
                restore(key);
            }
            restore("note");
            if (own) {
                writer.write(sheetId, columns.pick, row, REMOVED);
            }
            return;
        }
        if (col === columns.crew && typed) {
            const hours = writer.getters.getEvaluatedCell({
                sheetId, col: columns[kind === "eq" ? "rate_eq" : "rate"], row }).value;
            if (hours > 0) {
                restore("qty");
            }
            return;
        }
    }
    if (!content && kind) {
        const from = marks.templates[kind];
        const template = writer.content(sheetId, col, from);
        if (template) {
            writer.write(sheetId, col, row,
                writer.formula(sheetId, marks, kind, col, row) || template);
        }
    }
}

/** Escribe una ficha que manda el servidor ({head, groups}) en la barra ``bar``. */
export function writeCard(writer, sheetId, bar, { head, groups }) {
    const sizes = baseSizes(writer, head.base || "");
    const wanted = Object.fromEntries(
        GROUPS.map((group) => [group, Math.max(sizes[group], groups[group]?.length || 0)]));
    const card = ensureRows(writer, sheetId, bar, wanted);
    const marks = writer.marks[ARMAR];
    const { columns } = marks;
    const put = (key, row, value) => {
        const kind = cardRow(writer, sheetId, marks, row);
        const formula = kind && writer.formula(sheetId, marks, kind, columns[key], row);
        writer.write(sheetId, columns[key], row, String(value ?? "") || formula || "");
    };
    for (const [key, [column, down]] of Object.entries(HEAD_CELLS)) {
        put(column, bar + down, head[key]);
    }
    for (const group of GROUPS) {
        const slot = (row) => Number(writer.content(sheetId, columns.slot, row) || 1000);
        const rows = [...card.groups[group]].sort((a, b) => slot(a) - slot(b) || a - b);
        rows.forEach((row, index) => {
            for (const key of LINE_KEYS) {
                put(key, row, groups[group]?.[index]?.[key]);
            }
        });
    }
    foldFree(writer, sheetId, card, usedRows(writer, sheetId, marks, card, wanted));
}

/** Una ficha libre: la primera sin partida o una nueva. */
export function freeCard(writer, sheetId) {
    const marks = writer.marks[ARMAR];
    const bar = cardBars(writer, sheetId, marks).find(
        (row) => !writer.content(sheetId, marks.columns.pick, row));
    return bar === undefined ? addCard(writer, sheetId) : bar;
}
