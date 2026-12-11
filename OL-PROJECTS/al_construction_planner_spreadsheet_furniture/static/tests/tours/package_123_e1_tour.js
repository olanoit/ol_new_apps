import { registry } from "@web/core/registry";

/**
 * Paquete 1.23, entrega 1, con Oficina Técnica:
 * - M123-01: en OBRA, «25/10/2026» y «01/02/2027» se leen como fecha (dd/mm/aaaa
 *   de la compañía), aunque el usuario tenga otro idioma;
 * - M123-02: INICIO no muestra #NAME? y un cambio después de validar devuelve el
 *   paso «Validar y enviar» a «Falta».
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

function sheetModel() {
    const model = findModel(odoo.__WOWL_DEBUG__.root.__owl__);
    if (!model) {
        throw new Error("No se encontró la hoja abierta");
    }
    return model;
}

function evaluated(sheet, col, row) {
    const model = sheetModel();
    const sheetId = model.getters.getSheetIdByName(sheet);
    return model.getters.getEvaluatedCell({ sheetId, col, row }).value;
}

function write(sheet, col, row, content) {
    const model = sheetModel();
    const sheetId = model.getters.getSheetIdByName(sheet);
    model.dispatch("UPDATE_CELL", { sheetId, col, row, content });
}

function obraRow(label) {
    for (let row = 1; row < 40; row++) {
        if (evaluated("OBRA", 0, row) === label) {
            return row;
        }
    }
    throw new Error(`OBRA sin la fila ${label}`);
}

async function waitFor(check, message) {
    for (let attempt = 0; attempt < 60; attempt++) {
        if (check()) {
            return;
        }
        await new Promise((resolve) => setTimeout(resolve, 250));
    }
    console.error(message());
    throw new Error(message());
}

registry.category("web_tour.tours").add("al_construction_package_123_e1", {
    steps: () => [
        {
            trigger: ".o_action_manager",
            run: async () => {
                const env = odoo.__WOWL_DEBUG__.root.env;
                const [sheet] = await env.services.orm.searchRead(
                    "documents.document",
                    [["construction_sheet_kind", "=", "furniture"]],
                    ["id"],
                    { limit: 1, order: "id desc" }
                );
                await env.services.action.doAction({
                    type: "ir.actions.client",
                    tag: "action_open_spreadsheet",
                    params: { spreadsheet_id: sheet.id },
                });
            },
        },
        { trigger: ".o-sheet-list .o-sheet.active:contains('INICIO')" },
        {
            trigger: ".o_action_manager",
            run: async () => {
                // M123-02, punto 1: ninguna celda de la ruta muestra un error.
                await waitFor(
                    () => {
                        for (let row = 11; row <= 18; row++) {
                            for (const col of [3, 4]) {
                                if (String(evaluated("INICIO", col, row) ?? "").startsWith("#")) {
                                    return false;
                                }
                            }
                        }
                        return true;
                    },
                    () => {
                        const bad = [];
                        for (let row = 11; row <= 18; row++) {
                            for (const col of [3, 4]) {
                                const v = String(evaluated("INICIO", col, row) ?? "");
                                if (v.startsWith("#")) {
                                    const model = sheetModel();
                                    const sheetId = model.getters.getSheetIdByName("INICIO");
                                    const cell = model.getters.getEvaluatedCell({ sheetId, col, row });
                                    bad.push(`${"ABCDE"[col]}${row + 1}=${v} ${cell.message || ""}`);
                                }
                            }
                        }
                        return `INICIO muestra un error en la ruta: ${bad.join(" | ")}`;
                    }
                );
            },
            timeout: 30000,
        },
        {
            trigger: ".o_action_manager",
            run: async () => {
                // M123-01: fechas dd/mm con día mayor y menor que 12.
                const start = obraRow("Inicio");
                write("OBRA", 1, start, "25/10/2026");
                write("OBRA", 1, obraRow("Fin"), "01/02/2027");
                await waitFor(
                    () =>
                        evaluated("OBRA", 1, start) === 46320 &&
                        evaluated("OBRA", 1, obraRow("Fin")) === 46419,
                    () =>
                        `Fechas: ${evaluated("OBRA", 1, start)} y ${evaluated("OBRA", 1, obraRow("Fin"))}`
                );
            },
            timeout: 30000,
        },
        {
            trigger: ".o_action_manager",
            run: async () => {
                // M123-02, punto 3: validar y después cambiar la hoja.
                write("ERRORES", 0, 0, "Validada el 07/12/2026 10:00 · 0 errores · 0 avisos");
                write("TIPOLOGIAS", 1, 1, "Cocina cambiada después de validar");
                await waitFor(
                    () =>
                        String(evaluated("ERRORES", 0, 0)).startsWith("Cambios") &&
                        evaluated("INICIO", 3, 18) === "Falta",
                    () =>
                        `ERRORES!A1: ${evaluated("ERRORES", 0, 0)} · INICIO!D19: ${evaluated("INICIO", 3, 18)}`
                );
            },
            timeout: 30000,
        },
    ],
});
