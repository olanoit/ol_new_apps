/** @odoo-module **/

/**
 * Edición en la grilla del Cronograma (paquete 23, CR-179): días, inicio, fin y
 * predecesoras de una tarea; días, inicio y fin de una etapa.
 *
 * El editor es una capa encima de la celda: la grilla se vuelve a dibujar con
 * cada cambio y un campo dentro de ella perdería lo escrito. Las fechas y las
 * dependencias las calcula el servidor (`edit_gantt_cell` y
 * `action_gantt_edit_cell`); aquí solo se traduce lo escrito para la ayuda.
 */
import { onPatched, useExternalListener, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { escapeText } from "@al_project_gantt_base/js/gantt_setup";

const STAGE = "construction.space.stage";
const FIELDS = { stages: ["days", "start", "end"], tasks: ["days", "start", "end", "preds"] };
const LINK_CODES = { FC: "FS", CC: "SS", FF: "FF", CF: "SF", FS: "FS", SS: "SS", SF: "SF" };
const PRED = /^(\d+)\s*(FC|CC|FF|CF|FS|SS|SF)?\s*(?:([+-])\s*(\d+)\s*(?:d|d[ií]as?)?\.?)?$/i;
const HELP_WIDTH = 470;

/** «20FC+12; 23CC» -> [{text, number, type, lag}]; `number` es null en lo que
 * aún no se entiende. */
export function readPredecessors(text) {
    return (text || "").split(/[;,]/).map((part) => part.trim()).filter(Boolean).map((part) => {
        const match = part.match(PRED);
        if (!match) {
            return { text: part, number: null };
        }
        const lag = Number(match[4] || 0) * (match[3] === "-" ? -1 : 1);
        return { text: part, number: Number(match[1]), type: LINK_CODES[(match[2] || "FC").toUpperCase()], lag };
    });
}

const isoDay = (date) => date
    ? `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`
    : "";

export const ScheduleCells = (Base) => class extends Base {
    setup() {
        super.setup();
        // `null` sin celda abierta; con `reason`, solo la ayuda de una celda
        // que no se edita.
        this.editing = useState({ cell: null });
        this.cellInput = useRef("cellInput");
        this.cellFocus = null;
        onPatched(() => {
            const input = this.cellInput.el;
            if (input && this.cellFocus) {
                const { picker } = this.cellFocus;
                this.cellFocus = null;
                input.focus();
                if (input.type === "date") {
                    if (picker) {
                        try {
                            input.showPicker();
                        } catch {
                            // El navegador no abre el calendario sin un clic.
                        }
                    }
                } else {
                    input.select();
                }
            }
        });
        useExternalListener(window, "mousedown", (ev) => {
            if (this.editing.cell?.reason && !ev.target.closest(".o_cp_cell_help")) {
                this.closeCell();
            }
        }, { capture: true });
        useExternalListener(window, "keydown", (ev) => {
            if (ev.key === "Escape" && this.editing.cell?.reason) {
                this.closeCell();
            }
        });
    }

    // ------------------------------------------------------------------
    // Qué se edita
    // ------------------------------------------------------------------
    /** Por qué la fila no se edita («» si se edita, `null` si no aplica). */
    cellLock(task) {
        if (task.al_is_project || task.al_is_milestone_record) {
            return null;
        }
        if (this.schedule.rows === "tasks") {
            return task.cp_lock ?? "";
        }
        if (task.cp_stage) {
            return task.readonly ? _t("No tiene permiso para mover las etapas de este plan.") : "";
        }
        return task.cp_stage_group
            ? _t("Las fechas de una etapa padre salen de sus sub etapas.")
            : _t("Las fechas de un nivel de la obra salen de sus etapas.");
    }

    /** Subrayada si se edita; en gris, lo que calcula el sistema. */
    cellHtml(task, field, text) {
        const reason = this.cellLock(task);
        if (reason === null) {
            return `<span class="o_cp_calculated">${escapeText(text)}</span>`;
        }
        if (reason !== "") {
            return `<span class="o_cp_calculated" data-cp-cell="${field}">${escapeText(text)}</span>`;
        }
        const alert = field === "preds" && task.cp_required
            ? `<i class="fa fa-exclamation-triangle text-warning me-1 o_cp_required" title="${escapeText(this.requiredText(task))}"></i>` : "";
        return `${alert}<span class="o_cp_cell" data-cp-cell="${field}">${escapeText(text) || "&nbsp;&nbsp;&nbsp;"}</span>`;
    }

    requiredText(task) {
        const [year, month, day] = task.cp_required.split("-");
        return _t("Para cumplir sus predecesoras debería empezar el %s.", `${day}/${month}/${year}`);
    }

    get canEditCells() {
        return Boolean(this.state.meta.editable);
    }

    onGanttReady(gantt) {
        super.onGanttReady(gantt);
        gantt.attachEvent("onTaskClick", (id, ev) => {
            const cell = ev?.target?.closest?.(".gantt_cell")?.querySelector("[data-cp-cell]");
            if (!cell) {
                return true;
            }
            this.openCell(id, cell.dataset.cpCell, true);
            return false;
        });
        gantt.attachEvent("onGanttScroll", () => this.placeCell());
        gantt.attachEvent("onGanttRender", () => this.placeCell());
        const rowClass = gantt.templates.grid_row_class;
        gantt.templates.grid_row_class = (start, end, task) => {
            const base = rowClass ? rowClass(start, end, task) || "" : "";
            const { cell } = this.editing;
            return cell && !cell.reason && String(cell.id) === String(task.id) ? `${base} o_cp_row_editing` : base;
        };
    }

    // ------------------------------------------------------------------
    // Abrir y colocar
    // ------------------------------------------------------------------
    cellValue(task, field) {
        if (field === "days") {
            return String(this.rowDays(task) ?? "");
        }
        if (field === "preds") {
            return task.cp_preds || "";
        }
        if (this.schedule.rows === "stages") {
            return (field === "start" ? task.cp_start : task.cp_end) || "";
        }
        return isoDay(field === "start" ? task.start_date : task.end_date);
    }

    openCell(id, field, picker = false) {
        const task = this.gantt.getTask(id);
        const reason = this.cellLock(task);
        const before = this.editing.cell;
        const value = this.cellValue(task, field);
        this.editing.cell = {
            id, field, reason, value, original: value, error: "", conflict: "", saving: false,
            seen: { start: task.cp_start, end: task.cp_end, ...(this.schedule.rows === "tasks" ? { preds: task.cp_preds || "" } : {}) },
            box: null,
        };
        this.cellFocus = { picker };
        this.refreshRow(before);
        this.refreshRow(this.editing.cell);
        this.placeCell();
    }

    refreshRow(cell) {
        if (cell && !cell.reason && this.gantt?.isTaskExists(cell.id)) {
            this.gantt.refreshTask(cell.id);
        }
    }

    closeCell() {
        const cell = this.editing.cell;
        this.editing.cell = null;
        this.refreshRow(cell);
    }

    /** El editor sigue a su celda cuando la grilla se mueve o se redibuja. */
    placeCell() {
        const cell = this.editing.cell;
        if (!cell || !this.gantt) {
            return;
        }
        const node = this.gantt.$root?.querySelector(
            `.gantt_grid_data .gantt_row[data-task-id="${cell.id}"] [data-cp-cell="${cell.field}"]`
        )?.closest(".gantt_cell");
        if (!node) {
            return;
        }
        const rect = node.getBoundingClientRect();
        cell.box = { left: rect.left, top: rect.top, width: rect.width, height: rect.height };
    }

    get cellStyle() {
        const { left, top, width, height } = this.editing.cell.box || { left: -9999, top: 0, width: 80, height: 28 };
        // Una fecha necesita lugar para el botón del calendario.
        const wide = ["start", "end"].includes(this.editing.cell.field) ? Math.max(width, 116) : width;
        return `left:${left}px;top:${top}px;width:${wide}px;height:${height}px`;
    }

    /** Debajo de la celda; encima si no cabe. */
    get cellHelpStyle() {
        const box = this.editing.cell.box || { left: -9999, top: 0, height: 28 };
        const left = Math.max(4, Math.min(box.left, window.innerWidth - HELP_WIDTH - 8));
        const below = box.top + box.height + 90 < window.innerHeight;
        return `left:${left}px;max-width:${HELP_WIDTH}px;` + (this.editing.cell.reason ? "" : `width:${HELP_WIDTH}px;`) +
            (below ? `top:${box.top + box.height + 2}px` : `bottom:${window.innerHeight - box.top + 2}px`);
    }

    // ------------------------------------------------------------------
    // Ayuda
    // ------------------------------------------------------------------
    /** Lo escrito en predecesoras, traducido. */
    get cellTranslation() {
        const names = new Map();
        for (const row of this.ganttData?.data || []) {
            if (row.al_number) {
                names.set(row.al_number, row.text);
            }
        }
        const kinds = {
            FS: _t("Fin a comienzo"), SS: _t("Comienzo a comienzo"),
            FF: _t("Fin a fin"), SF: _t("Comienzo a fin"),
        };
        return readPredecessors(this.editing.cell.value).map((item, index) => {
            if (item.number === null) {
                return { key: index, code: item.text, text: "…" };
            }
            const days = Math.abs(item.lag);
            const wait = !item.lag ? "" : item.lag > 0
                ? (days === 1 ? _t("1 día hábil de espera") : _t("%s días hábiles de espera", days))
                : (days === 1 ? _t("1 día hábil de traslape") : _t("%s días hábiles de traslape", days));
            return {
                key: index, code: item.text,
                text: [names.get(item.number) || _t("N° %s", item.number), kinds[item.type], wait].filter(Boolean).join(" · "),
            };
        });
    }

    get cellHint() {
        const task = this.gantt?.isTaskExists(this.editing.cell.id) ? this.gantt.getTask(this.editing.cell.id) : {};
        const keys = _t("Enter guarda, Esc cancela.");
        const milestone = task.al_days === 0;
        const text = {
            days: this.schedule.rows === "tasks"
                ? _t("Días hábiles: conserva el inicio y calcula el fin; 0 es un hito.")
                : _t("Días hábiles: conserva el inicio y calcula el fin."),
            start: milestone ? _t("Un hito tiene una sola fecha.") : _t("Mueve la fila y conserva sus días hábiles."),
            end: milestone ? _t("Un hito tiene una sola fecha.") : _t("Conserva el inicio y calcula los días hábiles."),
            preds: _t("Tipos: FC, CC, FF y CF. Separe varias con punto y coma: 20FC+12; 23CC."),
        }[this.editing.cell.field];
        return `${text} ${keys}`;
    }

    // ------------------------------------------------------------------
    // Teclado y guardado
    // ------------------------------------------------------------------
    onCellInput(ev) {
        this.editing.cell.value = ev.target.value;
        this.editing.cell.error = "";
    }

    onCellKeydown(ev) {
        if (ev.key === "Escape") {
            ev.preventDefault();
            ev.stopPropagation();
            this.closeCell();
        } else if (ev.key === "Enter" || ev.key === "Tab") {
            ev.preventDefault();
            ev.stopPropagation();
            this.saveCell(ev.key === "Enter" ? "down" : ev.shiftKey ? "previous" : "next");
        }
    }

    onCellBlur(ev) {
        const cell = this.editing.cell;
        // Al pasar a otra celda, el campo anterior también pierde el foco.
        if (!cell || ev.target.dataset.cell !== `${cell.id}-${cell.field}` || cell.saving || cell.reason || cell.error || cell.conflict || !document.hasFocus()) {
            return;
        }
        this.saveCell();
    }

    /** La celda que sigue: la misma columna en la fila de abajo, o la columna
     * siguiente (y después, la primera de la fila de abajo). */
    nextCell(id, field, move) {
        const editable = (row) => this.cellLock(this.gantt.getTask(row)) === "";
        const below = (row, step) => {
            let next = step > 0 ? this.gantt.getNext(row) : this.gantt.getPrev(row);
            while (next && this.gantt.isTaskExists(next) && !editable(next)) {
                next = step > 0 ? this.gantt.getNext(next) : this.gantt.getPrev(next);
            }
            return next && this.gantt.isTaskExists(next) ? next : null;
        };
        if (move === "down") {
            const row = below(id, 1);
            return row && { id: row, field };
        }
        const fields = FIELDS[this.schedule.rows].filter((name) => name !== "preds" || this.columnPrefs.numbers);
        const step = move === "next" ? 1 : -1;
        const index = fields.indexOf(field) + step;
        if (fields[index]) {
            return { id, field: fields[index] };
        }
        const row = below(id, step);
        return row && { id: row, field: step > 0 ? fields[0] : fields[fields.length - 1] };
    }

    /** Lleva la fila a la vista sin mover el diagrama de lado. */
    revealRow(id) {
        const gantt = this.gantt;
        const { y, inner_height: height } = gantt.getScrollState();
        const top = gantt.getTaskTop(id);
        if (top < y) {
            gantt.scrollTo(null, top);
        } else if (top + gantt.config.row_height > y + height) {
            gantt.scrollTo(null, top + gantt.config.row_height - height);
        }
    }

    async saveCell(move = null) {
        const cell = this.editing.cell;
        if (!cell || cell.saving || cell.reason) {
            return;
        }
        const target = move && this.nextCell(cell.id, cell.field, move);
        const goOn = () => {
            this.closeCell();
            if (target && this.gantt?.isTaskExists(target.id)) {
                this.revealRow(target.id);
                this.openCell(target.id, target.field);
                // El mensaje de lo que se movió le quita alto a la grilla.
                const opened = this.editing.cell;
                setTimeout(() => {
                    if (this.gantt && this.editing.cell === opened) {
                        this.revealRow(target.id);
                        this.placeCell();
                    }
                }, 100);
            }
        };
        if (cell.value.trim() === cell.original) {
            goOn();
            return;
        }
        cell.saving = true;
        this.state.saving = true;
        let result;
        try {
            const stages = this.schedule.rows === "stages";
            const id = Number(String(cell.id).replace(/^s/, ""));
            result = stages
                ? await this.orm.call(STAGE, "action_gantt_edit_cell", [[id], cell.field, cell.value, cell.seen],
                    { chain: this.state.rescheduleChain })
                : await this.orm.call("project.project", "edit_gantt_cell",
                    [id, cell.field, cell.value, cell.seen, this.state.rescheduleChain]);
        } catch (error) {
            result = { error: error?.data?.message || error?.message || _t("No se pudo guardar el cambio.") };
        } finally {
            cell.saving = false;
            this.state.saving = false;
        }
        if (this.editing.cell !== cell) {
            return;
        }
        if (result.error || result.conflict) {
            cell.error = result.error || "";
            cell.conflict = result.conflict || "";
            this.cellFocus = null;
            this.cellInput.el?.focus();
            return;
        }
        this.closeCell();
        await this.reloadInPlace();
        this.onCellSaved(result);
        goOn();
    }

    onCellSaved(result) {
        this.state.lastSavedAt = new Date().toLocaleTimeString();
        if (this.schedule.rows === "stages") {
            this.notifyStage(result);
            return;
        }
        this.editor?._applyServerResult(result);
        this.onChanged(result);
    }

    async updateCell() {
        this.closeCell();
        await this.reloadInPlace();
    }

    /** Recarga sin perder el lugar ni las ramas cerradas. */
    async reloadInPlace() {
        const { x, y } = this.gantt.getScrollState();
        const closed = [];
        this.gantt.eachTask((task) => {
            if (task.$open === false && this.gantt.hasChild(task.id)) {
                closed.push(task.id);
            }
        });
        await this.reload();
        for (const id of closed) {
            if (this.gantt?.isTaskExists(id)) {
                this.gantt.close(id);
            }
        }
        this.gantt?.scrollTo(x, y);
    }

    onChanged(result) {
        super.onChanged(result);
        for (const row of result?.rescheduled || []) {
            if (this.gantt?.isTaskExists(row.id)) {
                Object.assign(this.gantt.getTask(row.id), { cp_start: row.start, cp_end: row.end });
            }
        }
    }

    /** «Deshacer» también devuelve las predecesoras: se vuelven a leer. */
    async undoChain() {
        const links = (this.state.chain?.undo || []).some((change) => change.links);
        await super.undoChain();
        if (links) {
            const { chain } = this.state;
            await this.reloadInPlace();
            this.state.chain = chain;
        }
    }
};
