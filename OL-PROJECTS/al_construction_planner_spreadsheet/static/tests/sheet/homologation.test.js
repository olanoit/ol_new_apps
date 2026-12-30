/** @odoo-module **/
/** Paquete 30 de CREVAL, CR-226: «Homologar partidas» y lo que falta aprobar. */
import { expect, test } from "@odoo/hoot";
import { click, queryAllTexts, queryOne, waitFor, waitForNone } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { registries } from "@odoo/o-spreadsheet";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { validate } from "@al_construction_planner_spreadsheet/send_to_planner";
import { call, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });
const LEVELING = "Nivelado de piso";
const CURB = "Sardinel de concreto para base de tabique";

test("homologate partidas", async () => {
    const sheet = await openSheet("Hoja ZZ-SEDE homologar");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { id, model, joined, at, get } = sheet;
    const write = (item, key, content) =>
        model.dispatch("UPDATE_CELL", { ...at("PRESUPUESTO", item, key), content });
    for (const [item, name] of [["01.02.01", LEVELING], ["01.01.01", CURB]]) {
        write(item, "partida_catalog", "");
        write(item, "client_description", "");
        write(item, "name", name);
    }
    await mountWithCleanup(MainComponentsContainer);
    const said = [];
    const env = Object.assign(Object.create(sheet.env), {
        model,
        constructionSheetKind: () => "budget",
        constructionMetadata: (key) => joined[key],
        constructionSendSheets: () => joined.construction_send_sheets || null,
        constructionOfferLocked: () => false,
        constructionNotify: (message) => said.push(String(message)),
        constructionDialog: (component, props) => sheet.env.services.dialog.add(component, props),
        constructionCall: (method, ...args) => call("documents.document", method, [[id], ...args]),
    });
    const qty = get("01.01.01", "qty_real", "PRESUPUESTO");
    // «Validar» abre la homologación con las dos filas.
    await validate(env);
    await waitFor(".o_cp_homologate_row");
    same(queryAllTexts(".o_cp_homologate_row b").sort(), [LEVELING, CURB], "Las dos filas");
    same(queryOne(".o_cp_homologate_apply").disabled, true, "Falta responder");
    const row = (item) => `.o_cp_homologate_row[data-item="${item}"]`;
    await click(`${row("01.02.01")} input[value=catalog]`);
    await animationFrame();
    same(queryOne(`${row("01.02.01")} .o_cp_homologate_partida input`).value.startsWith("Nivelación y preparación de piso"), true, "La sugerida");
    await click(`${row("01.01.01")} input[value=new]`);
    await animationFrame();
    same(queryOne(".o_cp_homologate_apply").disabled, true, "Faltan sus datos");
    for (const [field, label] of [["specialty", "Pisos ZZ"], ["group", "Obras menores ZZ"]]) {
        await click(`${row("01.01.01")} .o_cp_homologate_${field} input`);
        await waitFor(`.o_select_menu_item:contains(${label})`);
        await click(`.o_select_menu_item:contains(${label})`);
        await animationFrame();
    }
    same(queryOne(".o_cp_homologate_apply").disabled, false, "Todo respondido");
    await click(".o_cp_homologate_apply");
    // Vuelve a validar: queda la nueva, por aprobar.
    await waitFor(".o_cp_pending_partidas tbody tr");
    await waitForNone(".o_cp_homologate");
    same(get("01.02.01", "name", "PRESUPUESTO"), "Nivelación y preparación de piso", "El nombre del catálogo");
    same(get("01.02.01", "client_description", "PRESUPUESTO"), LEVELING, "El del cliente");
    same(get("01.01.01", "qty_real", "PRESUPUESTO"), qty, "Conserva el metrado");
    same(get("01.01.01", "state", "PRESUPUESTO"), "En aprobación", "El estado");
    same(queryAllTexts(".o_cp_pending_partidas tbody tr").length, 1, "Una por aprobar");
    await click(".o_cp_pending_remind");
    await waitForNone(".o_cp_pending_partidas");
    same(said.some((text) => text.startsWith("Recordatorio enviado")), true, "Recordado");
    // Desde el menú, «Ir» elige la fila.
    const menu = registries.topbarMenuRegistry.getMenuItems()
        .find((entry) => entry.id === "construction_partidas").children(env)
        .find((entry) => entry.id === "construction_homologate");
    same(menu.isVisible(env), true, "En el menú");
    await menu.execute(env);
    await waitFor(".o_cp_pending_go");
    await click(".o_cp_pending_go");
    await waitForNone(".o_cp_pending_partidas");
    same(model.getters.getActivePosition().row, at("PRESUPUESTO", "01.01.01", "name").row, "Va a su fila");
});
