/** @odoo-module **/
/**
 * Paquete 1.30, M130-01 y M130-02: estado de la planificación de la obra.
 *
 * - PlanningStrip: la tira de cinco íconos (Inicio y árbol de recursos).
 * - PlanningMatrix: la matriz de la ficha de la obra (widget de vista).
 * - RequiredPartsField: las cinco etiquetas de «Partes exigidas para operar».
 * - operation_blocked: el diálogo que detiene una operación.
 */
import { Component, onWillStart, onWillUpdateProps, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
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

    cellClass(part) {
        // Paquete 24, CR-184: los tres estados de las tarjetas.
        const state = { ok: "approved", pending: "loaded", missing: "stop", na: "none" }[part.content];
        return state || part.state;
    }

    title(part) {
        if (part.content) {
            return `${part.name}: ${part.text}`;
        }
        return `${part.name}: ${STATE_LABELS[part.state]} · ${part.count} / ${part.total}` +
            (part.missing ? ` · ${_t("Falta y la empresa la exige")}` : "");
    }
}

const PART_TITLES = {
    missing: (name, count) => (count === 1 ? _t("%s · 1 partida por completar", name)
        : _t("%(name)s · %(count)s partidas por completar", { name, count })),
    pending: (name, count) => (count === 1 ? _t("%s · 1 partida con las fechas de presupuestos", name)
        : _t("%(name)s · %(count)s partidas con las fechas de presupuestos", { name, count })),
};

/**
 * Paquete 24 de CREVAL, CR-184: las cinco tarjetas con lo que falta y, debajo,
 * la lista de la elegida. La cuenta sale de los estados que da el servidor; el
 * filtro por especialidad solo los vuelve a contar.
 */
export class PlanningCards extends Component {
    static template = "al_construction_planner.PlanningCards";
    static components = { Dropdown, DropdownItem };
    static props = {
        content: Object,
        projectId: Number,
        reload: Function,
        slots: { type: Object, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.state = useState({ group: false, part: false });
    }

    get group() {
        return this.props.content.groups.find((group) => group.id === this.state.group);
    }

    get partidas() {
        const { partidas } = this.props.content;
        return this.group ? partidas.filter((p) => p.group === this.group.id) : partidas;
    }

    get cards() {
        if (!this.group) {
            return this.props.content.cards;
        }
        return this.props.content.cards.map((card) => {
            const states = this.partidas.map((p) => p.parts[card.code]);
            const count = (state) => states.filter((s) => s === state).length;
            const missing = count("missing");
            const pending = count("pending");
            const na = count("na");
            const total = states.length - na;
            const state = missing ? "missing" : pending ? "pending" : total ? "ok" : "na";
            const text = {
                missing: missing === 1 ? _t("Falta 1") : _t("Faltan %s", missing),
                pending: _t("%s por confirmar", pending),
                ok: _t("Completo"),
                na: _t("No aplica"),
            }[state];
            return { ...card, missing, pending, na, total, state, text,
                     done: total - missing - pending };
        });
    }

    /** La elegida; al abrir, la primera con faltantes. */
    get selected() {
        const cards = this.cards;
        return (
            cards.find((card) => card.code === this.state.part) ||
            cards.find((card) => card.state === "missing") ||
            cards.find((card) => card.state === "pending") ||
            cards[0]
        );
    }

    countLabel(card) {
        const { done, total, na, missing, pending } = card;
        const parts = [
            missing || pending
                ? _t("%(done)s de %(total)s completas", { done, total })
                : na
                  ? _t("%(done)s de %(total)s", { done, total })
                  : _t("%(done)s de %(total)s partidas", { done, total }),
        ];
        if (missing && pending) {
            parts.push(_t("%s por confirmar", pending));
        }
        if (na) {
            parts.push(na === 1 ? _t("1 no aplica") : _t("%s no aplican", na));
        }
        return parts.join(" · ");
    }

    width(card, key) {
        return card.total ? (100 * card[key]) / card.total : 0;
    }

    get summary() {
        const cards = this.cards;
        const sum = (key) => cards.reduce((total, card) => total + card[key], 0);
        const count = this.partidas.length;
        const missing = sum("missing");
        const pending = sum("pending");
        const parts = [count === 1 ? _t("1 partida") : _t("%s partidas", count)];
        if (missing) {
            parts.push(missing === 1 ? _t("1 dato que falta") : _t("%s datos que faltan", missing));
        }
        if (pending) {
            parts.push(_t("%s por confirmar", pending));
        }
        return parts.join(" · ");
    }

    get rows() {
        const card = this.selected;
        return this.props.content.issues.filter(
            (issue) => issue.part === card.code && (!this.group || issue.group === this.group.id)
        );
    }

    get listTitle() {
        const card = this.selected;
        const make = PART_TITLES[card.state];
        return make ? make(card.name, card[card.state]) : card.name;
    }

    get pendingRows() {
        return this.rows.filter((row) => row.state === "pending");
    }

    get canConfirm() {
        return (
            this.selected.code === "time" && this.props.content.can_confirm && this.pendingRows.length > 0
        );
    }

    select(card) {
        this.state.part = card.code;
    }

    confirmDates() {
        const count = this.pendingRows.length;
        this.dialog.add(ConfirmationDialog, {
            title: _t("Confirmar las fechas"),
            body: _t(
                "%s partida(s) quedan con las fechas de presupuestos como definitivas. En la hoja se pueden desmarcar.",
                count
            ),
            confirmLabel: _t("Confirmar"),
            cancelLabel: _t("Volver"),
            confirm: async () => {
                await this.orm.call(PROJECT, "action_construction_confirm_dates", [
                    [this.props.projectId],
                    this.state.group,
                ]);
                await this.props.reload();
            },
            cancel: () => {},
        });
    }

    async goToCell(row) {
        const action = await this.orm.call(PROJECT, "action_construction_content_open", [
            [this.props.projectId],
            row.key,
            row.part,
            row.field,
        ]);
        await this.action.doAction(action);
    }
}

/** Tarjetas del plan de recursos, con lo de fuera de la venta y los tramos. */
export class PlanContent extends Component {
    static template = "al_construction_planner.PlanContent";
    static components = { PlanningCards };
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ data: null });
        onWillStart(() => this.load(this.props));
        onWillUpdateProps((next) => this.load(next));
    }

    get projectId() {
        return this.props.record.data.project_id.id;
    }

    async load(props = this.props) {
        const { resId } = props.record;
        this.state.data = resId
            ? await this.orm.call("construction.resource.plan", "get_construction_plan_content", [[resId]])
            : null;
    }
}

registry.category("view_widgets").add("construction_plan_content", { component: PlanContent });

/** Matriz de planificación de la ficha de la obra. */
export class PlanningMatrix extends Component {
    static template = "al_construction_planner.PlanningMatrix";
    static components = { PlanningCards };
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null, showAll: false, byGroup: false });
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

/** «Partes que detienen el envío del plan»: cualquiera se apaga (CR-185). */
export class SendPartsField extends RequiredPartsField {
    get parts() {
        const value = new Set((this.props.record.data[this.props.name] || "").split(","));
        return PARTS.map((part) => ({ ...part, on: value.has(part.code), locked: false }));
    }
}

registry.category("fields").add("construction_send_parts", {
    component: SendPartsField,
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
