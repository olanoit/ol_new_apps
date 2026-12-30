/**
 * Paquete 32 de CREVAL, CR-236: la receta de la ficha del APU en sus cuatro
 * grupos, cada uno con su subtotal. Se edita línea por línea, como siempre: el
 * grupo sale del tipo de recurso.
 */
import { registry } from "@web/core/registry";
import { formatFloat } from "@web/core/utils/numbers";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";
import { ListRenderer } from "@web/views/list/list_renderer";

export class ApuLinesRenderer extends ListRenderer {
    static rowsTemplate = "al_construction_planner_sale.ApuLines.Rows";

    /** Los grupos con sus líneas; el vacío también se ve. */
    get apuGroups() {
        const { records, fields } = this.props.list;
        return fields.apu_group.selection.map(([key, label]) => {
            const lines = records.filter((record) => record.data.apu_group === key);
            return {
                key, label, lines,
                total: formatFloat(lines.reduce((sum, { data }) => sum + (data.amount_unit || 0), 0), { digits: [16, 2] }),
            };
        });
    }

    /** Columnas antes de «Parcial», o -1 si la persona no ve montos. */
    get amountIndex() {
        return this.columns.findIndex((column) => column.name === "amount_unit");
    }
}

export class ApuLinesField extends X2ManyField {
    static components = { ...X2ManyField.components, ListRenderer: ApuLinesRenderer };
}

registry.category("fields").add("construction_apu_lines", { ...x2ManyField, component: ApuLinesField });
