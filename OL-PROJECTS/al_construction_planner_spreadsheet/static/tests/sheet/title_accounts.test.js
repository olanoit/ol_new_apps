/** @odoo-module **/
/** Paquete 22 de CREVAL, CR-169: cuentas de catálogo de los títulos. */
import { expect, test } from "@odoo/hoot";
import { click, queryAllTexts, queryOne, waitFor, waitForNone } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { validate } from "@al_construction_planner_spreadsheet/send_to_planner";
import { lockSoldSheet } from "@al_construction_planner_spreadsheet/sheet_rows";
import { call, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

for (const [name, role] of [["Hoja ZZ-TIENDA (test)", "sale"], ["Plan ZZ-TIENDA (test)", "plan"]]) {
    test(`choose the accounts (${role})`, async () => {
        const sheet = await openSheet(name);
        if (!sheet) {
            expect(sheet).toBe(null);
            return;
        }
        const { id, joined, model, raw, set } = sheet;
        same(joined.construction_catalog_levels, true, "Con catálogo");
        await mountWithCleanup(MainComponentsContainer);
        const said = [];
        const env = Object.assign(Object.create(sheet.env), {
            model,
            constructionSendSheets: () => joined.construction_send_sheets,
            constructionMetadata: (key) => joined[key],
            constructionOfferLocked: () => false,
            constructionNotify: (message, type, options) => said.push([String(message), type, options]),
            constructionDialog: (component, props) => sheet.env.services.dialog.add(component, props),
            constructionCall: (method, ...args) => call("documents.document", method, [[id], ...args]),
        });
        const refused = [];
        if (role === "plan") {
            lockSoldSheet(model, () => refused.push(1));
        }
        // Criterio 1: el resultado de «Validar» ofrece elegirlas.
        const first = await validate(env);
        same([first.catalog_titles, first.errors], [3, role === "plan" ? 3 : 0], "Tres sin cuenta");
        same(String(said[0][2].buttons[0].name), "Elegir cuentas", "El botón");
        await said[0][2].buttons[0].onClick();
        await waitFor(".o_cp_title_accounts tbody tr");
        // Criterio 2: solo los tres, con lo sugerido.
        same(queryAllTexts(".o_cp_title_accounts tbody tr td:first-child"), ["1", "1.01", "2.10"], "Los tres");
        same(queryAllTexts(".o_cp_title_accounts tbody tr td:last-child"), ["Sugerida", "Sugerida", role === "plan" ? "Sugerida" : "Por elegir"], "Estado");
        same(queryOne(".o_cp_title_accounts_summary").textContent,
            "3 títulos no tienen cuenta en el catálogo. Elija la cuenta de cada uno; 5 títulos ya la tienen.", "Resumen");
        await click("#o_cp_all_titles");
        await animationFrame();
        same(queryAllTexts(".o_cp_title_accounts tbody tr").length, 8, "Todos");
        await click("#o_cp_all_titles");
        await animationFrame();
        // Criterio 7: ni la archivada ni la de otro plan.
        await click("tr[data-item='2.10'] .o_select_menu_toggler");
        await waitFor(".o_select_menu_item");
        const options = queryAllTexts(".o_select_menu_item");
        same([options.some((text) => /archivada/i.test(text)), options.some((text) => /ajena/i.test(text)),
            options.some((text) => /VARIOS ZZ/.test(text))], [false, false, true], "La lista");
        await click(".o_select_menu_item:contains(VARIOS ZZ)");
        await animationFrame();
        await click(".o_cp_title_accounts_save");
        await waitForNone(".o_cp_title_accounts", { timeout: 60000 });
        same(raw("1", "specialty_catalog", "PRESUPUESTO"), "OBRAS PROVISIONALES", "Nivel 1");
        same(raw("1.01", "subspecialty_catalog", "PRESUPUESTO"), "SSOMA", "Nivel 2");
        same(raw("2.10", "subspecialty_catalog", "PRESUPUESTO"), "VARIOS ZZ", "Elegida");
        // Validada otra vez, sin títulos pendientes.
        same([said.length, said[1][1], said[1][2].buttons], [2, "success", undefined], "Sin pendientes");
        if (role === "plan") {
            const before = raw("1", "name", "PRESUPUESTO");
            set("1", { name: "Otro" }, "PRESUPUESTO");
            same([raw("1", "name", "PRESUPUESTO"), refused.length], [before, 1], "Lo demás sigue de consulta");
        }
    });
}
