/** @odoo-module **/
/** Paquete 24 de CREVAL, CR-189: fechas de presupuestos por confirmar. */
import { expect, test } from "@odoo/hoot";
import { registries } from "@odoo/o-spreadsheet";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { confirmDates, confirmSelection, goToCell } from "@al_construction_planner_spreadsheet/confirm_dates";
import { openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("budget dates wait for a confirmation", async () => {
    const sheet = await openSheet("Hoja ZZ-SEDE fechas");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { model, getters, get, raw, set, dates, select, undo } = sheet;
    // Criterios 1 y 2.
    const wanted = {
        "01.01.01": ["2026-12-07", 31, "2027-01-15"], "01.02.01": ["2027-01-04", 35, "2027-02-12"],
        "01.03.01": ["2027-02-01", 23, "2027-02-26"], "02.01.01": ["2027-03-01", 17, "2027-03-19"],
        "03.01.01": ["2027-02-15", 23, "2027-03-12"], "04.01.01": ["2026-12-14", 85, "2027-03-24"],
    };
    for (const [item, [start, days, end]] of Object.entries(wanted)) {
        same([...dates(item), get(item, "days"), get(item, "confirmed")], [start, end, days, false], item);
    }
    same(raw("01.01.01", "date_source"), "Presupuesto", "De presupuestos");
    same(get("01.03.01", "state"), "Fechas por confirmar", "Falta confirmar");
    same(get("01", "confirmed"), "", "El título no lleva la casilla");
    // Criterio 3.
    set("01.03.01", { days: "20" });
    same([get("01.03.01", "confirmed"), raw("01.03.01", "date_source"), get("01.03.01", "state")],
        [true, "Planificador", "OK"], "Escribir confirma");
    undo();
    same([get("01.03.01", "confirmed"), get("01.03.01", "days")], [false, 23], "Un solo Deshacer");
    // La selección y todas, cada una con un solo «Deshacer».
    select("01.03.01");
    same(confirmSelection(model), 1, "Una en la selección");
    same([get("01.03.01", "confirmed"), get("01.01.01", "confirmed")], [true, false], "Solo la elegida");
    same(raw("01.03.01", "date_source"), "Presupuesto", "Confirmar no cambia de dónde salieron");
    same(confirmDates(model), 5, "Las demás");
    same(Object.keys(wanted).every((item) => get(item, "confirmed") === true), true, "Todas");
    undo();
    same([get("01.03.01", "confirmed"), get("01.01.01", "confirmed")], [true, false], "Se deshace junto");
    // La celda que pide la tarjeta.
    same(goToCell(model, { item: "02.01.01", key: "partner" }), true, "Se encuentra");
    same(getters.getActivePosition(), sheet.at("CRONOGRAMA", "02.01.01", "partner"), "Contratista");
    // Cada opción, en su menú (paquete 32, CR-235).
    const env = {
        ...sheet.env, constructionSheetKind: () => "budget",
        constructionMetadata: (key) => (key === "construction_budget_role" ? "plan" : 7),
        constructionSendSheets: () => [],
    };
    const options = (id) => registries.topbarMenuRegistry.getMenuItems()
        .find((entry) => entry.id === id).children(env).map((entry) => entry.id)
        .filter((entry) => /^construction_(budget_plan|confirm|budget_role)/.test(entry));
    same(options("construction_planner"), [
        "construction_budget_plan_validate", "construction_budget_plan_send", "construction_budget_plan_bring",
        "construction_budget_plan_control", "construction_budget_plan_version", "construction_budget_role_upgrade",
    ], "Orden de «Planificación de obra»");
    same(options("construction_partidas"), ["construction_confirm_selection", "construction_confirm_all"],
        "Orden de «Partidas»");
});
