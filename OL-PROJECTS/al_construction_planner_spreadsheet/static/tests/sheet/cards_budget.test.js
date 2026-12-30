/** @odoo-module **/
/** Paquete 32 de CREVAL, CR-233: la ficha de APU en la hoja de presupuesto. */
import { expect, test } from "@odoo/hoot";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { collectSheets } from "@al_construction_planner_spreadsheet/send_to_planner";
import { call, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("card with two rates and a simulator", async () => {
    const sheet = await openSheet("Fichas ZZ presupuesto");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { id, model, getters, joined, undo } = sheet;
    const armar = getters.getSheetIdByName("ARMAR APU");
    const budget = getters.getSheetIdByName("PRESUPUESTO");
    const at = (name, key, row) => ({
        sheetId: getters.getSheetIdByName(name), col: sheet.columns(name)[key], row,
    });
    const put = (key, row, content, name = "ARMAR APU") =>
        model.dispatch("UPDATE_CELL", { ...at(name, key, row), content });
    const value = (key, row, name = "ARMAR APU") => getters.getEvaluatedCell(at(name, key, row)).value;
    const money = (key, row) => Math.round(Number(value(key, row)) * 100) / 100;
    const first = sheet.marks("PRESUPUESTO").header + 1;
    [["01", "Estructuras"], ["01.01", "Losas"], ["01.01.01", "Losa de patio"]].forEach(([item, name], index) => {
        put("item", first + index, item, "PRESUPUESTO");
        put("name", first + index, name, "PRESUPUESTO");
    });
    const partida = first + 2;
    for (const [key, content] of [["uom", "Units"], ["qty_real", "10"], ["mode", "Personal propio"]]) {
        put(key, partida, content, "PRESUPUESTO");
    }
    // La ficha se llena con el APU base y sus dos rendimientos.
    const { row, lines } = sheet.freeCard("mat");
    put("pick", row, "01.01.01 · Losa de patio");
    put("pick", row + 1, "Losa ZZ (test) · ZZ-LOSA");
    same([value("qty", row + 1), value("qty", row + 2)].map(Number), [8, 100], "Los dos rendimientos");
    same(money("partial", row), 32, "20 de mano de obra, 10 de material y 2 de equipos");
    same(Number(value("unit_cost", partida, "PRESUPUESTO")), 32, "Costo de la partida");
    same(value("note", row), "Sin diferencia", "Sin simular");
    // Un recurso más, de la lista; y quitar uno del APU base, que vuelve al deshacer.
    put("pick", lines[1], "Alambre ZZ (test) · ZZ-ALA");
    put("qty", lines[1], "0.05");
    same([money("partial", row), value("note", lines[1])], [32.25, "Agregado en esta obra"], "Agregado");
    put("pick", lines[0], "");
    same(money("partial", row), 22.25, "Sin el cemento");
    undo();
    same(money("partial", row), 32.25, "De vuelta");
    // Sin rendimiento propio de equipos, el de mano de obra sigue siendo un número.
    put("pick", row + 1, "");
    put("qty", row + 1, "12.5");
    same(value("qty", row + 2), 12.5, "El de mano de obra, como número");
    undo();
    undo();
    same(money("partial", row), 32.25, "Con su APU base");
    // Simular no cambia el costo; usarlo, sí. La mezcladora conserva su rendimiento.
    put("sim_partial", row + 1, "10");
    same([money("partial", row), money("sim_partial", row)], [32.25, 28.25], "Simulado");
    same(String(value("note", row)).startsWith("Baja 4.00"), true, value("note", row));
    same(Number(value("unit_cost", partida, "PRESUPUESTO")), 32.25, "El costo sigue");
    put("sim_partial", row + 3, "Sí");
    same(Number(value("unit_cost", partida, "PRESUPUESTO")), 28.25, "En uso");
    // Una fila insertada en Materiales nace con sus fórmulas y su lista.
    model.dispatch("ADD_COLUMNS_ROWS", {
        sheetId: armar, sheetName: "ARMAR APU", dimension: "ROW", base: lines[1], quantity: 1, position: "after",
    });
    put("pick", lines[1] + 1, "Cemento ZZ (test) · ZZ-CEM");
    put("qty", lines[1] + 1, "1");
    same(money("partial", row), 48.25, "La fila insertada suma");
    same(getters.getValidationRuleForCell(at("ARMAR APU", "pick", lines[1] + 1)) !== undefined, true, "Con lista");
    undo();
    undo();
    undo();
    same(money("partial", row), 28.25, "Tres Deshacer");
    // Usar la última ficha libre agrega otra.
    const before = getters.getNumberRows(armar);
    let free = 0;
    for (let next = sheet.freeCard("mat").row; free < 6; next = sheet.freeCard("mat").row, free++) {
        put("pick", next, `Ficha suelta ${free}`);
    }
    same(getters.getNumberRows(armar) > before, true, "Siempre queda una libre");
    for (; free > 0; free--) {
        undo();
    }
    same(getters.getSheetIdByName("PRESUPUESTO"), budget, "La hoja sigue");
    // La hoja de la obra nace de esta: se guarda como quedó.
    await call("documents.document", "write", [[id], { spreadsheet_data: JSON.stringify(model.exportData()) }]);
    await call("documents.document", "action_construction_send_to_planner", [
        [id], collectSheets(model, joined.construction_send_sheets), "budget",
    ]);
});
