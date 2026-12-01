/**
 * Paquete 10 de CREVAL, CR-84, punto 8.5: clic derecho › «Insertar fila» en
 * PRESUPUESTO de la hoja de presupuesto de construcción. La fila nueva queda
 * debajo de la activa con las fórmulas de esa fila; la lista de partidas, los
 * colores y los formatos la cubren porque cae dentro de sus rangos. Solo
 * actúa en una hoja de presupuesto con la columna de la partida del catálogo
 * (función «Catálogo de partidas» encendida); mobiliario no la tiene.
 */
import { registries } from "@odoo/o-spreadsheet";
import { _t } from "@web/core/l10n/translation";
import "@al_construction_planner_spreadsheet/send_to_planner";
import {
    headerColumn,
    insertRowWithFormulas,
} from "@al_construction_planner_spreadsheet/plan_subpartida";
import { PARTIDA_PICK_HEADER } from "@al_construction_planner_spreadsheet/partida_pick";

const { cellMenuRegistry, rowMenuRegistry } = registries;

function budgetSheet(env) {
    const getters = env.model.getters;
    const sheetId = getters.getActiveSheetId();
    if (getters.getSheetName(sheetId) !== "PRESUPUESTO") {
        return null;
    }
    if (env.constructionSheetKind && env.constructionSheetKind() !== "budget") {
        return null;
    }
    return headerColumn(getters, sheetId, PARTIDA_PICK_HEADER) >= 0 ? sheetId : null;
}

export function insertBudgetRow(env) {
    const sheetId = budgetSheet(env);
    if (!sheetId) {
        return;
    }
    const row = env.model.getters.getActivePosition().row;
    if (!row) {
        env.constructionNotify?.(_t("Elija una fila de partida, no el encabezado."), "warning");
        return;
    }
    insertRowWithFormulas(env.model, sheetId, row, { [row + 1]: row + 2 });
    // El ítem es texto: «02.05» no debe leerse como número ni fecha.
    env.model.dispatch("SET_FORMATTING", {
        sheetId,
        target: [{ left: 0, right: 0, top: row + 1, bottom: row + 1 }],
        format: "@",
    });
}

// Un objeto por registro: el registro escribe su identificador en el objeto.
const budgetRowItem = (sequence) => ({
    name: _t("Insertar fila de partida"),
    sequence,
    isVisible: (env) => Boolean(budgetSheet(env)),
    execute: insertBudgetRow,
    icon: "o-spreadsheet-Icon.INSERT_ROW_AFTER",
});
cellMenuRegistry.add("construction_budget_insert_row", budgetRowItem(5));
rowMenuRegistry.add("construction_budget_insert_row", budgetRowItem(5));
