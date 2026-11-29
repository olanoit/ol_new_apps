/** @odoo-module **/
/**
 * Tarjetas sobre las listas de «Costos de obra» (paquete 9), con el patrón de
 * la lista de Compras (`purchase_dashboard_list`). Las cifras se piden al
 * servidor con el dominio de la lista, solo cuando el dominio cambia (no al
 * paginar ni al seleccionar), y pulsar una tarjeta agrega su filtro sin
 * borrar los demás.
 */
import { Component, onWillStart, onWillUpdateProps, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatFloat } from "@web/core/utils/numbers";
import { listView } from "@web/views/list/list_view";
import { ListRenderer } from "@web/views/list/list_renderer";

export class AccrualListDashboard extends Component {
    static template = "al_construction_planner_account.AccrualListDashboard";
    static props = { list: { type: Object, optional: true } };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ cards: [] });
        this.domainKey = null;
        onWillStart(() => this.update(this.props));
        onWillUpdateProps((next) => this.update(next));
    }

    async update(props) {
        const list = props.list;
        const domain = (list && list.domain) || [];
        const key = JSON.stringify(domain);
        if (key === this.domainKey) {
            return;
        }
        this.domainKey = key;
        this.state.cards = await this.orm.call(list.resModel, "retrieve_accrual_dashboard", [domain]);
    }

    value(card) {
        if (card.value === null || card.value === undefined || card.value === false) {
            return "—";
        }
        return card.kind === "amount" ? formatFloat(card.value, { digits: [false, 0] }) : String(card.value);
    }

    toggle(card) {
        if (!card.filter) {
            return;
        }
        const searchModel = this.env.searchModel;
        const items = searchModel.getSearchItems((item) => item.name === card.filter);
        for (const item of items) {
            searchModel.toggleSearchItem(item.id);
        }
    }

    isActive(card) {
        const searchModel = this.env.searchModel;
        return (
            !!card.filter &&
            searchModel.getSearchItems((item) => item.name === card.filter && item.isActive).length > 0
        );
    }
}

export class AccrualListDashboardRenderer extends ListRenderer {
    static template = "al_construction_planner_account.AccrualListRenderer";
    static components = { ...ListRenderer.components, AccrualListDashboard };
}

registry.category("views").add("accrual_dashboard_list", {
    ...listView,
    Renderer: AccrualListDashboardRenderer,
});
