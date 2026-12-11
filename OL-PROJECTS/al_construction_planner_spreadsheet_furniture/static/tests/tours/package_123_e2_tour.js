import { registry } from "@web/core/registry";

/** Odoo 20: la celda con fórmula no trae content; se pide su fórmula. */
function writtenContent(getters, position) {
    const cell = getters.getCell(position);
    return cell?.isFormula ? cell.compiledFormula.toFormulaString(getters) : cell?.content;
}

/**
 * Paquete 1.23, entrega 2, M123-04, con Oficina Técnica: Ctrl+V de un bloque
 * mayor que la pestaña (ofrece ampliar y pega con fórmulas) y Ctrl+V en
 * VARIANTES A2 sin el error de panel inmovilizado.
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

function select(name, col, row) {
    const model = sheetModel();
    const sheetId = model.getters.getSheetIdByName(name);
    model.dispatch("ACTIVATE_SHEET", {
        sheetIdFrom: model.getters.getActiveSheetId(),
        sheetIdTo: sheetId,
    });
    model.selection.selectCell(col, row);
    return sheetId;
}

/** Ctrl+V del texto en la celda seleccionada, como el del navegador. */
function pasteText(text) {
    const grid = document.querySelector(".o-grid");
    const focusable = grid.querySelector("[tabindex], textarea, [contenteditable]") || grid;
    focusable.focus();
    const data = new DataTransfer();
    data.setData("text/plain", text);
    document.body.dispatchEvent(
        new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true })
    );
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

const ROWS = 30;

registry.category("web_tour.tours").add("al_construction_package_123_e2", {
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
            content: "Pegar en VARIANTES A2 (panel inmovilizado)",
            trigger: "body",
            run: () => {
                select("VARIANTES", 0, 1);
                pasteText("G1\tPiso 2\t201\tCocina");
            },
        },
        { trigger: ".o_notification:contains('Pegado: 1 filas')" },
        {
            content: "Sin el error de panel inmovilizado",
            trigger: "body",
            run: () => {
                const text = document.body.innerText;
                if (/inmovilizado|frozen pane/i.test(text) || document.querySelector(".o_error_dialog")) {
                    throw new Error("La hoja mostró el error de panel inmovilizado");
                }
            },
        },
        {
            content: "Pegar en BOM un bloque mayor que la pestaña",
            trigger: "body",
            run: () => {
                select("BOM", 0, 1);
                const lines = [];
                for (let index = 1; index <= ROWS; index++) {
                    lines.push(`C01\tMB${String(index).padStart(2, "0")}`);
                }
                pasteText(lines.join("\n"));
            },
        },
        { trigger: ".modal:contains('¿Ampliar a')" },
        { trigger: ".modal .modal-footer .btn-primary", run: "click" },
        {
            trigger: `.o_notification:contains('Pegado: ${ROWS} filas'):contains('${ROWS} calculadas')`,
            timeout: 30000,
        },
        {
            content: "Cada fila pegada tiene su fórmula",
            trigger: "body",
            run: () => {
                const model = sheetModel();
                const sheetId = model.getters.getSheetIdByName("BOM");
                const cost = headerCol(sheetId, "Costo de la línea (calc.)");
                for (let row = 1; row <= ROWS; row++) {
                    const typology = model.getters.getEvaluatedCell({ sheetId, col: 0, row }).value;
                    if (typology !== "C01") {
                        throw new Error(`BOM fila ${row + 1}: ${typology}`);
                    }
                    if (!model.getters.getCell({ sheetId, col: cost, row })?.isFormula) {
                        throw new Error(`BOM fila ${row + 1} sin fórmula de costo`);
                    }
                }
            },
        },
    ],
});

async function waitFor(check, message) {
    for (let attempt = 0; attempt < 120; attempt++) {
        if (check()) {
            return;
        }
        await new Promise((resolve) => setTimeout(resolve, 250));
    }
    throw new Error(message());
}

function cellContent(sheetId, col, row) {
    return writtenContent(sheetModel().getters, { sheetId, col, row }) || "";
}

/**
 * M123-05: el producto por nombre, la categoría por su último nivel, el
 * tablero propuesto en ACABADOS DE OBRA y «Material actual» desde la celda.
 */
registry.category("web_tour.tours").add("al_construction_package_123_e2_pick", {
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
            content: "Producto por nombre y categoría por su último nivel",
            trigger: "body",
            timeout: 40000,
            run: async () => {
                const model = sheetModel();
                const refId = model.getters.getSheetIdByName("REFERENCIAS");
                let refRow = -1;
                await waitFor(
                    () => {
                        for (let row = 2; row < model.getters.getNumberRows(refId); row++) {
                            if (model.getters.getEvaluatedCell({ sheetId: refId, col: 10, row }).value === "3105983") {
                                refRow = row;
                                return true;
                            }
                        }
                        return false;
                    },
                    () => "REFERENCIAS sin el producto 3105983"
                );
                const pick = model.getters.getEvaluatedCell({ sheetId: refId, col: 15, row: refRow }).value;
                const short = model.getters.getEvaluatedCell({ sheetId: refId, col: 14, row: refRow }).value;
                const sheetId = select("BOM", 0, 1);
                const product = headerCol(sheetId, "Producto");
                const category = headerCol(sheetId, "Categoría");
                model.dispatch("UPDATE_CELL", { sheetId, col: product, row: 1, content: "TORNILLOS 4X50 LECCO" });
                model.dispatch("UPDATE_CELL", { sheetId, col: category, row: 1, content: String(short).split(" / ").pop() });
                await waitFor(
                    () => cellContent(sheetId, product, 1) === pick && cellContent(sheetId, category, 1) === short,
                    () => `BOM: ${cellContent(sheetId, product, 1)} | ${cellContent(sheetId, category, 1)} ≠ ${pick} | ${short}`
                );
                if (!String(pick).endsWith(" · 3105983")) {
                    throw new Error(`Formato de la lista: ${pick}`);
                }
                // ACABADOS DE OBRA: el tablero propuesto es el material de referencia.
                const finishId = model.getters.getSheetIdByName("ACABADOS DE OBRA");
                const material = headerCol(finishId, "Material de referencia (calc.)");
                const board = headerCol(finishId, "Tablero");
                model.dispatch("UPDATE_CELL", { sheetId: finishId, col: 0, row: 1, content: "STD" });
                model.dispatch("UPDATE_CELL", { sheetId: finishId, col: material, row: 1, content: "TORNILLOS 4X50 LECCO" });
                await waitFor(
                    () => cellContent(finishId, board, 1) === pick,
                    () => `Tablero propuesto: ${cellContent(finishId, board, 1)}`
                );
                select("BOM", product, 1);
            },
        },
        {
            trigger: ".o-topbar-menu:contains('Planificación de obra')",
            run: "click",
        },
        { trigger: ".o-menu-item[data-name='construction_furniture_panel']", run: "click" },
        {
            content: "«Material actual» toma la celda seleccionada",
            trigger: ".o-al-planning input[placeholder='Material actual']",
            run: () => {
                const input = document.querySelector(".o-al-planning input[placeholder='Material actual']");
                if (!input.value.endsWith(" · 3105983")) {
                    throw new Error(`Material actual: ${input.value}`);
                }
            },
        },
    ],
});

/**
 * M123-07: restaurar una versión de la hoja de venta con METRADO lleno deja
 * METRADO igual, celda por celda, a la versión.
 */
function metradoContents() {
    const model = sheetModel();
    const sheetId = model.getters.getSheetIdByName("METRADO");
    const rows = [];
    for (let row = 0; row < 8; row++) {
        const values = [];
        for (let col = 0; col < model.getters.getNumberCols(sheetId); col++) {
            values.push(writtenContent(model.getters, { sheetId, col, row }) ?? "");
        }
        rows.push(values);
    }
    return rows;
}

registry.category("web_tour.tours").add("al_construction_package_123_e2_restore", {
    steps: () => [
        {
            trigger: ".o_action_manager",
            run: async () => {
                const env = odoo.__WOWL_DEBUG__.root.env;
                const [sheet] = await env.services.orm.searchRead(
                    "documents.document",
                    [["construction_sheet_kind", "=", "sale"], ["construction_source_id", "=", false]],
                    ["id"],
                    { limit: 1, order: "id desc" }
                );
                window.__m123SaleSheet = sheet.id;
                await env.services.action.doAction({
                    type: "ir.actions.client",
                    tag: "action_open_spreadsheet",
                    params: { spreadsheet_id: sheet.id },
                });
            },
        },
        { trigger: ".o-sheet-list .o-sheet:contains('METRADO')" },
        {
            content: "METRADO lleno y una versión guardada",
            trigger: "body",
            // Odoo 20: el libro tarda más en recalcular; las escrituras van en lote.
            timeout: 60000,
            run: async () => {
                const model = sheetModel();
                const sheetId = select("METRADO", 0, 1);
                const values = [
                    ["C01", "Cocina 01", "Cocina", "Mueble bajo", "4.2"],
                    ["C01", "Cocina 01", "Cocina", "Mueble alto", "3.1"],
                    ["CL01", "Closet 01", "Closet", "Closet", "2.4"],
                ];
                const cols = ["Tipología", "Nombre", "Partida", "Ítem de la obra", "Medida del detalle"].map(
                    (text) => headerCol(sheetId, text)
                );
                const commands = [];
                values.forEach((row, offset) =>
                    row.forEach((content, index) =>
                        commands.push(["UPDATE_CELL", { sheetId, col: cols[index], row: offset + 1, content }])
                    )
                );
                odoo.loader.modules.get("@al_construction_planner_spreadsheet/send_to_planner")
                    .dispatchBatch(model, commands);
                await new Promise((resolve) => setTimeout(resolve, 1500));
                window.__m123Metrado = metradoContents();
                await odoo.__WOWL_DEBUG__.root.env.services.orm.call(
                    "documents.document",
                    "construction_version_before",
                    [[window.__m123SaleSheet], "Antes de la prueba 1.23"]
                );
                model.dispatch("UPDATE_CELL", { sheetId, col: cols[0], row: 1, content: "C99" });
                model.dispatch("UPDATE_CELL", { sheetId, col: cols[4], row: 2, content: "" });
                await new Promise((resolve) => setTimeout(resolve, 500));
            },
        },
        { trigger: ".o-topbar-menu:contains('Hoja de venta')", run: "click" },
        { trigger: ".o-menu-item[data-name='construction_sale_restore']", run: "click" },
        { trigger: ".modal .o_construction_restore_pick", run: "click" },
        { trigger: ".modal .o_construction_restore_confirm:not([disabled])", run: "click" },
        {
            content: "METRADO igual a la versión, celda por celda",
            trigger: "body",
            timeout: 30000,
            run: async () => {
                const expected = JSON.stringify(window.__m123Metrado);
                await waitFor(
                    () => JSON.stringify(metradoContents()) === expected,
                    () => {
                        const now = metradoContents();
                        const diffs = [];
                        window.__m123Metrado.forEach((row, r) =>
                            row.forEach((value, c) => {
                                if (String(now[r][c]) !== String(value)) {
                                    diffs.push(`${r + 1}:${c + 1} ${value} ≠ ${now[r][c]}`);
                                }
                            })
                        );
                        return `METRADO difiere: ${diffs.slice(0, 8).join(" | ")}`;
                    }
                );
            },
        },
    ],
});
