/** @odoo-module **/

/** Paquete 1.35, M135-02: el requerimiento cancelado o fusionado, en lectura. */
import { Component, useState } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { useService } from "@web/core/utils/hooks";
import { REQUEST } from "./common";
import { HistoryPanel } from "./panels";

export class CancelledRequest extends Component {
    static template = "al_construction_planner_mrp_furniture.CancelledRequest";
    static components = { Dropdown, DropdownItem, HistoryPanel };
    static props = { requestId: Number, data: Object, back: Function, open: Function };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ history: false, closed: {} });
    }
    async openNative() {
        this.action.doAction(
            await this.orm.call(REQUEST, "get_native_action", [this.props.requestId]));
    }
    get panelProps() {
        return {
            requestId: this.props.requestId, close: () => (this.state.history = false),
            onDone: () => {},
        };
    }
}
