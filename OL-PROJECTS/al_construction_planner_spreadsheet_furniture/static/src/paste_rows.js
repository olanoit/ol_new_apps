/**
 * Paquete 1.23, M123-04: capacidad de filas y pegado por bloques en las hojas
 * de mobiliario (planificación y venta).
 *
 * - El pegado del plugin común (``paste_blocks.js``) llega aquí por su gancho:
 *   si el bloque no cabe en las filas con fórmulas, la hoja de planificación
 *   ofrece ampliar antes de pegar; la de venta pide «Ampliar filas…». Sin
 *   ampliar no se pega nada.
 * - Un pegado de más de 50 filas y la ampliación guardan antes una versión.
 * - El aviso dice las filas escritas y las calculadas.
 * - Las filas que agrega la hoja («Agregar filas» al pie) reciben sus fórmulas
 *   en la planificación; en la venta se avisa que use «Ampliar filas…».
 */
import { _t } from "@web/core/l10n/translation";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { pasteHooks } from "@al_construction_planner_spreadsheet/paste_blocks";
import { ensureCapacity } from "./sheet_import";

export const LARGE_PASTE = 50;
// Hojas que se están ampliando: sus filas nuevas no cuentan como agregadas a
// mano (el menú y el montaje usan entornos distintos; el modelo es el mismo).
const growing = new WeakSet();

/** Primera columna calculada de la pestaña, o -1. */
function firstFormulaColumn(getters, sheetId, isFormulaColumn) {
    const cols = getters.getNumberCols(sheetId);
    for (let col = 0; col < cols; col++) {
        if (isFormulaColumn(col)) {
            return col;
        }
    }
    return -1;
}

/** Filas del bloque con su fórmula en la primera columna calculada. */
export function calculatedRows(getters, sheetId, top, rows, col) {
    if (col < 0) {
        return null;
    }
    let count = 0;
    for (let row = top; row < top + rows; row++) {
        if (getters.getCell({ sheetId, col, row })?.isFormula) {
            count++;
        }
    }
    return count;
}

function ask(env, text) {
    return new Promise((resolve) => {
        env.constructionDialog(ConfirmationDialog, {
            title: _t("Ampliar y pegar"),
            body: text,
            confirmLabel: _t("Ampliar y pegar"),
            confirm: () => resolve(true),
            cancel: () => resolve(false),
        });
    });
}

/** Amplía sin que las filas nuevas cuenten como agregadas a mano. */
async function grow(env, rows) {
    growing.add(env.model);
    try {
        return await ensureCapacity(env, rows);
    } finally {
        growing.delete(env.model);
    }
}

/**
 * El pegado de la hoja de mobiliario. ``env`` es el de la acción con el
 * ``model`` de la hoja; ``kind`` es «sale» o «furniture».
 */
export async function furniturePaste(env, kind, paste) {
    const { model } = env;
    const getters = model.getters;
    const { sheetId, zone, rows, isFormulaColumn, write } = paste;
    const sheetName = getters.getSheetName(sheetId);
    const formulaCol = firstFormulaColumn(getters, sheetId, isFormulaColumn);
    const capacity = env.constructionSheetRows ? env.constructionSheetRows() : 0;
    // Filas de datos que pide el bloque (la fila 1 es el encabezado).
    const needed = zone.top + rows;
    if (formulaCol >= 0 && capacity && needed > capacity) {
        const free = Math.max(0, capacity - zone.top + 1);
        if (kind === "sale") {
            env.constructionNotify(
                _t(
                    "El bloque tiene %(rows)s filas y la pestaña admite %(free)s más: amplíe con Planificación de obra › Ampliar filas… y vuelva a pegar. No se pegó nada.",
                    { rows, free }
                ),
                "warning"
            );
            return;
        }
        const target = Math.ceil(needed * 1.1);
        const accepted = await ask(
            env,
            _t(
                "El bloque tiene %(rows)s filas y la pestaña admite %(free)s más. ¿Ampliar a %(target)s y pegar?",
                { rows, free, target }
            )
        );
        if (!accepted) {
            env.constructionNotify(_t("No se pegó nada."), "warning");
            return;
        }
        await env.constructionCall(
            "construction_version_before",
            _t("Antes de pegar %(rows)s filas en %(sheet)s", { rows, sheet: sheetName })
        );
        const done = await grow(env, needed);
        if (!done) {
            return;
        }
    } else if (rows > LARGE_PASTE) {
        await env.constructionCall(
            "construction_version_before",
            _t("Antes de pegar %(rows)s filas en %(sheet)s", { rows, sheet: sheetName })
        );
    }
    if (getters.getNumberRows(sheetId) < needed) {
        // Pestaña sin columnas calculadas: solo faltan filas.
        model.dispatch("ADD_COLUMNS_ROWS", {
            sheetId,
            sheetName,
            dimension: "ROW",
            base: getters.getNumberRows(sheetId) - 1,
            quantity: needed - getters.getNumberRows(sheetId),
            position: "after",
        });
    }
    const result = write();
    const calculated = calculatedRows(getters, sheetId, zone.top, rows, formulaCol);
    let text = _t("Pegado: %(rows)s filas en %(from)s–%(to)s", result);
    if (calculated !== null) {
        text += " · " + _t("%s calculadas", calculated);
    }
    if (result.skipped) {
        text += " · " + _t("se saltaron las columnas calculadas");
    }
    env.constructionNotify(text, calculated !== null && calculated < rows ? "warning" : "info");
}

/**
 * Filas agregadas al pie de una pestaña de datos (M123-04, punto 4): la
 * planificación las amplía con sus fórmulas; la venta avisa.
 */
function watchAddedRows(env, kind) {
    const { model } = env;
    let added = null;
    model.on("command-dispatched", null, ({ type, ...cmd }) => {
        if (
            type === "ADD_COLUMNS_ROWS" &&
            cmd.dimension === "ROW" &&
            !growing.has(model) &&
            cmd.position === "after"
        ) {
            added = cmd;
        }
    });
    model.on("command-finalized", null, () => {
        if (!added) {
            return;
        }
        const cmd = added;
        added = null;
        const getters = model.getters;
        const sheetId = cmd.sheetId;
        if (!getters.tryGetSheet(sheetId)) {
            return;
        }
        const header = [];
        for (let col = 0; col < getters.getNumberCols(sheetId); col++) {
            header.push(String(getters.getEvaluatedCell({ sheetId, col, row: 0 }).value || ""));
        }
        if (!header.some((text) => text.includes("(calc"))) {
            return;
        }
        const capacity = env.constructionSheetRows ? env.constructionSheetRows() : 0;
        const total = getters.getNumberRows(sheetId) - 1;
        if (!capacity || total <= capacity) {
            return;
        }
        if (kind === "sale") {
            // La hoja de venta se amplía rehaciéndola: se avisa, no se borra
            // nada (las filas pueden venir de un proceso de la hoja).
            env.constructionNotify(
                _t("Las filas después de la %s no tienen fórmulas: amplíe con Planificación de obra › Ampliar filas…", capacity + 1),
                "warning"
            );
            return;
        }
        Promise.resolve().then(async () => {
            await env.constructionCall(
                "construction_version_before",
                _t("Antes de ampliar la hoja a %s filas", total)
            );
            await grow(env, total);
        });
    });
}

/** Registra el pegado y las filas nuevas de la hoja abierta. */
export function setupFurnitureRows(env, kind) {
    pasteHooks.set(env.model.getters, (paste) => furniturePaste(env, kind, paste));
    watchAddedRows(env, kind);
}

/** «Ampliar filas…» de la hoja de planificación (M123-04, punto 3). */
export async function growPlanning(env, more = 300) {
    const current = env.constructionSheetRows();
    const target = current + more;
    await env.constructionCall(
        "construction_version_before",
        _t("Antes de ampliar la hoja a %s filas", target)
    );
    if (await grow(env, target)) {
        env.constructionNotify(_t("La hoja tiene %s filas con fórmulas.", env.constructionSheetRows()));
    }
}
