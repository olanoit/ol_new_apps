/** @odoo-module **/

/** Pedido complementario para corte: planta, motivo y aceptación (paquete 1.36, M136-03). */
import { Component, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { REQUEST, RwStepper, wholeSheets } from "./common";

export class ComplementDialog extends Component {
    static template = "al_construction_planner_mrp_furniture.ComplementDialog";
    static components = { Dialog, RwStepper };
    static props = {
        requestId: Number, onDone: Function, close: Function,
        reason: { type: String, optional: true }, unitIds: { type: Array, optional: true },
        materials: { type: Array, optional: true },
        // Paquete 1.34: la reposición de piezas pendientes.
        pendingIds: { type: Array, optional: true }, note: { type: String, optional: true },
    };
    setup() {
        this.orm = useService("orm");
        this.state = useState({
            data: null, reason: this.props.reason || "", units: [...(this.props.unitIds || [])],
            materials: (this.props.materials || []).map((m) => ({ ...m })), note: this.props.note || "", date: "",
            // Lo elegido a mano manda sobre lo propuesto.
            motive: null, plant: null,
            adding: false, term: "", found: [], busy: false,
        });
        onWillStart(async () => {
            this.state.data = await this.orm.call(REQUEST, "get_complement_data",
                [this.props.requestId, this.props.pendingIds || false]);
            this.state.date = this.state.data.date;
            if (this.state.reason === "damaged" && !this.props.unitIds) {
                this.state.units = this.state.data.units.filter((u) => u.bad).map((u) => u.id);
            }
        });
    }
    get chosen() {
        return this.state.data.units.filter((u) => this.state.units.includes(u.id));
    }
    get rest() {
        return this.state.data.units.filter((u) => !this.state.units.includes(u.id));
    }
    addUnit(ev) {
        const id = Number(ev.target.value);
        if (id) {
            this.state.units.push(id);
        }
        ev.target.value = "";
    }
    removeUnit(id) {
        this.state.units = this.state.units.filter((u) => u !== id);
    }

    // ------------------------------------------------------------------
    // Motivo de fabricación
    // ------------------------------------------------------------------
    get motive() {
        const { motives } = this.state.data;
        return this.state.motive === null
            ? motives.find((m) => this.state.reason && m.proposed === this.state.reason)
            : motives.find((m) => m.id === this.state.motive);
    }
    pickMotive(ev) {
        this.state.motive = Number(ev.target.value);
    }

    // ------------------------------------------------------------------
    // Planta
    // ------------------------------------------------------------------
    get plant() {
        const { plants } = this.state.data;
        return plants.find((p) => p.id === this.state.plant)
            || (this.chosen.some((u) => u.left) && plants.find((p) => p.is_assembly && !p.is_cut))
            || plants.find((p) => p.is_cut);
    }
    /** Dónde están las piezas de los muebles elegidos. */
    plantText(plant) {
        const here = this.chosen.filter((u) => plant.is_cut ? !u.left : plant.is_assembly && u.left);
        const parts = [];
        if (plant.is_cut) {
            parts.push(_t("Planta de corte del requerimiento"));
        }
        if (here.length) {
            const moving = here.every((u) => u.moving);
            const many = this.chosen.length > 1;
            parts.push(moving
                ? (many ? _t("Las piezas de los muebles vienen en camino") : _t("Las piezas del mueble vienen en camino"))
                : here.length < this.chosen.length
                    ? _t("Aquí están las piezas de %(here)s de %(total)s muebles", { here: here.length, total: this.chosen.length })
                    : many ? _t("Las piezas de los muebles están aquí") : _t("Las piezas del mueble ya están aquí"));
            if (!moving) {
                parts.push([...new Set(here.map((u) => u.state))].join(", "));
            }
        } else if (!plant.is_cut) {
            parts.push(this.chosen.length ? _t("Las piezas no están aquí") : _t("Corta piezas"));
        }
        return parts.join(" · ");
    }
    get notice() {
        const { name, accepts } = this.plant;
        return [
            accepts ? _t("Al pedirlo queda aceptado.")
                : _t("Lo acepta el encargado de producción de %s.", name),
            _t("Avisamos al jefe de producción y al supervisor de la obra."),
            _t("El costo va a los muebles elegidos y a la etapa del motivo."),
        ].join(" ");
    }

    // ------------------------------------------------------------------
    // Material
    // ------------------------------------------------------------------
    async search(ev) {
        this.state.term = ev.target.value;
        const found = this.state.term.trim().length < 3 ? { groups: [] } : await this.orm.silent.call(
            REQUEST, "search_complement_material", [this.props.requestId, this.state.term, this.plant.id]);
        this.state.found = found.groups.flatMap((group) => group.rows);
    }
    addMaterial(product) {
        if (!this.state.materials.some((m) => m.product_id === product.product_id)) {
            this.state.materials.push({ ...product, qty: 1 });
        }
        Object.assign(this.state, { adding: false, term: "", found: [] });
    }
    sheets(row) {
        if (row.kind !== "board") {
            return "";
        }
        const n = wholeSheets(row.qty);
        return n === 1 ? _t("sale 1 plancha") : _t("salen %s planchas", n);
    }
    get disabled() {
        return this.state.busy || !this.state.reason || !this.motive || !this.state.units.length
            || !this.state.date || !this.state.materials.some((m) => m.qty > 0)
            || (this.state.reason === "other" && !this.state.note.trim());
    }
    async confirm() {
        if (this.disabled) {
            return;
        }
        this.state.busy = true;
        try {
            await this.orm.call(REQUEST, "action_request_complement", [
                this.props.requestId, this.state.reason, this.state.units,
                this.state.materials.map((m) => ({ product_id: m.product_id, qty: m.qty })),
                this.state.date, this.state.note, this.props.pendingIds || false,
                this.motive.id, this.plant.id]);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
        this.props.onDone();
    }
}

export class RejectComplementDialog extends Component {
    static template = "al_construction_planner_mrp_furniture.RejectComplementDialog";
    static components = { Dialog };
    static props = { name: String, onReject: Function, close: Function };
    setup() {
        this.state = useState({ reason: "", busy: false });
    }
    async confirm() {
        this.state.busy = true;
        try {
            await this.props.onReject(this.state.reason);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
    }
}

/** La franja «Por aceptar», debajo de la cabecera de la vista de trabajo. */
export class ComplementStrip extends Component {
    static template = "al_construction_planner_mrp_furniture.ComplementStrip";
    static props = { requestId: Number, items: Array, onDone: Function };
    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.state = useState({ busy: false });
    }
    async run(method, args) {
        this.state.busy = true;
        try {
            await this.orm.call(REQUEST, method, [this.props.requestId, ...args]);
        } finally {
            this.state.busy = false;
        }
        await this.props.onDone();
    }
    reject(item) {
        this.dialog.add(RejectComplementDialog, {
            name: item.name,
            onReject: (reason) => this.run("action_reject_complement", [item.id, reason]),
        });
    }
}
