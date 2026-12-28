/**
 * Paquete 30 de CREVAL, CR-222: en la obra con un solo cronograma, las fechas de
 * una partida que ya está en Odoo se cambian en Planificación › Cronograma. Al
 * abrir, la hoja pone al día «Inicio fijo» y «Días», vacía «Predecesora» y deja
 * las tres de consulta; las filas que todavía no se enviaron se escriben aquí.
 */
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { DispatchResult } from "@odoo/o-spreadsheet";
import { onMounted } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { EDITS, isMuted, withoutHelp } from "@al_construction_planner_spreadsheet/sheet_rows";
import { FROM_SCHEDULE, schedulePlace, scheduleRows } from "@al_construction_planner_spreadsheet/schedule_rows";

const DATES = ["fixed", "days", "pred"];
const EPOCH = Date.UTC(1899, 11, 30);
const serial = (day) => (Date.parse(`${day}T00:00:00Z`) - EPOCH) / 86400000;

/** Filas con las fechas del Cronograma: ``[{row, item, fixed, days}]``. */
function datedRows(getters, place, dates) {
    return scheduleRows(getters, place)
        .filter((entry) => !entry.title && !entry.kids && dates[entry.item])
        .map((entry) => ({ ...entry, ...dates[entry.item] }));
}

/** Pone al día las fechas. Devuelve cuántas filas cambiaron. */
export function pourDates(model, dates) {
    const { getters } = model;
    const place = schedulePlace(getters);
    if (!place) {
        return 0;
    }
    const { sheetId, marks } = place;
    const value = (key, row) => getters.getEvaluatedCell({ sheetId, col: marks.columns[key], row }).value;
    const commands = [];
    let count = 0;
    for (const { row, fixed, days } of datedRows(getters, place, dates)) {
        if (value("fixed", row) === serial(fixed) && Number(value("days", row)) === Number(days) &&
            !value("pred", row) && value("date_source", row) === FROM_SCHEDULE) {
            continue;
        }
        count++;
        const texts = { fixed, days, pred: "", date_source: FROM_SCHEDULE };
        for (const [key, content] of Object.entries(texts)) {
            commands.push(["UPDATE_CELL", { sheetId, col: marks.columns[key], row, content }]);
        }
    }
    if (count) {
        withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    }
    return count;
}

/** El plazo de OBRA es el de la obra. ``site`` es ``{rótulo: fecha}``. */
export function pourSite(model, site) {
    const { getters } = model;
    const sheetId = getters.getSheetIdByName("OBRA");
    const commands = [];
    for (let row = 0; sheetId && row < getters.getNumberRows(sheetId); row++) {
        const day = site[getters.getCell({ sheetId, col: 0, row })?.content];
        if (day && getters.getEvaluatedCell({ sheetId, col: 1, row }).value !== serial(day)) {
            commands.push(["UPDATE_CELL", { sheetId, col: 1, row, content: day }]);
        }
    }
    if (commands.length) {
        withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    }
    return commands.length;
}

/** Las fechas de un título salen de sus partidas: el marco que traía la venta
 * ya no vale. */
export function freeTitles(model) {
    const { getters } = model;
    const place = schedulePlace(getters);
    const columns = place ? ["frame_start", "frame_end"].map((key) => place.marks.columns[key])
        .filter((col) => col !== undefined) : [];
    const commands = [];
    for (const { row } of columns.length ? scheduleRows(getters, place).filter((entry) => entry.title) : []) {
        for (const col of columns) {
            if (getters.getCell({ sheetId: place.sheetId, col, row })?.content) {
                commands.push(["UPDATE_CELL", { sheetId: place.sheetId, col, row, content: "" }]);
            }
        }
    }
    if (commands.length) {
        withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    }
    return commands.length;
}

/** ¿La orden escribe en una de las tres columnas de una fila del Cronograma? */
function touchesDates(getters, type, payload, dates) {
    const place = schedulePlace(getters);
    if (!place || (payload?.sheetId || getters.getActiveSheetId()) !== place.sheetId ||
        /COLUMNS_ROWS$/.test(type)) {
        return false;
    }
    const { row, col } = payload || {};
    const zones = row === undefined
        ? payload?.target || getters.getSelectedZones() : [{ top: row, bottom: row, left: col, right: col }];
    const columns = DATES.map((key) => place.marks.columns[key]);
    return datedRows(getters, place, dates).some((entry) => zones.some((zone) =>
        zone.top <= entry.row && entry.row <= zone.bottom &&
        columns.some((column) => zone.left <= column && column <= zone.right)));
}

export function lockDates(model, dates, notify) {
    const dispatch = model.dispatch;
    model.dispatch = (type, payload) => {
        if (isMuted(model) || !EDITS.has(type)) {
            return dispatch(type, payload);
        }
        if (touchesDates(model.getters, type, payload, dates)) {
            notify();
            return new DispatchResult("Readonly");
        }
        const result = dispatch(type, payload);
        // Un bloque pegado puede cubrir más que la celda elegida.
        if (/^(PASTE|AUTOFILL|SPLIT)/.test(type) && pourDates(model, dates)) {
            notify();
        }
        return result;
    };
}

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(() => {
            const dates = this.data?.construction_schedule_dates;
            if (!this.model || this.data.construction_plan_setup || !Object.keys(dates || {}).length) {
                return;
            }
            if (!this.model.getters.isReadonly()) {
                pourSite(this.model, this.data.construction_site_dates || {});
                freeTitles(this.model);
                pourDates(this.model, dates);
            }
            lockDates(this.model, dates, () => this.env.services.notification.add(
                _t("Las fechas de esta partida se cambian en Planificación › Cronograma."), { type: "warning" }));
        });
    },
});
