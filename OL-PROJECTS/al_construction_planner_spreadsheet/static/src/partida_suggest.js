/**
 * Paquete 30 de CREVAL, CR-221, punto 7: la lista de «Partida» ordenada para la
 * fila, en PRESUPUESTO y en CRONOGRAMA DE PROJECT. Al abrir muestra las partidas
 * parecidas al nombre de la fila (las compara el servidor, por palabras clave); al
 * escribir, las que tienen todas las palabras, con sus variantes por unidad. Cada
 * opción empieza con la unidad y debajo dice su sub-especialidad.
 */
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { registries } from "@odoo/o-spreadsheet";
import { onMounted } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { normText } from "@al_construction_planner_spreadsheet/send_to_planner";
import {
    PARTIDA_HEADER, partidaName, RowWriter, sheetMarks,
} from "@al_construction_planner_spreadsheet/sheet_rows";

const { autoCompleteProviders } = registries;
const RULES = ["PRESUPUESTO_partida", "PROJECT_partida"];
const LIMIT = 8;
// LISTAS: etiqueta, especialidad, sub-especialidad, und, nombre, estado, APU y lo que se elige.
const WIDTH = 8;

const suggesters = new WeakMap();

/** ``suggest(nombre)`` → etiquetas de las partidas parecidas. */
export function setPartidaSuggester(model, suggest) {
    const known = {};
    suggesters.set(model.getters, (name) => (known[name] = known[name] || suggest(name).catch(() => [])));
}

export const partidaRows = (getters) =>
    Object.values(new RowWriter(getters, () => {}, {}).list(PARTIDA_HEADER, WIDTH, WIDTH - 1));

export function asProposal(row, typed = "") {
    const [label, , group, uom, name, , , pick] = row;
    const real = label.includes(" → ") ? partidaName(label.split(" → ").pop()) : "";
    return {
        text: pick,
        htmlContent: [{ value: [uom, name].filter(Boolean).join(" · ") }],
        description: [real ? `Alias de «${real}»` : "", group].filter(Boolean).join(" · "),
        alwaysExpanded: true,
        // Ya viene filtrada: que el editor no la vuelva a filtrar.
        fuzzySearchKey: typed.replace(/[ ,()]/g, "") || pick,
    };
}

/** Las partidas con todas las palabras escritas; primero las que empiezan por la primera. */
export function searchPartidas(rows, typed) {
    const words = normText(typed).split(/\s+/).filter(Boolean);
    const found = rows.filter((row) => {
        const text = normText(`${row[4]} ${row[7]}`);
        return words.every((word) => text.includes(word));
    });
    const starts = (row) => (normText(row[4]).startsWith(words[0]) ? 0 : 1);
    return found
        .sort((a, b) => starts(a) - starts(b) || a[4].localeCompare(b[4]) || a[3].localeCompare(b[3]))
        .slice(0, LIMIT);
}

/** Elegir la misma que propuso el sistema no cambia la celda: igual queda confirmada. */
export function confirmChoice(model, position) {
    const { getters } = model;
    if (getters.getValidationRuleForCell(position)?.id === "PROJECT_partida") {
        const { confirmed } = sheetMarks(getters)[getters.getSheetName(position.sheetId)].columns;
        model.dispatch("UPDATE_CELL", { ...position, col: confirmed, content: "TRUE" });
    }
}

autoCompleteProviders.add("al_construction_partida", {
    sequence: 1,
    displayAllOnInitialContent: true,
    canBeToggled: false,
    async getProposals(_token, content) {
        const position = this.composer.currentEditedCell;
        const rule = position && this.getters.getValidationRuleForCell(position);
        if (!rule || !RULES.includes(rule.id) || String(content).startsWith("=")) {
            return [];
        }
        const rows = partidaRows(this.getters);
        const typed = String(content || "").trim();
        if (typed && content !== this.composer.initialContent) {
            return searchPartidas(rows, typed).map((row) => asProposal(row, typed));
        }
        const { columns } = sheetMarks(this.getters)[this.getters.getSheetName(position.sheetId)] || { columns: {} };
        const value = (key) => columns[key] === undefined ? ""
            : String(this.getters.getEvaluatedCell({ ...position, col: columns[key] }).value ?? "");
        const name = rule.id === "PROJECT_partida" ? value("name") : value("client_description") || value("name");
        const suggest = suggesters.get(this.getters);
        const labels = name && suggest ? await suggest(name) : [];
        const byLabel = new Map(rows.map((row) => [row[0], row]));
        return labels.map((label) => byLabel.get(label)).filter(Boolean).map((row) => asProposal(row));
    },
    selectProposal(_token, value) {
        const { currentEditedCell: position, initialContent, model } = this.composer;
        this.composer.setCurrentContent(value);
        this.composer.stopEdition();
        if (value === initialContent) {
            confirmChoice(model, position);
        }
    },
});

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(() => {
            if (this.model && this.data?.construction_sheet_kind === "budget") {
                setPartidaSuggester(this.model, (name) =>
                    this.orm.call("documents.document", "construction_partida_suggest", [[this.resId], name]));
            }
        });
    },
});
