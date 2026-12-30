/** @odoo-module **/
/** Paquete 24 de CREVAL, CR-188: partidas fuera de la venta. */
import { expect, test } from "@odoo/hoot";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { openSheet, pick } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("partidas out of the sale", async () => {
    const sheet = await openSheet("Hoja ZZ-SEDE fuera");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { env, get, raw, set, select, getters, at, undo, model } = sheet;
    const totals = () => {
        const { sheetId, col } = at("CONTROL", "01", "name");
        const sold = at("CONTROL", "01", "sold").col;
        const planned = at("CONTROL", "01", "planned").col;
        const value = (row, column) => getters.getEvaluatedCell({ sheetId, col: column, row }).value;
        const last = sheet.rowOf("CONTROL", "04.01.01");
        return [2, 3, 4].map((offset) => [col, sold, planned].map((column) => value(last + offset, column)));
    };
    same(totals(), [["De la venta", 104294.48, 104294.48], ["Fuera de la venta", 0, 0],
        ["Total de la obra", 104294.48, 104294.48]], "Sin nada fuera");
    // La lista del catálogo solo se ofrece en lo que está fuera de la venta.
    const arrow = (item, key) => getters.getCellIcons(at("CRONOGRAMA", item, key))
        .some((icon) => icon.type === "data_validation_list_icon");
    select("01.02");
    await pick(env, "construction_schedule_partida");
    same([arrow("01.02.01", "name"), arrow("01.02.02", "name"), arrow("01.02.02", "uom")],
        [false, true, true], "Dónde se elige");
    same([get("01.02.02", "origin"), get("01.02.02", "state")], ["Fuera de la venta", "Falta unidad"], "Recién puesta");
    // Criterios 1 y 2.
    set("01.02.02", { name: "Contrapiso nivelado" });
    same([get("01.02.02", "uom"), get("01.02.02", "unit_cost"), raw("01.02.02", "apu")], ["m²", 22, "ZA9"],
        "Del catálogo");
    same(get("01.02.02", "state"), "Falta metrado", "Falta el metrado");
    set("01.02.02", { site_qty: "500", mode: "Personal propio", fixed: "2027-02-15", days: "10" });
    same(get("01.02.02", "state"), "OK", "Completa");
    same(["sold", "planned", "diff", "state"].map((key) => get("01.02.02", key, "CONTROL")),
        [0, 11000, 11000, "Fuera de la venta"], "Su fila en CONTROL");
    same(totals(), [["De la venta", 104294.48, 104294.48], ["Fuera de la venta", 0, 11000],
        ["Total de la obra", 104294.48, 115294.48]], "Los tres totales");
    same(get("ZM-CEM", "qty", "INSUMOS DEL PROYECTO", "code"), 500, "Su material suma en la obra");
    // Un costo escrito reemplaza al del APU, y al borrarlo vuelve.
    set("01.02.02", { unit_cost: "30" });
    same([get("01.02.02", "uom"), get("01.02.02", "planned", "CONTROL"), get("01.02.02", "apu")], ["m²", 15000, null],
        "Costo escrito");
    undo();
    same([get("01.02.02", "unit_cost"), raw("01.02.02", "apu")], [22, "ZA9"], "Un solo Deshacer");
    // Escrita a mano: unidad de la lista y costo de su ficha en ARMAR APU.
    select("01.03.01");
    await pick(env, "construction_schedule_below");
    set("01.03.02", { name: "Limpieza final", site_qty: "10", mode: "Personal propio", fixed: "2027-03-01", days: "5" });
    same(getters.isDataValidationInvalid(at("CRONOGRAMA", "01.03.02", "name")), false, "Un nombre propio vale");
    same(get("01.03.02", "state"), "Falta unidad", "Criterio 4");
    set("01.03.02", { uom: "m²" });
    same(get("01.03.02", "state"), "Falta costo", "Criterio 5");
    const armar = getters.getSheetIdByName("ARMAR APU");
    const { pick: resource, qty } = sheet.columns("ARMAR APU");
    // La primera ficha libre y, en ella, la primera fila de Materiales.
    const { row, lines } = sheet.freeCard("mat");
    const put = (col, line, content) => model.dispatch("UPDATE_CELL", { sheetId: armar, col, row: line, content });
    put(resource, row, "01.03.02 · Limpieza final");
    put(resource, lines[0], "Cemento y arena (test) · ZM-CEM");
    put(qty, lines[0], "2");
    same([get("01.03.02", "unit_cost"), get("01.03.02", "state")], [24, "OK"], "Costo de su ficha");
    same(get("01.03.02", "planned", "CONTROL"), 240, "En CONTROL");
    // En una fila de la venta la unidad y el costo no se escriben.
    set("01.02.01", { unit_cost: "1" });
    same(get("01.02.01", "unit_cost"), 56.6, "Lo vendido no cambia");
    // Paquete 32: el estado de CONTROL según lo planificado frente a lo vendido.
    const control = (planned) => {
        for (const [key, content] of [["sold", "6080"], ["planned", planned]]) {
            const { sheetId, col, row } = at("CONTROL", "01.02.01", key);
            model.dispatch("UPDATE_CELL", { sheetId, col, row, content });
        }
        return [get("01.02.01", "planned", "CONTROL"), get("01.02.01", "state", "CONTROL")];
    };
    same(["5211.4", "6080", "6100", "6200", "7000"].map(control), [
        [5211.4, "Menos de lo vendido"], [6080, "Igual"], [6100, "Igual"], [6200, "Más de lo vendido"],
        [7000, "Supera el umbral"]], "Estado en CONTROL");
    // INICIO cuenta partidas como las tarjetas y el envío: sin subpartidas.
    const partidas = () => {
        const sheetId = getters.getSheetIdByName("INICIO");
        const cell = (col, line) => getters.getEvaluatedCell({ sheetId, col, row: line }).value;
        const line = [...Array(40).keys()].find((number) => cell(0, number) === "Partidas");
        return cell(1, line);
    };
    same(partidas(), 8, "Seis vendidas y dos de la obra");
    select("01.01.01");
    await pick(env, "construction_schedule_inside");
    same([get("01.01.01.01", "origin"), partidas()], ["Obra", 8], "Una subpartida no suma");
});
