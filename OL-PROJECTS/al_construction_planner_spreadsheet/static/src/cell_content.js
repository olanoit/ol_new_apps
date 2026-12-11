/** @odoo-module */
/**
 * Lo escrito en una celda, como en las versiones anteriores de o-spreadsheet.
 *
 * Odoo 20: una celda con fórmula ya no tiene ``content``, solo
 * ``compiledFormula``; el texto de la fórmula («=B2*C2») se pide a ella. Las
 * celdas con valor conservan ``content``.
 */

/** Texto escrito en ``cell`` (la fórmula con su «=»), o ``undefined``. */
export function contentOf(getters, cell) {
    if (!cell) {
        return undefined;
    }
    return cell.isFormula ? cell.compiledFormula.toFormulaString(getters) : cell.content;
}

/** Texto escrito en la celda de ``position`` ({sheetId, col, row}). */
export function cellContent(getters, position) {
    return contentOf(getters, getters.getCell(position));
}
