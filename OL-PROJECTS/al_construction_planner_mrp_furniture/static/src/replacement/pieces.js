/** @odoo-module **/

/** Elegir piezas del despiece para una reposición (paquete 1.36, M136-01). */
import { Component, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { REPLACEMENT, replacementDialog } from "@al_construction_planner_mrp_request/replacement/replacement";
import { _t } from "@web/core/l10n/translation";

const plain = (text) => String(text).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

export class ReplacementPiecesDialog extends Component {
    static template = "al_construction_planner_mrp_furniture.ReplacementPiecesDialog";
    static components = { Dialog };
    static props = { replacementId: Number, name: String, onDone: Function, close: Function };
    setup() {
        this.orm = useService("orm");
        this.state = useState({ data: null, term: "", picked: {}, busy: false });
        onWillStart(async () => {
            this.state.data = await this.orm.call(REPLACEMENT, "get_breakdown_rows", [this.props.replacementId]);
        });
    }
    get rows() {
        const words = plain(this.state.term).split(/\s+/).filter(Boolean);
        return this.state.data.rows.filter((row) => {
            const text = plain(`${row.name} ${row.size} ${row.material}`);
            return words.every((word) => text.includes(word));
        });
    }
    toggle(row) {
        if (row.id in this.state.picked) {
            delete this.state.picked[row.id];
        } else {
            this.state.picked[row.id] = 1;
        }
    }
    setQty(row, ev) {
        this.state.picked[row.id] = Math.min(row.qty, Math.max(1, parseInt(ev.target.value) || 1));
        ev.target.value = this.state.picked[row.id];
    }
    get count() {
        return Object.values(this.state.picked).reduce((sum, qty) => sum + qty, 0);
    }
    get countText() {
        return this.count === 1 ? _t("1 pieza elegida") : _t("%s piezas elegidas", this.count);
    }
    get addText() {
        return this.count === 1 ? _t("Agregar 1 pieza") : _t("Agregar %s piezas", this.count);
    }
    async confirm() {
        this.state.busy = true;
        try {
            await this.orm.call(REPLACEMENT, "action_add_breakdown_pieces", [this.props.replacementId, { ...this.state.picked }]);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
        await this.props.onDone();
    }
}
registry.category("actions").add("construction_replacement_pieces", replacementDialog(ReplacementPiecesDialog));

export class FromBreakdown extends Component {
    static template = "al_construction_planner_mrp_furniture.FromBreakdown";
    static props = { ...standardFieldProps };
}
registry.category("fields").add("construction_from_breakdown", { component: FromBreakdown, supportedTypes: ["boolean"] });
