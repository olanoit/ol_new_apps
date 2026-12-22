/** @odoo-module **/
/** Paquete 24 de CREVAL, CR-186: insertar y eliminar filas de CRONOGRAMA. */
import { expect, test } from "@odoo/hoot";
import { Model, registries } from "@odoo/o-spreadsheet";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import {
    insertChoices, insertScheduleItem, isUnder, nextChild, parentOf, schedulePlace, scheduleRows,
} from "@al_construction_planner_spreadsheet/schedule_rows";
import { book, offered, openSheet, pick } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("rows of the schedule", async () => {
    const sheet = await openSheet("Hoja ZZ-SEDE filas");
    if (!sheet) {
        // Sin la obra que deja test_creval_package24.py no hay nada que revisar.
        expect(sheet).toBe(null);
        return;
    }
    const { env, said, asked } = sheet;
    const before = {};
    const nativeVisible = () =>
        ["add_row_before", "add_column_before", "insert_cell", "delete_column", "delete_cell"].filter(
            (id) => registries.cellMenuRegistry.get(id).isVisible(env)
        );
    // Los códigos, con una tabla de casos
    {
        for (const [item, parent] of [
            ["01", ""], ["01.02", "01"], ["01.02.03", "01.02"], ["01.0102", "01.01"],
            ["01.0102.01", "01.0102"], ["01.02.03.10", "01.02.03"],
        ]) {
            same(parentOf(item), parent, `Cuelga ${item}`);
        }
        same([isUnder("01.02.03", "01"), isUnder("01.02", "01.02"), isUnder("01.021", "01.02")],
            [true, false, false], "Cuelga de");
        for (const [items, parent, next] of [
            [[], "01.01.01", "01.01.01.01"],
            [["01.01.01.01", "01.01.01.02"], "01.01.01", "01.01.01.03"],
            [["01.01.01.01", "01.01.01.05"], "01.01.01", "01.01.01.06"],
            [["01.01.01.09"], "01.01.01", "01.01.01.10"],
            [["01.01.01.99"], "01.01.01", "01.01.01.100"],
            [["01.0101", "01.0102"], "01.01", "01.0103"],
            [["1.1", "1.2"], "1", "1.3"],
            [["01.01.01.01.07"], "01.01.01", "01.01.01.01"],
        ]) {
            same(nextChild(items, parent), next, `Sigue en ${parent}`);
        }
        const rows = ["01", "01.01", "01.01.01", "02", "02.01"].map((item, index) => ({
            row: index + 1, item, title: item !== "01.01.01",
        }));
        const kinds = (row) => insertChoices(rows, row).map((choice) => choice.kind + " " + choice.item);
        same([1, 2, 3, 4, 5, 9].map(kinds), [
            [], ["partida 01.01.02"], ["inside 01.01.01.01", "below 01.01.02"], [],
            ["partida 02.01.01"], [],
        ], "Opciones");
    }
    // Criterios 1 y 5: dentro, hasta el nivel 6
    {
        const { set, select, get, raw, dates } = sheet;
        set("01.01.01", { partner: "CONTRATISTA ZZ-1", fixed: "2026-12-14", days: "31" });
        set("01.02.01", { fixed: "", pred: "01.01.01", days: "31", partner: "CONTRATISTA ZZ-2" });
        same(get("01.02.01", "confirmed"), true, "Escribir días confirma");
        select("01.02.01");
        same(offered(env), ["Insertar dentro 01.02.01.01", "Insertar debajo 01.02.02"], "Partida");
        same(offered(env, "rowMenuRegistry"), offered(env), "Número de fila");
        same(nativeVisible(), [], "Las opciones que desordenan la hoja no salen");
        before.dates = dates("01.02.01");
    }
    await pick(env, "construction_schedule_inside");
    // La primera subpartida toma lo escrito en su partida
    {
        const { get, raw, dates, getters, rowOf, undo, items, select } = sheet;
        same(
            ["level", "days", "pred", "partner", "site_qty", "confirmed"].map((key) => get("01.02.01.01", key)),
            [4, 31, "01.01.01", "CONTRATISTA ZZ-2", 500, true], "Subpartida");
        same(get("01.02.01.01", "mode"), get("01.02.01", "mode"), "Modalidad");
        same(["days", "pred", "partner", "fixed"].map((key) => raw("01.02.01", key)), ["", "", "", ""],
            "La partida deja de llevarlos");
        same([dates("01.02.01"), dates("01.02.01.01")], [before.dates, before.dates], "Sus fechas no cambian");
        same(getters.getActivePosition().row, rowOf("CRONOGRAMA", "01.02.01.01"), "Fila elegida");
        same(get("01.02.01", "state"), "OK", "Estado de la partida");
        // Un solo «Deshacer».
        undo();
        same(items().includes("01.02.01.01"), false, "Deshacer quita la fila");
        same([get("01.02.01", "days"), get("01.02.01", "pred"), dates("01.02.01")],
            [31, "01.01.01", before.dates], "Deshacer devuelve lo escrito");
        select("01.02.01");
    }
    await pick(env, "construction_schedule_inside");
    await pick(env, "construction_schedule_inside");
    await pick(env, "construction_schedule_inside");
    // Nivel 6, y ahí no hay más «dentro»
    {
        const { get, select, items } = sheet;
        same(get("01.02.01.01.01.01", "level"), 6, "Nivel");
        same(offered(env), ["Insertar debajo 01.02.01.01.01.02"], "Nivel 6");
        same(get("01.02.01.01", "state"), "OK", "El metrado baja completo");
        select("01.02.01.01.01");
        const before = items().length;
        // Criterio 4: el atajo y la opción nativa, por el mismo camino.
        const { model, getters } = sheet;
        const row = getters.getActivePosition().row;
        model.dispatch("ADD_COLUMNS_ROWS", {
            sheetId: getters.getActiveSheetId(), sheetName: "CRONOGRAMA", dimension: "ROW", base: row,
            quantity: 1, position: "before",
        });
        same(items().length, before + 1, "Una fila");
        const list = items();
        same(list.indexOf("01.02.01.01.02"), list.indexOf("01.02.01.01.01.01") + 1,
            "Debajo de todo lo que cuelga");
        same(get("01.02.01.01.02", "partner"), "CONTRATISTA ZZ-2", "Contratista de la fila de arriba");
        same(get("01.02.01.01.02", "state"), "Falta metrado", "Estado de la fila nueva");
    }
    // Criterio 2: debajo de una subpartida con dos hijas
    {
        const { select } = sheet;
        select("01.02.01.01");
        same(offered(env), ["Insertar dentro 01.02.01.01.03", "Insertar debajo 01.02.01.02"], "Opciones");
    }
    await pick(env, "construction_schedule_below");
    // Va después de sus hijas; criterio 3, el título
    {
        const { items, select } = sheet;
        const list = items();
        same(list.indexOf("01.02.01.02"), list.indexOf("01.02.01.01.02") + 1, "Posición");
        select("01.02");
        same(offered(env), ["Insertar partida 01.02.02"], "Título de nivel 2");
        select("01");
        same(offered(env), ["Elija una sub-especialidad"], "Título de nivel 1");
        select("01.02");
    }
    await pick(env, "construction_schedule_partida");
    // La partida nueva es de fuera de la venta
    {
        const { get, items, set } = sheet;
        const list = items();
        same(list.indexOf("01.02.02"), list.indexOf("01.02.01.02") + 1, "Al final del título");
        same([get("01.02.02", "origin"), get("01.02.02", "level"), get("01.02.02", "state")],
            ["Fuera de la venta", 3, "Falta unidad"], "Partida");
        same(get("01.02.02", "name", "CONTROL"), "", "CONTROL la muestra");
        set("01.02.02", { name: "Contrapiso" });
        same(get("01.02.02", "name", "CONTROL"), "Contrapiso", "Con su nombre");
    }
    // Criterio 6: lo de la venta no se elimina
    {
        const { model, getters, rowOf, items } = sheet;
        const before = items();
        model.dispatch("REMOVE_COLUMNS_ROWS", {
            sheetId: getters.getActiveSheetId(), sheetName: "CRONOGRAMA", dimension: "ROW",
            elements: [rowOf("CRONOGRAMA", "01.01.01")],
        });
        same(items(), before, "Sigue todo");
        // Ni columnas ni celdas.
        const columns = getters.getNumberCols(getters.getActiveSheetId());
        model.dispatch("REMOVE_COLUMNS_ROWS", {
            sheetId: getters.getActiveSheetId(), sheetName: "CRONOGRAMA", dimension: "COL", elements: [2],
        });
        same(getters.getNumberCols(getters.getActiveSheetId()), columns, "Las columnas siguen");
    }
    same(said, ["01.01.01: viene de la venta. No se elimina.",
        "CRONOGRAMA conserva sus columnas y celdas: agregue o quite filas completas."], "Avisos");
    // Una subpartida con hijas pide confirmación
    {
        const { model, getters, rowOf } = sheet;
        model.dispatch("REMOVE_COLUMNS_ROWS", {
            sheetId: getters.getActiveSheetId(), sheetName: "CRONOGRAMA", dimension: "ROW",
            elements: [rowOf("CRONOGRAMA", "01.02.01.01")],
        });
    }
    same(asked.map((entry) => entry[0]),
        ["01.02.01.01 tiene 3 filas debajo, que también se eliminan. ¿Continuar?"], "Pregunta");
    asked[0][1]();
    // Se va con las suyas, y «Deshacer» las devuelve
    {
        const { items, undo } = sheet;
        const gone = () => items().filter((item) => item.startsWith("01.02.01.01"));
        same(gone(), [], "Eliminadas");
        undo();
        same(gone().length, 4, "De vuelta");
    }
    // Punto 7: una fila pegada sin código
    {
        const { model, getters, columns, items } = sheet;
        const sheetId = getters.getActiveSheetId();
        const row = scheduleRows(getters, schedulePlace(getters)).pop().row + 1;
        model.dispatch("UPDATE_CELL", { sheetId, col: columns("CRONOGRAMA").name, row, content: "Pegada" });
        same(getters.getEvaluatedCell({ sheetId, col: columns("CRONOGRAMA").state, row }).value,
            "Fila sin código", "Estado");
        model.dispatch("UPDATE_CELL", { sheetId, col: columns("CRONOGRAMA").name, row, content: "" });
        same(items().length > 20, true, "Las demás siguen");
    }
    // Dos personas insertan a la vez
    {
        const { model } = sheet;
        // Un servidor en memoria: guarda los mensajes y los reparte en orden.
        const listeners = {};
        const queue = [];
        let last = "START_REVISION";
        const transport = {
            onNewMessage: (id, callback) => (listeners[id] = callback),
            leave: (id) => delete listeners[id],
            sendMessage: async (message) => queue.push(message),
        };
        const deliver = () => {
            while (queue.length) {
                const message = queue.shift();
                if (message.type === "REMOTE_REVISION" && message.serverRevisionId !== last) {
                    continue;
                }
                last = message.nextRevisionId || last;
                Object.values(listeners).forEach((listener) => listener(message));
            }
        };
        const data = { ...model.exportData(), revisionId: last };
        const config = (id) => ({
            custom: model.config.custom, transportService: transport, client: { id, name: id },
        });
        const people = ["ana", "luis"].map((id) => new Model(JSON.parse(JSON.stringify(data)), config(id)));
        const insert = (one, item, kind) => {
            const rows = scheduleRows(one.getters, schedulePlace(one.getters));
            const row = rows.find((entry) => entry.item === item).row;
            insertScheduleItem(one, insertChoices(rows, row).find((choice) => choice.kind === kind));
        };
        insert(people[0], "01.03.01", "inside");
        insert(people[1], "02.01.01", "inside");
        for (let turn = 0; turn < 5; turn++) {
            deliver();
        }
        const seen = people.map((one) => book(one).items());
        same(seen[0], seen[1], "Las dos ven lo mismo");
        same([seen[0].includes("01.03.01.01"), seen[0].includes("02.01.01.01")], [true, true],
            "Las dos filas");
        // La misma fila a la vez: las dos hojas quedan iguales, con el código una vez.
        insert(people[0], "03.01.01", "inside");
        insert(people[1], "03.01.01", "inside");
        for (let turn = 0; turn < 5; turn++) {
            deliver();
        }
        const [ana, luis] = people.map((one) => book(one).items());
        same(ana, luis, "Las dos siguen iguales");
        same(ana.filter((item) => item === "03.01.01.01").length, 1, "El código, una vez");
    }
});
