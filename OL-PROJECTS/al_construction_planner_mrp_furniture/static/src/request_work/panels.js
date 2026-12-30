/** @odoo-module **/

/** Paquete 1.33, M133-08: los paneles de la derecha de la vista de trabajo. */
import {
    Component, markup, onMounted, onWillStart, onWillUnmount, useExternalListener, useRef, useState,
} from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { REQUEST, materialsText } from "./common";

export class RwPanel extends Component {
    static template = "al_construction_planner_mrp_furniture.RwPanel";
    static props = { title: String, close: Function, slots: Object };
    setup() {
        const root = useRef("root");
        useExternalListener(window, "keydown", (ev) => {
            if (ev.key === "Escape") {
                ev.stopPropagation();
                this.props.close();
            }
        }, { capture: true });
        const before = document.activeElement;
        onMounted(() => {
            (root.el.querySelector(".o_rp_body input, .o_rp_body select, .o_rp_body textarea")
                || root.el.querySelector(".o_rp_confirm") || root.el).focus();
        });
        onWillUnmount(() => before?.focus?.());
    }
}

class BasePanel extends Component {
    static components = { RwPanel };
    static props = { requestId: Number, stage: { type: String, optional: true }, close: Function,
        onDone: Function };
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null, busy: false, date: "", reason: "" });
        onWillStart(() => this.start());
    }
    async start() {}
    async run(method, args) {
        this.state.busy = true;
        let result;
        try {
            result = await this.orm.call(REQUEST, method, [this.props.requestId, ...args]);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
        await this.props.onDone(result);
    }
}

/** Pantallas 8, 9 y 13 b: aprobar, enviar a aprobación o pedir. */
export class RequestPanel extends BasePanel {
    static template = "al_construction_planner_mrp_furniture.RequestPanel";
    async start() {
        this.state.data = await this.orm.call(
            REQUEST, "get_request_panel", [this.props.requestId, this.props.stage]);
        this.state.date = this.state.data.date;
    }
    materials(count) {
        return materialsText(count);
    }
    get disabled() {
        const data = this.state.data;
        return this.state.busy || !this.state.date
            || (data.reason_required && !this.state.reason.trim())
            || data.groups.some((g) => !g.partner_id && !g.chosen);
    }
    /** M131-04: una fila por contrata; las que eligen la misma se juntan. */
    get rows() {
        const rows = [];
        for (const group of this.state.data.groups) {
            const partner = group.partner_id || Number(group.chosen) || false;
            const same = partner && rows.find((row) => row.partner === partner);
            if (same) {
                same.groups.push(group);
            } else {
                rows.push({ partner, groups: [group], key: rows.length });
            }
        }
        return rows.map((row) => ({
            ...row,
            planned: row.groups.every((g) => g.partner_id),
            name: row.groups[0].name
                || this.state.data.partners.find((p) => p.id === row.partner)?.name,
            spaces: row.groups.map((g) => g.spaces).join(" · "),
            chosen: row.groups.filter((g) => !g.partner_id),
        }));
    }
    split(row) {
        for (const group of row.chosen) {
            group.chosen = "";
        }
    }
    confirm() {
        if (this.disabled) {
            return;
        }
        const { data, date, reason } = this.state;
        if (data.stage === "assembly") {
            return this.run("action_request_assembly", [date, data.groups.map((group) => ({
                partner_id: group.partner_id || Number(group.chosen) || false,
                space_ids: group.space_ids,
            })), reason || false]);
        }
        return data.approves
            ? this.run("action_approve_and_request", [date, reason || false])
            : this.run("action_request_cut", [date]);
    }
}

/** Pantalla 14: copiar material de otro requerimiento de la obra. */
export class CopyPanel extends BasePanel {
    static template = "al_construction_planner_mrp_furniture.CopyPanel";
    async start() {
        this.state.data = await this.orm.call(
            REQUEST, "get_copy_sources", [this.props.requestId, this.props.stage]);
    }
    confirm() {
        return this.run("action_copy_from", [this.props.stage, this.state.chosen]);
    }
}

export class HistoryPanel extends BasePanel {
    static template = "al_construction_planner_mrp_furniture.HistoryPanel";
    async start() {
        this.state.data = (await this.orm.call(REQUEST, "get_history", [this.props.requestId]))
            .map((message) => ({ ...message, body: markup(message.body) }));
    }
}

/** «Ver solicitud» cuando el exceso se aprueba en esta misma vista. */
export class PendingPanel extends BasePanel {
    static template = "al_construction_planner_mrp_furniture.PendingPanel";
    static props = { ...BasePanel.props, text: String, withdraw: [String, Boolean] };
    confirm() {
        return this.run(this.props.withdraw, []);
    }
}

/** M133-09 · «Partir requerimiento». */
export class SplitPanel extends BasePanel {
    static template = "al_construction_planner_mrp_furniture.SplitPanel";
    async start() {
        this.state.data = await this.orm.call(REQUEST, "get_split_panel", [this.props.requestId]);
        this.state.date = this.state.data.date;
        this.state.chosen = {};
        this.state.open = {};
    }
    count(group) {
        return group.items.filter((item) => this.state.chosen[item.id]).length;
    }
    get moved() {
        return this.state.data.groups.reduce((sum, group) => sum + this.count(group), 0);
    }
    noun(count) {
        return this.state.data.nouns[count === 1 ? 0 : 1];
    }
    toggle(group) {
        const all = this.count(group) === group.items.length;
        for (const item of group.items) {
            this.state.chosen[item.id] = !all;
        }
    }
    get disabled() {
        return this.state.busy || !this.moved || this.moved === this.state.data.total
            || !this.state.date || !this.state.reason.trim();
    }
    confirm() {
        const ids = this.state.data.groups.flatMap((g) => g.items.map((i) => i.id))
            .filter((id) => this.state.chosen[id]);
        return this.run("action_split", [ids, this.state.date, this.state.reason]);
    }
}

/** M133-09 · «Fusionar con otro». */
export class MergePanel extends BasePanel {
    static template = "al_construction_planner_mrp_furniture.MergePanel";
    async start() {
        this.state.data = await this.orm.call(REQUEST, "get_merge_panel", [this.props.requestId]);
        // M135-01: con más de uno, elige la persona; se cancela el elegido.
        const { options } = this.state.data;
        this.state.chosen = options.length === 1 ? options[0].id : false;
    }
    // Con el nombre de la variable del bucle, OWL pintaría siempre este.
    get chosen() {
        return this.state.data.options.find((option) => option.id === this.state.chosen);
    }
    confirm() {
        return this.run("action_merge", [this.state.chosen, this.state.reason]);
    }
}
