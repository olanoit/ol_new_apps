import { registry } from "@web/core/registry";

/**
 * Paquete 10 de CREVAL, CR-84, punto 11 y criterio 7: «Insertar subpartida»
 * en PLAN deja la fila con el ítem siguiente, sus fórmulas y su fila en
 * CONTROL; CONTROL avisa cuando el metrado de las subpartidas no suma el de
 * la partida y deja de avisar cuando suma.
 */
function findModel(node) {
    if (node.component?.model?.getters?.getSheetIdByName) {
        return node.component.model;
    }
    for (const child of Object.values(node.children || {})) {
        const model = findModel(child);
        if (model) {
            return model;
        }
    }
    return null;
}

function expect(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

function plan() {
    const model = findModel(odoo.__WOWL_DEBUG__.root.__owl__);
    const getters = model.getters;
    const sheetId = getters.getSheetIdByName("PLAN");
    const controlId = getters.getSheetIdByName("CONTROL");
    const value = (id, col, row) => getters.getEvaluatedCell({ sheetId: id, col, row }).value;
    const headerCol = (text) => {
        for (let col = 0; col < getters.getNumberCols(sheetId); col++) {
            if (value(sheetId, col, 0) === text) {
                return col;
            }
        }
        throw new Error(`Falta la columna ${text}`);
    };
    return { model, sheetId, controlId, value, headerCol };
}

const insert = [
    { trigger: ".o-topbar-menu:contains('Planificación de obra')", run: "click" },
    { trigger: ".o-menu-item[data-name='construction_plan_insert_subpartida']", run: "click" },
];

registry.category("web_tour.tours").add("al_construction_plan_subpartida", {
    steps: () => [
        {
            trigger: ".o_action_manager",
            run: async () => {
                const env = odoo.__WOWL_DEBUG__.root.env;
                const [sheet] = await env.services.orm.searchRead(
                    "documents.document",
                    [["name", "=", "Planificación de obra (subpartidas, test)"]],
                    ["id"],
                    { limit: 1 }
                );
                await env.services.action.doAction({
                    type: "ir.actions.client",
                    tag: "action_open_spreadsheet",
                    params: { spreadsheet_id: sheet.id },
                });
            },
        },
        { trigger: ".o-sheet-list .o-sheet:contains('PLAN')" },
        { trigger: ".o-topbar-menu:contains('Planificación de obra')", run: "click" },
        { trigger: ".o-menu-item[data-name='construction_budget_plan_bring']", run: "click" },
        { trigger: ".o_construction_bring_preview:contains('PLAN')" },
        { trigger: ".o_construction_bring_confirm", run: "click" },
        { trigger: ".o_notification:contains('Venta traída')" },
        {
            content: "PLAN activa, en la partida 01.01",
            trigger: ".o_action_manager",
            run: () => {
                const { model, sheetId, value, headerCol } = plan();
                expect(value(sheetId, 0, 1) === "01.01", `PLAN A2: ${value(sheetId, 0, 1)}`);
                expect(
                    value(sheetId, headerCol("Origen (calc.)"), 1) === "Venta",
                    "La partida vendida no dice «Venta»"
                );
                model.dispatch("ACTIVATE_SHEET", {
                    sheetIdFrom: model.getters.getActiveSheetId(),
                    sheetIdTo: sheetId,
                });
                model.selection.selectCell(0, 1);
            },
        },
        ...insert,
        {
            content: "La subpartida 01.01.01 queda debajo, con origen «Obra»",
            trigger: ".o_action_manager",
            run: () => {
                const { model, sheetId, value, headerCol } = plan();
                expect(value(sheetId, 0, 2) === "01.01.01", `PLAN A3: ${value(sheetId, 0, 2)}`);
                const madre = headerCol("Partida madre (calc.)");
                expect(
                    value(sheetId, headerCol("Origen (calc.)"), 2) === "Obra",
                    `Origen de la subpartida: ${value(sheetId, headerCol("Origen (calc.)"), 2)}; madre «${value(
                        sheetId,
                        madre,
                        2
                    )}»`
                );
                expect(value(sheetId, 0, 3) === "01.02", `PLAN A4: ${value(sheetId, 0, 3)}`);
                // La segunda, desde la propia subpartida.
                model.selection.selectCell(0, 2);
            },
        },
        ...insert,
        {
            content: "CONTROL: una fila por fila de PLAN y el aviso del metrado",
            trigger: ".o_action_manager",
            run: () => {
                const { model, sheetId, controlId, value, headerCol } = plan();
                const site = headerCol("Metrado de obra");
                expect(value(sheetId, 0, 3) === "01.01.02", `PLAN A4: ${value(sheetId, 0, 3)}`);
                expect(value(sheetId, 0, 4) === "01.02", `PLAN A5: ${value(sheetId, 0, 4)}`);
                const control = [2, 3, 4, 5].map((row) => value(controlId, 0, row));
                expect(
                    JSON.stringify(control) === JSON.stringify(["01.01", "01.01.01", "01.01.02", "01.02"]),
                    `CONTROL: ${JSON.stringify(control)}`
                );
                expect(
                    value(controlId, 6, 3) === "Subpartida",
                    `Estado de la subpartida: ${value(controlId, 6, 3)}`
                );
                // 60 + 30 de 100: avisa; 60 + 40: deja de avisar.
                model.dispatch("UPDATE_CELL", { sheetId, col: site, row: 2, content: "60" });
                model.dispatch("UPDATE_CELL", { sheetId, col: site, row: 3, content: "30" });
                const warning = String(value(controlId, 6, 2));
                expect(
                    warning.startsWith("Las subpartidas suman 90.00 de 100.00"),
                    `Aviso de CONTROL: ${warning}`
                );
                model.dispatch("UPDATE_CELL", { sheetId, col: site, row: 3, content: "40" });
                expect(
                    !String(value(controlId, 6, 2)).startsWith("Las subpartidas"),
                    `CONTROL sigue avisando: ${value(controlId, 6, 2)}`
                );
            },
        },
    ],
});
