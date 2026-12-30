/** @odoo-module **/
/** Paquete 32 de CREVAL, CR-233: la misma ficha en la hoja de planificación. */
import { expect, test } from "@odoo/hoot";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { readTrace } from "@al_construction_planner_spreadsheet/bring_preview";
import { collectSheets } from "@al_construction_planner_spreadsheet/send_to_planner";
import { call, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("the card keeps both rates in the site sheet", async () => {
    const sheet = await openSheet("Fichas ZZ obra");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { id, model, getters, joined, columns, get, set, marks } = sheet;
    const sheetId = getters.getSheetIdByName("ARMAR APU");
    const value = (key, row) => getters.getEvaluatedCell({ sheetId, col: columns("ARMAR APU")[key], row }).value;
    const row = marks("ARMAR APU").header + 1;
    same(value("pick", row), "01.01.01 · Losa de patio", "La ficha de la partida");
    same(value("pick", row + 1), "Losa ZZ (test) · ZZ-LOSA", "Su APU base");
    same([value("qty", row + 1), value("qty", row + 2)].map(Number), [8, 100], "Los dos rendimientos");
    same([Number(value("sim_partial", row + 1)), value("sim_partial", row + 3)], [10, "Sí"], "Lo simulado, en uso");
    same(Math.round(Number(value("partial", row)) * 100) / 100, 28.25, "El costo vendido");
    same(Math.round(Number(get("01.01.01", "unit_cost")) * 100) / 100, 28.25, "En CRONOGRAMA");
    // «Traer la venta…» sin cambios en la venta no marca nada en las fichas.
    const names = joined.construction_send_sheets;
    const brought = await call("documents.document", "construction_sheet_bring", [
        [id], collectSheets(model, names), readTrace(model)]);
    const cards = brought.tabs.find((tab) => tab.name === "ARMAR APU");
    same(cards ? cards.items.map((item) => [item.id, item.kind]).filter(([, kind]) => kind !== "same") : [], [], "Sin diferencias");
    // Dejar de usar lo simulado mueve lo planificado y no lo vendido.
    const sold = get("01.01.01", "sold", "CONTROL");
    const planned = get("01.01.01", "planned", "CONTROL");
    model.dispatch("UPDATE_CELL", {
        sheetId, col: columns("ARMAR APU").sim_partial, row: row + 3, content: "",
    });
    same([get("01.01.01", "sold", "CONTROL"), get("01.01.01", "planned", "CONTROL") - planned].map(Math.round),
        [Math.round(sold), 40], "Solo cambia lo planificado");
    model.dispatch("REQUEST_UNDO");
    set("01.01.01", { fixed: "2027-03-01", days: "5" });
    await call("documents.document", "action_construction_send_to_planner", [
        [id], collectSheets(model, names), "plan",
    ]);
});
