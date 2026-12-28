/**
 * Paquete 30 de CREVAL, CR-225: lo nuevo que vino de Project entra a CRONOGRAMA
 * al abrir la hoja, con su código, su metrado y sus fechas, para completar
 * recursos y costos. Si la carga se deshizo, sus filas salen.
 */
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { onMounted } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { parentOf } from "@al_construction_planner_spreadsheet/sheet_rows";
import {
    FROM_SCHEDULE, isUnder, ScheduleEdit, schedulePlace,
} from "@al_construction_planner_spreadsheet/schedule_rows";

/** Agrega y quita las filas. Devuelve {added, dropped, taken: [códigos usados], lost}. */
export function writeProjectRows(model, { add, drop }) {
    const result = { added: 0, dropped: 0, taken: [], lost: [] };
    if (!schedulePlace(model.getters)) {
        return { ...result, lost: add.map((row) => row.item) };
    }
    const edit = new ScheduleEdit(model);
    for (const item of drop) {
        const own = edit.find(item);
        if (!own || own.sold) {
            continue;
        }
        const parent = edit.find(parentOf(item));
        const alone = edit.rows.filter((entry) => parentOf(entry.item) === parentOf(item)).length === 1;
        if (parent && !parent.title && alone) {
            // La partida vuelve a llevar lo que había pasado a su primera subpartida.
            for (const key of ["mode", "partner"]) {
                edit.write(parent, key, edit.text(own, key));
            }
        }
        edit.remove(own);
        result.dropped++;
    }
    for (const row of add) {
        const known = edit.find(row.item);
        if (known) {
            if (edit.text(known, "name") !== row.name) {
                result.taken.push(row.item);
            }
            continue;
        }
        const parent = edit.find(row.parent);
        if (!parent) {
            result.lost.push(row.item);
            continue;
        }
        const after = Math.max(parent.row, ...edit.rows.filter((entry) => isUnder(entry.item, row.parent)).map((entry) => entry.row));
        const entry = edit.insert({ kind: parent.title ? "partida" : "inside", item: row.item, parent: row.parent, after });
        const values = {
            name: row.name, site_qty: row.qty || "", fixed: row.start, days: row.days, pred: "",
            date_source: FROM_SCHEDULE, confirmed: "TRUE", ...(parent.title ? { uom: row.uom } : {}),
        };
        for (const [key, content] of Object.entries(values)) {
            if (edit.columns[key] !== undefined) {
                edit.write(entry, key, String(content));
            }
        }
        result.added++;
    }
    edit.commit();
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
