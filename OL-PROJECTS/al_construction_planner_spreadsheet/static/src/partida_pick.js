/**
 * Paquete 10 de CREVAL, CR-84, punto 8: la partida del catálogo de
 * PRESUPUESTO se elige escribiendo parte del nombre o de un alias del cliente
 * («Partida (catálogo): escriba el nombre», con la lista de LISTAS que llena
 * «Traer de Odoo»). Al elegirla, la hoja escribe en la misma fila la
 * especialidad y la sub-especialidad del catálogo, la unidad y, si está
 * vacía, la descripción para el cliente (el alias o el nombre del catálogo).
 * Un nombre que no está en la lista se deja: al enviar entra como propuesta.
 * Solo actúa en una hoja con esa columna y esa lista (las de mobiliario no
 * las tienen).
 */
import { registries, UIPlugin } from "@odoo/o-spreadsheet";
import { keyColumns, normText } from "@al_construction_planner_spreadsheet/send_to_planner";
import { cellContent } from "@al_construction_planner_spreadsheet/cell_content";

const { featurePluginRegistry } = registries;

export const PARTIDA_PICK_HEADER = "Partida (catálogo): escriba el nombre";
export const PARTIDA_LIST_HEADER = "Partida (nombre · und · código)";
// Columnas de LISTAS después de la lista, con su clave en PRESUPUESTO
// (PARTIDA_LIST de project_project.py).
export const PARTIDA_LIST_KEYS = [
    "specialty_catalog",
    "subspecialty_catalog",
    "uom",
    "client_description",
    "state",
    "apu_pick",
];

export class ConstructionPartidaPickPlugin extends UIPlugin {
    /** {texto normalizado de la lista: [valores de LISTAS]} */
    partidaList() {
        if (this.partidas) {
            return this.partidas;
        }
        const getters = this.getters;
        const sheetId = getters.getSheetIdByName("LISTAS");
        this.partidas = {};
        if (!sheetId) {
            return this.partidas;
        }
        let start = -1;
        for (let col = 0; col < getters.getNumberCols(sheetId); col++) {
            if (cellContent(getters, { sheetId, col, row: 0 }) === PARTIDA_LIST_HEADER) {
                start = col;
                break;
            }
        }
        if (start < 0) {
            return this.partidas;
        }
        for (let row = 1; row < getters.getNumberRows(sheetId); row++) {
            const pick = cellContent(getters, { sheetId, col: start, row });
            if (!pick) {
                continue;
            }
            this.partidas[normText(pick)] = PARTIDA_LIST_KEYS.map(
                (_key, offset) => cellContent(getters, { sheetId, col: start + offset + 1, row }) ?? ""
            );
        }
        return this.partidas;
    }

    /** ¿La pestaña APU tiene ``pick`` («nombre · código») para elegir? */
    hasApu(pick) {
        const getters = this.getters;
        const sheetId = getters.getSheetIdByName("APU");
        if (!sheetId) {
            return false;
        }
        const code = String(pick).split(" · ").pop().trim();
        for (let row = 1; row < getters.getNumberRows(sheetId); row++) {
            for (let col = 0; col < Math.min(getters.getNumberCols(sheetId), 3); col++) {
                if (String(getters.getEvaluatedCell({ sheetId, col, row }).value ?? "").trim() === code) {
                    return true;
                }
            }
        }
        return false;
    }

    handle(cmd) {
        if (cmd.type !== "UPDATE_CELL" || this.filling) {
            return;
        }
        const getters = this.getters;
        const name = getters.getSheetName(cmd.sheetId);
        if (name === "LISTAS") {
            this.partidas = null;
            return;
        }
        if (name !== "PRESUPUESTO" || !cmd.row || !cmd.content) {
            return;
        }
        const header = cellContent(getters, { sheetId: cmd.sheetId, col: cmd.col, row: 0 });
        if (header !== PARTIDA_PICK_HEADER) {
            return;
        }
        const values = this.partidaList()[normText(cmd.content)];
        if (!values) {
            return;
        }
        const columns = keyColumns({ getters }).PRESUPUESTO || {};
        this.filling = true;
        try {
            PARTIDA_LIST_KEYS.forEach((key, index) => {
                const col = columns[key];
                if (col === undefined || col === cmd.col || key === "state") {
                    return;
                }
                const current = cellContent(getters, { sheetId: cmd.sheetId, col, row: cmd.row });
                // La descripción para el cliente y el APU no se pisan si ya
                // están escritos; el APU base solo si la hoja lo tiene en APU.
                if ((key === "client_description" || key === "apu_pick") && current) {
                    return;
                }
                if (key === "apu_pick" && (!values[index] || !this.hasApu(values[index]))) {
                    return;
                }
                this.dispatch("UPDATE_CELL", {
                    sheetId: cmd.sheetId,
                    col,
                    row: cmd.row,
                    content: String(values[index] ?? ""),
                });
            });
        } finally {
            this.filling = false;
        }
    }
}
featurePluginRegistry.add("al_construction_partida_pick", ConstructionPartidaPickPlugin);
