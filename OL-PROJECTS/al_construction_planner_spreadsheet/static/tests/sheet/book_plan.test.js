/** @odoo-module **/
/** Paquete 32 de CREVAL, CR-234: el libro cargado a la hoja de planificación. */
import { expect, test } from "@odoo/hoot";
import { click } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { previewExcel } from "@al_construction_planner_spreadsheet/excel_load";
import { bookEnv, bookFile, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("load the book into the plan sheet", async () => {
    let sheet = await openSheet("Libro ZZ obra");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    await mountWithCleanup(MainComponentsContainer);
    const { env, replaced } = bookEnv(sheet, "plan");
    await previewExcel(env, "libro.xlsx", await bookFile("ZZ obra.xlsx"));
    await animationFrame();
    const cells = (tab) => [...document.querySelectorAll(`tr[data-tab='${tab}'] td[data-kind]`)]
        .map((cell) => Number(cell.textContent));
    same(cells("PRESUPUESTO · partidas").at(-1) > 0, true, "Los datos de la venta no se aplican");
    same(cells("INSUMOS · precios").slice(0, 2), [0, 1], "Un precio distinto");
    same(cells("CRONOGRAMA")[0], 1, "Una partida fuera de la venta");
    await click(".o_construction_book_apply");
    await replaced;
    sheet = await openSheet("Libro ZZ obra", sheet);
    const { get, dates, raw } = sheet;
    same(Number(get("01.01.01", "qty_real", "PRESUPUESTO")), 90, "El metrado vendido");
    same(dates("01.01.01"), ["2026-07-06", "2026-07-08"], "Las fechas del libro");
    same([dates("01.01.02"), raw("01.01.02", "pred")], [["2026-07-09", "2026-07-10"], "01.01.01"], "Con su predecesora");
    same([get("01.02.02", "origin"), get("01.02.02", "name")], ["Fuera de la venta", "Partida nueva"], "Fuera de la venta");
    // La misma ficha que en la hoja de presupuesto, con el precio nuevo.
    const apu = (key) => get("ZZ-APU1", key, "APU", "code");
    same([Number(apu("productivity")), Number(apu("equipment_productivity")), apu("base")], [10, 100, "ZZ-LOSA"], "La ficha");
    same(Math.round(Number(apu("unit")) * 100) / 100, 29, "16 + 11 + 2");
});
