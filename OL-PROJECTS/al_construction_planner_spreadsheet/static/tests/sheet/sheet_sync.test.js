/** @odoo-module **/
/** Paquete 30 de CREVAL, correcciones, puntos 2 y 9. */
import { advanceTime, expect, globals, test } from "@odoo/hoot";
import { click, queryAllTexts, waitFor, waitForNone } from "@odoo/hoot-dom";
import { Model } from "@odoo/o-spreadsheet";
import { OdooDataProvider } from "@spreadsheet/data_sources/odoo_data_provider";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { ConnectionLostError } from "@web/core/network/rpc";
import { getService, mountWithCleanup } from "@web/../tests/web_test_helpers";
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { SpreadsheetCollaborativeChannel } from "@spreadsheet_edition/bundle/o_spreadsheet/collaborative/spreadsheet_collaborative_channel";
import { HomologationDialog } from "@al_construction_planner_sale/homologation/homologation";
import { deferEvaluation, resumeEvaluation } from "@al_construction_planner_spreadsheet/send_to_planner";
import { SheetSync } from "@al_construction_planner_spreadsheet/sheet_sync";
import { call, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

/** Un turno de verdad: el servidor de la prueba no usa el reloj simulado. */
const answered = async (done) => {
    for (let turn = 0; turn < 400 && !done(); turn++) {
        await call("res.users", "search_count", [[["id", "=", 1]]]);
    }
};

test("C9: con envíos que fallan, todo termina guardado", async () => {
    const sheet = await openSheet("Hoja que se guarda (test 30)");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    // La misma hoja, con el canal de verdad y una red que falla.
    let fail = "";
    const orm = { call: async (model, method, args) => {
        const how = fail;
        fail = "";
        if (how === "lost") {
            throw new ConnectionLostError("/web");
        }
        if (how === "server") {
            throw new Error("El servidor no respondió bien");
        }
        const result = await call(model, method, args);
        if (how === "unheard") {
            // Se guardó y la respuesta no llegó.
            throw new ConnectionLostError("/web");
        }
        return how === "refused" ? false : result;
    } };
    const channel = new SpreadsheetCollaborativeChannel({ services: {
        orm: { silent: orm }, bus_service: { addChannel() {}, subscribe() {} },
    } }, "documents.document", sheet.id);
    const { env } = sheet;
    const load = async () => {
        const joined = await (await globals.fetch(`/spreadsheet/data/documents.document/${sheet.id}`)).json();
        return [joined, (extra) => new Model(joined.data, {
            custom: { env, odooDataProvider: new OdooDataProvider(env) }, ...extra,
        }, joined.revisions || [])];
    };
    const [, open] = await load();
    const model = open({ transportService: channel, client: { id: "zz", name: "ZZ", userId: 1 } });
    model.session.sendToTransport = async (message) => channel.sendMessage(message).catch((error) => {
        // El error del servidor se muestra; aquí solo interesa la cola.
        if (error.message === "El servidor no respondió bien") {
            return new Promise(() => {});
        }
        throw error;
    });
    const told = [];
    const sync = new SheetSync(model.session, {
        missing: (revision) => call("documents.document", "construction_sheet_revisions", [[sheet.id], revision]),
        changed: (since) => told.push(Boolean(since)),
    });
    // En una pestaña propia, con lugar para escribir.
    const sheetId = "zz-guardar";
    const write = (command, values) =>
        same(model.dispatch(command, { sheetId, ...values }).isSuccessful, true, `${command} se aceptó`);
    write("CREATE_SHEET", { name: "ZZ GUARDAR", position: 0 });
    await answered(() => !sync.pending);
    same(sync.pending, false, "La pestaña quedó guardada");
    const kinds = ["", "lost", "unheard", "server", "refused"];
    for (let round = 0; round < 20; round++) {
        // Una escritura grande, como «Traer de Odoo», y un cambio enseguida.
        fail = kinds[round % kinds.length];
        deferEvaluation(model);
        for (let row = 0; row < 15; row++) {
            write("UPDATE_CELL", { col: 2, row: 20 + row, content: `T${round}.${row}` });
        }
        resumeEvaluation(model);
        write("UPDATE_CELL", { col: 3, row: 20 + round, content: `C${round}` });
        same(sync.pending, true, `Vuelta ${round}: hay algo por guardar`);
        await answered(() => !sync.pending || (!fail && !channel.constructionFlight));
        for (let turn = 0; turn < 5 && sync.pending; turn++) {
            sync.check();
            await sync.retry();
            await answered(() => !sync.pending);
        }
        same(sync.pending, false, `Vuelta ${round} (${kinds[round % kinds.length] || "sin fallas"})`);
    }
    const [, again] = await load();
    const saved = again({});
    const read = (col, row) => saved.getters.getCell({ sheetId, col, row })?.content;
    same(Array.from({ length: 20 }, (_, round) => read(3, 20 + round)),
        Array.from({ length: 20 }, (_, round) => `C${round}`), "Lo escrito enseguida");
    same(read(2, 34), "T19.14", "La última escritura");

    // Sin red: a los 15 segundos avisa, y al volver se guarda y el aviso se va.
    sync.check();
    told.length = 0;
    const down = () => { fail = "lost"; };
    const { missing } = sync;
    sync.missing = () => Promise.reject(new ConnectionLostError("/web"));
    down();
    write("UPDATE_CELL", { col: 4, row: 20, content: "Sin red" });
    sync.check();
    for (let second = 0; second < 14; second++) {
        await advanceTime(1000);
        down();
        sync.check();
    }
    same(told, [], "Todavía no avisa");
    await advanceTime(1500);
    down();
    sync.check();
    same(told, [true], "Avisa");
    fail = "";
    sync.missing = missing;
    await answered(() => !sync.busy);
    await sync.retry();
    await answered(() => !sync.pending);
    sync.check();
    same([sync.pending, told], [false, [true, false]], "Al volver se guarda y el aviso se va");
    const [, last] = await load();
    same(last({}).getters.getCell({ sheetId, col: 4, row: 20 })?.content, "Sin red", "Quedó guardado");
});

test("C9: con cambios sin guardar, el navegador pregunta; tras una descarga, la hoja sigue", async () => {
    const steps = [];
    const action = Object.create(SpreadsheetAction.prototype);
    Object.assign(action, {
        constructionSync: { pending: true, stop() {} },
        isReadonly: true,
        model: { leaveSession: async () => steps.push("sale"), joinSession: () => steps.push("vuelve"), off() {} },
    });
    const leaving = { type: "beforeunload", preventDefault: () => steps.push("pregunta") };
    await action._leaveSpreadsheet(leaving);
    same(steps, ["pregunta"], "Pregunta y la sesión sigue");
    steps.length = 0;
    action.constructionSync.pending = false;
    await action._leaveSpreadsheet(leaving);
    await advanceTime(1100);
    same(steps, ["sale", "vuelve"], "Guardado: no pregunta, y si la página se queda, vuelve a entrar");
    steps.length = 0;
    await action._leaveSpreadsheet({});
    await advanceTime(1100);
    same(steps, ["sale"], "Al ir a otra pantalla, sale");
});

test("C2: la ventana pide la sub-especialidad que falta", async () => {
    await mountWithCleanup(MainComponentsContainer);
    const applied = [];
    getService("dialog").add(HomologationDialog, {
        data: { rows: [] },
        title: "Pasar a PRESUPUESTO", applyLabel: "Pasar", backLabel: "Volver a la hoja",
        lines: [{ text: "1 partida nueva" }],
        ungrouped: [{
            id: 7, name: "Letrero ZZ", code: "DYA-0007", uom: "und", number: "36", specialty: "Arquitectura",
            groups: [{ value: 3, label: "Carpintería" }, { value: 4, label: "Obras menores" }],
        }],
        search: async () => [],
        apply: async (...given) => applied.push(given),
    });
    await waitFor(".o_cp_ungrouped");
    expect(".o_cp_ungrouped h5").toHaveText("1 partida no tiene sub-especialidad");
    expect(".o_cp_homologate_apply").not.toBeEnabled();
    expect(".o_cp_ungrouped_missing").toHaveText("Falta elegir 1 sub-especialidad.");
    await click(".o_cp_ungrouped_group input, .o_cp_ungrouped_group .o_select_menu_toggler");
    await waitFor(".o_select_menu_item");
    same(queryAllTexts(".o_select_menu_item"), ["Carpintería", "Obras menores"], "Las de su especialidad");
    await click(".o_select_menu_item:contains(Obras menores)");
    await waitForNone(".o_cp_ungrouped_missing");
    await click(".o_cp_homologate_apply");
    await waitForNone(".o_cp_homologate");
    same(applied, [[[], [{ partida_id: 7, group_id: 4 }]]], "Lo elegido");
});
