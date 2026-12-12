/** @odoo-module **/

/** Ventanas de pedido: M126-03 (pantalla 4) y M126-04 (pantalla 5). */
import { Component, onMounted, onWillStart, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { REQUEST, formatQty, materialsText, productsText } from "./common";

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

/** «lun 14/12» de una fecha ISO, como las pantallas del servidor. */
export function dayLabel(iso) {
    if (!iso) {
        return "";
    }
    return luxon.DateTime.fromISO(iso).setLocale(user.lang?.replace("_", "-") || "es")
        .toFormat("ccc dd/LL").replaceAll(".", "");
}

export class CutDialog extends RequestDialog {
    static template = "al_construction_planner_mrp_furniture.CutDialog";
    formatQty = formatQty;
    static props = { ...RequestDialog.props, onVersus: { type: Function, optional: true } };
    dataMethod = "get_cut_dialog_data";
    confirmMethod = "action_request_cut";
    get args() {
        return [this.props.requestId, this.state.date];
    }
    /** Paquete 1.28, M128-06: aviso si la necesidad pasó o la fecha va después. */
    get lateText() {
        const data = this.state.data;
        if (!data.needed_date || !this.state.date
                || (!data.late && this.state.date <= data.needed_date)) {
            return "";
        }
        return _t(
            "El plan necesitaba las piezas el %(needed)s: el requerimiento ya va atrasado. Con esta fecha, el corte se pide para el %(day)s.",
            { needed: dayLabel(data.needed_date), day: dayLabel(this.state.date) });
    }
    get dayText() {
        return dayLabel(this.state.date);
    }
    openVersus() {
        this.props.close();
        this.props.onVersus?.();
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
        })), this.state.comment || false];
    }
    // Paquete 1.31, M131-02: los accesorios sobre la tolerancia van a aprobación.
    get deviation() {
        return this.state.data.deviation;
    }
    get confirmLabel() {
        return this.deviation && this.deviation.policy === "approval"
            ? _t("Enviar a aprobación") : _t("Pedir material para armado");
    }
    qty(row, value) {
        return `${formatQty(value, row.decimals)} ${row.unit}`;
    }
    pct(value) {
        return `+${formatQty(value, 1)} %`;
    }
    get productsLabel() {
        return productsText(this.state.data.products);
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
            name: row.groups[0].name || this.state.data.partners.find((p) => p.id === row.partner)?.name,
            spaces: row.groups.map((g) => g.spaces).join(" · "),
            chosen: row.groups.filter((g) => !g.partner_id),
        }));
    }
    split(row) {
        for (const group of row.chosen) {
            group.chosen = "";
        }
    }
    letter(index) {
        return String.fromCharCode(65 + (index % 26));
    }
    get disabled() {
        return super.disabled || this.deviation?.blocked || this.state.data.groups.some((g) => !g.partner_id && !g.chosen);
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

/** Paquete 1.27, M127-05 · pantalla 21: aprobar el requerimiento. */
export class AnalysisDialog extends Component {
    static template = "al_construction_planner_mrp_furniture.AnalysisDialog";
    static components = { Dialog };
    static props = { requestId: Number, onDone: Function, close: Function };
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null, comment: "", busy: false });
        onWillStart(async () => {
            this.state.data = await this.orm.call(REQUEST, "get_analysis_dialog_data", [this.props.requestId]);
        });
    }
    money(value, sign = false) {
        const text = formatQty(Math.abs(value || 0), 2);
        const prefix = sign && value > 0 ? "+" : sign && value < 0 ? "−" : "";
        return `${prefix}${this.state.data.versus.currency || ""} ${text}`.trim();
    }
    pctText(value) {
        const sign = value > 0 ? "+" : value < 0 ? "−" : "";
        return `${sign}${formatQty(Math.abs(value || 0), 1)} %`;
    }
    /** M128-05: mismas unidades y decimales que el versus. */
    qty(row, value) {
        return `${formatQty(value, row.decimals)} ${row.unit}`;
    }
    materials(count) {
        return materialsText(count);
    }
    openProject() {
        this.props.close();
        this.action.doAction({ type: "ir.actions.act_window", res_model: "project.project",
            res_id: this.state.data.project_id, views: [[false, "form"]] });
    }
    async confirm() {
        this.state.busy = true;
        try {
            await this.orm.call(REQUEST, "action_analysis_approve", [this.props.requestId, this.state.comment]);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
        this.props.onDone();
    }
}
