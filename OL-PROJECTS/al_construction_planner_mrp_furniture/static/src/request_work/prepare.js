/** @odoo-module **/

/** M126-05 · Preparar material para corte (pantalla 6, tablet). */
import { Component, onWillStart, proxy, usePlugin, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { RwStepper, RwSteps, formatQty } from "./common";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

const PICKING = "stock.picking";

export class RequestPrepare extends Component {
    static template = "al_construction_planner_mrp_furniture.RequestPrepare";
    static components = { RwStepper, RwSteps };
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        const action = this.props.action;
        this.state = proxy({
            id: action.params?.picking_id || action.context?.active_id
                || this.props.state?.picking_id || false,
            data: null, list: [], short: {}, busy: false,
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
    get why() {
        const total = this.state.data.rows.length;
        if (this.state.data.state === "done") {
            return _t("Material entregado");
        }
        return this.done === total ? "" : _t("Faltan %(pending)s de %(total)s", {
            pending: total - this.done, total });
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
        return row.qty < row.demand;
    }
    async save(row, done, qty) {
        Object.assign(row, { done, qty });
        // Los cambios van al servidor en orden y «Entregar» espera al último:
        // si no, la entrega podía leer el material antes de la última marca.
        const call = () => this.orm.silent.call(PICKING, "action_prepare_move",
            [this.state.id, row.id, done, qty]);
        this.saving = (this.saving || Promise.resolve()).catch(() => {}).then(call);
        try {
            await this.saving;
        } catch (error) {
            await this.load();
            throw error;
        }
    }
    toggle(row) {
        if (this.state.data.can_edit) {
            return this.save(row, !row.done, row.done ? row.demand : row.qty);
        }
    }
    toggleShort(row) {
        this.state.short[row.id] = !this.state.short[row.id];
    }
    setShort(row, value) {
        return this.save(row, true, value);
    }
    async deliver() {
        this.state.busy = true;
        try {
            await (this.saving || Promise.resolve()).catch(() => {});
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
