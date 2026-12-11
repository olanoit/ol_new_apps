/** @odoo-module **/

/** M126-01 · Inicio en Manufactura (pantalla 1). */
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { REQUEST } from "./common";

// Paquete 1.28, M128-09: los nombres de etapa del tablero.
const COLUMNS = [
    { key: "analysis", label: _t("Análisis") },
    { key: "order", label: _t("Corte · por pedir") },
    { key: "wait", label: _t("Corte · esperando material") },
    { key: "cut", label: _t("Corte · cortando") },
    { key: "dispatch", label: _t("Despacho de piezas") },
    { key: "assembly", label: _t("Armado") },
];

export class RequestHome extends Component {
    static template = "al_construction_planner_mrp_furniture.RequestHome";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.columns = COLUMNS;
        this.state = useState({ mine: true, opened: true, data: null });
        onWillStart(() => this.load());
    }
    async load() {
        const data = await this.orm.call(REQUEST, "get_home_data", [], {
            mine: this.state.mine, opened: this.state.opened,
        });
        if (!data.is_manager || !data.use_global) {
            // Quien no es jefe de planta ve la lista de siempre.
            await this.action.doAction(data.legacy_action, { clearBreadcrumbs: true });
            return;
        }
        this.state.data = data;
    }
    get counters() {
        const c = this.state.data.columns;
        const total = Object.values(c).reduce((sum, cards) => sum + cards.length, 0);
        return _t("%(total)s abiertos · %(analysis)s en análisis · %(cut)s en corte · %(assembly)s en armado", {
            total, analysis: c.analysis.length,
            cut: c.order.length + c.wait.length + c.cut.length, assembly: c.assembly.length,
        });
    }
    get empty() {
        return Object.values(this.state.data.columns).every((cards) => !cards.length);
    }
    toggle(name) {
        this.state[name] = !this.state[name];
        return this.load();
    }
    open(card) {
        return this.action.doAction({
            type: "ir.actions.client", tag: `al_construction_request_${card.screen}`,
            name: card.title, context: { active_id: card.id }, params: { request_id: card.id },
        });
    }
    showList() {
        return this.action.doAction(this.state.data.legacy_action);
    }
}
registry.category("actions").add("al_construction_request_home", RequestHome);
