import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Component } from "@odoo/owl";

/**
 * Documento de origen de la solicitud: un enlace que abre el documento, sin
 * pasar por la solicitud (paquete 1.32, M132-07).
 */
export class ApprovalOriginField extends Component {
    static template = "al_approval_route.ApprovalOriginField";
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
    }

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    async open() {
        const action = await this.orm.call("approval.request", "action_open_construction_origin", [
            [this.props.record.resId],
        ]);
        await this.action.doAction(action);
    }
}

registry.category("fields").add("approval_origin", {
    component: ApprovalOriginField,
    displayName: "Documento de origen",
    supportedTypes: ["char"],
});
