/**
 * Paquete 30 de CREVAL, CR-219: «Asignar contrata…». Elige una contrata y la da a
 * las filas seleccionadas de CONTRATAS o a las partidas de la especialidad que aún
 * no la tienen. Se escribe en la partida, como al elegirla en la fila, y en un solo
 * paso: un «Deshacer» la revierte.
 */
import { registries } from "@odoo/o-spreadsheet";
import { Component, useState, xml } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { activateSheet } from "@al_construction_planner_spreadsheet/send_to_planner";
import { sheetMarks, withoutHelp } from "@al_construction_planner_spreadsheet/sheet_rows";

const { cellMenuRegistry, rowMenuRegistry, topbarMenuRegistry } = registries;
const CONTRACTS = "CONTRATAS";
const BUDGET = "PRESUPUESTO";

/** Las partidas de CONTRATAS: [{row, target, item, name, service, missing, specialty, catalog}]. */
export function contractRows(getters) {
    const marks = sheetMarks(getters);
    const [contracts, budget] = [marks[CONTRACTS], marks[BUDGET]];
    if (!contracts || budget?.columns.contract_pick === undefined) {
        return [];
    }
    const reader = (name, columns) => {
        const sheetId = getters.getSheetIdByName(name);
        return (key, row) => columns[key] === undefined
            ? "" : String(getters.getEvaluatedCell({ sheetId, col: columns[key], row }).value ?? "").trim();
    };
    const sold = reader(BUDGET, budget.columns);
    const targets = new Map();
    for (let row = budget.header + 1; row < getters.getNumberRows(getters.getSheetIdByName(BUDGET)); row++) {
        const item = sold("item", row);
        if (item && !targets.has(item)) {
            targets.set(item, row);
        }
    }
    const value = reader(CONTRACTS, contracts.columns);
    const end = contracts.templates.row ?? getters.getNumberRows(getters.getSheetIdByName(CONTRACTS));
    const rows = [];
    for (let row = contracts.header + 1; row < end; row++) {
        const item = value("item", row);
        // Una partida fuera de la venta no está en PRESUPUESTO, donde se guarda.
        if (item && targets.has(item)) {
            const target = targets.get(item);
            rows.push({
                row, target, item, name: value("name", row), service: value("service", row),
                missing: !value("code", row), specialty: sold("specialty", target), catalog: sold("catalog_code", target),
            });
        }
    }
    return rows;
}

/** Escribe la contrata en cada partida, en un solo paso del historial. */
export function writeContract(model, rows, service) {
    const { getters } = model;
    const sheetId = getters.getSheetIdByName(BUDGET);
    const col = sheetMarks(getters)[BUDGET].columns.contract_pick;
    const commands = rows.map(({ target }) => ["UPDATE_CELL", { sheetId, col, row: target, content: service }]);
    if (commands.length) {
        withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    }
    return commands.length;
}

/** {selected, siblings, specialty} desde la selección de CONTRATAS. */
export function contractScope(getters) {
    const rows = contractRows(getters);
    const zones = getters.getActiveSheetId() === getters.getSheetIdByName(CONTRACTS) ? getters.getSelectedZones() : [];
    const selected = rows.filter(({ row }) => zones.some((zone) => zone.top <= row && row <= zone.bottom));
    // Fuera de CONTRATAS, o en una fila vacía: la primera que falta.
    const first = selected[0] || rows.find((row) => row.missing);
    const specialty = first?.specialty || "";
    return { first, selected, specialty, siblings: rows.filter((row) => row.missing && row.specialty === specialty) };
}

export class AssignContractDialog extends Component {
    static components = { Dialog, SelectMenu };
    static props = ["close", "scope", "data", "assign"];
    static template = xml`
        <Dialog title="title" size="'md'" contentClass="'o_cp_assign_contract'">
            <label class="fw-bold mb-1">Contrata (servicio)</label>
            <SelectMenu choices="choices" value="state.service || undefined" required="true"
                        placeholder="placeholder" searchPlaceholder="searchLabel"
                        onSelect="(value) => this.choose(value)"/>
            <div class="text-muted small mt-1 o_cp_assign_reason" t-esc="reason"/>
            <div class="fw-bold mt-3 mb-1">Aplicar a</div>
            <div class="form-check" t-if="props.scope.siblings.length">
                <input type="radio" class="form-check-input" id="o_cp_to_specialty" name="o_cp_assign_to"
                       value="specialty" t-model="state.to"/>
                <label class="form-check-label" for="o_cp_to_specialty" t-esc="specialtyLabel"/>
            </div>
            <div class="form-check" t-if="props.scope.selected.length">
                <input type="radio" class="form-check-input" id="o_cp_to_selected" name="o_cp_assign_to"
                       value="selected" t-model="state.to"/>
                <label class="form-check-label" for="o_cp_to_selected" t-esc="selectedLabel"/>
            </div>
            <div class="text-warning-emphasis small mt-1 o_cp_assign_changes" t-if="changesLabel" t-esc="changesLabel"/>
            <div class="overflow-auto border rounded mt-3" style="max-height: min(360px, 40vh)">
                <table class="table table-sm align-middle mb-0">
                    <thead class="sticky-top bg-view"><tr><th>Ítem</th><th>Partida</th><th>Contrata de hoy</th></tr></thead>
                    <tbody>
                        <tr t-foreach="rows" t-as="row" t-key="row.item" t-att-data-item="row.item">
                            <td class="text-nowrap" t-esc="row.item"/>
                            <td t-esc="row.name"/>
                            <td>
                                <span t-if="row.missing" class="badge rounded-pill" style="background-color: #FDE9C8; color: #7A4B00">Falta contrata</span>
                                <t t-else="" t-esc="row.service"/>
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>
            <t t-set-slot="footer">
                <button class="btn btn-primary o_cp_assign_confirm" t-att-disabled="!state.service or !rows.length"
                        t-on-click="assign" t-esc="buttonLabel"/>
                <button class="btn btn-secondary" t-on-click="props.close">Cancelar</button>
            </t>
        </Dialog>
    `;

    setup() {
        this.title = _t("Asignar contrata");
        this.placeholder = _t("Elija una contrata");
        this.searchLabel = _t("Busque por nombre o código");
        const { first, siblings } = this.props.scope;
        // La que ya tiene la fila (la de su APU o la elegida) o la sugerida.
        this.initial = first.missing ? this.props.data.suggested[first.item] || null : { service: first.service, origin: "own" };
        this.state = useState({
            service: this.initial?.service || false, to: first.missing && siblings.length ? "specialty" : "selected",
        });
    }

    get choices() {
        const services = [...this.props.data.services];
        if (this.state.service && !services.includes(this.state.service)) {
            services.unshift(this.state.service);
        }
        return services.map((service) => ({ value: service, label: service }));
    }

    get reason() {
        const { first, specialty } = this.props.scope;
        if (!this.initial) {
            return _t("Sin sugerencia: la compañía aún no usó una contrata en esta partida ni en su especialidad.");
        }
        if (this.state.service !== this.initial.service) {
            return "";
        }
        return {
            own: _t("Es la que tiene hoy la partida %s.", first.item),
            partida: _t("Sugerida: es la última que se usó en la partida «%s».", first.name),
            specialty: _t("Sugerida: es la última que usó la especialidad «%s».", specialty),
        }[this.initial.origin];
    }

    get specialtyLabel() {
        const { siblings, specialty } = this.props.scope;
        const name = specialty || _t("Sin especialidad");
        return siblings.length === 1
            ? _t("La partida de «%s» sin contrata", name)
            : _t("Las %(count)s partidas de «%(name)s» sin contrata", { count: siblings.length, name });
    }

    get selectedLabel() {
        const count = this.props.scope.selected.length;
        return count === 1 ? _t("La fila seleccionada") : _t("Las %s filas seleccionadas", count);
    }

    get rows() {
        return this.state.to === "selected" ? this.props.scope.selected : this.props.scope.siblings;
    }

    get changesLabel() {
        const count = this.rows.filter((row) => !row.missing && row.service !== this.state.service).length;
        if (!count || !this.state.service) {
            return "";
        }
        return count === 1 ? _t("1 ya tiene contrata y cambia.") : _t("%s ya tienen contrata y cambian.", count);
    }

    get buttonLabel() {
        const count = this.rows.length;
        return count === 1 ? _t("Asignar a 1 partida") : _t("Asignar a %s partidas", count);
    }

    choose(service) {
        this.state.service = service;
    }

    assign() {
        this.props.assign(this.rows, this.state.service);
        this.props.close();
    }
}

export async function openAssignContract(env) {
    const { getters } = env.model;
    const scope = contractScope(getters);
    if (!scope.first) {
        env.constructionNotify(_t("CONTRATAS no tiene partidas por contrata sin su servicio."), "info");
        return;
    }
    const { first } = scope;
    const data = await env.constructionCall("construction_contract_choices", [
        { item: first.item, catalog: first.catalog, specialty: first.specialty },
    ]);
    activateSheet(env.model, getters.getSheetIdByName(CONTRACTS));
    env.constructionDialog(AssignContractDialog, {
        scope, data,
        assign: (rows, service) => {
            const count = writeContract(env.model, rows, service);
            env.constructionNotify(count === 1
                ? _t("1 partida con «%s».", service)
                : _t("%(count)s partidas con «%(service)s».", { count, service }));
        },
    });
}

const hasContracts = (env) => {
    const getters = env.model.getters;
    return ["sale", "plan"].includes(env.constructionMetadata?.("construction_budget_role")) && !getters.isReadonly() &&
        Boolean(getters.getSheetIdByName(CONTRACTS));
};
const inContracts = (env) => hasContracts(env) &&
    env.model.getters.getSheetName(env.model.getters.getActiveSheetId()) === CONTRACTS;
const item = {
    name: _t("Asignar contrata…"),
    sequence: 6,
    isVisible: inContracts,
    execute: openAssignContract,
};
cellMenuRegistry.add("construction_assign_contract", item);
rowMenuRegistry.add("construction_assign_contract", item);
topbarMenuRegistry.addChild("construction_assign_contract", ["construction_partidas"], {
    name: _t("Asignar contrata…"),
    sequence: 60,
    isVisible: hasContracts,
    execute: openAssignContract,
});
