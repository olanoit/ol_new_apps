/** @odoo-module **/
/** Paquete 32 de CREVAL, CR-234: el libro cargado a la hoja de presupuesto. */
import { expect, test } from "@odoo/hoot";
import { click, queryAllTexts, queryOne } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { previewExcel } from "@al_construction_planner_spreadsheet/excel_load";
import { collectSheets } from "@al_construction_planner_spreadsheet/send_to_planner";
import { bookEnv, bookFile, call, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });
const counts = () => Object.fromEntries(
    [...document.querySelectorAll(".o_construction_book_tabs tbody tr")].map((row) => [
        row.dataset.tab, [...row.querySelectorAll("td[data-kind]")].map((cell) => Number(cell.textContent)),
    ]));

test("load the book into the budget sheet", async () => {
    let sheet = await openSheet("Libro ZZ presupuesto");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const total = () => ["01.01.01", "01.01.02", "01.02.01"].map((item) =>
        Math.round(Number(sheet.get(item, "unit_cost", "PRESUPUESTO")) * 1e4) / 1e4);
    same(total(), [28.5, 12.2, 150], "Los costos del libro");
    await mountWithCleanup(MainComponentsContainer);
    const { env, replaced } = bookEnv(sheet, "sale");
    // La segunda carga del mismo libro no cambia nada.
    await previewExcel(env, "libro.xlsx", await bookFile("ZZ igual.xlsx"));
    await animationFrame();
    for (const [tab, [added, changed]] of Object.entries(counts())) {
        same([added, changed], [0, 0], `Sin cambios en ${tab}`);
    }
    const height = Math.round(queryOne(".modal-content").getBoundingClientRect().height);
    same(queryOne(".modal-dialog").style.maxWidth, "1080px", "El ancho de la ventana");
    same(height <= 720 ? "cabe" : height, "cabe", "En 720 de alto");
    same(queryAllTexts(".modal-footer button"), ["Cargar a la hoja", "Cancelar"], "Los botones");
    await click(".modal-footer .btn-secondary");
    await animationFrame();
    // Una partida propia de la hoja y un metrado cambiado en el libro.
    const { model, getters } = sheet;
    const row = getters.getNumberRows(getters.getSheetIdByName("PRESUPUESTO"));
    let free = sheet.marks("PRESUPUESTO").header + 1;
    const at = (key, line) => ({
        sheetId: getters.getSheetIdByName("PRESUPUESTO"), col: sheet.columns("PRESUPUESTO")[key], row: line,
    });
    while (free < row && getters.getEvaluatedCell(at("item", free)).value) {
        free++;
    }
    for (const [key, content] of Object.entries({
        item: "01.01.03", name: "Junta propia", uom: "Units", qty_real: "2", mode: "Personal propio", cost_no_apu: "7",
    })) {
        model.dispatch("UPDATE_CELL", { ...at(key, free), content });
    }
    await previewExcel(env, "libro.xlsx", await bookFile("ZZ metrado.xlsx"));
    await animationFrame();
    same(counts()["PRESUPUESTO · partidas"], [0, 1, 2, 0], "Un metrado distinto");
    await click(".o_construction_book_apply");
    await replaced;
    sheet = await openSheet("Libro ZZ presupuesto", sheet);
    same(["01.01.01", "01.01.03"].map((item) => Number(sheet.get(item, "qty_real", "PRESUPUESTO"))), [90, 2],
        "Lo del libro y lo propio");
    same(total(), [28.5, 12.2, 150], "Mismos costos");
    // El margen va sobre el costo en céntimos (282.50), como en el libro y en
    // la cotización: 353.125 y no 353.12.
    const line = [...Array(200).keys()].find((index) =>
        sheet.getters.getEvaluatedCell({
            sheetId: sheet.getters.getSheetIdByName("PRESUPUESTO"),
            col: sheet.columns("PRESUPUESTO").item, row: index }).value === "01.02.01");
    for (const [key, content] of Object.entries({ unit_cost: "282.496", margin_pct: "25" })) {
        sheet.model.dispatch("UPDATE_CELL", {
            sheetId: sheet.getters.getSheetIdByName("PRESUPUESTO"),
            col: sheet.columns("PRESUPUESTO")[key], row: line, content });
    }
    same(["price_unit", "subtotal"].map((key) => Number(sheet.get("01.02.01", key, "PRESUPUESTO"))),
        [353.125, 353.13], "El precio con el costo en céntimos");
    await call("documents.document", "action_construction_send_to_planner", [
        [sheet.id], collectSheets(sheet.model, sheet.joined.construction_send_sheets), "budget",
    ]);
});
