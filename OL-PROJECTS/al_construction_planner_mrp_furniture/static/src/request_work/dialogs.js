/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { REQUEST } from "./common";

export class ConfirmCancelCut extends Component {
    static template = "al_construction_planner_mrp_furniture.ConfirmCancelCut";
    static components = { Dialog };
    static props = { requestId: Number, onDone: Function, close: Function };
    setup() {
        this.orm = useService("orm");
        this.state = useState({ busy: false });
    }
    async confirm() {
        this.state.busy = true;
        try {
            await this.orm.call(REQUEST, "action_cancel_cut", [this.props.requestId]);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
        this.props.onDone();
    }
}
