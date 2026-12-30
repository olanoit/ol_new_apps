/**
 * Paquete 24 de CREVAL, CR-189: «Confirmar fechas de la selección» y «Confirmar
 * todas las fechas». Las fechas de presupuestos llegan sin confirmar; confirmar
 * varias es una sola acción para «Deshacer».
 *
 * También: la hoja que se abre desde las tarjetas de la obra (CR-184 y CR-185)
 * queda en la celda que falta y marca lo que allí se confirmó.
 */
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { registries } from "@odoo/o-spreadsheet";
import { onMounted } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { ARMAR, sheetMarks, withoutHelp } from "@al_construction_planner_spreadsheet/sheet_rows";
import { activeSchedule, SCHEDULE, schedulePlace, scheduleRows } from "@al_construction_planner_spreadsheet/schedule_rows";

const { topbarMenuRegistry } = registries;

/** Filas con inicio y fin propios que nadie confirmó. */
export function unconfirmedRows(getters, place, only = () => true) {
    const value = (key, row) => getters.getEvaluatedCell({
        sheetId: place.sheetId, col: place.marks.columns[key], row,
    }).value;
    return scheduleRows(getters, place).filter((entry) =>
        !entry.title && !entry.kids && only(entry) && value("confirmed", entry.row) !== true &&
        value("start", entry.row) && value("end", entry.row)
    );
}

/** Marca «Confirmada» en esas filas, de una vez. Devuelve cuántas. */
export function confirmDates(model, only) {
    const place = schedulePlace(model.getters);
    const rows = place ? unconfirmedRows(model.getters, place, only) : [];
    if (rows.length) {
        const commands = rows.map((entry) => ["UPDATE_CELL", {
            sheetId: place.sheetId, col: place.marks.columns.confirmed, row: entry.row, content: "TRUE",
        }]);
        withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    }
    return rows.length;
}

export function confirmSelection(model) {
    const zones = model.getters.getSelectedZones();
    return confirmDates(model, ({ row }) => zones.some((zone) => zone.top <= row && row <= zone.bottom));
}

function told(env, count) {
    env.constructionNotify(
        count ? _t("%s fechas confirmadas.", count) : _t("No hay fechas por confirmar."),
        count ? "success" : "info"
    );
}

const isPlan = (env) =>
    env.constructionMetadata?.("construction_budget_role") === "plan" && Boolean(schedulePlace(env.model.getters));

topbarMenuRegistry.addChild("construction_confirm_selection", ["construction_planner"], {
    name: _t("Confirmar fechas de la selección"),
    sequence: 22,
    isVisible: isPlan,
    isEnabled: (env) => Boolean(activeSchedule(env)),
    execute: (env) => told(env, confirmSelection(env.model)),
});
topbarMenuRegistry.addChild("construction_confirm_all", ["construction_planner"], {
    name: _t("Confirmar todas las fechas"),
    sequence: 23,
    isVisible: isPlan,
    execute: (env) => told(env, confirmDates(env.model)),
    separator: true,
});

/** Elige la celda de ``cell`` = {item, key, apu}. */
export function goToCell(model, { item, key, apu }) {
    const { getters } = model;
    const marks = sheetMarks(getters);
    const rowOf = (name, column) => {
        const sheetId = getters.getSheetIdByName(name);
        const col = marks[name]?.columns[column];
        for (let row = marks[name]?.header + 1; sheetId && col !== undefined && row < getters.getNumberRows(sheetId); row++) {
            if (String(getters.getEvaluatedCell({ sheetId, col, row }).value ?? "") === item) {
                return row;
            }
        }
        return -1;
    };
    let name = apu ? ARMAR : SCHEDULE;
    let row = item ? rowOf(name, "item") : -1;
    if (apu && row < 0) {
        // Un APU de la biblioteca no tiene bloque: su fila de CRONOGRAMA.
        name = SCHEDULE;
        row = item ? rowOf(name, "item") : -1;
    }
    if (row < 0) {
        return false;
    }
    const sheetId = getters.getSheetIdByName(name);
    if (getters.getActiveSheetId() !== sheetId) {
        model.dispatch("ACTIVATE_SHEET", { sheetIdFrom: getters.getActiveSheetId(), sheetIdTo: sheetId });
    }
    const { columns } = marks[name];
    model.selection.selectCell(columns[name === ARMAR ? ("title" in columns ? "title" : "pick") : key] ?? columns.name, row);
    return true;
}

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(async () => {
            if (!this.model || this.data?.construction_plan_setup) {
                return;
            }
            const items = this.data?.construction_confirm_items || [];
            if (items.length && !this.model.getters.isReadonly()) {
                confirmDates(this.model, ({ item }) => items.includes(item));
                await this.orm.call("documents.document", "construction_confirmed_in_sheet", [[this.resId]]);
            }
            const cell = this.params?.construction_cell;
            if (!cell) {
                return;
            }
            // La cuadrícula aún no tiene su tamaño: elegida antes, la celda
            // quedaría tapada por las filas y columnas fijas.
            await new Promise((resolve) =>
                requestAnimationFrame(() => requestAnimationFrame(resolve))
            );
            // La celda puede ser de una fila que entra al abrir (CR-225).
            await this.projectRows;
            if (goToCell(this.model, cell)) {
                const { col, row } = this.model.getters.getActivePosition();
                this.model.dispatch("SCROLL_TO_CELL", { col, row });
            } else {
                // Una hoja anterior no tiene con qué ubicar la celda: se dice.
                this.env.services.notification.add(
                    (this.data?.construction_sheet_layout || 0) < 7
                        ? _t("Esta hoja usa una plantilla anterior. Para ir a la celda, use «Planificación de obra › Actualizar a la plantilla vigente…».")
                        : _t("La partida %s no está en la hoja. Use «Traer la venta…».", cell.item || ""),
                    { type: "warning", sticky: true });
            }
        });
    },
});
