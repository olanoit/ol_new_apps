/**
 * Paquete 30 de CREVAL, CR-218: elegir de una lista en una celda con fórmula.
 *
 * Varias columnas traen una fórmula que propone el valor y una lista para
 * cambiarlo. El editor de Odoo abre la fórmula y no ofrece la lista. En las hojas
 * de trabajo del planificador, esas celdas se abren con el cuadro vacío y la lista
 * completa: escribir filtra, elegir guarda y salir sin elegir deja la fórmula (el
 * editor no escribe si el texto no cambió). La barra muestra el valor.
 */
import { stores } from "@odoo/o-spreadsheet";
import { patch } from "@web/core/utils/patch";
import { isPlannerBook } from "@al_construction_planner_spreadsheet/paste_blocks";
import { isClosedList } from "@al_construction_planner_spreadsheet/sheet_rows";

const LISTS = ["isValueInList", "isValueInRange"];

/** ¿La celda tiene una fórmula y una lista de la que se elige? */
export function isProposedChoice(getters, position) {
    return Boolean(
        getters.getCell(position)?.isFormula &&
            LISTS.includes(getters.getValidationRuleForCell(position)?.criterion.type) &&
            isPlannerBook(getters) &&
            !isClosedList(getters, position)
    );
}

patch(stores.CellComposerStore.prototype, {
    getComposerContent(position, selection) {
        if (position && isProposedChoice(this.getters, position)) {
            return {
                text: this.editionMode === "inactive"
                    ? this.getters.getEvaluatedCell(position).formattedValue : "",
            };
        }
        return super.getComposerContent(position, selection);
    },
});
