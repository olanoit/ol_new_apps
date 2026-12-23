/** @odoo-module **/
/** Paquete 22 de CREVAL, CR-171: contratista por título y en CONTRATAS. */
import { expect, test } from "@odoo/hoot";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { setAssignments } from "@al_construction_planner_spreadsheet/sheet_rows";
import { openSheet, pick } from "./sheet_helpers";

defineSpreadsheetModels();

const FULL = "Contrata a todo costo";
const [ONE, TWO] = ["CONTRATISTA ZZ-1", "CONTRATISTA ZZ-2"];
const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("contractor by title", async () => {
    const sheet = await openSheet("Plan ZZ-TIENDA contratistas");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { env, model, getters, get, set, select, undo, at, columns } = sheet;
    const said = [];
    const last = () => said[said.length - 1];
    setAssignments(model, { notify: (message) => said.push(message), ordered: ["2.0201"] });
    const partners = (...items) => items.map((item) => get(item, "partner") || "");
    const modes = (...items) => items.map((item) => get(item, "mode") || "");
    const all = ["2.0101", "2.0103", "2.0201", "2.1001"];
    const look = (item) => ["item", "name", "mode", "partner"].map((key) =>
        getters.getCellComputedStyle(at("CRONOGRAMA", item, key)).fillColor);
    const before = look("2.01");
    // El arranque: nadie tiene modalidad.
    for (const item of all) {
        set(item, { mode: "", partner: "" });
    }
    // Criterio 1, en dos elecciones.
    set("2.01", { mode: FULL });
    same(last(), `2 partidas de «TABIQUERÍA DE DRYWALL» tomaron ${FULL}.`, "Aviso de la modalidad");
    set("2.01", { partner: ONE });
    same([modes("2.0101", "2.0103"), partners("2.0101", "2.0103")], [[FULL, FULL], [ONE, ONE]], "Criterio 1");
    same(last(), `2 partidas de «TABIQUERÍA DE DRYWALL» tomaron ${FULL} · ${ONE}.`, "Aviso");
    same(modes("2.0201", "2.1001"), ["", ""], "Las de otro título no cambian");
    // Criterio 5: el título conserva su color y su nivel.
    same([look("2.01"), get("2.01", "level")], [before, 2], "Criterio 5");
    // Criterio 4: un solo deshacer.
    undo();
    same([partners("2.01", "2.0101", "2.0103"), modes("2.0101")], [["", "", ""], [FULL]], "Criterio 4");
    // Criterio 2: la que ya tiene el suyo lo conserva.
    set("2.0103", { partner: TWO });
    set("2.01", { partner: ONE });
    same(partners("2.0101", "2.0103"), [ONE, TWO], "Criterio 2");
    same(last(), `1 partida de «TABIQUERÍA DE DRYWALL» tomó ${FULL} · ${ONE}. 1 conservó el suyo.`, "Aviso");
    // Criterio 3, y la partida con orden (punto 9).
    set("2", { mode: FULL });
    same(modes(...all), [FULL, FULL, FULL, FULL], "Criterio 3: modalidad");
    set("2", { partner: TWO });
    same(partners(...all), [ONE, TWO, "", TWO], "Criterio 3: contratista");
    same(last(), `1 partida de «ARQUITECTURA» tomó ${FULL} · ${TWO}. 2 conservaron el suyo.`, "Con orden");
    // El personal propio no lleva contratista.
    set("1.0101", { mode: "Personal propio", partner: "" });
    set("1.0102", { mode: FULL, partner: "" });
    set("1", { partner: ONE });
    same(partners("1.0101", "1.0102"), ["", ONE], "Solo las que van por contrata");
    // Vaciar el título no toca sus partidas.
    set("2.01", { partner: "" });
    same(partners("2.0101", "2.0103"), [ONE, TWO], "Vaciar");
    // Criterio 6: el mismo dato en las dos pestañas.
    const contract = (item) => get(item, "partner", "CONTRATAS");
    same([contract("2.0101"), contract("2.0103")], [ONE, TWO], "CONTRATAS lo muestra");
    set("2.0101", { partner: TWO }, "CONTRATAS");
    same([get("2.0101", "partner"), contract("2.0101")], [TWO, TWO], "CONTRATAS → CRONOGRAMA");
    set("2.0101", { partner: ONE });
    same(contract("2.0101"), ONE, "CRONOGRAMA → CONTRATAS");
    // Punto 7: nadie tiene APU.
    const contracts = getters.getSheetIdByName("CONTRATAS");
    same(getters.isColHidden(contracts, columns("CONTRATAS").apu), true, "Código del APU, oculto");
    same(Object.keys(columns("CONTRATAS")).slice(4, 7), ["mode", "partner", "apu"], "Orden de las columnas");
    // Criterio 8: dos tramos sin contratista.
    set("2.01", { partner: "", mode: "" });
    set("2.0101", { partner: "" });
    for (const [kind, item] of [["inside", "2.0101"], ["below", "2.0101.01"]]) {
        select(item);
        await pick(env, `construction_schedule_${kind}`);
    }
    set("2.0101.01", { mode: FULL, partner: "", site_qty: "60" });
    set("2.0101.02", { mode: FULL, partner: "", site_qty: "60" });
    set("2.01", { partner: ONE });
    same(partners("2.0101.01", "2.0101.02", "2.0101"), [ONE, ONE, ""], "Criterio 8");
    same(contract("2.0101"), ONE, "El contratista común");
    // Criterio 9.
    set("2.0101.02", { partner: TWO });
    same(contract("2.0101"), "Varios", "Criterio 9");
    set("2.0101", { partner: ONE }, "CONTRATAS");
    same([contract("2.0101"), get("2.0101.02", "partner")], ["Varios", TWO], "Se cambia en CRONOGRAMA");
    same(last().startsWith("La partida tiene tramos"), true, "Lo dice");
    // Copiar y pegar sobre un título.
    set("2.0103", { partner: "" });
    set("2.01", { partner: "" });
    select("1.0102", "partner");
    model.dispatch("COPY");
    select("2.01", "partner");
    model.dispatch("PASTE", { target: getters.getSelectedZones() });
    same(partners("2.01", "2.0103"), [ONE, ONE], "Pegar sobre el título");
    same(look("2.01"), before, "Pegar no le quita el color");
    undo();
    same(partners("2.01", "2.0103"), ["", ""], "Un deshacer revierte el pegado");
});
