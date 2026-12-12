/** @odoo-module **/

/** Piezas comunes de las pantallas del paquete 1.26 (M126-00). */
import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { formatFloat } from "@web/core/utils/numbers";
import { parseFloat as parseLocale } from "@web/views/fields/parsers";

export const REQUEST = "construction.manufacturing.request";
export const STEPS = [
    _t("Analizar y aprobar"), _t("Pedir para corte"), _t("Entregar material"), _t("Cortar"),
    _t("Despachar piezas"), _t("Armar"), _t("En almacén"),
];
const ICONS = {
    kitchen: "fa-cutlery", bathroom: "fa-bath", closet: "fa-columns", laundry: "fa-tint",
    duct: "fa-bars", floor: "fa-building-o", apartment: "fa-home",
};

export function nodeIcon(kind) {
    return ICONS[kind] || "fa-cube";
}
export function formatQty(value, decimals) {
    return formatFloat(value || 0, { digits: [16, decimals] });
}
export function parseQty(text) {
    try {
        return parseLocale(text);
    } catch {
        return NaN;
    }
}
/** Paquete 1.31, M131-04: «1 producto», «2 productos». */
export function productsText(count) {
    return count === 1 ? _t("1 producto") : _t("%s productos", count);
}
/** «1 material», «2 materiales». */
export function materialsText(count) {
    return count === 1 ? _t("1 material") : _t("%s materiales", count);
}
/** Paquete 1.28, M128-02: diferencia en planchas enteras («+1 plancha», «igual»). */
export function sheetsDiff(diff) {
    const value = Math.round((diff || 0) * 100) / 100;
    if (!value) {
        return _t("igual");
    }
    const sign = value > 0 ? "+" : "−";
    const abs = Math.abs(value);
    return abs === 1 ? _t("%s1 plancha", sign) : _t("%(sign)s%(qty)s planchas",
        { sign, qty: formatQty(abs, Number.isInteger(abs) ? 0 : 2) });
}

/** Planchas enteras de una cantidad, sin el ruido del punto flotante. */
export function wholeSheets(qty) {
    return Math.ceil(Math.round(qty * 1e4) / 1e4);
}

/** Paquete 1.27, M127-01: siete pasos; el primero es «Analizar y aprobar». */
export class RwSteps extends Component {
    static template = "al_construction_planner_mrp_furniture.RwSteps";
    static props = { step: Number, analysis: { type: Boolean, optional: true } };
    setup() {
        this.steps = STEPS;
    }
    get current() {
        return this.props.analysis ? 0 : this.props.step + 1;
    }
}

export class RwStepper extends Component {
    static template = "al_construction_planner_mrp_furniture.RwStepper";
    static props = {
        value: Number, decimals: Number, label: String, onChange: Function,
        max: { type: Number, optional: true },
    };
    get text() {
        return formatQty(this.props.value, this.props.decimals);
    }
    set(value) {
        if (Number.isNaN(value)) {
            return;
        }
        value = Math.max(0, value);
        if (this.props.max !== undefined) {
            value = Math.min(value, this.props.max);
        }
        if (value !== this.props.value) {
            this.props.onChange(value);
        }
    }
    onInput(ev) {
        this.set(parseQty(ev.target.value));
        ev.target.value = this.text;
    }
    onKeydown(ev) {
        if (ev.key !== "Enter") {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        const inputs = [...document.querySelectorAll(".o_rw .o_rw_stepper input")];
        const next = inputs[inputs.indexOf(ev.target) + 1];
        ev.target.blur();
        next?.focus();
        next?.select();
    }
}
