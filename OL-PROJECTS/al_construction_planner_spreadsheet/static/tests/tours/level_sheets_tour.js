import { registry } from "@web/core/registry";

/**
 * Paquete 14 de CREVAL, CR-112 y CR-113: la ruta de la hoja de presupuesto por
 * niveles (filas, catálogo, bloque de ARMAR APU, precio cotizado, validar y
 * pasar) y la de la hoja de planificación (CRONOGRAMA: días, predecesora,
 * subpartida, PRESUPUESTO de solo consulta, validar).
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

function expect(value, wanted, message) {
    if (JSON.stringify(value) !== JSON.stringify(wanted)) {
        throw new Error(`${message}: ${JSON.stringify(value)} en vez de ${JSON.stringify(wanted)}`);
    }
}

/** Lectura y escritura por clave de columna y fila (la que ve la persona). */
function book() {
    const model = findModel(odoo.__WOWL_DEBUG__.root.__owl__);
    const getters = model.getters;
    const columns = {};
    const keys = getters.getSheetIdByName("_CLAVES");
    const cell = (col, row) => getters.getEvaluatedCell({ sheetId: keys, col, row }).value;
    for (let row = 1; row < getters.getNumberRows(keys); row++) {
        if (cell(0, row)) {
            (columns[cell(0, row)] ||= {})[String(cell(1, row)).replace("x:", "")] = cell(2, row) - 1;
        }
    }
    const at = (name, key, row) => ({
        sheetId: getters.getSheetIdByName(name), col: columns[name][key], row: row - 1,
    });
    return {
        model,
        get: (name, key, row) => getters.getEvaluatedCell(at(name, key, row)).value,
        shown: (name, key, row) => getters.getEvaluatedCell(at(name, key, row)).formattedValue,
        set: (name, row, values) => {
            for (const [key, content] of Object.entries(values)) {
                model.dispatch("UPDATE_CELL", { ...at(name, key, row), content });
            }
        },
        insert: (name, row) =>
            model.dispatch("ADD_COLUMNS_ROWS", {
                sheetId: getters.getSheetIdByName(name), sheetName: name, dimension: "ROW", base: row - 1,
                quantity: 1, position: "after",
            }),
        /** Texto del recurso en LISTAS, por su código. */
        inLists: (code) => {
            const sheetId = getters.getSheetIdByName("LISTAS");
            for (const id of Object.keys(getters.getCells(sheetId))) {
                const text = String(getters.getEvaluatedCell(getters.getCellPosition(id)).value);
                if (text.split(" · ").length === 4 && text.endsWith(` · ${code}`)) {
                    return text;
                }
            }
            throw new Error(`${code} no está en LISTAS`);
        },
        cellOf: (name, col, row) =>
            getters.getEvaluatedCell({ sheetId: getters.getSheetIdByName(name), col, row: row - 1 }).value,
    };
}

const open = (name) => ({
    trigger: "body",
    run: async () => {
        const env = odoo.__WOWL_DEBUG__.root.env;
        const [sheet] = await env.services.orm.searchRead(
            "documents.document", [["name", "=", name]], ["id"], { limit: 1 });
        await env.services.action.doAction({
            type: "ir.actions.client", tag: "action_open_spreadsheet",
            params: { spreadsheet_id: sheet.id },
        });
    },
});
const menu = (name) => [
    { trigger: ".o-topbar-menu:contains('Planificación de obra')", run: "click" },
    { trigger: `.o-menu-item[data-name='${name}']`, run: "click" },
];
const step = (content, run) => ({ content, trigger: "body", run });
const FULL = "Contrata a todo costo";
const OWN = "Personal propio";

registry.category("web_tour.tours").add("al_construction_level_budget", {
    steps: () => [
        open("Presupuesto por niveles (test)"),
        { trigger: ".o-sheet-list .o-sheet:contains('ARMAR APU')" },
        step("PRESUPUESTO por niveles, con subtotal y estado", () => {
            const { set, get, shown } = book();
            set("PRESUPUESTO", 3, { item: "01", name: "Arquitectura" });
            set("PRESUPUESTO", 4, { item: "01.01", name: "Tabiquería", start: "2026-12-01", end: "2027-01-15" });
            set("PRESUPUESTO", 5, { item: "01.01.01", name: "Tabique", uom: "Units", qty_real: "10", mode: OWN });
            expect(get("PRESUPUESTO", "state", 4), "Título", "Estado del título");
            expect(get("PRESUPUESTO", "state", 5), "Falta APU", "Estado de la partida");
            expect(shown("PRESUPUESTO", "start", 4).length, 10, "La fecha se ve como fecha");
            expect(shown("PRESUPUESTO", "name", 5), "      Tabique", "Sangría del nivel 3");
        }),
        step("Una fila insertada hereda fórmulas y suma en su título", () => {
            const { set, get, insert } = book();
            insert("PRESUPUESTO", 5);
            set("PRESUPUESTO", 6, {
                item: "01.01.02", name: "Instalación", uom: "Units", qty_real: "2", mode: FULL, unit_cost: "50",
            });
            expect(get("PRESUPUESTO", "state", 6), "OK", "Estado de la fila insertada");
            expect(get("PRESUPUESTO", "partial", 4), 100, "Subtotal de 01.01");
        }),
        step("ARMAR APU: el bloque calcula el costo unitario", () => {
            const { set, get, inLists } = book();
            expect(get("PRESUPUESTO", "state", 5), "Falta APU", "Antes del bloque");
            set("ARMAR APU", 3, { title: "01.01.01 · Tabique" });
            // Elegidos de la lista, aunque no estén todavía en INSUMOS.
            set("ARMAR APU", 4, { pick: inLists("TM-PLA"), qty: "0.5" });
            set("ARMAR APU", 5, { pick: inLists("TM-PAR"), qty: "2" });
            expect(get("ARMAR APU", "partial", 3), 24, "Costo unitario de la fila azul");
            expect(get("PRESUPUESTO", "unit_cost", 5), 24, "Costo unitario de la partida");
            expect(get("PRESUPUESTO", "state", 5), "OK", "Estado con APU");
        }),
        step("INSUMOS DEL PROYECTO: cantidad, y el precio cotizado llega al APU", () => {
            const { set, get } = book();
            expect(
                [get("INSUMOS DEL PROYECTO", "name", 3), get("INSUMOS DEL PROYECTO", "qty", 3)],
                ["[TM-PLA] Placa (test)", 5], "Primer insumo");
            set("INSUMOS DEL PROYECTO", 3, { quote: "30" });
            expect(get("PRESUPUESTO", "unit_cost", 5), 28, "Costo con el precio cotizado");
            set("INSUMOS DEL PROYECTO", 3, { quote: "" });
            expect(get("PRESUPUESTO", "unit_cost", 5), 24, "Costo con el precio vigente");
        }),
        step("INICIO: el total es el del pie y avisa del doble recargo", () => {
            const { model, cellOf } = book();
            const obra = model.getters.getSheetIdByName("OBRA");
            for (let row = 0; row < 30; row++) {
                const label = model.getters.getEvaluatedCell({ sheetId: obra, col: 0, row }).value;
                const content = { "Utilidad %": "12", "Margen por defecto %": "0", "Moneda": null }[label];
                if (content) {
                    model.dispatch("UPDATE_CELL", { sheetId: obra, col: 1, row, content });
                }
            }
            expect(cellOf("INICIO", 0, 6), "", "Sin margen no hay aviso");
            const { set } = book();
            set("PRESUPUESTO", 5, { margin_pct: "25" });
            expect(String(cellOf("INICIO", 0, 6)).includes("se recarga dos veces"), true, "Aviso de doble recargo");
        }),
        ...menu("construction_budget_sale_pass"),
        // El aviso, otra vez antes de enviar.
        { trigger: ".modal:contains('se recarga dos veces') .btn-primary", run: "click" },
        { trigger: ".modal [name='accept_warnings'] input, .modal button[name='action_import']" },
        step("Aceptar los avisos, si los hay", async () => {
            document.querySelector(".modal [name='accept_warnings'] input")?.click();
        }),
        { trigger: ".modal button[name='action_import']:visible:enabled", run: "click" },
        { trigger: ".modal:contains('costo directo (a costo)')" },
    ],
});

registry.category("web_tour.tours").add("al_construction_level_plan", {
    steps: () => [
        open("Planificación con cronograma (test)"),
        // Se arma sola al abrirla.
        { trigger: ".o-sheet-list .o-sheet:contains('CRONOGRAMA')", timeout: 60000 },
        step("Los títulos y las partidas de la venta", () => {
            const { get, model } = book();
            const items = Array.from({ length: 11 }, (_x, index) => get("CRONOGRAMA", "item", index + 2));
            expect(items[2], "01.01.01", "Primera partida");
            expect(items[10], "03.01.01", "Última partida");
            expect(get("CRONOGRAMA", "state", 12), "Falta fecha", "Estado sin fechas");
            expect(model.getters.getSheetName(model.getters.getSheetIds()[0]), "INICIO", "Primera pestaña");
        }),
        step("Días, inicio fijo y predecesora calculan inicio y fin", () => {
            const { set, get } = book();
            set("CRONOGRAMA", 4, { fixed: "2026-12-01", days: "5", partner: "Contratista (test)" });
            set("CRONOGRAMA", 6, { pred: "01.01.01", days: "3", partner: "Contratista (test)" });
            expect(get("CRONOGRAMA", "start", 6) > get("CRONOGRAMA", "end", 4), true,
                "La siguiente empieza después de su predecesora");
            expect(get("CRONOGRAMA", "start", 6) - get("CRONOGRAMA", "end", 4) <= 4, true,
                "En el día hábil siguiente");
            set("CRONOGRAMA", 4, { pred: "01.02.01" });
            expect(get("CRONOGRAMA", "state", 4), "Predecesora no está arriba", "Predecesora de abajo");
            set("CRONOGRAMA", 4, { pred: "" });
        }),
        step("Elegir la partida 01.01.01", () => {
            const { model } = book();
            model.dispatch("ACTIVATE_SHEET", {
                sheetIdFrom: model.getters.getActiveSheetId(),
                sheetIdTo: model.getters.getSheetIdByName("CRONOGRAMA"),
            });
            model.selection.selectCell(2, 3);
        }),
        { trigger: ".o-topbar-menu:contains('Insertar')", run: "click" },
        { trigger: ".o-menu-item[data-name='construction_schedule_inside']", run: "click" },
        step("La subpartida calcula sus fechas y sale en CONTROL", () => {
            const { set, get } = book();
            expect(get("CRONOGRAMA", "item", 5), "01.01.01.01", "Ítem de la subpartida");
            set("CRONOGRAMA", 5, { name: "Estructura (test)", fixed: "2026-12-01", days: "4", site_qty: "180" });
            expect(get("CRONOGRAMA", "origin", 5), "Obra", "Origen");
            expect(get("CRONOGRAMA", "end", 5) > get("CRONOGRAMA", "start", 5), true, "Fechas");
            expect(get("CRONOGRAMA", "end", 4), get("CRONOGRAMA", "end", 5), "La partida termina con ella");
            expect(get("CONTROL", "state", 6), "Subpartida", "CONTROL");
        }),
        step("PRESUPUESTO es solo de consulta", () => {
            const { set, get } = book();
            set("PRESUPUESTO", 5, { qty_real: "999" });
            expect(get("PRESUPUESTO", "qty_real", 5), 180, "Metrado vendido");
        }),
        { trigger: ".o_notification:contains('solo de consulta')" },
        ...menu("construction_budget_plan_bring"),
        { trigger: ".o_construction_bring_preview:contains('CRONOGRAMA')" },
        { trigger: ".o_construction_bring_confirm", run: "click" },
        { trigger: ".o_notification:contains('Traer la venta (versión anterior guardada)')" },
        step("Lo escrito por el residente sigue", () => {
            const { get } = book();
            expect(get("CRONOGRAMA", "name", 5), "Estructura (test)", "Subpartida");
            expect(get("CRONOGRAMA", "days", 5), 4, "Días");
        }),
    ],
});
