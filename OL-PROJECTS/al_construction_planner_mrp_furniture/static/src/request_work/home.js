/** @odoo-module **/

/** M126-01 · Inicio en Manufactura (pantalla 1). */
import { Component, onWillStart, proxy, usePlugin, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { REQUEST } from "./common";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

const COLUMNS = [
    { key: "order", label: _t("Por pedir") },
    { key: "wait", label: _t("Esperando material") },
    { key: "cut", label: _t("En corte") },
    { key: "dispatch", label: _t("Despachando") },
    { key: "assembly", label: _t("En armado") },
];

export class RequestHome extends Component {
    static template = "al_construction_planner_mrp_furniture.RequestHome";
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.columns = COLUMNS;
        this.state = proxy({ mine: true, opened: true, data: null });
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
        return _t("%(total)s abiertos · %(order)s por pedir · %(cut)s en corte · %(assembly)s en armado", {
            total, order: c.order.length, cut: c.cut.length, assembly: c.assembly.length,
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
