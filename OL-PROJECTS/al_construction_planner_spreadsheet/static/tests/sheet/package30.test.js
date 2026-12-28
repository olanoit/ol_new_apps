/** @odoo-module **/
/** Paquete 30 de CREVAL: CR-218 (listas), CR-219 (contratas) y CR-220 («Ir», redondeo). */
import { expect, test } from "@odoo/hoot";
import { click, queryAllTexts, queryOne, waitFor, waitForNone } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { stores } from "@odoo/o-spreadsheet";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { contractRows, contractScope } from "@al_construction_planner_spreadsheet/contract_assign";
import { goToWarning } from "@al_construction_planner_spreadsheet/warning_links";
import { call, openSheet, pick } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("lists, contracts and links", async () => {
    const sheet = await openSheet("Hoja ZZ-SEDE paquete 30");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { id, model, getters, joined, at, get, raw, undo } = sheet;
    // CR-218: la celda con fórmula y lista se edita vacía; la barra muestra su valor.
    const place = at("CONTRATAS", "03.01.01", "service");
    const editor = (editionMode) => Object.assign(
        Object.create(stores.CellComposerStore.prototype), { getters, model, editionMode });
    same(getters.getCell(place).isFormula, true, "Tiene fórmula");
    same(editor("editing").getComposerContent(place).text, "", "Cuadro vacío");
    same(editor("inactive").getComposerContent(place).text, get("03.01.01", "service", "CONTRATAS"), "En la barra, el valor");
    const cost = at("PRESUPUESTO", "03.01.01", "price_unit");
    same(editor("editing").getComposerContent(cost).text.startsWith("="), true, "Sin lista, su fórmula");
    // CR-220: el precio y el parcial, redondeados.
    const subtotal = get("03.01.01", "subtotal", "PRESUPUESTO");
    same(subtotal, Math.round(subtotal * 100) / 100, "Parcial a dos decimales");
    // CR-220: un bloque que cruza las columnas fijas se pega sin el aviso.
    const first = at("PRESUPUESTO", "03.01.01", "item");
    model.dispatch("ACTIVATE_SHEET", { sheetIdFrom: getters.getActiveSheetId(), sheetIdTo: first.sheetId });
    model.selection.selectCell(first.col, first.row);
    const pasted = model.dispatch("PASTE_FROM_OS_CLIPBOARD", {
        target: [{ left: first.col, right: first.col, top: first.row, bottom: first.row }],
        clipboardContent: { text: "03.01.01\tAparato pegado" },
    });
    // El plugin responde que él lo escribe: ni panel inmovilizado ni otro error.
    same(pasted.reasons, ["ConstructionPasteHandled"], "Sin el aviso");
    await animationFrame();
    same(get("03.01.01", "name", "PRESUPUESTO"), "Aparato pegado", "Pegado");
    undo();
    same(get("03.01.01", "name", "PRESUPUESTO"), "Aparato sanitario", "Un solo deshacer");
    // CR-219: la ventana desde una fila elegida.
    const rows = contractRows(getters);
    same(rows.length > 0 && rows.every((row) => row.item), true, "Las partidas por contrata");
    const sheetId = getters.getSheetIdByName("CONTRATAS");
    model.dispatch("ACTIVATE_SHEET", { sheetIdFrom: getters.getActiveSheetId(), sheetIdTo: sheetId });
    model.selection.selectCell(place.col, place.row);
    same(contractScope(getters).selected.map((row) => row.item), ["03.01.01"], "La fila elegida");
    await mountWithCleanup(MainComponentsContainer);
    const said = [];
    const env = Object.assign(Object.create(sheet.env), {
        model,
        constructionMetadata: (key) => joined[key],
        constructionNotify: (message) => said.push(String(message)),
        constructionDialog: (component, props) => sheet.env.services.dialog.add(component, props),
        constructionCall: (method, ...args) => call("documents.document", method, [[id], ...args]),
    });
    const before = raw("03.01.01", "contract_pick", "PRESUPUESTO");
    await pick(env, "construction_assign_contract");
    await waitFor(".o_cp_assign_contract tbody tr");
    same(queryAllTexts(".o_cp_assign_contract tbody tr td:first-child"), ["03.01.01"], "Lo que cambia");
    await click(".o_cp_assign_contract .o_select_menu_toggler");
    await waitFor(".o_select_menu_item");
    await click(".o_select_menu_item:contains(ZC-TAB)");
    await waitFor(".o_cp_assign_changes");
    same(queryOne(".o_cp_assign_changes").textContent, "1 ya tiene contrata y cambia.", "Dice cuántas cambian");
    await click(".o_cp_assign_confirm");
    await waitForNone(".o_cp_assign_contract");
    same(raw("03.01.01", "contract_pick", "PRESUPUESTO").endsWith("ZC-TAB"), true, "Asignada");
    same(get("03.01.01", "code", "CONTRATAS"), "ZC-TAB", "CONTRATAS la muestra");
    same(said.length, 1, "Un aviso");
    undo();
    same(raw("03.01.01", "contract_pick", "PRESUPUESTO"), before, "Un solo deshacer");
    // CR-220: «Ir» elige la celda del aviso.
    same(goToWarning(model, { sheet: "CONTRATAS", row: String(place.row + 1), column: "Contrata (servicio)" }), true, "Va");
    const active = getters.getActivePosition();
    same([active.sheetId, active.col, active.row], [place.sheetId, place.col, place.row], "La celda");
    same(goToWarning(model, { sheet: "NO EXISTE", row: "1", column: "" }), false, "Sin pestaña");
});
