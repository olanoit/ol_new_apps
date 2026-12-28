/**
 * Paquete 30 de CREVAL, CR-225: lo nuevo que vino de Project entra a CRONOGRAMA
 * al abrir la hoja, con su código, su metrado y sus fechas, para completar
 * recursos y costos. Si la carga se deshizo, sus filas salen.
 */
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { onMounted } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { parentOf, withoutHelp } from "@al_construction_planner_spreadsheet/sheet_rows";
import {
    FROM_SCHEDULE, insertScheduleItem, isUnder, removalOf, schedulePlace, scheduleRows, SCHEDULE,
} from "@al_construction_planner_spreadsheet/schedule_rows";

/** Agrega y quita las filas. Devuelve {added, dropped, taken: [códigos usados], lost}. */
export function writeProjectRows(model, { add, drop }) {
    const { getters } = model;
    const result = { added: 0, dropped: 0, taken: [], lost: [] };
    const read = () => {
        const place = schedulePlace(getters);
        return { ...place, rows: place ? scheduleRows(getters, place) : [] };
    };
    const text = ({ sheetId, marks }, key, row) =>
        getters.getCell({ sheetId, col: marks.columns[key], row })?.content || "";
    const batch = (commands) => withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    if (!schedulePlace(getters)) {
        return { ...result, lost: add.map((row) => row.item) };
    }
    for (const item of drop) {
        const place = read();
        const own = place.rows.find((entry) => entry.item === item && !entry.sold);
        if (!own) {
            continue;
        }
        const parent = place.rows.find((entry) => entry.item === parentOf(item));
        const alone = place.rows.filter((entry) => parentOf(entry.item) === parentOf(item)).length === 1;
        if (parent && !parent.title && alone) {
            // La partida vuelve a llevar lo que había pasado a su primera subpartida.
            batch(["mode", "partner"].map((key) => ["UPDATE_CELL", {
                sheetId: place.sheetId, col: place.marks.columns[key], row: parent.row, content: text(place, key, own.row),
            }]));
        }
        withoutHelp(model, () => model.dispatch("REMOVE_COLUMNS_ROWS", {
            sheetId: place.sheetId, sheetName: SCHEDULE, dimension: "ROW", elements: removalOf(place.rows, [own.row]).elements,
        }));
        result.dropped++;
    }
    for (const row of add) {
        const place = read();
        const known = place.rows.find((entry) => entry.item === row.item);
        if (known) {
            if (text(place, "name", known.row) !== row.name) {
                result.taken.push(row.item);
            }
            continue;
        }
        const parent = place.rows.find((entry) => entry.item === row.parent);
        if (!parent) {
            result.lost.push(row.item);
            continue;
        }
        const after = Math.max(parent.row, ...place.rows.filter((entry) => isUnder(entry.item, row.parent)).map((entry) => entry.row));
        insertScheduleItem(model, { kind: parent.title ? "partida" : "inside", item: row.item, parent: row.parent, after });
        const target = after + 1;
        const values = {
            name: row.name, site_qty: row.qty || "", fixed: row.start, days: row.days, pred: "",
            date_source: FROM_SCHEDULE, confirmed: "TRUE", ...(parent.title ? { uom: row.uom } : {}),
        };
        batch(Object.entries(values)
            .filter(([key]) => place.marks.columns[key] !== undefined)
            .map(([key, content]) => ["UPDATE_CELL", {
                sheetId: place.sheetId, col: place.marks.columns[key], row: target, content: String(content),
            }]));
        result.added++;
    }
    return result;
}

export function told({ added, dropped, taken, lost }) {
    return [
        added && (added === 1 ? _t("Entró 1 fila de Project a CRONOGRAMA: complete sus recursos y costos.")
            : _t("Entraron %s filas de Project a CRONOGRAMA: complete sus recursos y costos.", added)),
        dropped && (dropped === 1 ? _t("Salió 1 fila de una carga que se deshizo.")
            : _t("Salieron %s filas de una carga que se deshizo.", dropped)),
        taken.length && _t("El código %s ya está en la hoja con otro nombre: revise esa fila.", taken.join(", ")),
        lost.length && _t("No se encontró dónde poner %s: agréguela en su título.", lost.join(", ")),
    ].filter(Boolean).join(" ");
}

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        const take = async () => {
            if (!this.model || !this.data?.construction_project_rows || this.data.construction_plan_setup ||
                this.model.getters.isReadonly()) {
                return;
            }
            const call = (method, ...args) => this.orm.call("documents.document", method, [[this.resId], ...args]);
            await call("construction_version_before", _t("Antes de recibir las filas de Project"));
            const result = writeProjectRows(this.model, await call("construction_project_rows_take"));
            const message = told(result);
            if (message) {
                this.env.services.notification.add(message, {
                    type: result.taken.length || result.lost.length ? "warning" : "success", sticky: true,
                });
            }
        };
        onMounted(() => {
            this.projectRows = take();
            return this.projectRows;
        });
    },
});
