/** @odoo-module **/

/**
 * Línea base en el Cronograma (paquete 23, CR-180): «Fin base», «Desvío» en
 * días hábiles, la barra gris y el menú para elegir con cuál comparar, guardar
 * la de hoy y proponer otra referencia.
 *
 * El servidor decide con cuál se compara (la que dejó el usuario o la de
 * referencia) y entrega ya el fin base y el desvío de cada fila.
 */
import { Component, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { useAutofocus, useService } from "@web/core/utils/hooks";
import { barTextHtml, baselineBarHtml, escapeText } from "@al_project_gantt_base/js/gantt_setup";
import { toPlainDate } from "@al_project_gantt_base/js/gantt_adapter";

/** «+2 d» en rojo, «−1 d» en verde; sin desvío, vacío. */
export function varianceHtml(task) {
    if (task.cp_base_new) {
        return `<span class="o_cp_calculated">${escapeText(_t("Nueva"))}</span>`;
    }
    const days = task.cp_variance;
    if (!days) {
        return "";
    }
    return `<span class="${days > 0 ? "algantt-late" : "algantt-early"}">${days > 0 ? "+" : "−"}${Math.abs(days)} d</span>`;
}

/** Lo que trae el servidor de una fila contra su línea base. */
export function baselineFields(item) {
    return {
        cp_base_end: item?.base_end || "",
        cp_base_new: Boolean(item?.baseline_new),
        cp_variance: item?.baseline_variance_days || 0,
    };
}

/** La barra de una fila de días enteros (las etapas y sus títulos). */
export function baselineBarDates(item) {
    const start = toPlainDate(item?.base_start);
    const end = toPlainDate(item?.base_end);
    if (!start || !end) {
        return {};
    }
    end.setDate(end.getDate() + 1);
    return { al_baseline_start: start, al_baseline_end: end };
}

const shortDay = (text) => (text ? text.split("-").reverse().join("/") : "");

/** «Guardar la planificación de hoy…». */
export class SaveBaselineDialog extends Component {
    static template = "al_construction_planner.SaveBaselineDialog";
    static components = { Dialog };
    static props = { name: String, isFirst: Boolean, onSave: Function, close: Function };

    setup() {
        this.state = useState({ name: this.props.name, saving: false });
        useAutofocus({ refName: "name", selectAll: true });
    }

    async save() {
        if (!this.state.name.trim() || this.state.saving) {
            return;
        }
        this.state.saving = true;
        try {
            await this.props.onSave(this.state.name.trim());
            this.props.close();
        } finally {
            this.state.saving = false;
        }
    }
}

/** «Proponer como referencia…»: una línea base guardada y el motivo. */
export class ProposeBaselineDialog extends Component {
    static template = "al_construction_planner.ProposeBaselineDialog";
    static components = { Dialog };
    static props = {
        baselines: Array, reference: String, selected: Number, onPropose: Function, close: Function,
    };

    setup() {
        this.state = useState({ baselineId: this.props.selected, reason: "", saving: false });
        useAutofocus({ refName: "reason" });
    }

    get canSend() {
        return Boolean(this.state.baselineId && this.state.reason.trim() && !this.state.saving);
    }

    async send() {
        if (!this.canSend) {
            return;
        }
        this.state.saving = true;
        try {
            await this.props.onPropose(this.state.baselineId, this.state.reason.trim());
            this.props.close();
        } finally {
            this.state.saving = false;
        }
    }
}

export const ScheduleBaseline = (Base) => class extends Base {
    setup() {
        super.setup();
        this.dialog = useService("dialog");
        // Abierto desde un cambio de línea base o un aviso: con cuál compara,
        // sin tocar lo que dejó el usuario.
        this.compareWith = this.props.action?.context?.construction_baseline_id || null;
        this.schedule.baseline = { id: false };
    }

    getOptions() {
        const options = super.getOptions();
        if (this.compareWith) {
            options.construction_baseline_id = this.compareWith;
        }
        return options;
    }

    transformGanttData(ganttData, payload) {
        this.schedule.baseline = payload.construction?.baseline || { id: false };
        this.state.baselineId = this.schedule.baseline.id || null;
        return super.transformGanttData(ganttData, payload);
    }

    configSignature() {
        return JSON.stringify([super.configSignature(), Boolean(this.state.baselineId)]);
    }

    selectPlan(plan) {
        const site = this.siteId;
        super.selectPlan(plan);
        if (site && site !== this.siteId) {
            this.compareWith = null;
        }
    }

    async onRowsChange(rows) {
        if (rows !== this.schedule.rows) {
            this.compareWith = null;
        }
        await super.onRowsChange(rows);
    }

    // ------------------------------------------------------------------
    // Grilla y diagrama
    // ------------------------------------------------------------------
    planColumns() {
        return {
            ...super.planColumns(),
            cp_base_end: {
                name: "cp_base_end", label: `<span class="o_cp_calculated">${escapeText(_t("Fin base"))}</span>`,
                align: "left", width: 84, resize: true,
                template: (task) => `<span class="o_cp_calculated">${shortDay(task.cp_base_end)}</span>`,
            },
            cp_variance: {
                name: "cp_variance", label: _t("Desvío"), align: "right", width: 52, resize: true,
                template: varianceHtml,
            },
        };
    }

    get baselineColumns() {
        return this.state.baselineId ? ["cp_base_end", "cp_variance"] : [];
    }

    setupGantt() {
        super.setupGantt();
        if (!this.state.baselineId) {
            return;
        }
        // El texto de una etapa es propio: se le agrega la barra base que las
        // demás filas ya traen.
        const gantt = this.gantt;
        const text = gantt.templates.task_text;
        gantt.templates.task_text = (start, end, task) => {
            const bar = task.cp_stage ? baselineBarHtml(gantt, start, task) : "";
            return bar ? barTextHtml(text(start, end, task)) + bar : text(start, end, task);
        };
    }

    /** Después de mover sin recargar: el desvío de las filas que cambiaron. */
    onChanged(result) {
        super.onChanged(result);
        const baseline = result?.construction_baseline;
        if (!baseline || !this.state.baselineId) {
            return;
        }
        if (baseline.summary.id !== this.state.baselineId) {
            // Se compara con otra que la que dejó el usuario.
            this.reload();
            return;
        }
        Object.assign(this.schedule.baseline, baseline.summary);
        for (const [id, days] of Object.entries(baseline.rows)) {
            if (this.gantt?.isTaskExists(id)) {
                this.gantt.getTask(id).cp_variance = days || 0;
            }
        }
        this.gantt?.render();
    }

    /** El desvío de la obra, en la ayuda de «Fin programado». */
    get termFinishTitle() {
        const { name, deviation_text: deviation } = this.schedule.baseline;
        const same = this.schedule.rows === "tasks" || !this.schedule.hasProjectSchedule;
        return deviation && same
            ? `${super.termFinishTitle}. ${_t("Desvío contra «%(name)s»: %(days)s", { name, days: deviation })}`
            : super.termFinishTitle;
    }

    // ------------------------------------------------------------------
    // Menú «Línea base»
    // ------------------------------------------------------------------
    get baselineMenuTemplate() {
        return "al_construction_planner.ScheduleBaselineMenu";
    }

    get canSaveBaseline() {
        return Boolean(this.schedule.baseline.can_save);
    }

    /** «Referencia · 98 tareas · automática». */
    baselineDetail(baseline) {
        const count = this.schedule.rows === "stages"
            ? (baseline.task_count === 1 ? _t("1 etapa") : _t("%s etapas", baseline.task_count))
            : (baseline.task_count === 1 ? _t("1 tarea") : _t("%s tareas", baseline.task_count));
        return [
            baseline.is_reference ? _t("Referencia") : baseline.day, count,
            baseline.automatic ? _t("automática") : _t("guardada a mano"),
        ].join(" · ");
    }

    get proposableBaselines() {
        return (this.state.baselines || []).filter((item) => item.can_propose && !item.is_reference);
    }

    async setBaseline(baselineId) {
        const key = `${this.siteId}:${this.schedule.rows}`;
        const baselines = { ...(this.schedule.view_prefs.baselines || {}) };
        // La referencia no se guarda: si cambia, la pantalla la sigue.
        delete baselines[key];
        if (!baselineId || baselineId !== this.schedule.baseline.reference_id) {
            baselines[key] = baselineId || 0;
        }
        this.compareWith = null;
        await this.savePrefs({ baselines });
        await this.reload();
    }

    onCaptureBaseline() {
        const today = new Date();
        const pad = (value) => String(value).padStart(2, "0");
        const day = `${pad(today.getDate())}/${pad(today.getMonth() + 1)}/${today.getFullYear()}`;
        this.dialog.add(SaveBaselineDialog, {
            name: _t("Planificación del %s", day),
            isFirst: !this.schedule.baseline.reference_id,
            onSave: async (name) => {
                const saved = await this.orm.call(
                    "project.project", "action_construction_save_baseline",
                    [[this.siteId], this.schedule.rows, name]
                );
                this.notification.add(
                    saved.is_reference
                        ? _t("Se guardó «%s» y es la referencia de este cronograma.", saved.name)
                        : _t("Se guardó «%s». La referencia no cambia.", saved.name),
                    { type: "success" }
                );
                await this.reload();
            },
        });
    }

    onProposeBaseline() {
        const options = this.proposableBaselines;
        const current = options.find((item) => item.id === this.state.baselineId) || options[0];
        this.dialog.add(ProposeBaselineDialog, {
            baselines: options.map(({ id, name }) => ({ id, name })),
            reference: (this.state.baselines || []).find((item) => item.is_reference)?.name || "",
            selected: current?.id || 0,
            onPropose: async (baselineId, reason) => {
                const change = await this.orm.call(
                    "project.project", "action_construction_propose_baseline",
                    [[this.siteId], baselineId, reason]
                );
                this.notification.add(
                    change.state === "approved"
                        ? _t("Cambio de línea base %s aprobado.", change.name)
                        : _t("Se envió el cambio de línea base %s. Hasta su aprobación rige la referencia de hoy.", change.name),
                    { type: "success" }
                );
                await this.reload();
            },
        });
    }

    openBaselineChange() {
        this.action.doAction({
            type: "ir.actions.act_window", res_model: "construction.baseline.change",
            res_id: this.schedule.baseline.change.id, views: [[false, "form"]],
        });
    }
};
