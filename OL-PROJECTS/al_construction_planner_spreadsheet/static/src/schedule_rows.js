/**
 * Paquete 24 de CREVAL, CR-186: insertar y eliminar filas de CRONOGRAMA.
 *
 * El menú dice el código que se va a crear, y las opciones de la hoja de cálculo
 * (clic derecho, número de fila, menú Insertar y atajos) pasan por el mismo
 * camino: ninguna deja una fila sin código. Cada inserción o eliminación es una
 * sola acción para «Deshacer».
 *
 * Solo actúa en una hoja con la columna «Confirmada»; las anteriores conservan
 * «Insertar subpartida» hasta que se actualizan a la plantilla vigente.
 */
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { DispatchResult, registries } from "@odoo/o-spreadsheet";
import { onMounted } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import "@al_construction_planner_spreadsheet/plan_subpartida";
import {
    isMuted, isUnder, itemLevel, parentOf, sheetMarks, withoutHelp,
} from "@al_construction_planner_spreadsheet/sheet_rows";

export { isUnder, parentOf };

const { cellMenuRegistry, colMenuRegistry, coreViewsPluginRegistry, rowMenuRegistry, topbarMenuRegistry } =
    registries;

export const SCHEDULE = "CRONOGRAMA";
/** Origen de las fechas de una partida que ya está en el Cronograma de la obra. */
export const FROM_SCHEDULE = "Cronograma";
/** Una subpartida cuelga hasta el nivel 6. */
export const LAST_LEVEL = 6;
/** Lo que la primera subpartida recibe de su partida, que deja de llevarlo. */
const MOVED = ["partner", "fixed", "days", "pred", "confirmed", "date_source"];

// ---------------------------------------------------------------------------
// Códigos
// ---------------------------------------------------------------------------

/** Código siguiente de los que cuelgan de ``parent``; no llena los huecos. */
export function nextChild(items, parent) {
    let last = 0;
    let separator = ".";
    let width = 2;
    for (const item of items) {
        const match = parentOf(item) === parent && /^(\.?)(\d+)$/.exec(item.slice(parent.length));
        if (match) {
            separator = match[1];
            width = match[2].length;
            last = Math.max(last, Number(match[2]));
        }
    }
    return `${parent}${separator}${String(last + 1).padStart(width, "0")}`;
}

/**
 * Qué se puede insertar desde la fila ``row``: ``[{kind, item, parent, after}]``.
 * ``rows`` = ``[{row, item, title}]`` en el orden de la hoja.
 */
export function insertChoices(rows, row) {
    const active = rows.find((entry) => entry.row === row);
    if (!active) {
        return [];
    }
    const items = rows.map((entry) => entry.item);
    const under = rows.filter((entry) => isUnder(entry.item, active.item));
    const after = Math.max(row, ...under.map((entry) => entry.row));
    const inside = { item: nextChild(items, active.item), parent: active.item, after };
    if (active.title) {
        const children = under.filter((entry) => parentOf(entry.item) === active.item);
        const holds = children.length
            ? children.every((entry) => !entry.title)
            : itemLevel(active.item) > 1;
        return holds ? [{ ...inside, kind: "partida" }] : [];
    }
    const choices = itemLevel(active.item) < LAST_LEVEL ? [{ ...inside, kind: "inside" }] : [];
    const parent = parentOf(active.item);
    return parent
        ? [...choices, { kind: "below", item: nextChild(items, parent), parent, after }]
        : choices;
}

// ---------------------------------------------------------------------------
// La hoja
// ---------------------------------------------------------------------------

/** {sheetId, marks} de CRONOGRAMA si tiene la columna «Confirmada», o null. */
export function schedulePlace(getters) {
    const sheetId = getters.getSheetIdByName(SCHEDULE);
    const marks = sheetId && sheetMarks(getters)[SCHEDULE];
    return marks && marks.columns.confirmed !== undefined ? { sheetId, marks } : null;
}

/** Lo mismo, si es la pestaña que se está viendo. */
export function activeSchedule(env) {
    const getters = env.model.getters;
    const sheetId = getters.getActiveSheetId();
    return getters.getSheetName(sheetId) === SCHEDULE ? schedulePlace(getters) : null;
}

/** Las filas con código, con lo que la hoja calcula de cada una. */
export function scheduleRows(getters, { sheetId, marks }) {
    const { columns } = marks;
    const value = (key, row) => getters.getEvaluatedCell({ sheetId, col: columns[key], row }).value;
    const rows = [];
    const end = marks.templates.row ?? getters.getNumberRows(sheetId);
    for (let row = marks.header + 1; row < end; row++) {
        const item = String(value("item", row) ?? "").trim();
        if (item) {
            rows.push({
                row, item, title: value("title", row) === 1, kids: value("kids", row) === 1,
                sold: value("origin", row) === "Venta",
            });
        }
    }
    return rows;
}

export function currentChoices(model) {
    const place = schedulePlace(model.getters);
    const { sheetId, row } = model.getters.getActivePosition();
    return place && place.sheetId === sheetId
        ? insertChoices(scheduleRows(model.getters, place), row)
        : [];
}

/**
 * Varios cambios de filas de CRONOGRAMA en una sola escritura: la hoja se
 * calcula una vez, y no una por fila. ``rows`` va al día con lo que se pide.
 */
export class ScheduleEdit {
    constructor(model) {
        this.model = model;
        this.getters = model.getters;
        const { sheetId, marks } = schedulePlace(this.getters);
        Object.assign(this, { sheetId, columns: marks.columns, commands: [] });
        this.rows = scheduleRows(this.getters, { sheetId, marks }).map((entry) => ({ ...entry, was: entry.row, cells: {} }));
    }

    find(item) {
        return this.rows.find((entry) => entry.item === item);
    }

    text(entry, key) {
        return entry.cells[key] ?? (entry.was === undefined ? ""
            : this.getters.getCell({ sheetId: this.sheetId, col: this.columns[key], row: entry.was })?.content || "");
    }

    write(entry, key, content) {
        entry.cells[key] = content;
        this.commands.push(["UPDATE_CELL", { sheetId: this.sheetId, col: this.columns[key], row: entry.row, content }]);
    }

    /** Agrega la fila de ``choice``, como «Insertar dentro» o «Insertar partida». */
    insert(choice) {
        const { sheetId, columns } = this;
        const row = choice.after + 1;
        const above = this.rows.find((entry) => entry.row === choice.after);
        const mother = this.find(choice.parent);
        const first = choice.kind === "inside" && !this.rows.some((entry) => parentOf(entry.item) === choice.parent);
        this.commands.push(["ADD_COLUMNS_ROWS", {
            sheetId, sheetName: SCHEDULE, dimension: "ROW", base: choice.after, quantity: 1, position: "after",
        }]);
        for (const entry of this.rows) {
            entry.row += entry.row > choice.after ? 1 : 0;
        }
        const entry = { row, item: choice.item, title: false, kids: false, sold: false, cells: {} };
        this.rows.push(entry);
        this.rows.sort((a, b) => a.row - b.row);
        // El código es texto: «01.01.01» no debe leerse como fecha.
        this.commands.push(["UPDATE_CELL", { sheetId, col: columns.item, row, content: choice.item, format: "@" }]);
        this.commands.push(["SET_FORMATTING", {
            sheetId, target: [{ left: columns.name, right: columns.name, top: row, bottom: row }],
            format: `"${"   ".repeat(itemLevel(choice.item) - 1)}"@`,
        }]);
        if (first) {
            // Lo escrito en la partida pasa a su primera subpartida.
            this.write(entry, "mode", this.text(mother, "mode"));
            const sold = mother.was === undefined ? "" : this.getters.getEvaluatedCell({
                sheetId, col: columns.sold_qty, row: mother.was,
            }).value;
            this.write(entry, "site_qty", this.text(mother, "site_qty") || String(sold ?? ""));
            for (const key of MOVED) {
                const text = this.text(mother, key);
                if (text && !text.startsWith("=")) {
                    // El tramo es nuevo: sus fechas se escriben aquí hasta enviarlo.
                    this.write(entry, key, key === "date_source" && text === FROM_SCHEDULE ? "Planificador" : text);
                    this.write(mother, key, "");
                }
            }
        } else if (mother && !mother.title && above) {
            for (const key of ["mode", "partner"]) {
                const text = this.text(above, key);
                if (text) {
                    this.write(entry, key, text);
                }
            }
        }
        return entry;
    }

    /** Quita la fila con lo que cuelga de ella. */
    remove(entry) {
        const { elements } = removalOf(this.rows, [entry.row]);
        this.commands.push(["REMOVE_COLUMNS_ROWS", {
            sheetId: this.sheetId, sheetName: SCHEDULE, dimension: "ROW", elements,
        }]);
        this.rows = this.rows.filter((other) => !elements.includes(other.row));
        for (const other of this.rows) {
            other.row -= elements.filter((row) => row < other.row).length;
        }
    }

    commit() {
        const { commands } = this;
        this.commands = [];
        return commands.length
            ? withoutHelp(this.model, () => this.model.dispatch("AL_CONSTRUCTION_BATCH", { commands })) : null;
    }
}

/** Inserta la fila de ``choice`` y deja elegida su descripción. */
export function insertScheduleItem(model, choice) {
    const edit = new ScheduleEdit(model);
    const { row } = edit.insert(choice);
    const result = edit.commit();
    model.selection.selectCell(edit.columns.name, row);
    return result;
}

/** Las filas que se quitan al eliminar ``elements``, con lo que cuelga de ellas. */
export function removalOf(rows, elements) {
    const chosen = rows.filter((entry) => elements.includes(entry.row));
    const all = new Set(elements);
    for (const entry of rows) {
        if (chosen.some((other) => isUnder(entry.item, other.item))) {
            all.add(entry.row);
        }
    }
    return {
        sold: rows.filter((entry) => all.has(entry.row) && entry.sold),
        chosen,
        elements: [...all].sort((a, b) => a - b),
        extra: all.size - new Set(elements).size,
    };
}

const REFUSED = () => new DispatchResult("Readonly");

/**
 * Todo lo que agrega o quita filas, columnas o celdas de CRONOGRAMA pasa por
 * aquí. «Traer la venta…» y la carga escriben en silencio y no se tocan.
 */
export function guardSchedule(model, { notify, confirm }) {
    const dispatch = model.dispatch;
    model.dispatch = (type, payload) => {
        const place = !isMuted(model) && [
            "ADD_COLUMNS_ROWS", "REMOVE_COLUMNS_ROWS", "INSERT_CELL", "DELETE_CELL",
        ].includes(type) && schedulePlace(model.getters);
        if (!place || (payload.sheetId || model.getters.getActiveSheetId()) !== place.sheetId) {
            return dispatch(type, payload);
        }
        if (type === "INSERT_CELL" || type === "DELETE_CELL" || payload.dimension === "COL") {
            notify(_t("CRONOGRAMA conserva sus columnas y celdas: agregue o quite filas completas."));
            return REFUSED();
        }
        const rows = scheduleRows(model.getters, place);
        const last = Math.max(0, ...rows.map((entry) => entry.row));
        if (type === "ADD_COLUMNS_ROWS") {
            if (payload.base > last || !rows.some((entry) => entry.row === payload.base)) {
                // Debajo de lo escrito no hay código que poner.
                return payload.base > last ? dispatch(type, payload) : REFUSED();
            }
            const choice = insertChoices(rows, payload.base).pop();
            if (!choice) {
                notify(_t("Elija una sub-especialidad."));
                return REFUSED();
            }
            return insertScheduleItem(model, choice);
        }
        const removal = removalOf(rows, payload.elements);
        if (removal.sold.length) {
            notify(_t("%s: viene de la venta. No se elimina.", removal.sold[0].item));
            return REFUSED();
        }
        const remove = () => dispatch(type, { ...payload, elements: removal.elements });
        if (removal.extra) {
            confirm(
                _t("%(item)s tiene %(count)s filas debajo, que también se eliminan. ¿Continuar?", {
                    item: removal.chosen[0].item, count: removal.extra,
                }),
                remove
            );
            return REFUSED();
        }
        return remove();
    };
}

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(() => {
            if (this.model && this.data?.construction_budget_role === "plan") {
                const { notification, dialog } = this.env.services;
                guardSchedule(this.model, {
                    notify: (message) => notification.add(message, { type: "warning" }),
                    confirm: (body, accept) =>
                        dialog.add(ConfirmationDialog, {
                            title: _t("Eliminar filas"), body, confirm: accept, cancel: () => {},
                            confirmLabel: _t("Eliminar"), cancelLabel: _t("Cancelar"),
                        }),
                });
            }
        });
    },
});

/** Un título y una partida con subpartidas no llevan la casilla «Confirmada». */
patch(coreViewsPluginRegistry.get("data_validation_ui").prototype, {
    isCellValidCheckbox(position) {
        return (
            super.isCellValidCheckbox(position) &&
            (this.getters.getValidationRuleForCell(position)?.id !== "CRONOGRAMA_confirmed" ||
                typeof this.getters.getEvaluatedCell(position).value === "boolean")
        );
    },
});

// ---------------------------------------------------------------------------
// Menús
// ---------------------------------------------------------------------------
const NAMES = {
    inside: (item) => _t("Insertar dentro %s", item),
    below: (item) => _t("Insertar debajo %s", item),
    partida: (item) => _t("Insertar partida %s", item),
};
const choiceOf = (env, kind) =>
    activeSchedule(env) && currentChoices(env.model).find((choice) => choice.kind === kind);

/** ¿La fila elegida es un título del que cuelgan otros títulos? */
function needsSpecialty(env) {
    const place = activeSchedule(env);
    const row = env.model.getters.getActivePosition().row;
    return Boolean(
        place && !currentChoices(env.model).length &&
        scheduleRows(env.model.getters, place).some((entry) => entry.row === row && entry.title)
    );
}

function insertItems() {
    const items = Object.keys(NAMES).map((kind, index) => [`construction_schedule_${kind}`, {
        name: (env) => NAMES[kind](choiceOf(env, kind)?.item || ""),
        sequence: index + 1,
        isVisible: (env) => Boolean(choiceOf(env, kind)),
        execute: (env) => {
            const choice = choiceOf(env, kind);
            if (choice) {
                insertScheduleItem(env.model, choice);
            }
        },
        icon: "o-spreadsheet-Icon.INSERT_ROW_AFTER",
    }]);
    return [...items, ["construction_schedule_help", {
        name: () => String(_t("Elija una sub-especialidad")),
        sequence: 4,
        isVisible: needsSpecialty,
        isEnabled: () => false,
        execute: () => {},
        separator: true,
    }]];
}
for (const [id, item] of insertItems()) {
    cellMenuRegistry.add(id, item);
}
for (const [id, item] of insertItems()) {
    rowMenuRegistry.add(id, item);
}
for (const [id, item] of insertItems()) {
    topbarMenuRegistry.addChild(id, ["insert"], item);
}

// En «Partidas» va siempre y se activa en la fila donde se puede (CR-235).
topbarMenuRegistry.addChild("construction_schedule_subpartida", ["construction_partidas"], {
    name: _t("Insertar subpartida"),
    sequence: 16,
    isVisible: (env) => env.constructionMetadata?.("construction_budget_role") === "plan" &&
        !env.model.getters.isReadonly() && Boolean(schedulePlace(env.model.getters)),
    isEnabled: (env) => Boolean(choiceOf(env, "inside")),
    execute: (env) => insertScheduleItem(env.model, choiceOf(env, "inside")),
});

/** La opción de la hoja de cálculo no se ofrece en CRONOGRAMA. */
function hideInSchedule(node) {
    const previous = node.isVisible;
    node.isVisible = (env) => !activeSchedule(env) && (previous ? previous(env) : true);
}
const child = (node, id) => node.children.find((entry) => entry.id === id);
for (const id of [
    "add_row_before", "add_row_after", "add_column_before", "add_column_after", "insert_cell",
    "delete_column", "delete_cell",
]) {
    for (const registry of [cellMenuRegistry, rowMenuRegistry, colMenuRegistry]) {
        if (registry.contains(id)) {
            hideInSchedule(registry.get(id));
        }
    }
}
for (const id of ["insert_row", "insert_column", "insert_cell"]) {
    hideInSchedule(child(topbarMenuRegistry.get("insert"), id));
}
const deleteMenu = child(topbarMenuRegistry.get("edit"), "delete");
for (const id of ["edit_delete_column", "edit_delete_cell_shift_up", "edit_delete_cell_shift_left"]) {
    hideInSchedule(child(deleteMenu, id));
}
