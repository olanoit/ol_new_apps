/**
 * Paquete 30 de CREVAL, CR-220: «Ir» en los avisos de «Pasar a la cotización». La
 * revisión es una ventana del servidor sobre la hoja abierta: el clic la cierra y
 * elige la celda del aviso.
 */
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { useExternalListener } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { activateSheet, locateCell } from "@al_construction_planner_spreadsheet/send_to_planner";

/** Elige la celda del enlace; falso si la hoja no tiene esa pestaña. */
export function goToWarning(model, { sheet, row, column }) {
    const place = locateCell(model.getters, sheet, row, column);
    if (!place) {
        return false;
    }
    activateSheet(model, place.sheetId);
    model.selection.selectCell(place.col, place.row);
    return true;
}

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        useExternalListener(document, "click", async (ev) => {
            const link = ev.target.closest?.("a.o_construction_cell_link");
            if (!link || !this.model) {
                return;
            }
            ev.preventDefault();
            ev.stopPropagation();
            const place = { ...link.dataset };
            await this.actionService.doAction({ type: "ir.actions.act_window_close" });
            goToWarning(this.model, place);
        }, { capture: true });
    },
});
