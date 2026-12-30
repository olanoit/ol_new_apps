/** @odoo-module **/

/** Reposición a planta: aprobar, rechazar y nivel exigido (paquete 1.36, M136-01). */
import { Component, onWillStart, useEffect, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { badgeSelectionField, BadgeSelectionField } from "@web/views/fields/badge_selection/badge_selection_field";

export const REPLACEMENT = "construction.replacement.request";

/** Abre un diálogo desde el botón de la ficha y la vuelve a leer al terminar. */
export function replacementDialog(component) {
    return (env, action) => {
        env.services.dialog.add(component, {
            replacementId: action.params.replacement_id, name: action.params.name || "",
            onDone: () => env.services.action.doAction("soft_reload"),
        });
    };
}

const dialogProps = { replacementId: Number, name: String, onDone: Function, close: Function };

export class ReplacementApproveDialog extends Component {
    static template = "al_construction_planner_mrp_request.ApproveDialog";
    static components = { Dialog };
    static props = dialogProps;
    setup() {
        this.orm = useService("orm");
        this.state = useState({
            data: null, materials: [], date: "", note: "", adding: false, term: "", found: [], busy: false,
        });
        onWillStart(async () => {
            this.state.data = await this.orm.call(REPLACEMENT, "get_approval_data", [this.props.replacementId]);
            this.state.materials = this.state.data.materials;
            this.state.date = this.state.data.date;
        });
    }
    async search(ev) {
        const term = ev.target.value;
        this.state.term = term;
        const found = term.trim().length < 3 ? [] : await this.orm.silent.call(
            REPLACEMENT, "search_replacement_material", [this.props.replacementId, term]);
        if (this.state.term === term) {
            this.state.found = found;
        }
    }
    add(row) {
        if (!this.state.materials.some((m) => m.product_id === row.product_id)) {
            this.state.materials.push({ ...row, qty: 1 });
        }
        Object.assign(this.state, { adding: false, term: "", found: [] });
    }
    get disabled() {
        return this.state.busy || !this.state.date
            || (this.state.data.needs_material && !this.state.materials.some((m) => m.qty > 0));
    }
    async confirm() {
        this.state.busy = true;
        try {
            await this.orm.call(REPLACEMENT, "action_approve", [
                this.props.replacementId,
                this.state.materials.map((m) => ({ product_id: m.product_id, qty: m.qty })),
                this.state.date, this.state.note]);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
        await this.props.onDone();
    }
}

export class ReplacementRejectDialog extends Component {
    static template = "al_construction_planner_mrp_request.RejectDialog";
    static components = { Dialog };
    static props = dialogProps;
    setup() {
        this.orm = useService("orm");
        this.state = useState({ reason: "", busy: false });
    }
    async confirm() {
        this.state.busy = true;
        try {
            await this.orm.call(REPLACEMENT, "action_reject", [this.props.replacementId, this.state.reason]);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
        await this.props.onDone();
    }
}

registry.category("actions").add("construction_replacement_approve", replacementDialog(ReplacementApproveDialog));
registry.category("actions").add("construction_replacement_reject", replacementDialog(ReplacementRejectDialog));

/** Los niveles que tiene la plantilla de la obra, con sus nombres. */
export class ConstructionLevelBadge extends BadgeSelectionField {
    get options() {
        return this.props.record.data[`${this.props.name}_options`] || super.options;
    }
}
registry.category("fields").add("construction_level_badge", {
    ...badgeSelectionField, component: ConstructionLevelBadge, supportedTypes: ["selection"],
});

/** «Piezas (2)»: el número de filas de una lista en su pestaña. */
export class ConstructionTabCounts extends Component {
    static template = "al_construction_planner_mrp_request.TabCounts";
    static props = { record: Object, readonly: { type: Boolean, optional: true }, tabs: Object };
    setup() {
        this.root = useRef("root");
        // Las pestañas se dibujan después y al recargar: se vuelve a escribir.
        useEffect(() => {
            const sheet = this.root.el && this.root.el.closest(".o_form_renderer");
            if (!sheet) {
                return;
            }
            const write = () => {
                for (const [page, field] of Object.entries(this.props.tabs)) {
                    const tab = sheet.querySelector(`.o_notebook .nav-link[name="${page}"]`);
                    const list = this.props.record.data[field];
                    if (tab && list && tab.dataset.count !== String(list.count)) {
                        tab.dataset.count = list.count;
                    }
                }
            };
            write();
            const observer = new MutationObserver(write);
            observer.observe(sheet, { childList: true, subtree: true });
            return () => observer.disconnect();
        });
    }
}
registry.category("view_widgets").add("construction_tab_counts", {
    component: ConstructionTabCounts,
    extractProps: ({ options }) => ({ tabs: options }),
});
