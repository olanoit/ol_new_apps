/** Paquete 13 de CREVAL, CR-104: la lista de la cotización muestra solo
 * secciones, sub-especialidades y partidas. Las líneas del pie (gastos
 * generales, imprevistos, utilidad y descuento: «Rol en la obra» distinto de
 * Partida) no se ven ni suman en los subtotales de las secciones; van en el
 * bloque «Pie del presupuesto». */
import {
    getSectionRecords,
    SectionAndNoteListRenderer,
} from "@account/components/section_and_note_fields_backend/section_and_note_fields_backend";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";

export function isConstructionFooter(record) {
    const role = record.data.construction_line_role;
    return !record.data.display_type && Boolean(role) && role !== "partida";
}

patch(SectionAndNoteListRenderer.prototype, {
    getRowClass(record) {
        const classes = super.getRowClass(record);
        return isConstructionFooter(record) ? `${classes} d-none o_cp_footer_line` : classes;
    },

    getFormattedValue(column, record) {
        if (
            this.isSection(record) &&
            this.props.aggregatedFields.includes(column.name) &&
            this.props.list.records.some(isConstructionFooter)
        ) {
            const total = getSectionRecords(this.props.list, record)
                .filter((line) => !this.isSection(line) && !isConstructionFooter(line))
                .reduce((sum, line) => sum + line.data[column.name], 0);
            const formatter = registry.category("formatters").get(column.fieldType, (val) => val);
            return formatter(total, {
                ...formatter.extractOptions?.(column),
                data: record.data,
                field: record.fields[column.name],
            });
        }
        return super.getFormattedValue(column, record);
    },
});
