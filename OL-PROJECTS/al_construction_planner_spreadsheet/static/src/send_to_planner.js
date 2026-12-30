import { helpers, registries, UIPlugin } from "@odoo/o-spreadsheet";
import { useSubEnv } from "@odoo/owl";
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

const { coreViewsPluginRegistry, corePluginRegistry, featurePluginRegistry, topbarMenuRegistry } =
    registries;

const BATCH_COMMAND = "AL_CONSTRUCTION_BATCH";
const BATCH_SIZE = 2000;
// M117-08: desde aquí un lote recalcula el libro una vez, al terminar. Celda por
// celda, la hoja actualiza sus dependencias y recalcula cada búsqueda que mira esas
// columnas: con las fórmulas de 1,500 filas, cada lote tardaba minutos.
const FULL_EVALUATION_FROM = 200;

/**
 * Agrupa muchos comandos en una sola revisión de la hoja: cada dispatch
 * suelto es una revisión que viaja sola al servidor, y una importación de
 * miles de celdas no terminaba de guardarse (paquete 1.13, M113-04).
 */
class ConstructionBatchPlugin extends UIPlugin {
    handle(cmd) {
        if (cmd.type === BATCH_COMMAND) {
            if (cmd.commands.length >= FULL_EVALUATION_FROM) {
                this.dispatch("EVALUATE_CELLS", { cellIds: [] });
            }
            for (const [type, payload] of cmd.commands) {
                const result = this.dispatch(type, payload);
                // Las reglas y las tablas se rechazan sin aviso si llegan mal.
                if (type !== "UPDATE_CELL" && !result.isSuccessful) {
                    console.warn(`La hoja rechazó ${type}:`, result.reasons);
                }
            }
        }
    }
}
featurePluginRegistry.add("al_construction_batch", ConstructionBatchPlugin);

/**
 * M117-08: cada regla nueva de validación copia y recalcula todas las reglas de la
 * pestaña para quitarles lo que se solape. BOM y PIEZAS llevan tres reglas por fila:
 * con 1,700 filas son 10,000 reglas y varios minutos, también al reabrir la hoja. Sin
 * solape no hay nada que quitar, y el resultado es el mismo sin esa copia.
 */
patch(corePluginRegistry.get("dataValidation").prototype, {
    removeRangesFromRules(sheetId, ranges, rules, editingRuleId) {
        const overlaps = rules.some(
            (rule) =>
                rule.id !== editingRuleId &&
                rule.ranges.some((one) =>
                    ranges.some((other) => helpers.overlap(one.zone, other.zone))
                )
        );
        return overlaps
            ? super.removeRangesFromRules(sheetId, ranges, rules, editingRuleId)
            : [...rules];
    },
});

/**
 * Evaluación aplazada: entre ``deferEvaluation`` y ``resumeEvaluation`` la hoja no
 * evalúa al cerrar cada comando o lote; ``resumeEvaluation`` evalúa una sola vez
 * todo lo pendiente. Si algo pidió rehacer las dependencias (filas nuevas, tablas,
 * tablas dinámicas), evalúa el libro entero; si no, solo las celdas escritas y las
 * que dependen de ellas, juntas. Ampliar la hoja de mobiliario a 1,650 filas
 * escribe unas 66,000 fórmulas: evaluarlas mientras se escriben costaba unos 30 s
 * de más. Importar 1,500 filas en una hoja ya ampliada volvía a calcular, en cada
 * lote de 2,000 celdas, las fórmulas que miran columnas enteras.
 *
 * Mientras tanto, ``getEvaluatedCell`` devuelve los valores de antes: quien
 * aplaza no lee valores de lo que acaba de escribir ni de filas que se movieron.
 */
patch(coreViewsPluginRegistry.get("evaluation").prototype, {
    beforeHandle(cmd) {
        patchSpreadInvalidation(this.evaluator);
        if (cmd.type === BATCH_COMMAND) {
            if (cmd.defer) {
                this.alDeferred = true;
            } else if (cmd.resume) {
                this.alDeferred = false;
            }
        }
        super.beforeHandle(cmd);
    },
    finalize() {
        if (!this.alDeferred) {
            super.finalize();
        }
    },
});

/**
 * Celdas que dependen de lo que derramó una fórmula de matriz. La hoja de Odoo 19
 * copia en cada derrame el conjunto de celdas pendientes y lo vuelve a agregar
 * entero: con 3,300 listas de _LISTAS que derraman (categorías, productos y
 * módulos de cada fila de PIEZAS y BOM), unos 10 s de cada recálculo completo de
 * la hoja de mobiliario. Aquí se agregan solo las celdas nuevas; las pendientes
 * ya se van a calcular. Reemplazo sin ``super()``: ARQUITECTURA_COMUN, sección 7.
 */
let spreadPatched = false;
const inside = (small, big) =>
    small.left >= big.left &&
    small.right <= big.right &&
    small.top >= big.top &&
    small.bottom <= big.bottom;
function patchSpreadInvalidation(evaluator) {
    const proto = evaluator && Object.getPrototypeOf(evaluator);
    if (spreadPatched || !proto || typeof proto.invalidatePositionsDependingOnSpread !== "function") {
        return;
    }
    spreadPatched = true;
    proto.invalidatePositionsDependingOnSpread = function (sheetId, resultZone) {
        const { top, left, bottom, right } = resultZone;
        // La zona derramada sin su primera celda (la de la fórmula).
        const start = [];
        if (bottom > top) {
            start.push({ sheetId, zone: { top: top + 1, bottom, left, right: left } });
        }
        if (right > left) {
            start.push({ sheetId, zone: { top, bottom, left: left + 1, right } });
        }
        if (!start.length) {
            return;
        }
        const graph = this.formulaDependencies();
        const pending = this.nextRangesToUpdate;
        const seen = [...start];
        const isSeen = (range) =>
            seen.some(
                (other) =>
other.sheetId === range.sheetId && inside(range.zone, other.zone)
            );
        const found = [];
        const queue = [...start];
        while (queue.length) {
            for (const range of graph.rTree.search(queue.pop())) {
                if (isSeen(range) || pending.has(range)) {
                    continue;
                }
                seen.push(range);
                queue.push(range);
                if (!(range.sheetId === sheetId && inside(range.zone, resultZone))) {
                    found.push(range);
                }
            }
        }
        pending.addMany(found);
    };
}

/** Despacha ``commands`` ([tipo, datos]) en revisiones de 2 000 comandos. */
export function dispatchBatch(model, commands) {
    for (let start = 0; start < commands.length; start += BATCH_SIZE) {
        model.dispatch(BATCH_COMMAND, { commands: commands.slice(start, start + BATCH_SIZE) });
    }
}

// Aplazamientos abiertos por modelo: uno dentro de otro no evalúa al cerrar.
const deferrals = new WeakMap();

/** Abre una escritura aplazada; se cierra siempre con ``resumeEvaluation``. */
export function deferEvaluation(model) {
    deferrals.set(model, (deferrals.get(model) || 0) + 1);
    model.dispatch(BATCH_COMMAND, { commands: [], defer: true });
}

/**
 * Cierra una escritura aplazada: despacha ``commands`` en un solo lote (pocos:
 * tablas, tablas dinámicas) y, si era la última abierta, evalúa el libro una vez.
 */
export function resumeEvaluation(model, commands = []) {
    const depth = Math.max(0, (deferrals.get(model) || 1) - 1);
    deferrals.set(model, depth);
    model.dispatch(BATCH_COMMAND, { commands, defer: depth > 0, resume: depth === 0 });
}

export const KEYS_SHEET = "_CLAVES";
export const ERRORS_SHEET = "ERRORES";

const isEmpty = (value) => value === null || value === undefined || value === "";

/**
 * Última fila (0 = la primera) con algún valor en la pestaña, leyendo solo
 * las celdas que existen (paquete 1.13, M113-02): una hoja de 8 000 filas
 * con fórmulas vacías no se recorre entera.
 */
export function lastDataRow(getters, sheetId) {
    let last = -1;
    for (const cellId of Object.keys(getters.getCells(sheetId))) {
        const position = getters.getCellPosition(cellId);
        if (position.row <= last) {
            continue;
        }
        if (!isEmpty(getters.getEvaluatedCell(position).value)) {
            last = position.row;
        }
    }
    return last;
}

/**
 * Valores calculados de las pestañas de la hoja, fila por fila, sin las filas
 * vacías del final. Con ``names``, solo esas pestañas (M113-02: el envío no
 * lleva REFERENCIAS, _LISTAS ni RESUMEN).
 */
export function collectSheets(model, names = null) {
    const getters = model.getters;
    const sheets = {};
    for (const sheetId of getters.getSheetIds()) {
        const name = getters.getSheetName(sheetId);
        if (names && !names.includes(name)) {
            continue;
        }
        const zone = getters.getSheetZone(sheetId);
        const bottom = Math.min(zone.bottom, lastDataRow(getters, sheetId));
        const rows = [];
        for (let row = zone.top; row <= bottom; row++) {
            const values = [];
            for (let col = zone.left; col <= zone.right; col++) {
                const value = getters.getEvaluatedCell({ sheetId, col, row }).value;
                values.push(isEmpty(value) ? "" : value);
            }
            while (values.length && values[values.length - 1] === "") {
                values.pop();
            }
            rows.push(values);
        }
        while (rows.length && !rows[rows.length - 1].length) {
            rows.pop();
        }
        sheets[name] = rows;
    }
    return sheets;
}

/** {pestaña: {clave: columna (0 = A)}} de la pestaña oculta _CLAVES (M116-09). */
export function keyColumns(model) {
    const result = {};
    const rows = collectSheets(model, [KEYS_SHEET])[KEYS_SHEET] || [];
    for (const [sheet, key, column] of rows.slice(1)) {
        if (sheet && key && typeof column === "number" && column >= 1) {
            (result[sheet] = result[sheet] || {})[key] = column - 1;
        }
    }
    return result;
}

/** Id de la pestaña ``name``; la crea al final si no existe. */
export function ensureSheet(model, name) {
    const getters = model.getters;
    let sheetId = getters.getSheetIdByName(name);
    if (!sheetId) {
        sheetId = model.uuidGenerator.uuidv4();
        model.dispatch("CREATE_SHEET", {
            sheetId,
            name,
            position: getters.getSheetIds().length,
        });
    }
    return sheetId;
}

/** Escribe ``rows`` desde la fila ``startRow`` (0 = la primera), columna A. */
export function writeRows(model, sheetId, rows, startRow) {
    const commands = [];
    rows.forEach((values, rowIndex) => {
        values.forEach((value, col) => {
            commands.push([
                "UPDATE_CELL",
                {
                    sheetId,
                    col,
                    row: startRow + rowIndex,
                    content: isEmpty(value) || value === false ? "" : String(value),
                },
            ]);
        });
    });
    dispatchBatch(model, commands);
}

/**
 * Vacía las celdas con contenido de ``target`` (zonas) sin tocar sus listas
 * (paquete 1.17, M117-04). No usa DELETE_CONTENT: en la hoja de Odoo 19 ese
 * comando quita de una regla de lista de valores cada celda que ya estaba
 * vacía, como la tecla Suprimir, y la regla termina por desaparecer.
 */
export function clearCells(model, sheetId, target) {
    const getters = model.getters;
    const commands = [];
    for (const cellId of Object.keys(getters.getCells(sheetId))) {
        const { col, row } = getters.getCellPosition(cellId);
        const inside = target.some(
            (zone) =>
                row >= zone.top && row <= zone.bottom && col >= zone.left && col <= zone.right
        );
        if (inside && getters.getCell({ sheetId, col, row })?.content) {
            commands.push(["UPDATE_CELL", { sheetId, col, row, content: "" }]);
        }
    }
    dispatchBatch(model, commands);
}

/** Borra los datos de la pestaña desde la fila ``fromRow`` (0 = la primera). */
export function clearData(model, sheetId, fromRow = 1) {
    const zone = model.getters.getSheetZone(sheetId);
    if (zone.bottom >= fromRow) {
        clearCells(model, sheetId, [
            { top: fromRow, bottom: zone.bottom, left: zone.left, right: zone.right },
        ]);
    }
}

export function activateSheet(model, sheetId) {
    const from = model.getters.getActiveSheetId();
    if (from !== sheetId) {
        model.dispatch("ACTIVATE_SHEET", { sheetIdFrom: from, sheetIdTo: sheetId });
    }
}

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        const notification = useService("notification");
        const dialog = useService("dialog");
        useSubEnv({
            constructionSheetKind: () =>
                this.data?.construction_project_id || this.data?.construction_sheet_kind
                    ? this.data?.construction_sheet_kind || "furniture"
                    : false,
            constructionSendSheets: () => this.data?.construction_send_sheets || null,
            constructionCall: (method, ...args) =>
                this.orm.call("documents.document", method, [[this.resId], ...args]),
            constructionReplace: (method, ...args) => this.constructionReplace(method, ...args),
            constructionDoAction: (action, options = {}) =>
                this.actionService.doAction(action, options),
            constructionResId: () => this.resId,
            constructionSheetRows: () => this.data?.construction_sheet_rows || 0,
            constructionSetSheetRows: (rows) => {
                if (this.data) {
                    this.data.construction_sheet_rows = rows;
                }
            },
            constructionNotify: (message, type = "success", options = {}) =>
                notification.add(message, { type, ...options }),
            constructionDialog: (component, props, options = {}) =>
                dialog.add(component, props, options),
            constructionOfferLocked: () => Boolean(this.data?.construction_offer_locked),
            constructionMetadata: (key) => this.data?.[key],
        });
    },
});

const isBudget = (env) => env.constructionSheetKind && env.constructionSheetKind() === "budget";
const isFurniture = (env) =>
    env.constructionSheetKind && env.constructionSheetKind() === "furniture";
// CREVAL, paquete 5, CR-38: la hoja de presupuesto de construcción tiene dos
// usos; sin uso, la «Presupuesto y plan» de antes, con su menú de siempre.
const budgetRole = (env) =>
    (env.constructionMetadata && env.constructionMetadata("construction_budget_role")) || false;
const isBudgetLegacy = (env) => isBudget(env) && !budgetRole(env);
const isBudgetSale = (env) => isBudget(env) && budgetRole(env) === "sale";
const isBudgetPlan = (env) => isBudget(env) && budgetRole(env) === "plan";

/** Las pestañas que lee el envío (M113-02). */
function collectForSend(env) {
    const names = env.constructionSendSheets && env.constructionSendSheets();
    return collectSheets(env.model, names && names.length ? names : null);
}

async function send(env, target) {
    const action = await env.constructionCall(
        "action_construction_send_to_planner",
        collectForSend(env),
        target
    );
    await env.constructionDoAction(action);
}

/**
 * Paquete 1.23, M123-12, punto 6: «Ir» lleva a la celda del error con un clic.
 * El enlace ``construction-cell://<sheetId>/<col>/<row>`` activa la pestaña y
 * selecciona la celda (fila y columna desde 0).
 */
const CELL_LINK = "construction-cell://";

registries.urlRegistry.add("construction_cell", {
    match: (url) => url.startsWith(CELL_LINK),
    createLink: (url, label) => ({ label, url, isExternal: false, isUrlEditable: false }),
    urlRepresentation: (url, getters) =>
        getters.tryGetSheetName(url.slice(CELL_LINK.length).split("/")[0]) || url,
    open(url, env) {
        const [sheetId, col, row] = url.slice(CELL_LINK.length).split("/");
        const model = env.model;
        if (!model.getters.tryGetSheet(sheetId)) {
            return;
        }
        model.dispatch("ACTIVATE_SHEET", {
            sheetIdFrom: model.getters.getActiveSheetId(),
            sheetIdTo: sheetId,
        });
        model.selection.selectCell(Number(col) || 0, Number(row) || 0);
    },
    sequence: -1,
});

/** {sheetId, col, row} de la celda de un error, o null si no hay pestaña. */
export function locateCell(getters, sheet, row, column) {
    const sheetId = sheet && getters.getSheetIdByName(sheet);
    if (!sheetId) {
        return null;
    }
    let col = 0;
    const wanted = normText(column || "");
    if (wanted) {
        // Los encabezados van en la fila 1 o, en la plantilla 6, en la 2.
        for (let index = 0; index < 2 * getters.getNumberCols(sheetId); index++) {
            const position = {
                sheetId, col: index % getters.getNumberCols(sheetId),
                row: Math.floor(index / getters.getNumberCols(sheetId)),
            };
            const title = normText(getters.getEvaluatedCell(position).value ?? "");
            if (title === wanted || title.replace(/\s*\(calc\.?\)$/, "") === wanted) {
                col = position.col;
                break;
            }
        }
    }
    return { sheetId, col, row: Number(row) > 0 ? Number(row) - 1 : 0 };
}

/** El enlace «Ir» de una fila de ERRORES: a la celda si se ubica, si no a la pestaña. */
export function errorLink(model, sheet, row, column) {
    const place = locateCell(model.getters, sheet, row, column);
    return place
        ? `=HYPERLINK("${CELL_LINK}${place.sheetId}/${place.col}/${place.row}","${_t("Ir")}")`
        : "";
}

/**
 * Pestaña ERRORES común (paquete 1.16, M116-09): estado arriba y, por fila,
 * hoja, fila, columna, mensaje, tipo y un enlace «Ir» a la celda.
 */
export function writeErrors(model, result) {
    const sheetId = ensureSheet(model, ERRORS_SHEET);
    clearData(model, sheetId, 0);
    const now = luxon.DateTime.now().toFormat("dd/MM/yyyy HH:mm");
    writeRows(
        model,
        sheetId,
        [
            [
                _t("Validada el %(date)s · %(errors)s errores · %(warnings)s avisos", {
                    date: now,
                    errors: result.errors,
                    warnings: result.warnings,
                }),
            ],
            [_t("Hoja"), _t("Fila"), _t("Columna"), _t("Mensaje"), _t("Tipo"), _t("Ir")],
        ],
        0
    );
    const rows = result.rows.map(([sheet, row, column, message, kind]) => [
        sheet, row, column, message, kind, errorLink(model, sheet, row, column),
    ]);
    writeRows(model, sheetId, rows, 2);
    return sheetId;
}

/**
 * Funciones que corren después de «Validar» con su resultado: el puente de
 * mobiliario escribe el estado de la hoja en INICIO (paquete 1.13, M113-07).
 */
export const afterValidateHooks = [];

/**
 * Paquete 24, CR-185: la ventana del envío del plan. La pone plan_send.js, que
 * usa funciones de este archivo.
 */
export const planWindow = { open: null };

/** Paquete 22, CR-169: la ventana de cuentas de los títulos (title_accounts.js). */
export const titleAccounts = { open: null };

/** Paquete 30, CR-226: las ventanas de homologación (homologation.js). */
export const homologation = { open: null };

/**
 * Pone al día una lista de LISTAS escribiendo solo las celdas que cambiaron.
 * Devuelve cuántas.
 */
export function writeListRows(model, list) {
    const { getters } = model;
    const sheetId = list && getters.getSheetIdByName("LISTAS");
    if (!sheetId || getters.isReadonly()) {
        return 0;
    }
    let start = -1;
    for (let col = 0; col < getters.getNumberCols(sheetId) && start < 0; col++) {
        start = getters.getCell({ sheetId, col, row: 0 })?.content === list.headers[0] ? col : -1;
    }
    if (start < 0) {
        return 0;
    }
    const last = getters.getNumberRows(sheetId) - 1;
    if (list.rows.length > last) {
        return writeProducts(model, list);
    }
    const commands = [];
    for (let row = 1; row <= last; row++) {
        const values = list.rows[row - 1] || [];
        for (let offset = 0; offset < list.headers.length; offset++) {
            const content = values[offset] || "";
            const position = { sheetId, col: start + offset, row };
            if ((getters.getCell(position)?.content || "") !== content) {
                commands.push(["UPDATE_CELL", { ...position, content }]);
            }
        }
    }
    dispatchBatch(model, commands);
    return commands.length;
}

/**
 * ``resolve``: abre lo que falta homologar o aprobar aunque sea ``quiet`` (los
 * envíos). «Traer…» valida en silencio y no abre nada.
 */
export async function validate(env, { quiet = false, inWindow = false, resolve = !quiet } = {}) {
    const result = await env.constructionCall(
        "action_construction_validate",
        collectForSend(env)
    );
    writeListRows(env.model, result.partidas);
    const sheetId = writeErrors(env.model, result);
    for (const hook of afterValidateHooks) {
        hook(env, result, { quiet });
    }
    if (resolve && result.homologation && homologation.open) {
        const { rows, pending } = result.homologation;
        const own = pending.length + rows.reduce((total, row) => total + row.places.length, 0);
        if (result.errors > own) {
            env.constructionNotify(
                _t("La hoja tiene otros errores: %s. Vea la pestaña ERRORES.", result.errors - own), "danger");
        }
        homologation.open(env, result.homologation);
        return result;
    }
    if (inWindow && result.content) {
        // Lo que falta se ve en la ventana del envío.
        return result;
    }
    // Paquete 22, CR-169: con títulos sin cuenta, «Elegir cuentas».
    const options = result.catalog_titles && titleAccounts.open
        ? { sticky: true, buttons: [{ name: _t("Elegir cuentas"), primary: true, onClick: () => titleAccounts.open(env) }] }
        : {};
    if (result.errors) {
        activateSheet(env.model, sheetId);
    }
    if (!quiet || result.errors) {
        env.constructionNotify(
            result.errors
                ? _t("%s errores: vea la pestaña ERRORES.", result.errors)
                : _t("La hoja no tiene errores (%s avisos).", result.warnings),
            result.errors ? "danger" : "success",
            options
        );
    }
    return result;
}

/** M113-03: el maestro se valida antes de abrir el asistente; con errores no se envía. */
/**
 * Ganchos antes del envío de la hoja de planificación (paquete 1.18,
 * M118-02): cada uno recibe ``env`` y devuelve ``false`` para no enviar o un
 * objeto con ``after`` (función que corre después del envío).
 */
export const beforeSendHooks = [];

async function sendFurniture(env) {
    const result = await validate(env, { quiet: true });
    if (result.errors) {
        return;
    }
    const afterSend = [];
    for (const hook of beforeSendHooks) {
        const answer = await hook(env);
        if (answer === false) {
            return;
        }
        if (answer && answer.after) {
            afterSend.push(answer.after);
        }
    }
    await send(env, "budget");
    for (const after of afterSend) {
        await after();
    }
}

async function updateCosts(env) {
    const model = env.model;
    const sheetId = model.getters.getSheetIdByName("INSUMOS");
    if (!sheetId) {
        return;
    }
    const rows = collectSheets(model, ["INSUMOS"]).INSUMOS || [];
    const header = rows[0] || [];
    // Código y precio por su clave (paquete 1.16: el código va al final);
    // en una hoja anterior, el código en la columna A y el precio por su
    // encabezado.
    const keys = keyColumns(model).INSUMOS || {};
    const codeCol = keys.code ?? 0;
    const priceCol =
        // En la plantilla 6 el precio es una fórmula: el cotizado o el vigente.
        keys.current ??
        keys.price ??
        header.findIndex((name) => ["Precio sin IGV", "Precio", "Costo vigente"].includes(name));
    const codes = rows.slice(1).map((row) => row[codeCol]).filter(Boolean);
    const costs = await env.constructionCall("construction_current_costs", codes);
    let updated = 0;
    const commands = [];
    rows.slice(1).forEach((row, index) => {
        const current = costs[row[codeCol]];
        if (current && priceCol >= 0) {
            commands.push([
                "UPDATE_CELL",
                { sheetId, col: priceCol, row: index + 1, content: String(current[0]) },
            ]);
            updated++;
        }
    });
    dispatchBatch(model, commands);
    env.constructionNotify(_t("%s insumos con el costo vigente del maestro.", updated));
}

export const normText = (text) =>
    String(text || "")
        .normalize("NFD")
        .replace(/[̀-ͯ]/g, "")
        .toLowerCase()
        .trim();

/**
 * Escribe filas por la clave de cada columna (M116-09): la columna sale de
 * _CLAVES o, en una hoja anterior, de su encabezado. Las columnas de fórmula
 * no se tocan.
 */
function writeKeyed(model, name, spec, keys) {
    const sheetId = model.getters.getSheetIdByName(name);
    if (!sheetId) {
        return;
    }
    const header = (collectSheets(model, [name])[name] || [[]])[0] || [];
    const byHeader = {};
    header.forEach((text, col) => {
        byHeader[normText(text)] = byHeader[normText(text)] ?? col;
    });
    const columns = {};
    for (const key of spec.keys) {
        let col = keys[name]?.[key];
        if (col === undefined) {
            for (const alias of spec.aliases[key] || [key]) {
                if (byHeader[normText(alias)] !== undefined) {
                    col = byHeader[normText(alias)];
                    break;
                }
            }
        }
        if (col === undefined) {
            continue;
        }
        if (spec.calculated) {
            // Las columnas de fórmula de la plantilla de la hoja.
            if (spec.calculated.includes(key)) {
                continue;
            }
        } else {
            const formula = model.getters.getCell({ sheetId, col, row: 1 });
            if (formula && formula.isFormula) {
                continue;
            }
        }
        columns[key] = col;
    }
    const commands = [];
    spec.rows.forEach((values, rowIndex) => {
        spec.keys.forEach((key, index) => {
            if (columns[key] === undefined) {
                return;
            }
            commands.push([
                "UPDATE_CELL",
                {
                    sheetId,
                    col: columns[key],
                    row: rowIndex + 1,
                    content: isEmpty(values[index]) ? "" : String(values[index]),
                },
            ]);
        });
    });
    dispatchBatch(model, commands);
}

/**
 * CREVAL, paquete 5, CR-43: renueva la lista de productos del maestro en
 * LISTAS (las columnas de su encabezado; una hoja anterior no la tiene).
 * Devuelve cuántos productos escribió.
 */
export function writeProducts(model, products) {
    const sheetId = products && model.getters.getSheetIdByName("LISTAS");
    if (!sheetId) {
        return 0;
    }
    const header = (collectSheets(model, ["LISTAS"]).LISTAS || [[]])[0] || [];
    const start = header.indexOf(products.headers[0]);
    if (start < 0) {
        return 0;
    }
    const width = products.headers.length;
    const zone = model.getters.getSheetZone(sheetId);
    const rows = products.rows.length;
    if (zone.bottom < rows) {
        model.dispatch("ADD_COLUMNS_ROWS", {
            sheetId,
            sheetName: model.getters.getSheetName(sheetId),
            dimension: "ROW",
            base: zone.bottom,
            quantity: rows - zone.bottom + 1,
            position: "after",
        });
    }
    clearCells(model, sheetId, [
        { top: rows + 1, bottom: Math.max(rows + 1, zone.bottom), left: start, right: start + width - 1 },
    ]);
    const commands = [];
    products.rows.forEach((values, index) => {
        values.forEach((value, offset) => {
            commands.push([
                "UPDATE_CELL",
                { sheetId, col: start + offset, row: index + 1, content: isEmpty(value) ? "" : String(value) },
            ]);
        });
    });
    dispatchBatch(model, commands);
    return rows;
}

async function bringFromOdoo(env) {
    const data = await env.constructionCall("construction_odoo_rows");
    writeProducts(env.model, data._products);
    // Paquete 10, CR-84: la lista de partidas del catálogo y sus alias.
    writeProducts(env.model, data._partidas);
    // OBRA y PRESUPUESTO llegan con su primera fila (encabezados y fórmulas).
    const fromTop = data._from_top || ["OBRA"];
    const keys = keyColumns(env.model);
    for (const [name, spec] of Object.entries(data._keyed || {})) {
        writeKeyed(env.model, name, spec, keys);
    }
    for (const [name, rows] of Object.entries(data)) {
        if (name.startsWith("_") || !rows.length) {
            continue;
        }
        const sheetId = env.model.getters.getSheetIdByName(name);
        if (!sheetId) {
            continue;
        }
        writeRows(env.model, sheetId, rows, fromTop.includes(name) ? 0 : 1);
    }
    // CREVAL, paquete 5, CR-43: cuántos APU, insumos y partidas trajo.
    const count = (name) => (data._keyed?.[name]?.rows || data[name]?.slice?.(1) || []).length;
    env.constructionNotify(
        _t("Datos de Odoo traídos a la hoja: %(apu)s APU, %(insumos)s insumos y %(partidas)s partidas.", {
            apu: count("APU"),
            insumos: count("INSUMOS"),
            partidas: count("PRESUPUESTO"),
        })
    );
}

async function newVersion(env) {
    const action = await env.constructionCall("action_construction_new_version");
    await env.constructionDoAction(action);
}

async function upgradeBudget(env) {
    const action = await env.constructionReplace(
        "construction_budget_upgrade",
        collectForSend(env),
        env.model.exportData()
    );
    await env.constructionDoAction(action, { stackPosition: "replaceCurrentAction" });
}

async function downloadTemplate(env) {
    const action = await env.constructionCall("action_construction_download_template");
    await env.constructionDoAction(action);
}

// La barra de la hoja muestra todos los menús raíz (no evalúa su isVisible):
// «Planificación de obra» está en todas y cada opción es visible según la hoja
// (paquete 1.13, M113-03: el maestro no ve las opciones del presupuesto);
// «Partidas» y «APU» los filtra sheet_menus.js (paquete 32 de CREVAL, CR-235).
//
// Las opciones de la venta y de la obra llevan números alternados: la raya va en
// la última de cada grupo, y la de una opción oculta también se dibuja.
topbarMenuRegistry.add("construction_planner", {
    name: (env) =>
        env.constructionSheetKind && env.constructionSheetKind() === "sale"
            ? _t("Hoja de venta")
            : _t("Planificación de obra"),
    sequence: 95,
});
topbarMenuRegistry.add("construction_partidas", { name: _t("Partidas"), sequence: 96 });
topbarMenuRegistry.add("construction_apu", { name: _t("APU"), sequence: 97 });
const budgetItems = [
    ["construction_send_budget", {
        name: _t("Enviar al planificador: presupuesto"),
        sequence: 101,
        // Con la cotización confirmada, precio y metrado van por cambio de obra (D3).
        isEnabled: (env) => !(env.constructionOfferLocked && env.constructionOfferLocked()),
        execute: (env) => send(env, "budget"),
        icon: "o-spreadsheet-Icon.ARROW_RIGHT",
    }],
    ["construction_send_plan", {
        name: _t("Enviar al planificador: presupuesto y plan"),
        sequence: 102,
        execute: (env) => send(env, "plan"),
    }],
    ["construction_validate", {
        name: _t("Validar plantilla"),
        sequence: 103,
        execute: (env) => validate(env),
    }],
    ["construction_update_costs", {
        name: _t("Actualizar insumos"),
        sequence: 104,
        execute: (env) => updateCosts(env),
    }],
    ["construction_bring", {
        name: _t("Traer de Odoo"),
        sequence: 105,
        execute: (env) => bringFromOdoo(env),
    }],
    ["construction_new_version", {
        name: _t("Nueva versión"),
        sequence: 106,
        execute: (env) => newVersion(env),
    }],
    // CREVAL, paquete 5, CR-38, punto 4: la hoja anterior pasa a ser la hoja
    // de presupuesto de venta, con la plantilla de hoy y lo que tenía escrito.
    ["construction_budget_upgrade", {
        name: _t("Actualizar a la plantilla vigente…"),
        sequence: 107,
        separator: true,
        execute: (env) =>
            env.askConfirmation(
                _t(
                    "La hoja se rehace como hoja de presupuesto de venta, con la plantilla de hoy y los datos que escribió (las fórmulas propias pasan como su valor). Antes se guarda una versión. La hoja de planificación de obra se crea desde la obra. ¿Continuar?"
                ),
                () => upgradeBudget(env)
            ),
    }],
];
// Maestro de mobiliario: Importar Excel, Control de alcance y Traer de Odoo
// llegan con los bloques 4b y 4c.
const furnitureItems = [
    ["construction_furniture_template", {
        name: _t("Descargar formato de carga"),
        sequence: 120,
        separator: true,
        execute: (env) => downloadTemplate(env),
    }],
    ["construction_furniture_validate", {
        name: _t("Validar"),
        sequence: 140,
        execute: (env) => validate(env),
    }],
    ["construction_furniture_send", {
        name: _t("Enviar al planificador"),
        sequence: 160,
        separator: true,
        execute: (env) => sendFurniture(env),
        icon: "o-spreadsheet-Icon.ARROW_RIGHT",
    }],
    ["construction_furniture_version", {
        name: _t("Nueva versión"),
        sequence: 190,
        execute: (env) => newVersion(env),
    }],
];
for (const [id, item] of budgetItems) {
    topbarMenuRegistry.addChild(id, ["construction_planner"], { ...item, isVisible: isBudgetLegacy });
}
// «Traer de Odoo» de la plantilla 6 vive en sheet_bring.js, que usa este archivo.
export const bringHooks = {};

/** El aviso de INICIO: margen en las partidas y además utilidad en el pie. */
export function doubleCharge(model) {
    const sheetId = model.getters.getSheetIdByName("INICIO");
    const value = sheetId && model.getters.getEvaluatedCell({ sheetId, col: 0, row: 5 }).value;
    return typeof value === "string" && !value.startsWith("#") ? value : "";
}

// CR-38: hoja de presupuesto de venta y hoja de planificación de obra.
const offerLocked = (env) => env.constructionOfferLocked && env.constructionOfferLocked();
const roleItems = [
    [isBudgetSale, "construction_budget_sale_validate", _t("Validar"), 10, (env) => validate(env)],
    [isBudgetSale, "construction_budget_sale_pass", _t("Pasar a la cotización"), 20, async (env) => {
        if (offerLocked(env)) {
            env.constructionNotify(
                _t("La cotización ya está confirmada: los cambios de precio o metrado van por cambio de obra."),
                "warning"
            );
            return;
        }
        const result = await validate(env, { quiet: true, resolve: true });
        if (result.errors) {
            return;
        }
        // CR-112, punto 9: el aviso de doble recargo de INICIO, otra vez aquí.
        const warning = doubleCharge(env.model);
        if (warning) {
            env.askConfirmation(_t("%s ¿Pasar de todas formas a la cotización?", warning), () =>
                send(env, "budget")
            );
            return;
        }
        await send(env, "budget");
    }],
    [isBudgetSale, "construction_budget_sale_bring", _t("Traer de Odoo"), 30, (env) =>
        env.constructionMetadata("construction_sheet_layout") >= 6
            ? bringHooks.sheet(env, {
                  title: _t("Traer de Odoo"),
                  reason: _t("Antes de traer de Odoo"),
                  names: env.constructionSendSheets(),
              })
            : bringFromOdoo(env)],
    [isBudgetSale, "construction_budget_sale_version", _t("Nueva versión"), 60, (env) => newVersion(env)],
    // «Traer la venta» (con vista previa y huella) vive en plan_bring.js.
    [isBudgetPlan, "construction_budget_plan_validate", _t("Validar"), 11, (env) => validate(env)],
    [isBudgetPlan, "construction_budget_plan_send", _t("Enviar al planificador: plan"), 21, async (env) => {
        const result = await validate(env, { quiet: true, inWindow: true, resolve: true });
        if (result.homologation) {
            return;
        }
        if (result.content && planWindow.open) {
            planWindow.open(env, result.content, () => send(env, "plan"));
        } else if (!result.errors) {
            await send(env, "plan");
        }
    }, true],
    [isBudgetPlan, "construction_budget_plan_version", _t("Nueva versión"), 61, (env) => newVersion(env)],
    // CR-112 y CR-113: la plantilla de hoy en una hoja ya creada, o la biblioteca
    // de la compañía al día en una hoja de la plantilla 6.
    [(env) => isBudgetSale(env) || isBudgetPlan(env), "construction_budget_role_upgrade",
        _t("Actualizar a la plantilla vigente…"), 70, (env) =>
            env.askConfirmation(
                _t(
                    "La hoja se rehace con la plantilla de hoy, la biblioteca de APU de la compañía y los datos que escribió (las fórmulas propias de las pestañas de la plantilla pasan como su valor; las pestañas que agregó se quedan). Antes se guarda una versión. ¿Continuar?"
                ),
                () => upgradeBudget(env)
            )],
];
for (const [isVisible, id, name, sequence, execute, separator = false] of roleItems) {
    topbarMenuRegistry.addChild(id, ["construction_planner"], { name, sequence, isVisible, execute, separator });
}
topbarMenuRegistry.addChild("construction_budget_costs", ["construction_apu"], {
    name: _t("Actualizar insumos"),
    sequence: 20,
    isVisible: (env) => isBudgetSale(env) || isBudgetPlan(env),
    execute: (env) => updateCosts(env),
});
for (const [id, item] of furnitureItems) {
    topbarMenuRegistry.addChild(id, ["construction_planner"], { ...item, isVisible: isFurniture });
}
topbarMenuRegistry.addChild("construction_no_sheet", ["construction_planner"], {
    name: _t("Abra la hoja de trabajo desde la obra o la cotización"),
    sequence: 200,
    isVisible: (env) => !isBudget(env) && !isFurniture(env),
    isEnabled: () => false,
    execute: () => {},
});
// Archivo › Enviar al planificador se queda (también valida antes).
topbarMenuRegistry.addChild("construction_send_to_planner", ["file"], {
    name: _t("Enviar al planificador"),
    sequence: 25,
    isVisible: isFurniture,
    execute: (env) => sendFurniture(env),
    icon: "o-spreadsheet-Icon.ARROW_RIGHT",
});
