/** @odoo-module **/
/**
 * Paquete 1.30, M130-04: «Fabricación por tipo de mueble» en Ajustes.
 * Una fila por tipo de mueble, una etiqueta por etapa de la cadena; un clic
 * la prende o la apaga y se guarda solo.
 */
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

const MODEL = "construction.family.stage.off";

export class FamilyStages extends Component {
    static template = "al_construction_planner_furniture.FamilyStages";
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({ data: null, busy: false });
        onWillStart(async () => {
            this.state.data = await this.orm.call(MODEL, "get_family_stage_table", []);
        });
    }

    isOn(row, stage) {
        return row.on.includes(stage.id);
    }

    cellClass(row, stage) {
        if (!this.isOn(row, stage)) {
            return "o_cp_fs_off";
        }
        return stage.index === 0 ? "o_cp_fs_first" : stage.index === 1 ? "o_cp_fs_second" : "o_cp_fs_other";
    }

    async toggle(row, stage) {
        if (!this.state.data.can_edit || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            this.state.data = await this.orm.call(MODEL, "toggle_family_stage", [row.family, stage.id]);
        } catch (error) {
            this.notification.add(error.data?.message || String(error), { type: "warning" });
        } finally {
            this.state.busy = false;
        }
    }
}

registry.category("view_widgets").add("construction_family_stages", {
    component: FamilyStages,
});
