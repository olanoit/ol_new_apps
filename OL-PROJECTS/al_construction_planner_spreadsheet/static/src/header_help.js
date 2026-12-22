/**
 * Ayuda al pasar el cursor por el encabezado de una columna de la plantilla
 * (paquete 24 de CREVAL, CR-187). Convive con los avisos de la hoja de cálculo.
 */
import { registries } from "@odoo/o-spreadsheet";
import { Component, xml } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { activeSchedule } from "@al_construction_planner_spreadsheet/schedule_rows";

/** {clave de columna de CRONOGRAMA: texto} */
const HELP = {
    site_qty: () => String(_t("Divida por tramos o zonas; los metrados deben sumar el de la partida.")),
};

export class HeaderHelp extends Component {
    static maxSize = { maxHeight: 120 };
    static template = xml`<div class="o_construction_header_help p-2 bg-white border rounded shadow-sm small"
        style="width: 260px; white-space: normal" t-esc="props.text"/>`;
    static props = { cellPosition: Object, text: String, onClosed: { type: Function, optional: true } };
}

/** El texto de la celda, o null si no es un encabezado con ayuda. */
export function headerHelp({ sheetId, col, row }, getters) {
    const place = activeSchedule({ model: { getters } });
    if (!place || place.sheetId !== sheetId || row !== place.marks.header) {
        return null;
    }
    const key = Object.keys(HELP).find((name) => place.marks.columns[name] === col);
    return key ? HELP[key]() : null;
}

registries.cellPopoverRegistry.add("ConstructionHeaderHelp", {
    onHover: (position, getters) => {
        const text = headerHelp(position, getters);
        return text
            ? { isOpen: true, props: { cellPosition: position, text }, Component: HeaderHelp, cellCorner: "bottom-left" }
            : { isOpen: false };
    },
});
