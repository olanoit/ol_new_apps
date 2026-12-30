/**
 * Paquete 14 de CREVAL, CR-112 y CR-113: las filas de las hojas de
 * construcción de la plantilla 6. El servidor deja en cada pestaña una fila
 * plantilla oculta con sus fórmulas y en _CLAVES dónde está cada columna. Aquí:
 *
 * - una fila insertada (clic derecho) nace con las fórmulas de la pestaña, y la
 *   de abajo vuelve a mirar a la de arriba;
 * - vaciar una celda calculada le devuelve su fórmula;
 * - ARMAR APU: escribir la partida hace de la fila la cabecera azul del bloque;
 *   elegir un recurso nuevo lo agrega a INSUMOS con su precio;
 * - PRESUPUESTO: elegir la partida del catálogo llena su unidad;
 * - «Precio cotizado» y «Contrata (servicio)» se guardan en la fila de su insumo
 *   y de su partida, porque esas pestañas se calculan solas;
 * - en la hoja de planificación, PRESUPUESTO es solo de consulta.
 *
 * Una hoja anterior o de mobiliario no tiene filas plantilla: nada la toca.
 */
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { coreTypes, DispatchResult, registries, UIPlugin } from "@odoo/o-spreadsheet";
import { onMounted } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { KEYS_SHEET, normText } from "@al_construction_planner_spreadsheet/send_to_planner";
import {
    byCards, cardRow, cardWritten, insertedRow, NAME_HEADER,
} from "@al_construction_planner_spreadsheet/sheet_cards";

const { coreViewsPluginRegistry, featurePluginRegistry, iconsOnCellRegistry } = registries;

export const ARMAR = "ARMAR APU";
export const PROJECT = "CRONOGRAMA DE PROJECT";
const OWN_MODE = "Personal propio";
const REFERENCE = /!\$?([A-Z]+)\$?(\d+)\)$/;
const RESOURCE_KEYS = ["kind", "name", "uom", "code", "current", "currency", "date", "source"];
const PARTIDA_KEYS = [
    "specialty_catalog", "subspecialty_catalog", "uom", "client_description", "state", "apu_pick", "name",
];
export const RESOURCE_HEADER = "Recurso (tipo · nombre · und · código)";
export const PARTIDA_HEADER = "Partida (nombre · und · código)";
const QTY_FORMAT = "#,##0.0000";
const HOURS_FORMAT = '"Jornada "0';

/** «Demolición · m² · ARQ-0001» → «Demolición». */
export const partidaName = (label) => label.split(" · ").slice(0, -2).join(" · ") || label;

const letterToCol = (letters) =>
    [...letters].reduce((total, letter) => total * 26 + letter.charCodeAt(0) - 64, 0) - 1;

/**
 * {pestaña: {columns: {clave: columna}, header: fila, templates: {variante: fila}}}
 * desde _CLAVES (todo desde 0). Lee el texto de ``=ROW(...)``, que la hoja corrige
 * al insertar filas, y no su valor, que se calcula después.
 */
export function sheetMarks(getters) {
    const result = {};
    const sheetId = getters.getSheetIdByName(KEYS_SHEET);
    if (!sheetId) {
        return result;
    }
    const text = (col, row) => getters.getCell({ sheetId, col, row })?.content || "";
    for (let row = 1; row < getters.getNumberRows(sheetId); row++) {
        const name = text(0, row);
        const key = text(1, row);
        const place = REFERENCE.exec(text(2, row));
        if (!name || !key || !place) {
            continue;
        }
        const sheet = (result[name] = result[name] || { columns: {}, header: 0, templates: {} });
        if (key.startsWith("template:")) {
            sheet.templates[key.slice(9)] = Number(place[2]) - 1;
        } else if (!key.startsWith("first:")) {
            sheet.columns[key.replace(/^x:/, "")] = letterToCol(place[1]);
            sheet.header = Number(place[2]) - 1;
        }
    }
    return result;
}

/** Nivel de un ítem, como la columna «Nivel»: «01.0102» es 01 › 01 › 02. */
export function itemLevel(item) {
    const [first, ...parts] = String(item).split(".");
    return parts.reduce(
        (level, { length }) => level + (length > 2 && length % 2 === 0 ? length / 2 : 1), first ? 1 : 0
    );
}

/** Código del que cuelga ``item``: «01.02» de «01.02.03» y «01.01» de «01.0102». */
export function parentOf(item) {
    const parts = item.split(".");
    const last = parts[parts.length - 1];
    if (parts.length > 1 && last.length > 2 && last.length % 2 === 0) {
        return item.slice(0, -2);
    }
    return parts.slice(0, -1).join(".");
}

/** ¿``item`` cuelga de ``parent``, en cualquier nivel? */
export function isUnder(item, parent) {
    for (let code = parentOf(item); code; code = parentOf(code)) {
        if (code === parent) {
            return true;
        }
    }
    return false;
}

const muted = new WeakSet();

/** Paquete 22, CR-171: lo que la hoja sabe de Odoo: {notify, ordered}. */
const assignments = new WeakMap();

export function setAssignments(model, { notify, ordered = [] }) {
    assignments.set(model.getters, { notify, ordered: new Set(ordered) });
}

/** ¿Escribe ahora «Traer…» o la carga, y no la persona? */
export const isMuted = (model) => muted.has(model.getters);

/** Corre ``write`` sin las ayudas por celda: lo que escribe ya viene completo. */
export function withoutHelp(model, write) {
    muted.add(model.getters);
    try {
        return write();
    } finally {
        muted.delete(model.getters);
    }
}

/** Escritura de filas de la plantilla, para el plugin y para «Traer…». */
export class RowWriter {
    constructor(getters, dispatch, marks = null) {
        this.getters = getters;
        this.dispatch = dispatch;
        this.marks = marks || sheetMarks(getters);
    }

    /** Las marcas otra vez, después de insertar o quitar filas. */
    refresh() {
        this.marks = sheetMarks(this.getters);
        return this.marks;
    }

    content(sheetId, col, row) {
        return col === undefined ? "" : this.getters.getCell({ sheetId, col, row })?.content || "";
    }

    write(sheetId, col, row, content) {
        if (col !== undefined && this.content(sheetId, col, row) !== content) {
            this.dispatch("UPDATE_CELL", { sheetId, col, row, content });
        }
    }

    format(sheetId, col, row, format) {
        this.dispatch("SET_FORMATTING", {
            sheetId, target: [{ left: col, right: col, top: row, bottom: row }], format,
        });
    }

    /** La fórmula de la columna para la fila, o null. */
    formula(sheetId, marks, variant, col, row) {
        const from = marks.templates[variant];
        const cell = from !== undefined && this.getters.getCell({ sheetId, col, row: from });
        return cell && cell.isFormula
            ? this.getters.getTranslatedCellFormula(sheetId, 0, row - from, cell.compiledFormula.tokens)
            : null;
    }

    /** Pone las fórmulas de la fila; con ``above``, solo las que miran arriba. */
    fill(sheetId, marks, row, variant = "row", above = false) {
        const from = marks.templates[variant];
        const upper = new RegExp(`[A-Z]${from}(?!\\d)`);
        for (let col = 0; col < this.getters.getNumberCols(sheetId); col++) {
            const template = this.content(sheetId, col, from);
            if (!template.startsWith("=") || (above && !upper.test(template))) {
                continue;
            }
            if (above && !this.content(sheetId, col, row).startsWith("=")) {
                continue;
            }
            this.write(sheetId, col, row, this.formula(sheetId, marks, variant, col, row));
        }
    }

    isBlue(sheetId, marks, row) {
        return marks.columns.blue !== undefined && this.content(sheetId, marks.columns.blue, row) === "=1";
    }

    variant(sheetId, marks, row) {
        if (byCards(marks)) {
            return cardRow(this, sheetId, marks, row);
        }
        return this.isBlue(sheetId, marks, row) ? "blue" : "row";
    }

    /** Código siguiente de un APU: «R» y el primer número libre. */
    nextCode() {
        let last = 0;
        for (const [name, key] of [[ARMAR, "code"], ["APU", "code"]]) {
            const sheetId = this.getters.getSheetIdByName(name);
            const col = this.marks[name]?.columns[key];
            if (!sheetId || col === undefined) {
                continue;
            }
            for (let row = 0; row < this.getters.getNumberRows(sheetId); row++) {
                const match = /^R(\d+)$/.exec(this.content(sheetId, col, row));
                last = match ? Math.max(last, Number(match[1])) : last;
            }
        }
        return `R${String(last + 1).padStart(2, "0")}`;
    }

    /** La fila pasa a ser la cabecera azul de un bloque. */
    toBlue(sheetId, marks, row, values = {}) {
        const { columns } = marks;
        if (!this.isBlue(sheetId, marks, row)) {
            for (const key of ["crew", "qty", "pct", "stage", "client_supply", "apu_uom"]) {
                this.write(sheetId, columns[key], row, "");
            }
            this.fill(sheetId, marks, row, "blue");
            this.format(sheetId, columns.qty, row, HOURS_FORMAT);
        }
        // Otra partida en el mismo bloque: el nombre del APU es el suyo.
        this.write(sheetId, columns.apu_name, row, values.apu_name || "");
        const code = values.code || this.content(sheetId, columns.code, row) || this.nextCode();
        this.write(sheetId, columns.code, row, code);
        for (const key of ["title", "crew", "qty", "stage"]) {
            if (values[key] !== undefined) {
                this.write(sheetId, columns[key], row, String(values[key]));
            }
        }
    }

    /** La fila vuelve a ser la de un recurso, en blanco. */
    toRow(sheetId, marks, row) {
        const { columns } = marks;
        const keys = ["title", "pick", "crew", "qty", "pct", "stage", "client_supply", "price", "code",
            "apu_name", "apu_uom"];
        for (const key of keys) {
            this.write(sheetId, columns[key], row, "");
        }
        this.fill(sheetId, marks, row);
        this.format(sheetId, columns.qty, row, QTY_FORMAT);
    }

    indent(sheetId, marks, row, item) {
        const level = item ? itemLevel(item) : 1;
        this.format(sheetId, marks.columns.name, row, level > 1 ? `"${"   ".repeat(level - 1)}"@` : "");
    }

    /** Fila (desde 0) de la pestaña cuya columna ``key`` dice ``value``, o -1. */
    find(name, key, value) {
        const sheetId = this.getters.getSheetIdByName(name);
        const marks = this.marks[name];
        if (!sheetId || !marks) {
            return -1;
        }
        const col = marks.columns[key];
        const end = Math.min(...Object.values(marks.templates), this.getters.getNumberRows(sheetId));
        for (let row = marks.header + 1; row < end; row++) {
            if (this.content(sheetId, col, row) === value) {
                return row;
            }
        }
        return -1;
    }

    /** Agrega el recurso a INSUMOS (``record`` por clave) si falta. */
    addInsumo(record) {
        if (!record.code || this.find("INSUMOS", "code", record.code) >= 0) {
            return;
        }
        const sheetId = this.getters.getSheetIdByName("INSUMOS");
        const marks = this.marks.INSUMOS;
        const row = this.find("INSUMOS", "code", "");
        if (row < 0) {
            return;
        }
        for (const [key, value] of Object.entries(record)) {
            this.write(sheetId, marks.columns[key], row, String(value ?? ""));
        }
    }

    /**
     * {texto normalizado: [valores]} de una lista de LISTAS. ``back``: cuántas
     * columnas antes de la de ``header`` empieza la lista.
     */
    list(header, width, pick = 0, back = 0) {
        const result = {};
        const sheetId = this.getters.getSheetIdByName("LISTAS");
        if (!sheetId) {
            return result;
        }
        let start = -1;
        for (let col = 0; col < this.getters.getNumberCols(sheetId) && start < 0; col++) {
            start = this.content(sheetId, col, 0) === header ? col : -1;
        }
        pick += start >= 0 ? back : 0;
        start -= start >= 0 ? back : 0;
        for (let row = 1; start >= 0 && row < this.getters.getNumberRows(sheetId); row++) {
            const text = this.content(sheetId, start + pick, row);
            if (!text) {
                break;
            }
            result[normText(text)] = Array.from({ length: width }, (_x, offset) =>
                this.content(sheetId, start + offset, row)
            );
        }
        return result;
    }
}

export class ConstructionRowsPlugin extends UIPlugin {
    static getters = ["isConstructionOutside"];

    isConstructionOutside(sheetId, row) {
        return this.isOutside(sheetId, row);
    }

    beforeHandle(cmd) {
        // Un comando del núcleo (borrar, pegar formato) escribe celdas por
        // dentro, cuando aún no se puede escribir: se atiende al terminar.
        if (!this.inside && cmd.type !== "UPDATE_CELL" && coreTypes.has(cmd.type)) {
            this.inside = cmd.type;
        }
    }

    finalize() {
        this.marks = null;
        this.lists = {};
    }

    handle(cmd) {
        const nested = this.inside && this.inside !== cmd.type;
        if (!nested) {
            this.inside = null;
        }
        if (cmd.type !== "UPDATE_CELL" && coreTypes.has(cmd.type)) {
            this.marks = null;
        }
        if (nested || this.filling) {
            return;
        }
        const rows = cmd.dimension === "ROW";
        this.filling = true;
        try {
            if (cmd.type === "UPDATE_CELL") {
                if (cmd.content !== undefined && !muted.has(this.getters)) {
                    this.written(cmd.sheetId, cmd.col, cmd.row, String(cmd.content ?? ""));
                }
            } else if (cmd.type === "DELETE_CONTENT" && !muted.has(this.getters)) {
                this.deleted(cmd.sheetId, cmd.target);
            } else if (cmd.type === "ACTIVATE_SHEET") {
                this.apuColumn(cmd.sheetIdTo);
            } else if (cmd.type === "ADD_COLUMNS_ROWS" && rows) {
                this.inserted(cmd);
            } else if (cmd.type === "REMOVE_COLUMNS_ROWS" && rows) {
                this.removed(cmd);
            }
        } finally {
            this.filling = false;
        }
    }

    writer() {
        this.marks = this.marks || sheetMarks(this.getters);
        return new RowWriter(this.getters, this.dispatch, this.marks);
    }

    /** {name, marks, writer} de una fila de datos de la plantilla, o null. */
    place(sheetId, row) {
        const name = this.getters.getSheetName(sheetId);
        const writer = this.writer();
        const marks = writer.marks[name];
        return marks && Object.keys(marks.templates).length && row > marks.header &&
            row < Math.min(...Object.values(marks.templates))
            ? { name, marks, writer }
            : null;
    }

    deleted(sheetId, target) {
        for (const zone of target) {
            const numberOfRows = this.getters.getNumberRows(sheetId);
            for (let row = zone.top; row <= Math.min(zone.bottom, numberOfRows - 1); row++) {
                if (!this.place(sheetId, row)) {
                    continue;
                }
                for (let col = zone.left; col <= zone.right; col++) {
                    this.written(sheetId, col, row, "");
                }
            }
        }
    }

    written(sheetId, col, row, content) {
        const place = this.place(sheetId, row);
        if (!place) {
            return;
        }
        const { name, marks, writer } = place;
        const { columns } = marks;
        const typed = content && !content.startsWith("=");
        if (name === ARMAR && byCards(marks)) {
            cardWritten(writer, sheetId, marks, row, col, content, {
                pickResource: (text) => this.resourcePicked(writer, text, true),
                picked: (text) => this.outsideBlock(writer, text),
            });
            this.marks = null;
            return;
        }
        if (name === ARMAR && col === columns.title && (typed || writer.isBlue(sheetId, marks, row))) {
            if (typed) {
                writer.toBlue(sheetId, marks, row);
                this.outsideBlock(writer, content);
            } else if (!content) {
                writer.toRow(sheetId, marks, row);
            }
            return;
        }
        if (name === ARMAR && col === columns.pick && typed && !writer.isBlue(sheetId, marks, row)) {
            this.resourcePicked(writer, content);
        } else if (name === "INSUMOS DEL PROYECTO" && col === columns.quote) {
            this.redirect(writer, sheetId, marks, row, col, content, "code", ["INSUMOS", "code", "quote"]);
            return;
        } else if (name === "CONTRATAS" && col === columns.service) {
            this.redirect(writer, sheetId, marks, row, col, content, "item",
                ["PRESUPUESTO", "item", "contract_pick"]);
            return;
        } else if (name === "CONTRATAS" && col === columns.partner) {
            this.partnerWritten(writer, sheetId, marks, row, col, content);
            return;
        } else if (["PRESUPUESTO", "CRONOGRAMA"].includes(name) && col === columns.item) {
            writer.indent(sheetId, marks, row, content);
        } else if (name === "PRESUPUESTO" && col === columns.name && typed) {
            this.partidaPicked(writer, sheetId, marks, row, content);
        } else if (name === PROJECT && col === columns.partida) {
            this.projectPicked(writer, sheetId, marks, row, content);
        } else if (name === "CRONOGRAMA" && col === columns.name && typed && this.isOutside(sheetId, row)) {
            this.outsidePicked(writer, sheetId, marks, row, content);
        }
        if (name === "CRONOGRAMA" && [columns.mode, columns.partner].includes(col) && typed) {
            this.titleAssigned(writer, sheetId, marks, row, col === columns.mode ? "mode" : "partner", content);
        }
        if (name === "CRONOGRAMA" && columns.confirmed !== undefined) {
            content = this.scheduleWritten(writer, sheetId, marks, row, col, content);
        }
        if (!content) {
            const formula = writer.formula(sheetId, marks, writer.variant(sheetId, marks, row), col, row);
            if (formula) {
                writer.write(sheetId, col, row, formula);
            }
        }
    }

    /**
     * Paquete 24: escribir inicio, días o predecesora confirma las fechas de la
     * fila (CR-189), y la unidad y el costo solo se escriben en una partida fuera
     * de la venta (CR-188). Devuelve lo que queda: vacío, la fórmula de la columna.
     */
    scheduleWritten(writer, sheetId, marks, row, col, content) {
        const { columns } = marks;
        const value = (key) => this.getters.getEvaluatedCell({ sheetId, col: columns[key], row }).value;
        const dated = value("title") !== 1 && value("kids") !== 1;
        const dates = ["fixed", "days", "pred"];
        if (dates.some((key) => col === columns[key]) && dated) {
            if (content) {
                writer.write(sheetId, columns.confirmed, row, "TRUE");
                writer.write(sheetId, columns.date_source, row, "Planificador");
            } else if (dates.every((key) => !writer.content(sheetId, columns[key], row))) {
                writer.write(sheetId, columns.date_source, row, "");
                writer.write(sheetId, columns.confirmed, row,
                    writer.formula(sheetId, marks, "row", columns.confirmed, row) || "");
            }
        } else if (col === columns.confirmed && !dated) {
            return "";
        } else if ([columns.uom, columns.unit_cost].includes(col) && content && !content.startsWith("=") &&
            (value("origin") !== "Fuera de la venta" || value("mother"))) {
            return "";
        } else if (col === columns.unit_cost && !content.startsWith("=") && this.isOutside(sheetId, row)) {
            // Un costo escrito reemplaza al del APU; al borrarlo, vuelve.
            if (content) {
                writer.write(sheetId, columns.uom, row, String(value("uom") || ""));
            }
            writer.write(sheetId, columns.apu, row,
                content ? "" : writer.formula(sheetId, marks, "row", columns.apu, row) || "");
        }
        return content;
    }

    /** El contratista de CONTRATAS es el de CRONOGRAMA; con tramos, se elige allá (CR-171). */
    partnerWritten(writer, sheetId, marks, row, col, content) {
        const split = this.getters.getEvaluatedCell({ sheetId, col: marks.columns.split, row }).value === 1;
        if (split && !content.startsWith("=")) {
            writer.write(sheetId, col, row, writer.formula(sheetId, marks, "row", col, row) || "");
            assignments.get(this.getters)?.notify(
                _t("La partida tiene tramos: el contratista de cada uno se elige en CRONOGRAMA."));
            return;
        }
        this.redirect(writer, sheetId, marks, row, col, content, "item", ["CRONOGRAMA", "item", "partner"]);
    }

    /**
     * Paquete 22, CR-171: la modalidad o el contratista elegidos en un título van a
     * las partidas de último nivel que cuelgan de él y tienen esa celda vacía. El
     * contratista, solo a las que van por contrata.
     */
    titleAssigned(writer, sheetId, marks, row, key, content) {
        const { columns } = marks;
        const value = (name, at) => this.getters.getEvaluatedCell({ sheetId, col: columns[name], row: at }).value;
        if (value("title", row) !== 1) {
            return;
        }
        const { notify, ordered } = assignments.get(this.getters) || { ordered: new Set() };
        const title = String(value("item", row)).trim();
        const text = (name, at) => writer.content(sheetId, columns[name], at).trim();
        const own = normText(OWN_MODE);
        const mode = key === "mode" ? content : text("mode", row);
        const partner = key === "partner" ? content : text("partner", row);
        const end = marks.templates.row ?? this.getters.getNumberRows(sheetId);
        const took = new Set();
        const kept = new Set();
        const give = (name, at, wanted) => {
            const current = text(name, at);
            if (!current && !(name === "partner" && ordered.has(String(value("item", at)).trim()))) {
                writer.write(sheetId, columns[name], at, wanted);
                took.add(at);
            } else if (name === key && normText(current) !== normText(wanted)) {
                kept.add(at);
            }
        };
        for (let at = marks.header + 1; at < end; at++) {
            const item = String(value("item", at) ?? "").trim();
            if (!item || value("title", at) === 1 || value("kids", at) === 1 || !isUnder(item, title)) {
                continue;
            }
            if (key === "mode") {
                give("mode", at, mode);
            }
            const goes = text("mode", at);
            if (partner && goes && normText(goes) !== own) {
                give("partner", at, partner);
            }
        }
        const name = String(value("name", row) || title).trim();
        const what = [mode, partner].filter(Boolean).join(" · ");
        const parts = [
            took.size === 0
                ? _t("Ninguna partida de «%s» cambió.", name)
                : took.size === 1
                    ? _t("1 partida de «%(name)s» tomó %(what)s.", { name, what })
                    : _t("%(count)s partidas de «%(name)s» tomaron %(what)s.", { count: took.size, name, what }),
        ];
        const others = [...kept].filter((at) => !took.has(at)).length;
        if (others) {
            parts.push(others === 1 ? _t("1 conservó el suyo.") : _t("%s conservaron el suyo.", others));
        }
        notify?.(parts.map(String).join(" "));
    }

    /** «Código del APU» de CONTRATAS, a la vista solo si alguna partida tiene APU. */
    apuColumn(sheetId) {
        const col = this.writer().marks.CONTRATAS?.columns.apu;
        if (col === undefined || this.getters.getSheetName(sheetId) !== "CONTRATAS" || this.getters.isReadonly()) {
            return;
        }
        let used = false;
        for (let row = 1; row < this.getters.getNumberRows(sheetId) && !used; row++) {
            used = Boolean(this.getters.getEvaluatedCell({ sheetId, col, row }).value);
        }
        if (used === this.getters.isColHidden(sheetId, col)) {
            this.dispatch(used ? "UNHIDE_COLUMNS_ROWS" : "HIDE_COLUMNS_ROWS", { sheetId, dimension: "COL", elements: [col] });
        }
    }

    /** ¿Es la fila de una partida fuera de la venta (CR-188)? */
    isOutside(sheetId, row) {
        this.marks = this.marks || sheetMarks(this.getters);
        const columns = this.marks.CRONOGRAMA?.columns;
        if (columns?.confirmed === undefined || sheetId !== this.getters.getSheetIdByName("CRONOGRAMA")) {
            return false;
        }
        const value = (key) => this.getters.getEvaluatedCell({ sheetId, col: columns[key], row }).value;
        return value("origin") === "Fuera de la venta" && !value("mother") && value("title") !== 1;
    }

    /** Elegida del catálogo, trae su nombre, su unidad y su APU, y de él su costo. */
    outsidePicked(writer, sheetId, marks, row, content) {
        const picked = this.partida(writer, content);
        if (!picked) {
            return;
        }
        const { columns } = marks;
        const code = picked.apu_pick.split(" · ").pop();
        const known = code && writer.find("APU", "code", code) >= 0;
        const formula = (key) => writer.formula(sheetId, marks, "row", columns[key], row) || "";
        writer.write(sheetId, columns.name, row, picked.client_description);
        writer.write(sheetId, columns.uom, row, picked.uom);
        writer.write(sheetId, columns.apu, row, known ? code : formula("apu"));
        writer.write(sheetId, columns.unit_cost, row, formula("unit_cost"));
    }

    /** Con su bloque en ARMAR APU, el costo de la partida sale de él. */
    outsideBlock(writer, title) {
        const sheetId = this.getters.getSheetIdByName("CRONOGRAMA");
        const marks = writer.marks.CRONOGRAMA;
        const row = marks?.columns.confirmed === undefined
            ? -1 : writer.find("CRONOGRAMA", "item", title.split(" · ")[0].trim());
        if (row >= 0 && this.isOutside(sheetId, row)) {
            for (const key of ["apu", "unit_cost"]) {
                const col = marks.columns[key];
                writer.write(sheetId, col, row, writer.formula(sheetId, marks, "row", col, row) || "");
            }
        }
    }

    /** El dato va a la fila de su insumo o partida; aquí queda la fórmula. */
    redirect(writer, sheetId, marks, row, col, content, by, [name, key, field]) {
        if (content.startsWith("=")) {
            return;
        }
        const value = this.getters.getEvaluatedCell({ sheetId, col: marks.columns[by], row }).value;
        const target = value ? writer.find(name, key, String(value)) : -1;
        if (target >= 0) {
            writer.write(this.getters.getSheetIdByName(name), writer.marks[name].columns[field], target, content);
        }
        writer.write(sheetId, col, row, writer.formula(sheetId, marks, "row", col, row) || "");
    }

    /** En una ficha (paquete 32) el recurso se elige como «nombre · código». */
    resourcePicked(writer, content, byName = false) {
        this.lists = this.lists || {};
        const width = RESOURCE_KEYS.length + 1;
        const key = byName ? "names" : "resources";
        this.lists[key] = this.lists[key] ||
            writer.list(byName ? NAME_HEADER : RESOURCE_HEADER, width, 0, byName ? width : 0);
        const values = this.lists[key][normText(content)];
        if (values) {
            writer.addInsumo(Object.fromEntries(RESOURCE_KEYS.map((key, index) => [key, values[index + 1]])));
        }
    }

    /** La partida del catálogo que dice ``content``: {clave: valor}, o null. */
    partida(writer, content) {
        this.lists = this.lists || {};
        const width = PARTIDA_KEYS.length + 1;
        this.lists.partidas = this.lists.partidas || writer.list(PARTIDA_HEADER, width, width - 1);
        const values = this.lists.partidas[normText(content)];
        return values
            ? Object.fromEntries(["partida_catalog", ...PARTIDA_KEYS].map((key, index) => [key, values[index]]))
            : null;
    }

    partidaPicked(writer, sheetId, marks, row, content) {
        const picked = this.partida(writer, content);
        if (!picked) {
            return;
        }
        const { columns } = marks;
        writer.write(sheetId, columns.partida_catalog, row, picked.partida_catalog);
        for (const key of ["uom", "specialty_catalog", "subspecialty_catalog"]) {
            writer.write(sheetId, columns[key], row, picked[key]);
        }
        if (!writer.content(sheetId, columns.client_description, row)) {
            writer.write(sheetId, columns.client_description, row, picked.client_description);
        }
        if (normText(content) !== normText(picked.client_description)) {
            // Un nombre repetido se elige con su unidad y código.
            writer.write(sheetId, columns.name, row, picked.client_description);
        }
        // El APU base del catálogo, si está en la biblioteca de la hoja y la
        // fila no tiene otro.
        const code = picked.apu_pick.split(" · ").pop();
        if (code && writer.content(sheetId, columns.apu_pick, row).startsWith("=") &&
            writer.find("APU", "code", code) >= 0) {
            writer.write(sheetId, columns.apu_pick, row, picked.apu_pick);
        }
    }

    /** CR-221: la partida elegida en el cronograma de Project queda confirmada, con su unidad. */
    projectPicked(writer, sheetId, marks, row, content) {
        const { columns } = marks;
        const picked = content && this.partida(writer, content);
        const label = picked ? picked.partida_catalog.split(" → ").pop() : "";
        if (picked) {
            // El nombre va sin la unidad ni el código; un alias, con el de su partida.
            writer.write(sheetId, columns.partida, row, partidaName(label));
        }
        writer.write(sheetId, columns.uom, row, picked ? picked.uom : "");
        writer.write(sheetId, columns.catalog, row, picked && picked.state !== "Propuesta" ? label : "");
        writer.write(sheetId, columns.confirmed, row, content ? "TRUE" : "");
    }

    inserted(cmd) {
        const start = cmd.position === "before" ? cmd.base : cmd.base + 1;
        const place = this.place(cmd.sheetId, start);
        if (!place) {
            return;
        }
        const end = start + cmd.quantity;
        for (let row = start; row < end; row++) {
            if (byCards(place.marks)) {
                insertedRow(place.writer, cmd.sheetId, place.marks, row, end);
            } else {
                place.writer.fill(cmd.sheetId, place.marks, row);
            }
        }
        this.lookUp(cmd.sheetId, end);
    }

    removed(cmd) {
        const elements = [...cmd.elements].sort((a, b) => a - b);
        elements.forEach((element, index) => {
            this.lookUp(cmd.sheetId, element - index);
        });
    }

    /** La fila vuelve a mirar a la que tiene encima. */
    lookUp(sheetId, row) {
        const place = this.place(sheetId, row);
        if (place) {
            const variant = place.writer.variant(sheetId, place.marks, row);
            if (!variant) {
                return;
            }
            place.writer.fill(sheetId, place.marks, row, variant, true);
        }
    }
}
featurePluginRegistry.add("al_construction_rows", ConstructionRowsPlugin);

/**
 * Lo que calcula la hoja en una celda con lista no es un error, y el nombre de una
 * partida se puede escribir sin que esté en el catálogo: sin la marca roja.
 */
patch(coreViewsPluginRegistry.get("data_validation_ui").prototype, {
    getValidationResultForCell(position) {
        const result = super.getValidationResultForCell(position);
        if (
            !result.isValid && this.getters.getSheetIdByName("INSUMOS DEL PROYECTO") &&
            (["PRESUPUESTO_partida", "CRONOGRAMA_partida", "PROJECT_partida"].includes(result.rule.id) || this.getters.getCell(position)?.isFormula)
        ) {
            return { isValid: true };
        }
        return result;
    },
});

/** La flecha de la lista solo se ve donde se elige: en lo que está fuera de la venta. */
export const isClosedList = (getters, position) =>
    ["CRONOGRAMA_partida", "CRONOGRAMA_uom"].includes(getters.getValidationRuleForCell(position)?.id) &&
    !getters.isConstructionOutside(position.sheetId, position.row);

const listIcon = iconsOnCellRegistry.get("data_validation_list_icon");
iconsOnCellRegistry.replace("data_validation_list_icon", (getters, position) => {
    const icon = listIcon(getters, position);
    return icon && isClosedList(getters, position) ? undefined : icon;
});

/**
 * CR-113, punto 6: en la hoja de planificación PRESUPUESTO es lo vendido, solo de
 * consulta. Se cuidan las órdenes de la persona; «Traer la venta» escribe en lote.
 */
export const EDITS = new Set([
    "UPDATE_CELL", "DELETE_CONTENT", "PASTE", "PASTE_FROM_OS_CLIPBOARD", "CUT", "AUTOFILL",
    "AUTOFILL_AUTO", "ADD_COLUMNS_ROWS", "REMOVE_COLUMNS_ROWS", "MOVE_COLUMNS_ROWS", "MOVE_RANGES",
    "SORT_CELLS", "CLEAR_CELL", "CLEAR_CELLS", "DELETE_SHEET", "DELETE_CELL", "INSERT_CELL",
    "REPLACE_SEARCH", "SPLIT_TEXT_INTO_COLUMNS", "REMOVE_DUPLICATES",
]);

/** Porcentajes del pie en OBRA: en la hoja de planificación son de consulta (paquete 22, CR-170). */
const FOOTER_LABELS = ["Gastos generales %", "Imprevistos %", "Utilidad %", "Descuento %"];

function touchesFooter(getters, type, payload) {
    const sheetId = getters.getSheetIdByName("OBRA");
    if (!sheetId || (payload?.sheetId || getters.getActiveSheetId()) !== sheetId || isMuted({ getters })) {
        return false;
    }
    const zones = type === "UPDATE_CELL" || type === "CLEAR_CELL"
        ? [{ top: payload.row, bottom: payload.row, right: payload.col }]
        : payload?.target || getters.getSelectedZones();
    for (let row = 0; row < getters.getNumberRows(sheetId); row++) {
        if (FOOTER_LABELS.includes(getters.getCell({ sheetId, col: 0, row })?.content) &&
            zones.some((zone) => zone.top <= row && row <= zone.bottom && zone.right < 3)) {
            return true;
        }
    }
    return false;
}

export function lockSoldSheet(model, notify) {
    const dispatch = model.dispatch;
    model.dispatch = (type, payload) => {
        if (EDITS.has(type) && touchesFooter(model.getters, type, payload)) {
            notify(_t("Los porcentajes del pie se definen en la hoja de presupuesto de la venta."));
            return new DispatchResult("Readonly");
        }
        const locked = model.getters.getSheetIdByName("PRESUPUESTO");
        if (EDITS.has(type) && locked && (payload?.sheetId || model.getters.getActiveSheetId()) === locked) {
            notify();
            return new DispatchResult("Readonly");
        }
        return dispatch(type, payload);
    };
}

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(() => {
            // Paquete 22, CR-167: por ser de planificación, tenga o no CRONOGRAMA.
            if (this.model && this.data?.construction_budget_role === "plan") {
                setAssignments(this.model, {
                    notify: (message) => this.env.services.notification.add(message, { type: "info" }),
                    ordered: this.data.construction_ordered_items,
                });
                lockSoldSheet(this.model, (message) =>
                    this.env.services.notification.add(
                        message || _t("PRESUPUESTO es lo vendido, solo de consulta: planifique en CRONOGRAMA y ARMAR APU."),
                        { type: "warning" }
                    )
                );
            }
        });
    },
});
