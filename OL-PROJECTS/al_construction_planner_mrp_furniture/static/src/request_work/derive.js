/** @odoo-module **/

/** Derivar el corte de un requerimiento a otra planta (paquete 1.36, M136-05). */
import { Component, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { REQUEST } from "./common";

export class DeriveCutDialog extends Component {
    static template = "al_construction_planner_mrp_furniture.DeriveCutDialog";
    static components = { Dialog };
    static props = { requestId: Number, onDone: Function, close: Function };
    setup() {
        this.orm = useService("orm");
        this.state = useState({ data: null, plant: null, reason: "", busy: false });
        onWillStart(async () => {
            this.state.data = await this.orm.call(REQUEST, "get_derive_data", [this.props.requestId]);
            const others = this.state.data.plants.filter((p) => !p.current);
            // Con una sola planta posible, ya viene elegida.
            this.state.plant = others.length === 1 ? others[0].id : null;
        });
    }
    get plants() {
        return this.state.data.plants;
    }
    get plant() {
        return this.plants.find((p) => p.id === this.state.plant);
    }
    get alone() {
        return this.plants.length < 2;
    }
    plantText(plant) {
        return _t("%(what)s · %(count)s en corte", {
            what: plant.current ? _t("Planta de corte de hoy") : plant.operation,
            count: plant.cutting === 1 ? _t("1 requerimiento") : _t("%s requerimientos", plant.cutting),
        });
    }
    get effect() {
        if (!this.plant) {
            return "";
        }
        const { assembly } = this.state.data;
        const target = this.plant.short;
        return [
            _t("Pasan a %s el corte, la entrega del material y el packing de piezas.", target),
            assembly && (this.plant.is_assembly
                ? _t("El armado sigue en %s: no hay traslado entre plantas.", assembly)
                : _t("El armado sigue en %(assembly)s: las piezas se trasladan desde %(target)s.", { assembly, target })),
            _t("El encargado de %s recibe «Revisar y pedir material».", target),
        ].filter(Boolean).join(" ");
    }
    get disabled() {
        return this.state.busy || !this.plant || !this.state.reason.trim();
    }
    async confirm() {
        if (this.disabled) {
            return;
        }
        this.state.busy = true;
        try {
            await this.orm.call(REQUEST, "action_derive_cut",
                [this.props.requestId, this.plant.id, this.state.reason]);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
        await this.props.onDone();
    }
}
