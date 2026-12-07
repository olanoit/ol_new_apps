/** @odoo-module **/

/** Ventanas de pedido: M126-03 (pantalla 4) y M126-04 (pantalla 5). */
import { Component, onMounted, onWillStart, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { REQUEST } from "./common";

class RequestDialog extends Component {
    static components = { Dialog };
    static props = { requestId: Number, onDone: Function, close: Function };
    setup() {
        this.orm = useService("orm");
        // Sin useAutofocus: pone el cursor al final y un campo de fecha no lo admite.
        const date = useRef("date");
        onMounted(() => date.el?.focus());
        this.state = useState({ data: null, date: "", busy: false });
        useHotkey("enter", () => this.confirm(), { bypassEditableProtection: false });
        onWillStart(async () => {
            const data = await this.orm.call(REQUEST, this.dataMethod, [this.props.requestId]);
            this.state.data = data;
            this.state.date = data.date;
        });
    }
    get disabled() {
        return this.state.busy || !this.state.date;
    }
    async confirm() {
        if (this.disabled) {
            return;
        }
        this.state.busy = true;
        try {
            await this.orm.call(REQUEST, this.confirmMethod, this.args);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
        this.props.onDone();
    }
}

export class CutDialog extends RequestDialog {
    static template = "al_construction_planner_mrp_furniture.CutDialog";
    dataMethod = "get_cut_dialog_data";
    confirmMethod = "action_request_cut";
    get args() {
        return [this.props.requestId, this.state.date];
    }
}

export class AssemblyDialog extends RequestDialog {
    static template = "al_construction_planner_mrp_furniture.AssemblyDialog";
    dataMethod = "get_assembly_dialog_data";
    confirmMethod = "action_request_assembly";
    get args() {
        return [this.props.requestId, this.state.date, this.state.data.groups.map((group) => ({
            partner_id: group.partner_id || Number(group.chosen) || false,
            space_ids: group.space_ids,
        }))];
    }
    letter(index) {
        return String.fromCharCode(65 + (index % 26));
    }
    get disabled() {
        return super.disabled || this.state.data.groups.some((g) => !g.partner_id && !g.chosen);
    }
}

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
