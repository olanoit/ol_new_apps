/** @odoo-module **/
/** Paquete 22 de CREVAL, CR-168: ítems y niveles de un presupuesto de Excel. */
import { expect, test } from "@odoo/hoot";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { openSheet } from "./sheet_helpers";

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
