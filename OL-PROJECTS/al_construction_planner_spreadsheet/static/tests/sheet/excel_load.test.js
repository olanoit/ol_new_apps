/** @odoo-module **/
/** Paquete 24 de CREVAL, CR-190: cargar en la hoja lo escrito en Excel. */
import { expect, test } from "@odoo/hoot";
import { click, queryAll, queryAllTexts, queryOne, waitForNone } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { applyExcel, previewExcel } from "@al_construction_planner_spreadsheet/excel_load";
import { collectSheets } from "@al_construction_planner_spreadsheet/send_to_planner";
import { call, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("load an Excel file", async () => {
    const sheet = await openSheet("Hoja ZZ-SEDE Excel");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { id, joined, model, get, raw, dates, items, undo } = sheet;
    const [file] = await call("ir.attachment", "search_read", [[["name", "=", "ZZ-SEDE carga.xlsx"]], ["datas"]]);
    await mountWithCleanup(MainComponentsContainer);
    const said = [];
    const calls = [];
    const env = Object.assign(Object.create(sheet.env), {
        model,
        constructionSendSheets: () => joined.construction_send_sheets,
        constructionMetadata: (key) => joined[key] ?? { construction_budget_role: "plan" }[key],
        constructionOfferLocked: () => false,
        constructionNotify: (message) => said.push(String(message)),
        constructionDialog: (component, props) => sheet.env.services.dialog.add(component, props),
        constructionCall: (method, ...args) => {
            calls.push(method);
            return call("documents.document", method, [[id], ...args]);
        },
    });
    const before = items();
    // Criterio 1: los conteos y la tabla.
    await previewExcel(env, "carga.xlsx", file.datas);
    await animationFrame();
    same(queryAllTexts(".o_construction_excel_load .badge.fs-6"),
        ["5 filas nuevas", "1 fila cambia", "1 cambio no se aplica", "4 partidas sin cambios"], "Conteos");
    same([queryAll(".o_construction_excel_load tbody tr").length, queryAll(".o_construction_excel_load tbody input:checked").length,
        queryOne(".o_construction_excel_apply").textContent], [7, 6, "Cargar 6 filas a la hoja"], "La tabla");
    same(items(), before, "La vista previa no escribe");
    // Criterio 3: desmarcar una deja las demás.
    await click("tr[data-item='01.02.01'] input");
    await animationFrame();
    same(queryOne(".o_construction_excel_apply").textContent, "Cargar 5 filas a la hoja", "Desmarcada");
    // Una fila madre desmarcada se lleva las suyas, y una hija la trae.
    await click("tr[data-item='01.01.01.01'] input");
    await animationFrame();
    same(queryOne(".o_construction_excel_apply").textContent, "Cargar 2 filas a la hoja", "Sin su madre");
    await click("tr[data-item='01.01.01.01.02'] input");
    await animationFrame();
    same(queryOne(".o_construction_excel_apply").textContent, "Cargar 4 filas a la hoja", "Con su madre");
    await click("tr[data-item='01.01.01.01.01'] input");
    await click("tr[data-item='01.02.01'] input");
    await animationFrame();
    await click(".o_construction_excel_apply");
    await waitForNone(".o_construction_excel_load", { timeout: 60000 });
    // Criterios 2 y 4.
    same(calls[1], "construction_version_before", "Primero guarda la versión");
    same(items(), ["01", "01.01", "01.01.01", "01.01.01.01", "01.01.01.01.01", "01.01.01.01.02", "01.01.01.02",
        "01.02", "01.02.01", "01.02.02", "01.03", "01.03.01", ...before.slice(before.indexOf("01.03.01") + 1)], "Las filas");
    same(dates("01.01.01.01.01"), ["2026-12-07", "2026-12-19"], "Piso 1");
    same(dates("01.01.01.01.02"), ["2026-12-21", "2026-12-30"], "Piso 2");
    same(dates("01.01.01.02"), ["2026-12-31", "2027-01-12"], "Zona agencia");
    same([get("01.01.01.01.01", "confirmed"), get("01.01.01.01.01", "date_source"), get("01.01.01.01.01", "partner")],
        [true, "Planificador", "CONTRATISTA ZZ-1"], "Fechas confirmadas");
    same([get("01.02.02", "origin"), get("01.02.02", "uom"), get("01.02.02", "unit_cost"), get("01.02.02", "site_qty")],
        ["Fuera de la venta", "m²", 22, 500], "Fuera de la venta");
    same(get("01.02.01", "partner"), "CONTRATISTA ZZ-2", "La que cambia");
    same(get("01.03.01", "sold_qty"), 200, "Lo vendido no cambia");
    same([calls.at(-1), said.length], ["action_construction_validate", 2], "Al final valida");
    expect(said[0]).toMatch(/6 filas cargadas/);
    // Criterio 8: el mismo archivo ya no trae nada que cargar.
    const again = await call("documents.document", "construction_excel_preview",
        [[id], "carga.xlsx", file.datas, collectSheets(model, joined.construction_send_sheets)]);
    same(again.lines.map((line) => [line.item, line.kind]), [["01.03.01", "rejected"]], "Segunda carga");
    // Criterio 5: un solo Deshacer.
    undo();
    same([items(), raw("01.02.01", "partner")], [before, ""], "Un solo Deshacer");
    // Criterio 10: 580 filas en una sola acción, con sus fórmulas.
    const many = Array.from({ length: 580 }, (_value, index) => ({
        new: true, item: `04.01.01.${String(index + 1).padStart(3, "0")}`, mother: index ? null : sheet.rowOf("CRONOGRAMA", "04.01.01"),
        record: { item: `04.01.01.${String(index + 1).padStart(3, "0")}`, name: `Tramo ${index + 1}`, site_qty: "1" },
    }));
    same(applyExcel(model, "CRONOGRAMA", many), 580, "Cuántas");
    same([items().length, get("04.01.01.580", "name"), get("04.01.01.580", "origin")],
        [before.length + 580, "Tramo 580", "Obra"], "Ninguna se pierde");
    undo();
    same(items(), before, "Y se deshacen juntas");
});
