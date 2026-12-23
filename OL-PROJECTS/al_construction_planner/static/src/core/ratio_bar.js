/** @odoo-module **/

/**
 * Barra de un avance guardado como proporción (0 a 1), con el porcentaje en un
 * decimal (paquete 29 de CREVAL, CR-214). La barra nativa espera de 0 a 100.
 */
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { formatFloat } from "@web/core/utils/numbers";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class ConstructionRatioBar extends Component {
    static template = "al_construction_planner.RatioBar";
    static props = { ...standardFieldProps };

    get percent() {
        return 100 * (this.props.record.data[this.props.name] || 0);
    }

    get width() {
        return Math.min(Math.max(this.percent, 0), 100);
    }

    get label() {
        return `${formatFloat(this.percent, { digits: [16, 1] })} %`;
    }
}

registry.category("fields").add("construction_ratio_bar", {
    component: ConstructionRatioBar,
    supportedTypes: ["float"],
});
