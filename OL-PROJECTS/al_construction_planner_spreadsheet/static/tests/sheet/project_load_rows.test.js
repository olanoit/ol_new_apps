/** @odoo-module **/
/** Paquete 30 de CREVAL, CR-225: lo nuevo de Project en CRONOGRAMA. */
import { expect, test } from "@odoo/hoot";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { told, writeProjectRows } from "@al_construction_planner_spreadsheet/project_load_rows";
import { schedulePlace, scheduleRows } from "@al_construction_planner_spreadsheet/schedule_rows";
import { call, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("new rows of Project enter the sheet, and leave when undone", async () => {
    const sheet = await openSheet("Hoja ZZ-SEDE carga de Project");
    if (!sheet) {
        // Sin la obra que deja test_creval_package24.py no hay nada que revisar.
        expect(sheet).toBe(null);
        return;
    }
    const { id, model, get, raw, dates, joined, said, set } = sheet;
    const items = () => scheduleRows(model.getters, schedulePlace(model.getters)).map((row) => row.item);
    const before = items();
    set("01.02.01", { partner: "CONTRATISTA ZZ-1" });
    same(joined.construction_project_rows, true, "La hoja sabe que hay filas");
    const rows = await call("documents.document", "construction_project_rows_take", [[id]]);
    same(rows.add.length, 3, "Tres filas");
    same(await call("documents.document", "construction_project_rows_take", [[id]]), { add: [], drop: [] }, "Una sola vez");
    const result = writeProjectRows(model, rows);
    same([result.added, result.taken, result.lost], [3, [], []], "Entran las tres");
    same(told(result), "Entraron 3 filas de Project a CRONOGRAMA: complete sus recursos y costos.", "Lo dice");
    const now = items();
    same(now.slice(now.indexOf("01.02.01"), now.indexOf("01.02.01") + 3), ["01.02.01", "01.02.01.01", "01.02.01.02"], "Debajo de su partida");
    same(now.filter((item) => item.startsWith("01.03.")).at(-1), "01.03.09", "Al final de su título");
    same([raw("01.03.09", "name"), get("01.03.09", "site_qty"), get("01.03.09", "uom")], ["Piso vinílico (test)", 25, "m²"], "Con sus datos");
    same(dates("01.03.09"), ["2027-02-08", "2027-02-10"], "Con sus fechas");
    same([get("01.02.01.01", "confirmed"), raw("01.02.01.01", "date_source")], [true, "Cronograma"], "Las da el Cronograma");
    same([raw("01.02.01.01", "partner"), raw("01.02.01", "partner")], ["CONTRATISTA ZZ-1", ""], "La primera recibe lo de su partida");
    same(writeProjectRows(model, rows).added, 0, "No se repiten");
    set("01.03.09", { name: "Otra partida" });
    same(writeProjectRows(model, rows).taken, ["01.03.09"], "Avisa del código usado");
    // Una carga deshecha y otra aplicada: salen y entran en una sola escritura.
    let writes = 0;
    const dispatch = model.dispatch;
    model.dispatch = (...args) => {
        writes++;
        return dispatch(...args);
    };
    const both = writeProjectRows(model, { ...rows, drop: rows.add.map((row) => row.item) });
    model.dispatch = dispatch;
    same([both.added, both.dropped, both.taken, writes], [3, 3, [], 1], "Una sola escritura");
    same(items(), now, "En el mismo lugar");
    same([raw("01.03.09", "name"), raw("01.02.01.01", "partner")], ["Piso vinílico (test)", "CONTRATISTA ZZ-1"], "Con sus datos");
    // «Deshacer la carga»
    const undone = writeProjectRows(model, { add: [], drop: rows.add.map((row) => row.item).reverse() });
    same([undone.dropped, items()], [3, before], "Salen las tres");
    same(raw("01.02.01", "partner"), "CONTRATISTA ZZ-1", "La partida recupera lo suyo");
    same(said, [], "Sin avisos de la hoja");
    same(writeProjectRows(model, { add: [{ ...rows.add[0], item: "09.09.01", parent: "09.09" }], drop: [] }).lost, ["09.09.01"], "Sin su título");
});
