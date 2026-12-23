/** @odoo-module **/
/** Paquete 22 de CREVAL, CR-168: ítems y niveles de un presupuesto de Excel. */
import { expect, test } from "@odoo/hoot";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { collectSheets } from "@al_construction_planner_spreadsheet/send_to_planner";
import { lockSoldSheet } from "@al_construction_planner_spreadsheet/sheet_rows";
import { call, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const LEVELS = {
    "1": 1, "1.01": 2, "1.0101": 3, "1.0102": 3, "2": 1, "2.01": 2, "2.0101": 3, "2.0103": 3, "2.02": 2,
    "2.0201": 3, "2.10": 2, "2.1001": 3, "3": 1, "3.01": 2, "3.0101": 3, "3.0102": 3,
};

test("CR-168: items and levels as in the file", async () => {
    const sheet = await openSheet("Hoja ZZ-TIENDA (test)");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { get, set, getters } = sheet;
    const read = (item, key) => get(item, key, "PRESUPUESTO");
    for (const [item, level] of Object.entries(LEVELS)) {
        expect(read(item, "level")).toBe(level, { message: `Nivel de ${item}` });
        expect(read(item, "state")).toBe(item.length === 6 ? "OK" : "Título", { message: `Estado de ${item}` });
    }
    // Cada partida suma en su título.
    expect(read("2.10", "partial")).toBeCloseTo(216, { digits: 2 });
    expect(read("2.02", "partial")).toBeCloseTo(4957.2, { digits: 2 });
    expect(read("2", "partial")).toBeCloseTo(20981.2, { digits: 2 });
    // Escribir 2.10 conserva el cero; subpartidas y sus tramos.
    const cases = { "2.10": 2, "2.0101.01": 4, "2.0101.01.01": 5, "01.01.01": 3, "01.010203": 4, "7": 1 };
    set("3.0102", { item: "2.20" }, "PRESUPUESTO");
    let current = "2.20";
    expect(getters.getEvaluatedCell(sheet.at("PRESUPUESTO", current, "item")).type).toBe("text");
    set("2.10", { item: "2.90" }, "PRESUPUESTO");
    for (const [item, level] of Object.entries(cases)) {
        if (LEVELS[item] && item !== "2.10") {
            continue;
        }
        set(current, { item }, "PRESUPUESTO");
        expect(read(item, "level")).toBe(level, { message: `Nivel de ${item}` });
        current = item;
    }
});

test("CR-170: the footer goes into the sale", async () => {
    const sheet = await openSheet("Hoja ZZ-TIENDA (test)");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { getters, model, id, joined } = sheet;
    const obra = getters.getSheetIdByName("OBRA");
    const rowOf = (label) => {
        for (let row = 0; row < 40; row++) {
            if (getters.getCell({ sheetId: obra, col: 0, row })?.content === label) {
                return row;
            }
        }
    };
    for (const [label, content] of [["Gastos generales %", "8"], ["Utilidad %", "7"]]) {
        model.dispatch("UPDATE_CELL", { sheetId: obra, col: 1, row: rowOf(label), content });
    }
    const action = await call("documents.document", "action_construction_send_to_planner",
        [[id], collectSheets(model, joined.construction_send_sheets), "budget"]);
    expect(action.res_model).toBe("construction.budget.book.wizard");
});

test("CR-170: the footer is read-only in the planning sheet", async () => {
    const sheet = await openSheet("Plan ZZ-TIENDA (test)");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { getters, model } = sheet;
    const said = [];
    lockSoldSheet(model, (message) => said.push(String(message)));
    const sheetId = getters.getSheetIdByName("OBRA");
    const row = [...Array(40).keys()].find((at) => getters.getCell({ sheetId, col: 0, row: at })?.content === "Utilidad %");
    model.dispatch("UPDATE_CELL", { sheetId, col: 1, row, content: "9" });
    expect(getters.getCell({ sheetId, col: 1, row })?.content || "").not.toBe("9");
    expect(said).toEqual(["Los porcentajes del pie se definen en la hoja de presupuesto de la venta."]);
    expect(getters.getCell({ sheetId, col: 2, row }).content).toBe("Se definen en la hoja de presupuesto de la venta.");
    const other = [...Array(40).keys()].find((at) => getters.getCell({ sheetId, col: 0, row: at })?.content === "Fin de la obra");
    model.dispatch("UPDATE_CELL", { sheetId, col: 1, row: other, content: "2027-03-31" });
    expect(said.length).toBe(1);
});
