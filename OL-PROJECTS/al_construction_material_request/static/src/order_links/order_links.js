import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Component } from "@odoo/owl";

const COLORS = { purchase: "text-bg-success", cancel: "text-bg-light" };

/**
 * Órdenes de compra de una línea de requerimiento (paquete 15, CR-128): el
 * número de cada una, que la abre, y su estado.
 */
export class AlOrderLinks extends Component {
    static template = "al_construction_material_request.OrderLinks";
    static props = { ...standardFieldProps };

    setup() {
        this.action = useService("action");
    }

    get orders() {
        return this.props.record.data[this.props.name] || [];
    }

    color(order) {
        return COLORS[order.state] || "text-bg-info";
    }

    open(order) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "purchase.order",
            res_id: order.id,
            views: [[false, "form"]],
        });
    }
}

registry.category("fields").add("al_order_links", {
    component: AlOrderLinks,
    supportedTypes: ["json"],
});
