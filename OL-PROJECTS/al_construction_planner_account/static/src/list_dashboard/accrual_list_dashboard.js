/** @odoo-module **/
/**
 * Tarjetas sobre las listas de «Costos de obra» (paquete 9), con el patrón de
 * la lista de Compras (`purchase_dashboard_list`). Las cifras se piden al
 * servidor con el dominio de la lista, solo cuando el dominio cambia (no al
 * paginar ni al seleccionar), y pulsar una tarjeta agrega su filtro sin
 * borrar los demás. Los filtros de las propias tarjetas no entran en sus
 * cifras: si la acción abre con «Por aprobar: yo», las demás tarjetas no
 * quedan en cero.
 */
import { Component, onWillStart, onWillUpdateProps, useState } from "@odoo/owl";
import { Domain } from "@web/core/domain";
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
        this.cardFilters = new Set();
        onWillStart(() => this.update(this.props));
        onWillUpdateProps((next) => this.update(next));
    }

    /** Dominio de la lista sin los filtros de las tarjetas (mismo armado
     * que `SearchModel._getDomain`). */
    cardsDomain() {
        const searchModel = this.env.searchModel;
        const domains = [searchModel.globalDomain];
        for (const group of searchModel._getGroups()) {
            const items = group.activeItems.filter((item) => {
                const searchItem = searchModel.searchItems[item.searchItemId];
                return !(searchItem && this.cardFilters.has(searchItem.name));
            });
            const groupDomains = items.map((item) => searchModel._getSearchItemDomain(item)).filter(Boolean);
            if (groupDomains.length) {
                domains.push(Domain.or(groupDomains));
            }
        }
        return Domain.and(domains).toList(searchModel.domainEvalContext);
    }

    async update(props) {
        const list = props.list;
        const key = JSON.stringify((list && list.domain) || []);
        if (key === this.domainKey) {
            return;
        }
        this.domainKey = key;
        const known = this.cardFilters.size;
        // Las tarjetas de importe siguen la búsqueda activa (el dominio de la
        // lista); las de conteo, la lista sin los filtros de las tarjetas.
        const fetch = () =>
            this.orm.call(list.resModel, "retrieve_accrual_dashboard", [
                this.cardsDomain(),
                (list && list.domain) || [],
            ]);
        let cards = await fetch();
        this.cardFilters = new Set(cards.map((card) => card.filter).filter(Boolean));
        if (!known && this.cardFilters.size) {
            // Primera carga: recién se conocen los filtros de las tarjetas.
            cards = await fetch();
        }
        this.state.cards = cards;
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
