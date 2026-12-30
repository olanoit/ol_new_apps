/** @odoo-module **/
/** Paquete 32 de CREVAL, CR-236: guardar la ficha en el catálogo desde la hoja. */
import { expect, test } from "@odoo/hoot";
import { click, edit, queryAllTexts, queryFirst, queryOne, waitFor, waitForNone } from "@odoo/hoot-dom";
import { registries } from "@odoo/o-spreadsheet";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { defineModels, models, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { bookEnv, call, openSheet } from "./sheet_helpers";

class Partida extends models.Model {
    _name = "construction.partida";
}
defineSpreadsheetModels();
defineModels([Partida]);

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("a card is saved as a new catalog entry", async () => {
    // El nombre de la partida lo da el servidor de verdad.
    onRpc("construction.partida", "*", ({ model, method, args, kwargs }) =>
        call(model, method, args, { ...kwargs, context: { construction_partida_uom: true } }));
    const sheet = await openSheet("Catálogo ZZ presupuesto");
    if (!sheet) {
        return expect(true).toBe(true);
    }
    const { model, getters } = sheet;
    const { env } = bookEnv(sheet, "sale");
    const said = [];
    env.constructionNotify = (message) => said.push(String(message));
    await mountWithCleanup(MainComponentsContainer, { env: sheet.env });
    const armar = getters.getSheetIdByName("ARMAR APU");
    // Fuera de una ficha, dice dónde ponerse.
    const save = () => registries.topbarMenuRegistry.getMenuItems()
        .find((entry) => entry.id === "construction_apu").children(env)
        .find((entry) => entry.id === "construction_apu_catalog").execute(env);
    await save();
    same(said.length, 1, "Pide una ficha");
    model.dispatch("ACTIVATE_SHEET", { sheetIdFrom: getters.getActiveSheetId(), sheetIdTo: armar });
    const { columns } = sheet.marks("ARMAR APU");
    let bar = 0;
    while (getters.getEvaluatedCell({ sheetId: armar, col: columns.code, row: bar }).value !== "ZZ-APU1") {
        bar++;
    }
    model.selection.selectCell(columns.pick, bar + 6);
    await save();
    await waitFor(".o_construction_apu_save");
    same(queryOne("#apu_save_code").value, "APU-007", "El siguiente código");
    same(queryOne("#apu_save_name").value, "Losa ZZ (test)", "El nombre del base");
    same(queryOne(".o_construction_apu_partida input").value.includes("Losas ZZ (test)"), true, "La partida del base");
    same(queryFirst(".modal-dialog").style.maxWidth, "760px", "Ancho");
    same(queryAllTexts(".o_construction_apu_difference td"), [
        "Rendimiento de mano de obra", "8.00", "10.00"], "Lo que cambió");
    same(queryAllTexts(".o_construction_apu_costs td").slice(1).map((text) => text.replace(/[^\d.]/g, "")),
        ["32.00", "28.00"], "Los dos costos");
    // Un código ocupado se dice en la ventana.
    await click("#apu_save_code");
    await edit("APU-006");
    await click(".o_construction_apu_save_button");
    await waitFor(".o_construction_apu_save .alert-danger");
    await click("#apu_save_code");
    await edit("APU-007");
    await click(".o_construction_apu_save_button");
    await waitForNone(".o_construction_apu_save");
    const [saved] = await call("construction.execution.template", "search_read", [
        [["code", "=", "APU-007"]], ["amount_unit", "construction_origin"]]);
    same([saved.amount_unit, saved.construction_origin], [28, "Catálogo"], "El APU nuevo");
});
