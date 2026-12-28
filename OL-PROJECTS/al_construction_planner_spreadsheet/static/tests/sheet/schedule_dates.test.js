/** @odoo-module **/
/** Paquete 30 de CREVAL, CR-222: las fechas de la obra con un solo cronograma. */
import { expect, test } from "@odoo/hoot";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { freeTitles, lockDates, pourDates, pourSite } from "@al_construction_planner_spreadsheet/schedule_dates";
import { openSheet, pick } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("the schedule of the site gives the dates", async () => {
    const sheet = await openSheet("Hoja ZZ-SEDE cronograma");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { env, model, get, raw, set, dates, select, at, getters, joined } = sheet;
    const wanted = joined.construction_schedule_dates;
    same(wanted["01.03.01"], { fixed: "2027-02-08", days: "5" }, "Lo que dice Odoo");
    // El plazo de OBRA sigue al de la obra.
    const site = joined.construction_site_dates;
    same(pourSite(model, { ...site, "Inicio de la obra": "2027-01-04" }) > 0, true, "Cambió el inicio");
    same([pourSite(model, site) > 0, pourSite(model, site)], [true, 0], "Vuelve al de la obra, una sola vez");
    const said = [];
    set("01.03.01", { fixed: "", days: "9", pred: "01.01.01" });
    pourDates(model, wanted);
    lockDates(model, wanted, () => said.push(1));
    same(dates("01.03.01"), ["2027-02-08", "2027-02-12"], "Al día al abrir");
    same([raw("01.03.01", "pred"), raw("01.03.01", "date_source")], ["", "Cronograma"], "Sin predecesora");
    same(pourDates(model, wanted), 0, "Una sola vez");
    // El título va del inicio de su primera partida al fin de la última.
    const days = getters.getNumberRows(getters.getSheetIdByName("CRONOGRAMA"));
    freeTitles(model);
    const rows = Array.from({ length: days - 1 }, (_, row) => row + 1).map((row) => ["item", "start", "end"].map((key) =>
        getters.getEvaluatedCell({ ...at("CRONOGRAMA", "01.03.01", key), row }).value));
    const inside = rows.filter(([item, start]) => /^01\.03\../.test(item) && start);
    const title = rows.find(([item]) => item === "01.03");
    same(title.slice(1), [Math.min(...inside.map((row) => row[1])), Math.max(...inside.map((row) => row[2]))],
         "Las fechas del título son las de sus partidas");
    same(freeTitles(model), 0, "Una sola vez");
    // En gris y sin poder escribirse.
    const fill = (item, key) => getters.getCellComputedStyle(at("CRONOGRAMA", item, key)).fillColor;
    same(fill("01.03.01", "fixed") === fill("01.03.01", "uom"), true, "Gris como lo calculado");
    same(fill("01.03.01", "fixed") === fill("01.03.01", "partner"), false, "Lo demás sigue amarillo");
    set("01.03.01", { fixed: "2027-03-01" });
    set("01.03.01", { days: "9" });
    set("01.03.01", { pred: "01.01.01" });
    same([dates("01.03.01")[0], get("01.03.01", "days"), said.length], ["2027-02-08", 5, 3], "No cambian");
    select("01.03.01", "days");
    model.dispatch("DELETE_CONTENT", { sheetId: getters.getActiveSheetId(), target: getters.getSelectedZones() });
    same([get("01.03.01", "days"), said.length], [5, 4], "Tampoco al borrar");
    set("01.03.01", { site_qty: "210" });
    same([get("01.03.01", "site_qty"), said.length], [210, 4], "El metrado se escribe");
    // «Insertar dentro»: el tramo nace con las fechas de su partida y se edita.
    select("01.03.01");
    await pick(env, "construction_schedule_inside");
    same([dates("01.03.01.01")[0], raw("01.03.01.01", "date_source")], ["2027-02-08", "Planificador"], "Las de su partida");
    set("01.03.01.01", { days: "3" });
    same([get("01.03.01.01", "days"), said.length], [3, 4], "El tramo nuevo se edita");
});
