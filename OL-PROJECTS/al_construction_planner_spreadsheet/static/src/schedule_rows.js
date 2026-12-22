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
import { isMuted, itemLevel, sheetMarks, withoutHelp } from "@al_construction_planner_spreadsheet/sheet_rows";

const { cellMenuRegistry, colMenuRegistry, coreViewsPluginRegistry, rowMenuRegistry, topbarMenuRegistry } =
    registries;

export const SCHEDULE = "CRONOGRAMA";
/** Una subpartida cuelga hasta el nivel 6. */
export const LAST_LEVEL = 6;
/** Lo que la primera subpartida recibe de su partida, que deja de llevarlo. */
const MOVED = ["partner", "fixed", "days", "pred", "confirmed", "date_source"];

// ---------------------------------------------------------------------------
// Códigos
// ---------------------------------------------------------------------------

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

/** Inserta la fila de ``choice`` y deja elegida su descripción. */
export function insertScheduleItem(model, choice) {
    const getters = model.getters;
    const place = schedulePlace(getters);
    const { sheetId, marks } = place;
    const { columns } = marks;
    const rows = scheduleRows(getters, place);
    const content = (key, row) => getters.getCell({ sheetId, col: columns[key], row })?.content || "";
    const target = choice.after + 1;
    const commands = [["ADD_COLUMNS_ROWS", {
        sheetId, sheetName: SCHEDULE, dimension: "ROW", base: choice.after, quantity: 1, position: "after",
    }]];
    const write = (key, row, text) =>
        commands.push(["UPDATE_CELL", { sheetId, col: columns[key], row, content: text }]);
    // El código es texto: «01.01.01» no debe leerse como fecha.
    commands.push(["UPDATE_CELL", {
        sheetId, col: columns.item, row: target, content: choice.item, format: "@",
    }]);
    commands.push(["SET_FORMATTING", {
        sheetId, target: [{ left: columns.name, right: columns.name, top: target, bottom: target }],
        format: `"${"   ".repeat(itemLevel(choice.item) - 1)}"@`,
    }]);
    const mother = rows.find((entry) => entry.item === choice.parent);
    const first = choice.kind === "inside" && !rows.some((entry) => parentOf(entry.item) === choice.parent);
    if (first) {
        // Lo escrito en la partida pasa a su primera subpartida.
        write("mode", target, content("mode", mother.row));
        const sold = getters.getEvaluatedCell({ sheetId, col: columns.sold_qty, row: mother.row }).value;
        write("site_qty", target, content("site_qty", mother.row) || String(sold ?? ""));
        for (const key of MOVED) {
            const text = content(key, mother.row);
            if (text && !text.startsWith("=")) {
                write(key, target, text);
                write(key, mother.row, "");
            }
        }
    } else if (mother && !mother.title) {
        for (const key of ["mode", "partner"]) {
            const text = content(key, choice.after);
            if (text) {
                write(key, target, text);
            }
        }
    }
    const result = withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    model.selection.selectCell(columns.name, target);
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
