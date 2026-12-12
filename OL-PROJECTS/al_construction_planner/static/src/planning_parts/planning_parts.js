/** @odoo-module **/
/**
 * Paquete 1.30, M130-01 y M130-02: estado de la planificación de la obra.
 *
 * - PlanningStrip: la tira de cinco íconos (Inicio y árbol de recursos).
 * - PlanningMatrix: la matriz de la ficha de la obra (widget de vista).
 * - RequiredPartsField: las cinco etiquetas de «Partes exigidas para operar».
 * - operation_blocked: el diálogo que detiene una operación.
 */
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

const PROJECT = "project.project";

export const PARTS = [
    { code: "scope", name: _t("Alcance"), icon: "fa-sitemap" },
    { code: "time", name: _t("Tiempo"), icon: "fa-calendar" },
    { code: "cost", name: _t("Costo"), icon: "fa-money" },
    { code: "materials", name: _t("Materiales"), icon: "fa-cubes" },
    { code: "labor", name: _t("Mano de obra"), icon: "fa-users" },
];

export const STATE_LABELS = {
    approved: _t("Aprobado"),
    loaded: _t("Cargado"),
    none: _t("Sin cargar"),
};

/** Tira de cinco cuadros de 24 px; el título dice parte, estado y cuenta. */
export class PlanningStrip extends Component {
    static template = "al_construction_planner.PlanningStrip";
    static props = { strip: { type: Array }, small: { type: Boolean, optional: true } };

    title(part) {
        return `${part.name}: ${STATE_LABELS[part.state]} · ${part.count} / ${part.total}` +
            (part.missing ? ` · ${_t("Falta y la empresa la exige")}` : "");
    }
}

/** Matriz de planificación de la ficha de la obra. */
export class PlanningMatrix extends Component {
    static template = "al_construction_planner.PlanningMatrix";
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null, showAll: false });
        onWillStart(() => this.load());
    }

    get projectId() {
        return this.props.record.resId;
    }

    async load() {
        if (!this.projectId) {
            return;
        }
        this.state.data = await this.orm.call(PROJECT, "get_construction_planning_matrix",
                                              [[this.projectId]]);
    }

    get rows() {
        const rows = this.state.data.rows;
        return this.state.showAll ? rows : rows.slice(0, 5);
    }

    stateLabel(state) {
        return STATE_LABELS[state];
    }

    operatesLabel(row) {
        return { yes: _t("Sí"), no: _t("No"), authorized: _t("Autorizada") }[row.operates];
    }

    percent(part) {
        return part.total ? Math.round((100 * part.count) / part.total) : 0;
    }

    async open(part, groupId = false) {
        const action = await this.orm.call(PROJECT, "action_construction_planning_open",
                                           [[this.projectId], part, groupId]);
        if (action.type === "ir.actions.act_window" && !action.views) {
            // Las acciones del servidor que solo traen ``view_mode``.
            action.views = action.view_mode.split(",").map((mode) => [false, mode]);
        }
        await this.action.doAction(action);
    }

    async request() {
        await this.props.record.save();
        const action = await this.orm.call(PROJECT, "action_construction_request_operation",
                                           [[this.projectId]]);
        await this.action.doAction(action, {
            onClose: async () => {
                await this.props.record.load();
                await this.load();
            },
        });
    }

    async restore() {
        await this.orm.call(PROJECT, "action_construction_restore_parts", [[this.projectId]]);
        await this.props.record.load();
        await this.load();
    }
}

registry.category("view_widgets").add("construction_planning_matrix", {
    component: PlanningMatrix,
});

/** «Partes exigidas para operar»: cinco etiquetas; el Alcance no se apaga. */
export class RequiredPartsField extends Component {
    static template = "al_construction_planner.RequiredPartsField";
    static props = { ...standardFieldProps };

    get parts() {
        const value = new Set((this.props.record.data[this.props.name] || "").split(","));
        value.add("scope");
        return PARTS.map((part) => ({ ...part, on: value.has(part.code), locked: part.code === "scope" }));
    }

    toggle(part) {
        if (part.locked || this.props.readonly) {
            return;
        }
        const on = new Set(this.parts.filter((p) => p.on).map((p) => p.code));
        if (on.has(part.code)) {
            on.delete(part.code);
        } else {
            on.add(part.code);
        }
        const value = PARTS.map((p) => p.code).filter((code) => on.has(code)).join(",");
        this.props.record.update({ [this.props.name]: value });
    }
}

registry.category("fields").add("construction_required_parts", {
    component: RequiredPartsField,
    supportedTypes: ["char"],
});

/** Diálogo «Aún no se puede …» (M130-02, punto 11). */
export class OperationBlockedDialog extends Component {
    static template = "al_construction_planner.OperationBlockedDialog";
    static components = { Dialog };
    static props = {
        close: Function,
        title: String,
        subtitle: String,
        parts: Array,
        projectId: Number,
        canRequest: Boolean,
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
    }

    async request() {
        const action = await this.orm.call(PROJECT, "action_construction_request_operation",
                                           [[this.props.projectId]]);
        this.props.close();
        await this.action.doAction(action);
    }
}

registry.category("actions").add("al_construction_planner.operation_blocked", (env, action) => {
    const params = action.params || {};
    env.services.dialog.add(OperationBlockedDialog, {
        title: params.title,
        subtitle: params.subtitle,
        parts: params.parts || [],
        projectId: params.project_id,
        canRequest: Boolean(params.can_request),
    });
});
