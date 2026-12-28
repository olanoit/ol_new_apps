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
import {
    activateSheet, collectSheets, dispatchBatch, KEYS_SHEET,
} from "@al_construction_planner_spreadsheet/send_to_planner";
import { PROJECT, withoutHelp } from "@al_construction_planner_spreadsheet/sheet_rows";

const MARK = "load:stamp";

/** Instante de la carga que muestra la pestaña, y dónde está cada fila de _CLAVES. */
function readMark(model, name) {
    const sheetId = model.getters.getSheetIdByName(KEYS_SHEET);
    const text = (col, row) => model.getters.getCell({ sheetId, col, row })?.content || "";
    const own = [];
    let stamp = 0;
    let last = 0;
    for (let row = 0; sheetId && row < model.getters.getNumberRows(sheetId); row++) {
        if (text(0, row)) {
            last = row + 1;
        }
        if (text(0, row) === name) {
            own.push(row);
            stamp = text(1, row) === MARK ? Number(text(2, row)) || 0 : stamp;
        }
    }
    return { sheetId, own, last, stamp };
}

/** Las filas de _CLAVES de la pestaña: en las que tenía y, si faltan, al final. */
function markCommands(model, name, marks) {
    const { sheetId, own, last } = readMark(model, name);
    if (!sheetId) {
        return [];
    }
    const places = marks.map((_mark, index) => own[index] ?? last + index - own.length);
    const commands = [];
    const size = model.getters.getNumberRows(sheetId);
    const bottom = Math.max(0, ...places) + 1;
    if (bottom > size) {
        commands.push(["ADD_COLUMNS_ROWS", {
            sheetId, sheetName: KEYS_SHEET, dimension: "ROW", base: size - 1, quantity: bottom - size, position: "after",
        }]);
    }
    for (const [index, row] of [...places, ...own.slice(marks.length)].entries()) {
        for (let col = 0; col < 4; col++) {
            commands.push(["UPDATE_CELL", { sheetId, col, row, content: String(marks[index]?.[col] ?? "") }]);
        }
    }
    return commands;
}

/** Pone o reescribe la pestaña ``sheet`` (datos de hoja de cálculo) en su sitio. */
export function writeProjectSheet(model, { sheet, marks, styles, obra, calendar }) {
    const getters = model.getters;
    let sheetId = getters.getSheetIdByName(sheet.name);
    if (!sheetId) {
        sheetId = getters.getSheetIds().includes(sheet.id) ? model.uuidGenerator.uuidv4() : sheet.id;
        const ids = getters.getSheetIds();
        // Nace con otro nombre: al renombrarla, las fórmulas de INICIO que ya
        // la nombran la encuentran.
        const created = model.dispatch("CREATE_SHEET", {
            sheetId, name: `${sheet.name} (1)`, position: ids.indexOf(getters.getSheetIdByName("OBRA")) + 1 || ids.length,
            cols: sheet.colNumber, rows: sheet.rowNumber,
        });
        if (!created.isSuccessful) {
            return false;
        }
        model.dispatch("RENAME_SHEET", {
            sheetId, oldName: `${sheet.name} (1)`, newName: sheet.name,
        });
    }
    const commands = [
        ["FREEZE_ROWS", { sheetId, quantity: sheet.panes.ySplit }],
        ["FREEZE_COLUMNS", { sheetId, quantity: sheet.panes.xSplit }],
    ];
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
    const hidden = (headers) => Object.keys(headers).filter((key) => headers[key].isHidden).map(Number);
    const shownRows = getters.getHiddenRowsGroups(sheetId).flat();
    if (shownRows.length) {
        commands.push(["UNHIDE_COLUMNS_ROWS", { sheetId, dimension: "ROW", elements: shownRows }]);
    }
    commands.push(["HIDE_COLUMNS_ROWS", { sheetId, dimension: "COL", elements: hidden(sheet.cols) }]);
    commands.push(["HIDE_COLUMNS_ROWS", { sheetId, dimension: "ROW", elements: hidden(sheet.rows) }]);
    const ranges = (list) => list.map((xc) => getters.getRangeDataFromZone(sheetId, helpers.toZone(xc)));
    for (const { ranges: zones, isBlocking, ...rule } of sheet.dataValidationRules) {
        commands.push(["ADD_DATA_VALIDATION_RULE", { sheetId, rule: { ...rule, isBlocking }, ranges: ranges(zones) }]);
    }
    for (const { ranges: zones, ...cf } of sheet.conditionalFormats) {
        commands.push(["ADD_CONDITIONAL_FORMAT", { sheetId, cf, ranges: ranges(zones) }]);
    }
    commands.push(...markCommands(model, sheet.name, marks));
    commands.push(...obraDates(model, obra), ...obraCalendar(model, calendar));
    withoutHelp(model, () => dispatchBatch(model, commands));
    return true;
}

/** El calendario con que se comparó el cronograma: OBRA dice el mismo. */
function obraCalendar(model, calendar = {}) {
    const sheetId = model.getters.getSheetIdByName("OBRA");
    const rows = collectSheets(model, ["OBRA"]).OBRA || [];
    return rows.flatMap((line, row) =>
        line[0] in calendar && String(line[1] ?? "") !== calendar[line[0]]
            ? [["UPDATE_CELL", { sheetId, col: 1, row, content: calendar[line[0]] }]] : []);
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
        const current = () =>
            readMark(this.model, PROJECT).stamp === stamp && this.model.getters.getSheetIdByName(PROJECT);
        const open = async () => {
            const sheetId = this.model.getters.getSheetIdByName(PROJECT);
            if (this.params?.construction_sheet === PROJECT && sheetId) {
                // La cuadrícula aún no tiene su tamaño.
                await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                activateSheet(this.model, sheetId);
            }
        };
        if (current()) {
            return open();
        }
        const sheets = collectSheets(this.model, [PROJECT, "PRESUPUESTO", "LISTAS", KEYS_SHEET]);
        const data = await this.orm.call("documents.document", "construction_schedule_take", [
            [this.resId], stamp, { ...sheets, LISTAS: (sheets.LISTAS || []).slice(0, 1) },
        ]);
        if (!data || current()) {
            return open();
        }
        await this.orm.call("documents.document", "construction_version_before", [
            [this.resId], _t("Antes de actualizar el cronograma de Project"),
        ]);
        if (writeProjectSheet(this.model, data)) {
            this.env.services.notification.add(
                _t("Pestaña «CRONOGRAMA DE PROJECT» actualizada (versión anterior guardada)."),
                { type: "success" }
            );
        }
        return open();
    },
});
