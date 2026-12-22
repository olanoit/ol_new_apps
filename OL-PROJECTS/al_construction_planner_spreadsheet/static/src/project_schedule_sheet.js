/**
 * Paquete 20 de CREVAL, CR-163: la pestaña «CRONOGRAMA DE PROJECT» de la hoja de
 * presupuesto. La cotización guarda el cronograma cargado; al abrir la hoja, si
 * su pestaña no es la de la última carga, se guarda una versión y se escribe
 * aquí, con lo que otras personas tengan sin guardar en el archivo.
 */
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { onMounted } from "@odoo/owl";
import { helpers } from "@odoo/o-spreadsheet";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { collectSheets, dispatchBatch, KEYS_SHEET } from "@al_construction_planner_spreadsheet/send_to_planner";

const MARK = "load:stamp";

/** Fila (desde 0) de la marca en _CLAVES y su valor. */
function readMark(model, name) {
    const rows = collectSheets(model, [KEYS_SHEET])[KEYS_SHEET] || [];
    const row = rows.findIndex((line) => line[0] === name && line[1] === MARK);
    let last = rows.length;
    while (last && !rows[last - 1].some((value) => value !== "" && value !== false && value !== null)) {
        last--;
    }
    return { row: row < 0 ? last : row, stamp: row < 0 ? 0 : Number(rows[row][2]) || 0 };
}

/** Pone o reescribe la pestaña ``sheet`` (datos de hoja de cálculo) en su sitio. */
export function writeProjectSheet(model, { sheet, styles, obra }, stamp) {
    const getters = model.getters;
    const mark = readMark(model, sheet.name);
    let sheetId = getters.getSheetIdByName(sheet.name);
    if (!sheetId) {
        sheetId = getters.getSheetIds().includes(sheet.id) ? model.uuidGenerator.uuidv4() : sheet.id;
        const next = getters.getSheetIdByName("ERRORES");
        const ids = getters.getSheetIds();
        // Nace con otro nombre: al renombrarla, las fórmulas de INICIO que ya
        // la nombran la encuentran.
        const created = model.dispatch("CREATE_SHEET", {
            sheetId, name: `${sheet.name} (1)`, position: next ? ids.indexOf(next) : ids.length,
            cols: sheet.colNumber, rows: sheet.rowNumber,
        });
        if (!created.isSuccessful) {
            return false;
        }
        model.dispatch("RENAME_SHEET", {
            sheetId, oldName: `${sheet.name} (1)`, newName: sheet.name,
        });
        model.dispatch("FREEZE_ROWS", { sheetId, quantity: sheet.panes.ySplit });
    }
    const commands = [];
    const size = getters.getNumberRows(sheetId);
    if (size < sheet.rowNumber) {
        model.dispatch("ADD_COLUMNS_ROWS", {
            sheetId, sheetName: sheet.name, dimension: "ROW", base: size - 1,
            quantity: sheet.rowNumber - size, position: "after",
        });
    }
    // Lo de la carga anterior: contenido y formato.
    for (const cellId of Object.keys(getters.getCells(sheetId))) {
        const { col, row } = getters.getCellPosition(cellId);
        if (!sheet.cells[helpers.toXC(col, row)]) {
            commands.push(["UPDATE_CELL", { sheetId, col, row, content: "" }]);
        }
    }
    commands.push(["CLEAR_FORMATTING", { sheetId, target: [getters.getSheetZone(sheetId)] }]);
    for (const [xc, format] of Object.entries(sheet.formats)) {
        commands.push(["SET_FORMATTING", { sheetId, target: [helpers.toZone(xc)], format }]);
    }
    for (const [xc, style] of Object.entries(sheet.styles)) {
        commands.push(["SET_FORMATTING", { sheetId, target: [helpers.toZone(xc)], style: styles[style] }]);
    }
    for (const [xc, content] of Object.entries(sheet.cells)) {
        commands.push(["UPDATE_CELL", { sheetId, ...helpers.toCartesian(xc), content }]);
    }
    for (const [col, { size: width }] of Object.entries(sheet.cols)) {
        commands.push(["RESIZE_COLUMNS_ROWS", {
            sheetId, dimension: "COL", elements: [Number(col)], size: width,
        }]);
    }
    const keysId = getters.getSheetIdByName(KEYS_SHEET);
    if (keysId) {
        [sheet.name, MARK, String(stamp)].forEach((content, col) =>
            commands.push(["UPDATE_CELL", { sheetId: keysId, col, row: mark.row, content }])
        );
    }
    commands.push(...obraDates(model, obra));
    dispatchBatch(model, commands);
    return true;
}

/** «Inicio de la obra» y «Fin de la obra» de OBRA, solo si están vacías. */
function obraDates(model, obra) {
    const sheetId = model.getters.getSheetIdByName("OBRA");
    if (!sheetId) {
        return [];
    }
    const rows = collectSheets(model, ["OBRA"]).OBRA || [];
    const empty = [];
    const days = {};
    rows.forEach((line, row) => {
        const label = line[0];
        if (!(label in obra)) {
            return;
        }
        const text = model.getters.getEvaluatedCell({ sheetId, col: 1, row });
        if (text.type === "empty" || text.value === "" || text.value === null) {
            empty.push(["UPDATE_CELL", { sheetId, col: 1, row, content: obra[label] }]);
        } else {
            days[label] = text.value;
        }
    });
    // Con una sola vacía, el fin no puede quedar antes del inicio.
    const [start, end] = ["Inicio de la obra", "Fin de la obra"];
    if (empty.length === 1) {
        const toNumber = (text) => Math.round(Date.parse(text) / 86400000) + 25569;
        const first = days[start] ?? toNumber(obra[start]);
        const last = days[end] ?? toNumber(obra[end]);
        if (typeof first === "number" && typeof last === "number" && last < first) {
            return [];
        }
    }
    return empty;
}

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(() => {
            if (this.data?.construction_schedule_stamp && this.model && !this.model.getters.isReadonly()) {
                this.constructionProjectSchedule(this.data.construction_schedule_stamp);
            }
        });
    },

    async constructionProjectSchedule(stamp) {
        const name = "CRONOGRAMA DE PROJECT";
        const current = () =>
            readMark(this.model, name).stamp === stamp && this.model.getters.getSheetIdByName(name);
        if (current()) {
            return;
        }
        const data = await this.orm.call("documents.document", "construction_schedule_take", [
            [this.resId], stamp,
        ]);
        if (!data || current()) {
            return;
        }
        await this.orm.call("documents.document", "construction_version_before", [
            [this.resId], _t("Antes de actualizar el cronograma de Project"),
        ]);
        if (writeProjectSheet(this.model, data, stamp)) {
            this.env.services.notification.add(
                _t("Pestaña «CRONOGRAMA DE PROJECT» actualizada (versión anterior guardada)."),
                { type: "success" }
            );
        }
    },
});
