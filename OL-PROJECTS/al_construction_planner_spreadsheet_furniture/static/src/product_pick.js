/**
 * Paquete 1.23, M123-05: producto y categoría con un solo formato en la hoja
 * de planificación de mobiliario.
 *
 * - Producto (BOM, PIEZAS) y Tablero (ACABADOS DE OBRA) reconocen el código, el
 *   nombre exacto del producto, «[código] nombre» o el texto de la lista, y la
 *   celda se reescribe como en la lista: «nombre · unidad · código».
 * - Categoría acepta el último nivel («MELAMINA») si es único en su grupo y se
 *   reescribe con la ruta corta («PRINCIPAL / MELAMINA»).
 * - ACABADOS DE OBRA propone como Tablero el «Material de referencia» del
 *   acabado cuando la celda está vacía.
 * Lo que no se reconoce queda como está: Validar lo informa (M123-03).
 */
import { normText } from "@al_construction_planner_spreadsheet/send_to_planner";

export const REFERENCE_SHEET = "REFERENCIAS";
const FINISH_SHEET = "ACABADOS DE OBRA";
const SEPARATOR = " · ";
// Columnas de REFERENCIAS (sheet ref de project_project.py).
const REF = { display: 9, code: 10, uom: 11, short: 14, pick: 15, group: 16, last: 17 };
// Pestaña → encabezados de las columnas que se reconocen.
const PRODUCT_COLUMNS = { BOM: "Producto", PIEZAS: "Producto", [FINISH_SHEET]: "Tablero" };
const CATEGORY_HEADER = "Categoría";
const GROUP_HEADER = "Grupo de categoría";
const MATERIAL_HEADER = "Material de referencia (calc.)";
// Columnas de ACABADOS DE OBRA que vienen de la venta (A a D).
const FINISH_SOLD_COLS = 4;

function text(value) {
    return value === null || value === undefined ? "" : String(value).trim();
}

/** Productos y categorías de REFERENCIAS, con sus claves de búsqueda. */
export function referenceIndex(model) {
    const getters = model.getters;
    const sheetId = getters.getSheetIdByName(REFERENCE_SHEET);
    const index = {
        picks: new Set(),
        byKey: new Map(),
        shorts: new Set(),
        categories: [],
    };
    if (!sheetId) {
        return index;
    }
    const value = (col, row) => text(getters.getEvaluatedCell({ sheetId, col, row }).value);
    const add = (key, pick) => {
        const norm = normText(key);
        if (!norm) {
            return;
        }
        const found = index.byKey.get(norm);
        // Dos productos con el mismo nombre: el nombre no basta.
        index.byKey.set(norm, found && found !== pick ? null : pick);
    };
    const seenShort = new Set();
    for (let row = 2; row < getters.getNumberRows(sheetId); row++) {
        const code = value(REF.code, row);
        if (!code) {
            continue;
        }
        const pick = value(REF.pick, row);
        if (pick) {
            index.picks.add(pick);
            add(pick, pick);
            add(code, pick);
            const display = value(REF.display, row);
            add(display, pick);
            add(display.replace(/^\[[^\]]*\]\s*/, ""), pick);
        }
        const short = value(REF.short, row);
        if (short && !seenShort.has(short)) {
            seenShort.add(short);
            index.shorts.add(short);
            index.categories.push({
                short,
                group: value(REF.group, row),
                last: value(REF.last, row) || short.split(" / ").pop(),
            });
        }
    }
    return index;
}

/** El texto de la lista del producto, o "" si no se reconoce o ya lo es. */
export function resolveProduct(index, value) {
    const wanted = text(value);
    if (!wanted || index.picks.has(wanted)) {
        return "";
    }
    return index.byKey.get(normText(wanted)) || "";
}

/** La ruta corta de la categoría, o "" si no se reconoce o ya lo es. */
export function resolveCategory(index, value, group) {
    const wanted = text(value);
    if (!wanted || index.shorts.has(wanted)) {
        return "";
    }
    const norm = normText(wanted);
    const found = index.categories.filter(
        (item) =>
            (normText(item.last) === norm || normText(item.short) === norm) &&
            (!group || normText(item.group) === normText(group))
    );
    return found.length === 1 ? found[0].short : "";
}

function headers(getters, sheetId) {
    const result = {};
    for (let col = 0; col < getters.getNumberCols(sheetId); col++) {
        const title = text(getters.getEvaluatedCell({ sheetId, col, row: 0 }).value);
        if (title && !(title in result)) {
            result[title] = col;
        }
    }
    return result;
}

function content(getters, sheetId, col, row) {
    const cell = getters.getCell({ sheetId, col, row });
    return cell && !cell.isFormula ? text(cell.content) : "";
}

/**
 * Las celdas reescritas de los cambios ``touched`` = {sheetId: Set de "col:row"}:
 * ``[[sheetId, col, row, contenido]]``.
 */
export function normalizeCells(model, touched, index = null) {
    const getters = model.getters;
    const changes = [];
    for (const [sheetId, positions] of Object.entries(touched)) {
        if (!getters.tryGetSheet(sheetId)) {
            continue;
        }
        const name = getters.getSheetName(sheetId);
        if (!(name in PRODUCT_COLUMNS)) {
            continue;
        }
        const cols = headers(getters, sheetId);
        const productCol = cols[PRODUCT_COLUMNS[name]];
        const categoryCol = cols[CATEGORY_HEADER];
        const groupCol = cols[GROUP_HEADER];
        for (const position of positions) {
            const [col, row] = position.split(":").map(Number);
            if (row < 1 || (col !== productCol && col !== categoryCol)) {
                continue;
            }
            index = index || referenceIndex(model);
            const current = content(getters, sheetId, col, row);
            const resolved =
                col === productCol
                    ? resolveProduct(index, current)
                    : resolveCategory(
                          index,
                          current,
                          groupCol === undefined ? "" : content(getters, sheetId, groupCol, row)
                      );
            if (resolved && resolved !== current) {
                changes.push([sheetId, col, row, resolved]);
            }
        }
    }
    return changes;
}

/** ACABADOS DE OBRA: el Tablero vacío toma el «Material de referencia». */
export function proposeFinishBoards(model, index = null) {
    const getters = model.getters;
    const sheetId = getters.getSheetIdByName(FINISH_SHEET);
    if (!sheetId) {
        return [];
    }
    const cols = headers(getters, sheetId);
    const boardCol = cols[PRODUCT_COLUMNS[FINISH_SHEET]];
    const materialCol = cols[MATERIAL_HEADER];
    if (boardCol === undefined || materialCol === undefined) {
        return [];
    }
    const changes = [];
    for (let row = 1; row < getters.getNumberRows(sheetId); row++) {
        const material = text(getters.getEvaluatedCell({ sheetId, col: materialCol, row }).value);
        if (!material || content(getters, sheetId, boardCol, row)) {
            continue;
        }
        index = index || referenceIndex(model);
        const pick = index.picks.has(material) ? material : resolveProduct(index, material);
        if (pick) {
            changes.push([sheetId, boardCol, row, pick]);
        }
    }
    return changes;
}

/** Reconoce lo escrito en la hoja abierta al cerrar cada comando. */
export function watchProductCells(model) {
    let touched = {};
    let finishChanged = false;
    let writing = false;
    const remember = (cmd) => {
        if (cmd.type === "UPDATE_CELL" && "content" in cmd) {
            (touched[cmd.sheetId] ||= new Set()).add(`${cmd.col}:${cmd.row}`);
            // A a D de ACABADOS DE OBRA los escribe «Traer la venta»; un cambio
            // en el Tablero (G) no vuelve a proponer.
            if (cmd.col < FINISH_SOLD_COLS && model.getters.getSheetName(cmd.sheetId) === FINISH_SHEET) {
                finishChanged = true;
            }
        }
    };
    model.on("command-dispatched", null, (cmd) => {
        if (writing) {
            return;
        }
        remember(cmd);
        for (const [type, payload] of cmd.commands || []) {
            remember({ type, ...payload });
        }
    });
    const apply = (changes) => {
        if (!changes.length) {
            return;
        }
        writing = true;
        try {
            for (const [sheetId, col, row, value] of changes) {
                model.dispatch("UPDATE_CELL", { sheetId, col, row, content: value });
            }
        } finally {
            writing = false;
        }
    };
    model.on("command-finalized", null, () => {
        if (writing || (!Object.keys(touched).length && !finishChanged)) {
            return;
        }
        const current = touched;
        const finish = finishChanged;
        touched = {};
        finishChanged = false;
        const index = referenceIndex(model);
        if (!index.picks.size) {
            return;
        }
        const changes = normalizeCells(model, current, index);
        if (finish) {
            changes.push(...proposeFinishBoards(model, index));
        }
        apply(changes);
    });
    // Al abrir: REFERENCIAS se llena con las listas de Odoo, que cargan después.
    let attempts = 0;
    const proposeWhenLoaded = () => {
        const index = referenceIndex(model);
        if (index.picks.size) {
            apply(proposeFinishBoards(model, index));
        } else if (attempts++ < 30) {
            setTimeout(proposeWhenLoaded, 1000);
        }
    };
    proposeWhenLoaded();
}
