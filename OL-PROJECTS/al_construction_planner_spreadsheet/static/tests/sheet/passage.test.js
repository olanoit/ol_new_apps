/** @odoo-module **/
/** Paquete 30 de CREVAL, CR-221: del cronograma de Project a PRESUPUESTO. */
import { expect, test } from "@odoo/hoot";
import { click, queryAllTexts, queryOne, waitFor, waitForNone } from "@odoo/hoot-dom";
import { registries } from "@odoo/o-spreadsheet";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { asProposal, confirmChoice, partidaRows, searchPartidas } from "@al_construction_planner_spreadsheet/partida_suggest";
import {
    confirmPartidas, PassButton, passToBudget, projectPlace, splitActivity, waitingRows,
} from "@al_construction_planner_spreadsheet/project_passage";
import { writeProjectSheet } from "@al_construction_planner_spreadsheet/project_schedule_sheet";
import { activateSheet, collectSheets } from "@al_construction_planner_spreadsheet/send_to_planner";
import { PROJECT } from "@al_construction_planner_spreadsheet/sheet_rows";
import { call, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });
const [WALL, PIPE, HAUL] = ["Tabique ZZ (test)", "Tubería ZZ (test)", "Acarreo ZZ (test)"];

test("project schedule to budget", async () => {
    const sheet = await openSheet("Hoja del taller (test 30)");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { id, model, joined, getters } = sheet;
    const names = getters.getSheetIds().map((sheetId) => getters.getSheetName(sheetId));
    same(names.indexOf(PROJECT), names.indexOf("OBRA") + 1, "Va después de OBRA");
    const place = () => projectPlace(getters);
    const rowOf = (number) => place().rows.find((row) => String(place().value("number", row)) === String(number));
    const at = (number, key) => ({ sheetId: place().sheetId, col: place().marks.columns[key], row: rowOf(number) });
    const value = (number, key) => getters.getEvaluatedCell(at(number, key)).value ?? "";
    const write = (number, key, content) => model.dispatch("UPDATE_CELL", { ...at(number, key), content });
    const budget = () => {
        const rows = collectSheets(model, ["PRESUPUESTO"]).PRESUPUESTO;
        const { columns, header } = sheet.marks("PRESUPUESTO");
        return rows.slice(header + 1).filter((row) => row[columns.item]).map((row) =>
            Object.fromEntries(Object.entries(columns).map(([key, col]) => [key, row[col] ?? ""])));
    };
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
    same([value(28, "state"), value(29, "what"), value(1, "what")], ["Listo", "Partida", "Proyecto"], "Recién cargada");
    const step = () => collectSheets(model, ["INICIO"]).INICIO.flat().filter((text) => String(text).startsWith("Por revisar"));
    same(step().length, 1, "INICIO dice «Por revisar»");

    // El botón cuenta y lleva a la primera.
    activateSheet(model, place().sheetId);
    await mountWithCleanup(PassButton, { env });
    const missing = waitingRows(getters);
    same(queryOne(".o_cp_pass_budget").textContent, `Pasar a PRESUPUESTO · faltan ${missing.length}`, "Cuántas faltan");
    await click(".o_cp_pass_budget");
    same(getters.getActivePosition().row, missing[0], "La primera que falta");

    // La lista: con todas las palabras, unidad primero; elegir confirma y pone la unidad.
    const rows = partidaRows(getters);
    const [found] = searchPartidas(rows, "tabique zz");
    const proposal = asProposal(found, "tabique zz");
    same(proposal.htmlContent[0].value, `m ZZ221 · ${WALL}`, "Unidad y nombre");
    write(29, "partida", proposal.text);
    same([value(29, "partida"), value(29, "uom"), value(29, "confirmed")], [WALL, "m ZZ221", true], "Elegida");
    same(value(29, "state"), "Listo · junto con la 28", "Con cuál se junta");
    write(30, "partida", proposal.text);
    same(value(29, "state"), "Listo · junto con la 28 y la 30", "Con cuáles");
    write(30, "partida", "");
    same([value(30, "uom"), value(30, "state")], ["", "Elija la partida"], "Vacía");

    // Título → Partida: lo de abajo son sus actividades.
    write(29, "confirmed", "");
    same(value(29, "state"), "Por confirmar", "Sin la casilla");
    confirmChoice(model, at(29, "partida"));
    same(value(29, "confirmed"), true, "Elegir la propuesta la confirma");
    write(48, "what", "Partida");
    same(value(49, "what"), "Actividad", "Debajo de una partida");
    write(48, "what", "");
    same(value(48, "what"), "Título", "Vacío vuelve a lo propuesto");

    // Repartir la 28 y deshacer.
    const count = place().rows.length;
    model.selection.selectCell(at(28, "name").col, rowOf(28));
    splitActivity(model);
    same(place().rows.length, count + 1, "Una fila más");
    const extra = rowOf(28) + 1;
    same([String(place().value("number", extra)), place().value("what", extra), place().value("state", extra)],
        ["28", "Partida", "Elija la partida"], "El mismo N°, sin partida");
    model.dispatch("REQUEST_UNDO");
    same(place().rows.length, count, "Deshecho");

    // Lo que no interesa a la prueba, «No va»; las propuestas se confirman juntas.
    confirmPartidas(model);
    for (const row of place().rows) {
        const number = Number(place().value("number", row));
        if (!["", "Título", "Proyecto", "Control"].includes(place().value("what", row)) && ![5, 28, 29, 49].includes(number)) {
            write(number, "what", "No va");
        }
    }
    same(waitingRows(getters), [], "Nada por revisar");
    same(budget(), [], "PRESUPUESTO sigue vacío");
    await passToBudget(env);
    await waitFor(".o_cp_homologate_lines");
    same(queryAllTexts(".o_cp_homologate_lines li")[0], "3 partidas nuevas en 4 títulos nuevos", "El resumen");
    await click(".o_cp_homologate_apply");
    await waitForNone(".o_cp_homologate");
    const written = budget();
    same(written.map((row) => row.item), ["01", "01.01", "01.01.01", "01.01.02", "02", "02.01", "02.01.01"], "Los ítems");
    same(written.map((row) => row.name).filter((name) => [HAUL, WALL, PIPE].includes(name)), [HAUL, WALL, PIPE], "Las partidas");
    same([written[2].qty_real, written[3].qty_real, written[3].state], [1, "", "Falta metrado"], "Metrados");
    same(getters.getSheetName(getters.getActiveSheetId()), "PRESUPUESTO", "Abre PRESUPUESTO");
    same([value(28, "state"), value(28, "item")], ["En PRESUPUESTO", "01.01.02"], "En la pestaña");
    model.dispatch("REQUEST_UNDO");
    same(budget(), [], "Un solo «Deshacer»");
    model.dispatch("REQUEST_REDO");

    // Renumerar e insertar: «Ítem» sigue a su fila; borrarla lo dice.
    const budgetId = getters.getSheetIdByName("PRESUPUESTO");
    const wall = sheet.at("PRESUPUESTO", "01.01.02", "item");
    model.dispatch("ADD_COLUMNS_ROWS", {
        sheetId: budgetId, sheetName: "PRESUPUESTO", dimension: "ROW", base: wall.row - 1, quantity: 1, position: "after",
    });
    model.dispatch("UPDATE_CELL", { ...wall, row: wall.row + 1, content: "01.01.05" });
    same(value(28, "item"), "01.01.05", "Sigue a su partida");
    // Otra pasada: nada nuevo, y el metrado escrito se queda.
    model.dispatch("UPDATE_CELL", { ...sheet.at("PRESUPUESTO", "01.01.05", "qty_real"), content: "60" });
    await passToBudget(env);
    await waitFor(".o_cp_homologate_lines");
    same(queryAllTexts(".o_cp_homologate_lines li")[0], "0 partidas nuevas en 0 títulos nuevos", "Sin cambios");
    await click(".o_cp_homologate_apply");
    await waitForNone(".o_cp_homologate");
    same(budget().find((row) => row.item === "01.01.05").qty_real, 60, "El metrado");
    // La misma carga, escrita otra vez, conserva lo elegido.
    const sheets = collectSheets(model, [PROJECT, "PRESUPUESTO", "LISTAS", "_CLAVES"]);
    const taken = await call("documents.document", "construction_schedule_take",
        [[id], joined.construction_schedule_stamp, { ...sheets, LISTAS: sheets.LISTAS.slice(0, 1) }]);
    same(writeProjectSheet(model, taken), true, "Escrita");
    same([value(29, "partida"), value(29, "state"), value(30, "what"), value(29, "item")],
        [WALL, "En PRESUPUESTO", "No va", "01.01.05"], "Conserva lo elegido");
    model.dispatch("REMOVE_COLUMNS_ROWS", {
        sheetId: budgetId, sheetName: "PRESUPUESTO", dimension: "ROW", elements: [wall.row + 1],
    });
    same(value(28, "state"), "Se borró de PRESUPUESTO", "Borrada");
    const menu = registries.topbarMenuRegistry.getMenuItems()
        .find((entry) => entry.id === "construction_partidas").children(env).map((entry) => entry.id);
    same(menu.includes("construction_project_confirm_all"), true, "En el menú");
});
