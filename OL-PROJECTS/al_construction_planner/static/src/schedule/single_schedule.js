/** @odoo-module **/

/**
 * Paquete 30 de CREVAL, CR-222.
 *
 * `StartGuard`: lo que responde el servidor cuando una fecha no se cambia sin
 * más. Con orden emitida, el motivo debajo de la barra de herramientas; con la
 * partida empezada, la ventana «Cambiar el inicio», que pide un motivo y repite
 * el cambio con él.
 *
 * `SingleSchedule`: la obra con un solo cronograma. Títulos, partidas con sus
 * actividades plegadas, hitos y controles.
 */
import { Component, onMounted, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { escapeText } from "@al_project_gantt_base/js/gantt_setup";

export class StartChangeDialog extends Component {
    static template = "al_construction_planner.StartChangeDialog";
    static components = { Dialog };
    static props = { question: Object, answer: Function, close: Function };

    setup() {
        this.state = useState({ reason: "" });
        const keep = useRef("keep");
        // Lo elegido de entrada es conservar el inicio.
        onMounted(() => keep.el.focus());
    }

    get title() {
        return _t("Cambiar el inicio · %s", this.props.question.name);
    }

    keep() {
        this.props.close();
    }

    change() {
        const reason = this.state.reason.trim();
        if (reason) {
            this.props.answer(reason);
            this.props.close();
        }
    }
}

export const StartGuard = (Base) => class extends Base {
    setup() {
        super.setup();
        this.dialogs = useService("dialog");
        this.kept = useState({ notice: null });
    }

    get noticeTemplate() {
        return "al_construction_planner.ScheduleKept";
    }

    /** ¿El servidor no guardó nada porque la fecha se conserva? */
    isKept(result) {
        return Boolean(result?.held || result?.question);
    }

    /** Repite la llamada con el motivo, si la persona decide cambiar el inicio. */
    async answered(call) {
        this.kept.notice = null;
        const result = await call({});
        if (!result?.question) {
            return result;
        }
        const reason = await new Promise((resolve) => {
            this.dialogs.add(StartChangeDialog, { question: result.question, answer: resolve }, { onClose: () => resolve("") });
        });
        return reason ? call({ context: { construction_start_reason: reason } }) : result;
    }

    async saveChanges(changeset) {
        this.state.saving = true;
        try {
            return await this.answered((kwargs) =>
                this.orm.call("project.project", "apply_gantt_changes", [changeset], kwargs));
        } finally {
            this.state.saving = false;
        }
    }

    onChanged(result) {
        super.onChanged(result);
        if (this.isKept(result)) {
            // La barra vuelve a donde estaba.
            this.reloadInPlace().then(() => this.showKept(result));
        }
    }

    showKept(result) {
        this.kept.notice = result.held || {
            text: _t("%s conserva su inicio.", result.question.name), started: true,
        };
    }

    async openKeptOrder() {
        const { model, id } = this.kept.notice;
        await this.action.doAction({ type: "ir.actions.act_window", res_model: model, res_id: id, views: [[false, "form"]] });
    }

    startLockHtml(task) {
        return task.cp_start_lock
            ? `<i class="fa fa-lock me-1 o_cp_start_lock" title="${escapeText(task.cp_start_lock)}"></i>` : "";
    }
};

export const SingleSchedule = (Base) => class extends Base {
    setup() {
        super.setup();
        Object.assign(this.schedule, { single: false, moveTo: "" });
    }

    transformGanttData(ganttData, payload) {
        const result = super.transformGanttData(ganttData, payload);
        const construction = payload.construction || {};
        this.schedule.single = Boolean(construction.single_schedule);
        this.schedule.moveTo = construction.move_to || "";
        if (this.schedule.single && this.schedule.rows === "tasks") {
            for (const row of result.data) {
                // Las actividades se ven al desplegar su partida.
                row.open = row.cp_kind !== "partida";
            }
            result.data.sort((a, b) => a.al_number - b.al_number);
        }
        return result;
    }

    setupGantt() {
        super.setupGantt();
        const { templates } = this.gantt;
        const taskClass = templates.task_class;
        templates.task_class = (start, end, task) => {
            const base = taskClass(start, end, task);
            return [
                task.cp_kind ? base.replace(/o_cp_project_(title|task)/, "") + ` o_cp_kind_${task.cp_kind}` : base,
                task.cp_start_lock ? "o_cp_start_locked" : "",
            ].join(" ");
        };
    }

    /** Lo desplegado sigue desplegado: al leer de nuevo, las partidas llegan
     * plegadas. */
    async reloadInPlace() {
        const opened = [];
        this.gantt.eachTask((task) => {
            if (task.cp_kind === "partida" && task.$open) {
                opened.push(task.id);
            }
        });
        await super.reloadInPlace();
        for (const id of opened) {
            if (this.gantt?.isTaskExists(id)) {
                this.gantt.open(id);
            }
        }
    }

    /** «Mover todo el cronograma al …»: conserva días hábiles y predecesoras. */
    async moveSchedule() {
        this.state.saving = true;
        let result;
        try {
            result = await this.orm.call("project.project", "construction_move_gantt_schedule", [[this.siteId]]);
        } finally {
            this.state.saving = false;
        }
        await this.reloadInPlace();
        this.editor?._applyServerResult(result);
        this.onChanged(result);
    }
};
