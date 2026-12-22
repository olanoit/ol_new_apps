/** @odoo-module **/

/** M126-05 · Preparar material (pantalla 6, tablet); paquete 1.33: con lo que
 *  está en camino o en compra (M133-04) y para armado (M133-05). */
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { RwStepper, RwSteps, formatQty } from "./common";

const PICKING = "stock.picking";

export class RequestPrepare extends Component {
    static template = "al_construction_planner_mrp_furniture.RequestPrepare";
    static components = { RwStepper, RwSteps };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        const action = this.props.action;
        this.state = useState({
            id: action.params?.picking_id || action.context?.active_id
                || this.props.state?.picking_id || false,
            data: null, list: [], short: {}, share: {}, busy: false, furniture: false,
        });
        onWillStart(() => this.load());
    }
    async load() {
        if (!this.state.id) {
            this.state.list = await this.orm.call(PICKING, "get_prepare_list", []);
            return;
        }
        this.props.updateActionState?.({ picking_id: this.state.id });
        this.state.data = await this.orm.call(PICKING, "get_prepare_data", [this.state.id]);
    }
    open(id) {
        this.state.id = id;
        return this.load();
    }
    get done() {
        return this.state.data.rows.filter((r) => r.done).length;
    }
    /** Lo que espera un traslado, una compra o no alcanza en la planta. */
    get waiting() {
        return this.state.data.rows.filter((r) => !r.done && !r.enough);
    }
    get canDeliver() {
        return this.done > 0 && this.done + this.waiting.length === this.state.data.rows.length;
    }
    get deliverLabel() {
        if (this.waiting.length) {
            return _t("Entregar lo disponible");
        }
        return this.state.data.stage === "cut" ? _t("Entregar a corte") : _t("Entregar a armado");
    }
    get summary() {
        const rows = this.state.data.rows;
        const count = (kind) => rows.filter((r) => r.tags.some((tag) => tag.kind === kind)).length;
        const missing = rows.filter((r) => r.missing).length;
        return [
            [_t("Listos"), _t("%(done)s de %(total)s", {
                done: rows.filter((r) => r.enough).length, total: rows.length })],
            [_t("En camino"), count("transfer")], [_t("En compra"), count("buy")],
            [_t("Falta"), missing],
        ].filter(([, value], index) => !index || value);
    }
    get why() {
        const total = this.state.data.rows.length;
        if (this.state.data.state === "done") {
            return _t("Material entregado");
        }
        return this.done === total ? "" : _t("%(done)s de %(total)s listos", {
            done: this.done, total });
    }
    get families() {
        return this.state.data.families.map((family) => ({
            ...family, rows: this.state.data.rows.filter((r) => r.family === family.id) }))
            .filter((family) => family.rows.length);
    }
    qty(row, value) {
        return formatQty(value, row.kind === "board" && Number.isInteger(value) ? 0 : row.decimals);
    }
    isShort(row) {
        return row.qty < row.deliver;
    }
    async save(row, done, qty) {
        Object.assign(row, { done, qty });
        try {
            await this.orm.silent.call(PICKING, "action_prepare_move",
                [this.state.id, row.id, done, qty]);
        } catch (error) {
            await this.load();
            throw error;
        }
    }
    /** Paquete 1.28, M128-07: sin stock suficiente la casilla no se marca. */
    canCheck(row) {
        return this.state.data.can_edit && (row.done || row.enough);
    }
    toggle(row) {
        if (this.canCheck(row)) {
            return this.save(row, !row.done, row.done ? row.deliver : row.qty);
        }
    }
    toggleShort(row) {
        this.state.short[row.id] = !this.state.short[row.id];
        if (this.state.short[row.id] && !row.done && !row.enough) {
            // «Falta» propone entregar lo que hay.
            return this.save(row, true, Math.min(row.available, row.deliver));
        }
    }
    maxShort(row) {
        return row.enough ? row.deliver : Math.min(row.available, row.deliver);
    }
    setShort(row, value) {
        return this.save(row, true, value);
    }
    async deliver() {
        this.state.busy = true;
        try {
            const result = await this.orm.call(PICKING, "action_deliver_to_cut", [this.state.id]);
            if (result && result.type) {
                // Odoo pide algo más (un lote, una confirmación): se abre ahí.
                return this.action.doAction(result, { onClose: () => this.load() });
            }
            await this.load();
        } finally {
            this.state.busy = false;
        }
    }
    async requestMissing() {
        this.state.busy = true;
        try {
            await this.orm.call(PICKING, "action_request_missing", [this.state.id]);
            await this.load();
        } finally {
            this.state.busy = false;
        }
    }
    openTag(tag) {
        this.action.doAction({ type: "ir.actions.act_window", res_model: tag.model,
            res_id: tag.res_id, views: [[false, "form"]] });
    }
    print() {
        return this.action.doAction("stock.action_report_picking", {
            additionalContext: { active_ids: [this.state.id], active_id: this.state.id },
        });
    }
    openNative() {
        this.action.doAction({ type: "ir.actions.act_window", res_model: PICKING,
            res_id: this.state.id, views: [[false, "form"]] });
    }
}
registry.category("actions").add("al_construction_request_prepare", RequestPrepare);
