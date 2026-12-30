/**
 * Paquete 24 de CREVAL, CR-190: descargar la hoja para llenarla en Excel y cargar
 * lo escrito. El servidor compara el archivo, lo que se descargó y la hoja de hoy;
 * aquí se elige qué se carga y se escribe en una sola acción para «Deshacer».
 *
 * Paquete 32, CR-234: el mismo menú acepta el libro de APU y presupuesto. El
 * servidor lo reconoce por sus hojas y la hoja se rehace con él, como en
 * «Actualizar a la plantilla vigente…»; antes se guarda una versión.
 */
import { registries } from "@odoo/o-spreadsheet";
import { Component, onMounted, useRef, useState, xml } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { downloadFile } from "@web/core/network/download";
import { patch } from "@web/core/utils/patch";
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import {
    BookLoadDialog, MAX_BYTES, readFile, waitingBook,
} from "@al_construction_planner_spreadsheet/../lib/book/book_load";
import { collectSheets } from "@al_construction_planner_spreadsheet/send_to_planner";
import { compareItems } from "@al_construction_planner_spreadsheet/sheet_bring";
import { itemLevel, RowWriter, sheetMarks, withoutHelp } from "@al_construction_planner_spreadsheet/sheet_rows";

const { topbarMenuRegistry } = registries;

const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
/** Desde aquí la lectura se nota: se avisa. */
const SLOW_BYTES = 2 * 1024 * 1024;
/** Lo que la partida deja de llevar cuando recibe sus primeros tramos (CR-186). */
const MOVED = ["partner", "fixed", "days", "pred", "confirmed", "date_source"];
const isUnder = (item, other) => item !== other && item.startsWith(other);

/**
 * Escribe las líneas de la vista previa en la pestaña ``name``: una sola revisión.
 * Devuelve cuántas filas escribió.
 */
export function applyExcel(model, name, lines) {
    const { getters } = model;
    const sheetId = getters.getSheetIdByName(name);
    const marks = sheetMarks(getters)[name];
    const writer = new RowWriter(getters, () => {});
    const { columns } = marks;
    const commands = [];
    const write = (row, key, content, extra = {}) => {
        if (columns[key] !== undefined) {
            commands.push(["UPDATE_CELL", { sheetId, col: columns[key], row, content, ...extra }]);
        }
    };
    const restored = (key, row) => writer.formula(sheetId, marks, "row", columns[key], row) || "";
    const changed = lines.filter((line) => !line.new);
    const added = lines.filter((line) => line.new).sort((a, b) => compareItems(a.item, b.item));
    for (const line of changed) {
        for (const [key, content] of Object.entries(line.record)) {
            write(line.row, key, content || restored(key, line.row));
        }
    }
    for (const row of new Set(added.map((line) => line.mother).filter((mother) => mother !== null))) {
        for (const key of MOVED) {
            write(row, key, "");
        }
    }
    // Cada fila nueva va después de la última que la precede; de abajo arriba,
    // insertar no mueve las que faltan.
    const rows = [];
    const end = marks.templates.row ?? getters.getNumberRows(sheetId);
    for (let row = marks.header + 1; row < end; row++) {
        const item = String(getters.getEvaluatedCell({ sheetId, col: columns.item, row }).value ?? "").trim();
        if (item) {
            rows.push({ row, item });
        }
    }
    const places = new Map();
    for (const line of added) {
        const before = rows.filter((entry) => compareItems(entry.item, line.item) < 0).pop();
        const after = before ? before.row : marks.header;
        places.set(after, [...(places.get(after) || []), line]);
    }
    for (const [after, group] of [...places].sort((a, b) => b[0] - a[0])) {
        const inHeader = after === marks.header;
        commands.push(["ADD_COLUMNS_ROWS", {
            sheetId, sheetName: name, dimension: "ROW", quantity: group.length,
            base: inHeader ? after + 1 : after, position: inHeader ? "before" : "after",
        }]);
        group.forEach((line, index) => {
            const row = after + 1 + index;
            for (const [key, content] of Object.entries(line.record)) {
                if (content !== "") {
                    // El código es texto: «01.01.01» no debe leerse como fecha.
                    write(row, key, content, ["item", "pred"].includes(key) ? { format: "@" } : {});
                }
            }
            const level = itemLevel(line.item);
            commands.push(["SET_FORMATTING", {
                sheetId, target: [{ left: columns.name, right: columns.name, top: row, bottom: row }],
                format: level > 1 ? `"${"   ".repeat(level - 1)}"@` : "",
            }]);
        });
    }
    if (commands.length) {
        withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    }
    return changed.length + added.length;
}

export class ExcelLoadDialog extends Component {
    static components = { Dialog };
    static props = ["close", "data", "apply"];
    static template = xml`
        <Dialog title="title" size="'xl'">
            <div t-ref="body" class="o_construction_excel_load">
                <div class="row mb-3">
                    <t t-foreach="info" t-as="field" t-key="field[0]">
                        <div class="col-2 fw-bold" t-esc="field[0]"/>
                        <div class="col-4 text-break" t-esc="field[1]"/>
                    </t>
                </div>
                <div class="d-flex flex-wrap gap-2 mb-3">
                    <span t-foreach="badges" t-as="badge" t-key="badge[0]" class="badge rounded-pill fs-6"
                          t-attf-class="text-bg-{{badge[1]}}" t-esc="badge[2]"/>
                </div>
                <div t-foreach="props.data.notes" t-as="note" t-key="note_index" class="alert alert-info py-1" t-esc="note"/>
                <div t-if="state.lines.length" class="overflow-auto" style="max-height: 45vh">
                    <table class="table table-sm align-middle mb-0">
                        <thead class="sticky-top bg-view">
                            <tr><th/><th>Ítem</th><th>Descripción</th><th>Qué se carga</th><th>Resultado</th></tr>
                        </thead>
                        <tbody>
                            <tr t-foreach="state.lines" t-as="line" t-key="line.id"
                                t-att-class="{ 'text-muted': line.kind === 'rejected' }" t-att-data-item="line.item">
                                <td>
                                    <i t-if="line.kind === 'rejected'" class="fa fa-ban" title="No se aplica"/>
                                    <input t-else="" type="checkbox" class="form-check-input" t-att-checked="line.marked"
                                           t-att-aria-label="line.item"
                                           t-on-change="(ev) => this.mark(line, ev.target.checked)"/>
                                </td>
                                <td class="text-nowrap"><t t-esc="line.item"/>
                                    <div t-if="line.assigned" class="small text-muted">código asignado</div></td>
                                <td t-esc="line.name"/>
                                <td><t t-esc="line.what"/>
                                    <div t-if="line.note" class="small text-muted" t-esc="line.note"/></td>
                                <td><span class="badge rounded-pill" t-att-style="styles[line.kind]" t-esc="line.result"/></td>
                            </tr>
                        </tbody>
                    </table>
                </div>
                <p t-else="" class="fs-5 o_construction_excel_same">Sin cambios</p>
            </div>
            <t t-set-slot="footer">
                <button class="btn btn-primary o_construction_excel_apply" t-att-disabled="!chosen.length or state.busy"
                        t-on-click="load" t-esc="button"/>
                <button class="btn btn-secondary" t-on-click="props.close">Cancelar</button>
            </t>
        </Dialog>
    `;

    setup() {
        const { info, counts, lines } = this.props.data;
        this.title = _t("Cargar Excel a la hoja");
        this.info = [
            [_t("Archivo"), info.file], [_t("Hoja"), info.sheet],
            [_t("Descargado"), info.date], [_t("Cambios en Odoo"), info.changes],
        ].map(([label, value]) => [String(label), value]);
        const say = (count, one, many) => (count === 1 ? one : many);
        this.badges = [
            ["new", "success", say(counts.new, _t("1 fila nueva"), _t("%s filas nuevas", counts.new))],
            ["change", "warning", say(counts.change, _t("1 fila cambia"), _t("%s filas cambian", counts.change))],
            ["rejected", "danger", say(counts.rejected, _t("1 cambio no se aplica"),
                _t("%s cambios no se aplican", counts.rejected))],
            ["same", "secondary", say(counts.same, _t("1 partida sin cambios"),
                _t("%s partidas sin cambios", counts.same))],
        ].map(([id, color, text]) => [id, color, String(text)]);
        const pill = (background, color) => `background-color: ${background}; color: ${color}`;
        this.styles = {
            new: pill("#D9EFDF", "#1E6B3A"), outside: pill("#E4DCF7", "#4A3B7C"),
            change: pill("#FDE9C8", "#7A4B00"), conflict: pill("#FDE9C8", "#7A4B00"),
            rejected: pill("#F6D5D8", "#8A1C27"),
        };
        this.state = useState({ lines: lines.map((line) => ({ ...line })), busy: false });
        const body = useRef("body");
        onMounted(() => {
            const dialog = body.el.closest(".modal-dialog");
            if (dialog) {
                dialog.style.maxWidth = "1080px";
            }
        });
    }

    get chosen() {
        return this.state.lines.filter((line) => line.marked);
    }

    get button() {
        const count = this.chosen.length;
        return String(count === 1 ? _t("Cargar 1 fila a la hoja") : _t("Cargar %s filas a la hoja", count));
    }

    /** Una fila nueva va con las nuevas de las que cuelga; sin ella, no van las suyas. */
    mark(line, marked) {
        line.marked = marked;
        for (const other of this.state.lines.filter((entry) => entry.new && line.new)) {
            if (marked ? isUnder(line.item, other.item) : isUnder(other.item, line.item)) {
                other.marked = marked;
            }
        }
    }

    async load() {
        this.state.busy = true;
        try {
            await this.props.apply(this.chosen);
        } finally {
            this.state.busy = false;
        }
        this.props.close();
    }
}

const NAMES = { plan: "CRONOGRAMA", sale: "PRESUPUESTO" };
const role = (env) => env.constructionMetadata("construction_budget_role");
const written = (env) => collectSheets(env.model, env.constructionSendSheets());

export async function downloadExcel(env) {
    const { name, data } = await env.constructionCall("construction_excel_download", written(env));
    const bytes = Uint8Array.from(atob(data), (char) => char.charCodeAt(0));
    downloadFile(new Blob([bytes], { type: XLSX }), name, XLSX);
}

const askPreview = (env, { name, data }) =>
    env.constructionCall("construction_excel_preview", name, data, written(env));

/** La vista previa del libro; al cargarlo, la hoja se vuelve a abrir. */
function previewBook(env, file, preview) {
    env.constructionDialog(BookLoadDialog, {
        file,
        data: preview,
        preview: async (other) => {
            const data = await askPreview(env, other);
            if (data.book) {
                return data;
            }
            previewRows(env, data);
            return null;
        },
        apply: async ({ name, data }) => {
            const action = await env.constructionReplace(
                "construction_book_load", name, data, written(env), env.model.exportData());
            await env.constructionDoAction(action, { stackPosition: "replaceCurrentAction" });
        },
    });
}

/** Muestra la vista previa del archivo (``data``, en base64). */
export async function previewExcel(env, name, data) {
    if (data.length > SLOW_BYTES) {
        env.constructionNotify(_t("Leyendo el archivo…"), "info");
    }
    const preview = await askPreview(env, { name, data });
    return preview.book ? previewBook(env, { name, data }, preview) : previewRows(env, preview);
}

function previewRows(env, preview) {
    env.constructionDialog(ExcelLoadDialog, {
        data: preview,
        apply: async (lines) => {
            await env.constructionCall("construction_version_before", _t("Antes de cargar Excel"));
            const count = applyExcel(env.model, NAMES[role(env)], lines);
            env.constructionNotify(_t("%s filas cargadas (versión anterior guardada).", count));
            // Se valida sin escribir ERRORES: así «Deshacer» revierte la carga y no
            // la lista de errores.
            const { errors, warnings } = await env.constructionCall("action_construction_validate", written(env));
            env.constructionNotify(
                errors ? _t("%s errores en la hoja: use «Validar» para verlos.", errors)
                    : _t("La hoja no tiene errores (%s avisos).", warnings),
                errors ? "danger" : "success"
            );
        },
    });
    return preview;
}

export function chooseExcel(env) {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = ".xlsx";
    input.addEventListener("change", () => {
        const [file] = input.files;
        if (!file) {
            return;
        }
        if (file.size > MAX_BYTES) {
            env.constructionNotify(_t("El archivo pesa más de 60 MB."), "danger");
            return;
        }
        readFile(file).then(({ name, data }) => previewExcel(env, name, data));
    });
    input.click();
}

/** El libro elegido en la cotización sigue en su hoja, que recién se abre. */
patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(() => {
            const file = this.model && this.data?.construction_budget_role === "sale" && waitingBook.take();
            if (file) {
                previewExcel(Object.create(this.env, { model: { value: this.model } }), file.name, file.data);
            }
        });
    },
});

const hasExcel = (env) =>
    Boolean(env.constructionMetadata && NAMES[role(env)] && env.constructionMetadata("construction_sheet_layout") >= 7);
const locked = (env) => role(env) === "sale" && env.constructionOfferLocked();
for (const [suffix, isRole, sequence] of [["sale", "sale", 40], ["plan", "plan", 41]]) {
    topbarMenuRegistry.addChild(`construction_excel_load_${suffix}`, ["construction_planner"], {
        name: _t("Cargar Excel a la hoja…"),
        sequence,
        isVisible: (env) => hasExcel(env) && role(env) === isRole,
        isEnabled: (env) => !env.model.getters.isReadonly() && !locked(env),
        execute: chooseExcel,
    });
    topbarMenuRegistry.addChild(`construction_excel_download_${suffix}`, ["construction_planner"], {
        name: _t("Descargar para trabajar en Excel"),
        sequence: sequence + 2,
        isVisible: (env) => hasExcel(env) && role(env) === isRole,
        isReadonlyAllowed: true,
        execute: downloadExcel,
        separator: suffix === "plan",
    });
}
