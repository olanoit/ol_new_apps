/** @odoo-module **/
/* Paquete 1.29, M129-02: en «Operaciones» de una transferencia de un
 * requerimiento de fabricación, las líneas van agrupadas por piso y
 * departamento, con una fila de grupo «Piso 11 · Dpto 1101 · 4 muebles». Sin
 * requerimiento la lista es la de siempre. */
import { patch } from "@web/core/utils/patch";
import { registry } from "@web/core/registry";
import { CharField, charField } from "@web/views/fields/char/char_field";
import { MovesListRenderer } from "@stock/views/picking_form/stock_move_one2many";

patch(MovesListRenderer.prototype, {
    get constructionRows() {
        const records = this.props.list.records;
        if (!records.some((record) => record.data.construction_serve_group)) {
            return records.map((record) => ({ key: `r_${record.id}`, record }));
        }
        const order = (record) => record.data.construction_serve_sequence || Number.MAX_SAFE_INTEGER;
        const sorted = [...records].sort((a, b) => order(a) - order(b));
        const rows = [];
        let current = null;
        for (const record of sorted) {
            const group = record.data.construction_serve_group || "";
            if (group && group !== current) {
                rows.push({ key: `g_${rows.length}`, group });
            }
            current = group;
            rows.push({ key: `r_${record.id}`, record });
        }
        return rows;
    },
});

/** Texto de la línea; con varios muebles, la lista completa al pasar el ratón. */
export class ConstructionServeChar extends CharField {
    static template = "al_construction_planner_mrp_furniture.ConstructionServeChar";

    get tooltip() {
        return this.props.record.data.construction_serve_tooltip || "";
    }
}

registry.category("fields").add("construction_serve_char", {
    ...charField,
    component: ConstructionServeChar,
});
