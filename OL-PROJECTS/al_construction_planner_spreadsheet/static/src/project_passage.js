/**
 * Paquete 30 de CREVAL, CR-221: revisar «CRONOGRAMA DE PROJECT» y pasarlo a
 * PRESUPUESTO. El botón de la barra dice cuántas filas faltan y lleva a la
 * primera; con todo revisado, una ventana resume lo que va a entrar y homologa
 * los nombres nuevos. Pasar es una sola acción para «Deshacer».
 */
import { helpers, registries } from "@odoo/o-spreadsheet";
import { Component, onMounted, onWillUnmount, xml } from "@odoo/owl";
import { HomologationDialog } from "@al_construction_planner_sale/homologation/homologation";
import { _t } from "@web/core/l10n/translation";
import { activateSheet, collectSheets, writeListRows } from "@al_construction_planner_spreadsheet/send_to_planner";
import { PROJECT, RowWriter, sheetMarks, withoutHelp } from "@al_construction_planner_spreadsheet/sheet_rows";

const { cellMenuRegistry, rowMenuRegistry, topbarComponentRegistry, topbarMenuRegistry } = registries;
const BUDGET = "PRESUPUESTO";
const CHARGED = ["Partida", "Partida aparte"];
const WAITING = ["Elija la partida", "Por confirmar"];
// Lo que «Repartir en otra partida» repite de la fila.
const REPEATED = ["number", "name", "days", "start", "end", "preds", "proposed", "key", "name_key", "parent", "up"];

/** {sheetId, marks, value(clave, fila), rows} de la pestaña, o null si no está. */
export function projectPlace(getters) {
    const sheetId = getters.getSheetIdByName(PROJECT);
    const marks = sheetId && sheetMarks(getters)[PROJECT];
    if (!marks || marks.columns.confirmed === undefined || marks.templates.row === undefined) {
        return null;
    }
    const value = (key, row) => getters.getEvaluatedCell({ sheetId, col: marks.columns[key], row }).value ?? "";
    const rows = [];
    for (let row = marks.header + 1; row < marks.templates.row; row++) {
        if (value("number", row) !== "") {
            rows.push(row);
        }
    }
    return { sheetId, marks, value, rows };
}

/** Filas que faltan revisar. */
export function waitingRows(getters) {
    const place = projectPlace(getters);
    return place ? place.rows.filter((row) => WAITING.includes(place.value("state", row))) : [];
}

/** Confirma las propuestas de esas filas, de una vez. Devuelve cuántas. */
export function confirmPartidas(model, only = () => true) {
    const place = projectPlace(model.getters);
    const rows = (place?.rows || []).filter((row) => only(row) && place.value("state", row) === "Por confirmar");
    if (rows.length) {
        const commands = rows.map((row) => ["UPDATE_CELL", {
            sheetId: place.sheetId, col: place.marks.columns.confirmed, row, content: "TRUE",
        }]);
        withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    }
    return rows.length;
}

/** La actividad de la fila elegida, otra vez debajo, para su otra partida. */
export function splitActivity(model) {
    const { getters } = model;
    const place = projectPlace(getters);
    const { row } = getters.getActivePosition();
    const { sheetId, marks } = place;
    const content = (key) => getters.getCell({ sheetId, col: marks.columns[key], row })?.content || "";
    const commands = [["ADD_COLUMNS_ROWS", {
        sheetId, sheetName: PROJECT, dimension: "ROW", base: row, quantity: 1, position: "after",
    }]];
    const put = (key, text) => commands.push(["UPDATE_CELL", {
        sheetId, col: marks.columns[key], row: row + 1, content: text,
    }]);
    REPEATED.forEach((key) => put(key, content(key)));
    if (!content("what").startsWith("=")) {
        put("what", content("what"));
    }
    withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    model.selection.selectCell(marks.columns.partida, row + 1);
}

/** Dónde queda cada fila nueva: las del final usan las filas libres de la pestaña. */
function placeInserts(getters, sheetId, marks, inserts) {
    const { columns, header, templates } = marks;
    const filled = (row) => ["item", "name"].some((key) =>
        getters.getCell({ sheetId, col: columns[key], row })?.content);
    let last = header;
    for (let row = header + 1; row < templates.row - 9; row++) {
        last = filled(row) ? row : last;
    }
    const added = [];
    const rows = [];
    // Dónde queda hoy una fila después de insertar las de más arriba.
    const shift = (row) => row + added.reduce((total, { base, quantity }) => total + (base < row ? quantity : 0), 0);
    for (let index = 0; index < inserts.length;) {
        const { after } = inserts[index];
        let quantity = 1;
        while (inserts[index + quantity]?.after === after && index + quantity < inserts.length) {
            quantity++;
        }
        // ``after`` cuenta desde 1, como la hoja.
        const base = after ? after - 1 : last;
        const start = shift(base) + 1;
        if (base < last || base + quantity >= templates.row - 9) {
            added.push({ base, quantity, at: start - 1 });
        }
        for (let offset = 0; offset < quantity; offset++) {
            rows.push(start + offset);
        }
        index += quantity;
    }
    const commands = added.map(({ at, quantity }) => ["ADD_COLUMNS_ROWS", {
        sheetId, sheetName: BUDGET, dimension: "ROW", base: at, quantity, position: "after",
    }]);
    return { commands, rows, shift };
}

/** Escribe en las dos pestañas lo que decidió el servidor. */
export function writePassage(model, { updates, inserts, rows, done }) {
    const { getters } = model;
    const marks = sheetMarks(getters);
    const budgetId = getters.getSheetIdByName(BUDGET);
    const projectId = getters.getSheetIdByName(PROJECT);
    const budget = marks[BUDGET];
    const project = marks[PROJECT];
    const placed = placeInserts(getters, budgetId, budget, inserts);
    const { commands } = placed;
    const put = (sheetId, col, row, content) => col !== undefined &&
        commands.push(["UPDATE_CELL", { sheetId, col, row, content: String(content ?? "") }]);
    const writer = new RowWriter(getters, (type, payload) => commands.push([type, payload]), marks);
    const at = {};
    for (const { row, values } of updates) {
        for (const [key, value] of Object.entries(values)) {
            put(budgetId, budget.columns[key], placed.shift(row - 1), value);
        }
    }
    inserts.forEach(({ values }, index) => {
        const row = placed.rows[index];
        at[values.item] = row;
        for (const [key, value] of Object.entries(values)) {
            // Lo vacío conserva la fórmula de la columna.
            if (value !== "" && value !== false && value !== null) {
                put(budgetId, budget.columns[key], row, value);
            }
        }
        writer.indent(budgetId, budget, row, values.item);
    });
    const col = budget.columns.item;
    for (let row = budget.header + 1; row < budget.templates.row; row++) {
        const item = getters.getCell({ sheetId: budgetId, col, row }) &&
            getters.getEvaluatedCell({ sheetId: budgetId, col, row }).value;
        if (item) {
            at[String(item)] = placed.shift(row);
        }
    }
    const letter = helpers.toXC(col, 0).replace("1", "");
    for (const { row, item, values } of rows) {
        for (const [key, value] of Object.entries(values)) {
            put(projectId, project.columns[key], row - 1, value);
        }
        put(projectId, project.columns.item, row - 1, item && at[item] !== undefined
            ? `=IFERROR(${BUDGET}!$${letter}$${at[item] + 1}&"","")` : "");
    }
    put(projectId, project.columns.passed, 0, done);
    withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
}

const written = (env) => collectSheets(env.model, env.constructionSendSheets());

function summary({ new: fresh, known, titles, joined, free, orphans }) {
    const joinedRows = joined.reduce((total, { numbers }) => total + numbers.length, 0);
    const lines = [{
        text: _t("%(fresh)s partidas nuevas en %(titles)s títulos nuevos", { fresh, titles }),
    }, {
        text: _t("%s partidas ya estaban: solo se actualizan sus fechas", known),
    }];
    if (joined.length) {
        lines.push({
            text: _t("%(rows)s actividades se juntan en %(partidas)s partidas", { rows: joinedRows, partidas: joined.length }),
            detail: joined.map(({ name, numbers }) => `${name}: ${numbers.join(", ")}`),
        });
    }
    if (free) {
        lines.push({ text: _t("%s filas no pasan: son controles o las marcó «No va»", free) });
    }
    if (orphans.length) {
        lines.push({
            warning: true, detail: orphans,
            text: _t("%s partidas se quedaron sin actividad de Project: se conservan", orphans.length),
        });
    }
    return lines.map((line) => ({ ...line, text: String(line.text) }));
}

/** El botón: va a la primera fila que falta o abre la ventana. */
export async function passToBudget(env) {
    const { model } = env;
    const [missing] = waitingRows(model.getters);
    if (missing !== undefined) {
        const place = projectPlace(model.getters);
        activateSheet(model, place.sheetId);
        const col = place.marks.columns[place.value("state", missing) === "Por confirmar" ? "confirmed" : "partida"];
        model.selection.selectCell(col, missing);
        model.dispatch("SCROLL_TO_CELL", { col, row: missing });
        return;
    }
    const sheets = written(env);
    const review = await env.constructionCall("construction_passage_review", sheets);
    env.constructionDialog(HomologationDialog, {
        data: review.homologation,
        ungrouped: review.ungrouped,
        title: String(_t("Pasar a PRESUPUESTO")),
        applyLabel: String(_t("Pasar")),
        backLabel: String(_t("Volver a la hoja")),
        lines: summary(review),
        search: (term) => env.constructionCall("construction_homologation_search", term),
        apply: async (answers, sections) => {
            const before = JSON.stringify([sheets[PROJECT], sheets[BUDGET]]);
            const changed = () => {
                const now = collectSheets(model, [PROJECT, BUDGET]);
                return JSON.stringify([now[PROJECT], now[BUDGET]]) !== before;
            };
            const told = () => env.constructionNotify(
                _t("Otra persona cambió la hoja mientras tanto. Pulse «Pasar a PRESUPUESTO» otra vez."), "warning");
            if (changed()) {
                return told();
            }
            await env.constructionCall("construction_version_before", _t("Antes de pasar el cronograma a PRESUPUESTO"));
            const result = await env.constructionCall("construction_passage", sheets, answers, sections);
            if (changed()) {
                return told();
            }
            writeListRows(model, result.partidas);
            writePassage(model, result);
            activateSheet(model, model.getters.getSheetIdByName(BUDGET));
            env.constructionNotify(_t("PRESUPUESTO: %(fresh)s partidas nuevas y %(known)s que ya estaban.", {
                fresh: result.new, known: result.known,
            }));
        },
    });
}

const canPass = (env) =>
    env.constructionMetadata?.("construction_budget_role") === "sale" && !env.constructionOfferLocked?.() &&
    !env.model.getters.isReadonly() && Boolean(projectPlace(env.model.getters));
const isOpen = (env) =>
    env.model.getters.getSheetName(env.model.getters.getActiveSheetId()) === PROJECT;

export class PassButton extends Component {
    static props = {};
    static template = xml`
        <button t-if="shown" type="button" class="btn btn-primary btn-sm text-nowrap o_cp_pass_budget" t-on-click="pass" t-esc="label"/>`;

    setup() {
        onMounted(() => this.env.model.on("update", this, () => this.render()));
        onWillUnmount(() => this.env.model.off("update", this));
    }

    get shown() {
        return isOpen(this.env) && canPass(this.env);
    }

    get label() {
        const { length } = waitingRows(this.env.model.getters);
        return length === 1 ? _t("Pasar a PRESUPUESTO · falta 1")
            : length ? _t("Pasar a PRESUPUESTO · faltan %s", length) : _t("Pasar a PRESUPUESTO");
    }

    pass() {
        return passToBudget(this.env);
    }
}

topbarComponentRegistry.add("construction_pass_budget", {
    component: PassButton,
    isVisible: (env) => env.constructionMetadata?.("construction_budget_role") === "sale",
    sequence: 5,
});

const chosenRow = (env) => {
    const place = isOpen(env) && canPass(env) && projectPlace(env.model.getters);
    const { row } = env.model.getters.getActivePosition();
    return Boolean(place) && place.rows.includes(row) && CHARGED.includes(place.value("what", row));
};
const splitItem = (sequence) => ({
    name: _t("Repartir en otra partida"),
    sequence,
    isVisible: chosenRow,
    execute: (env) => splitActivity(env.model),
});
cellMenuRegistry.add("construction_project_split", splitItem(5));
rowMenuRegistry.add("construction_project_split", splitItem(5));

const told = (env, count) => env.constructionNotify(
    count === 1 ? _t("1 partida confirmada.") : count ? _t("%s partidas confirmadas.", count)
        : _t("No hay partidas propuestas por confirmar."), count ? "success" : "info");

for (const [id, name, sequence, execute, isEnabled = isOpen, separator = false] of [
    ["construction_project_pass", _t("Pasar a PRESUPUESTO"), 10, passToBudget, () => true],
    ["construction_project_confirm_selection", _t("Confirmar la selección"), 20, (env) => {
        const zones = env.model.getters.getSelectedZones();
        told(env, confirmPartidas(env.model, (row) => zones.some((zone) => zone.top <= row && row <= zone.bottom)));
    }],
    ["construction_project_confirm_all", _t("Confirmar todas"), 30, (env) => told(env, confirmPartidas(env.model))],
    ["construction_project_split", _t("Repartir en otra partida"), 40, (env) => splitActivity(env.model), chosenRow, true],
]) {
    topbarMenuRegistry.addChild(id, ["construction_partidas"], {
        name, sequence, execute, isEnabled, separator, isVisible: canPass,
    });
}
