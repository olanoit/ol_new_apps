/** @odoo-module **/

/** Pestaña «Costo y cobro» de una reposición (paquete 1.36, M136-04). */
import { Component, onWillStart, onWillUpdateProps, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

export class ReplacementCost extends Component {
    static template = "al_construction_planner_mrp_request.ReplacementCost";
    static props = { ...standardWidgetProps };
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null, busy: false });
        this.key = "";
        onWillStart(() => this.load(this.props));
        onWillUpdateProps((props) => this.load(props));
    }
    async load({ record }) {
        const key = `${record.resId}|${record.data.state}|${record.isDirty}`;
        if (key === this.key) {
            return;
        }
        this.key = key;
        this.state.data = record.resId
            ? await this.orm.call(record.resModel, "get_replacement_cost_data", [record.resId])
            : null;
    }
    async save(values) {
        const { resModel, resId } = this.props.record;
        this.state.busy = true;
        try {
            this.state.data = await this.orm.call(resModel, "action_set_replacement_charges", [resId, values]);
        } catch (error) {
            this.state.data = await this.orm.call(resModel, "get_replacement_cost_data", [resId]);
            throw error;
        } finally {
            this.state.busy = false;
        }
    }
    toggle(charge, ev) {
        return this.save({ [charge.field]: ev.target.checked });
    }
    pickOrder(charge, ev) {
        return this.save({ [charge.order_field]: parseInt(ev.target.value) || false });
    }
    open(row) {
        this.action.doAction({
            type: "ir.actions.act_window", res_model: row.model, res_id: row.id, views: [[false, "form"]],
        });
    }
}
registry.category("view_widgets").add("construction_replacement_cost", { component: ReplacementCost });
