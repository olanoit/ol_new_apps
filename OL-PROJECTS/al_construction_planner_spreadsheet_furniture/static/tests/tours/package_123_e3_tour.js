import { registry } from "@web/core/registry";

/**
 * Paquete 1.23, entrega 3, en la hoja de planificación:
 * - M123-14: Archivo sin historial nativo, plantilla ni papelera para Oficina
 *   Técnica; administración los ve.
 * - M123-12, punto 9: el menú agrupado por paso de la ruta.
 * - M123-06: los tableros de PIEZAS entran al costo; sin m² útiles, la celda avisa.
 */
const HIDDEN = ["version_history", "save_as_template", "move_to_trash"];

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

function sheetModel() {
    const model = findModel(odoo.__WOWL_DEBUG__.root.__owl__);
    if (!model) {
        throw new Error("No se encontró la hoja abierta");
    }
    return model;
}

function headerCol(sheetId, text) {
    const getters = sheetModel().getters;
    for (let col = 0; col < getters.getNumberCols(sheetId); col++) {
        if (getters.getEvaluatedCell({ sheetId, col, row: 0 }).value === text) {
            return col;
        }
    }
    throw new Error(`Sin la columna ${text}`);
}

async function waitFor(check, message) {
    for (let attempt = 0; attempt < 160; attempt++) {
        if (check()) {
            return;
        }
        await new Promise((resolve) => setTimeout(resolve, 250));
    }
    throw new Error(message());
}

const openLastSheet = {
    // Odoo 20: __WOWL_DEBUG__ existe cuando el cliente web ya montó.
    trigger: ".o_action_manager",
    run: async () => {
        const env = odoo.__WOWL_DEBUG__.root.env;
        const [sheet] = await env.services.orm.searchRead(
            "documents.document",
            [["construction_sheet_kind", "=", "furniture"], ["construction_source_id", "=", false]],
            ["id"],
            { limit: 1, order: "id desc" }
        );
        await env.services.action.doAction({
            type: "ir.actions.client",
            tag: "action_open_spreadsheet",
            params: { spreadsheet_id: sheet.id },
        });
    },
};

function fileItems() {
    return HIDDEN.filter((id) => document.querySelector(`.o-menu-item[data-name='${id}']`));
}

registry.category("web_tour.tours").add("al_construction_package_123_e3", {
    steps: () => [
        openLastSheet,
        { trigger: ".o-sheet-list .o-sheet.active:contains('INICIO')" },
        { trigger: ".o-topbar-menu[data-id='file']", run: "click" },
        {
            content: "M123-14: Archivo sin las tres funciones",
            trigger: ".o-menu .o-menu-item",
            run: () => {
                if (fileItems().length) {
                    throw new Error(`Archivo muestra ${fileItems().join(", ")}`);
                }
            },
        },
        { trigger: ".o-topbar-menu[data-id='construction_planner']", run: "click" },
        {
            content: "M123-12: menú agrupado",
            trigger: ".o-menu-item[data-name='construction_group_bring']",
            run: () => {
                if (document.querySelector(".o-menu > .o-menu-item[data-name='construction_furniture_send']")) {
                    throw new Error("«Enviar» sigue suelto en el menú");
                }
            },
        },
        { trigger: ".o-menu-item[data-name='construction_group_check']", run: "click" },
        { trigger: ".o-menu-item[data-name='construction_furniture_validate']" },
        { trigger: ".o-grid", run: "click" },
        {
            content: "M123-06: planchas, costo y aviso sin m² útiles",
            trigger: "body",
            timeout: 60000,
            run: async () => {
                const model = sheetModel();
                const getters = model.getters;
                const refId = getters.getSheetIdByName("REFERENCIAS");
                const picks = {};
                await waitFor(
                    () => {
                        for (let row = 2; row < getters.getNumberRows(refId); row++) {
                            const code = getters.getEvaluatedCell({ sheetId: refId, col: 10, row }).value;
                            if (code === "TAB1231" || code === "TAB1232") {
                                picks[code] = getters.getEvaluatedCell({ sheetId: refId, col: 15, row }).value;
                            }
                        }
                        return picks.TAB1231 && picks.TAB1232;
                    },
                    () => "REFERENCIAS sin los tableros de prueba"
                );
                const typId = getters.getSheetIdByName("TIPOLOGIAS");
                model.dispatch("UPDATE_CELL", { sheetId: typId, col: 0, row: 1, content: "C01" });
                const piecesId = getters.getSheetIdByName("PIEZAS");
                const write = (header, row, content) =>
                    model.dispatch("UPDATE_CELL", {
                        sheetId: piecesId, col: headerCol(piecesId, header), row, content,
                    });
                for (const [row, code] of [[1, "TAB1231"], [2, "TAB1232"]]) {
                    write("Tipología", row, "C01");
                    write("Producto", row, picks[code]);
                    write("Cantidad", row, "2");
                    write("Largo (mm)", row, "1000");
                    write("Ancho (mm)", row, "1000");
                }
                const value = (sheetId, header, row) =>
                    getters.getEvaluatedCell({ sheetId, col: headerCol(sheetId, header), row }).value;
                await waitFor(
                    () =>
                        value(piecesId, "Planchas (calc.)", 1) === 0.5 &&
                        value(piecesId, "Costo de tableros (calc.)", 1) === 100 &&
                        value(piecesId, "Planchas (calc.)", 2) === "sin m² útiles" &&
                        value(typId, "Costo de materiales (calc.)", 1) === 100,
                    () =>
                        `Planchas ${value(piecesId, "Planchas (calc.)", 1)} / ` +
                        `${value(piecesId, "Costo de tableros (calc.)", 1)} / ` +
                        `${value(piecesId, "Planchas (calc.)", 2)} / ` +
                        `TIPOLOGIAS ${value(typId, "Costo de materiales (calc.)", 1)}`
                );
            },
        },
    ],
});

registry.category("web_tour.tours").add("al_construction_package_123_e3_admin", {
    steps: () => [
        openLastSheet,
        { trigger: ".o-sheet-list .o-sheet.active:contains('INICIO')" },
        { trigger: ".o-topbar-menu[data-id='file']", run: "click" },
        {
            content: "M123-14: administración ve las funciones nativas",
            trigger: ".o-menu .o-menu-item",
            run: () => {
                if (!fileItems().length) {
                    throw new Error("Administración no ve las funciones de Archivo");
                }
            },
        },
    ],
});
