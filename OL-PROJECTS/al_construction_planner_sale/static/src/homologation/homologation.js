/**
 * Paquete 30 de CREVAL, CR-226: «Homologar partidas». Cada nombre que el
 * catálogo no reconoce se responde: es una partida del catálogo, y el nombre
 * queda como alias, o es una partida nueva, y va a aprobación. La misma ventana
 * sirve a la hoja de presupuesto, a la de planificación y al libro de Excel.
 */
import { Component, onMounted, useState, xml } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

/** Lo que devuelve el servidor ya viene buscado (también por código o alias). */
export class PartidaSelectMenu extends SelectMenu {
    filterOptions(_searchString, groups) {
        super.filterOptions("", groups);
    }
}

const asChoice = (partida) => ({
    ...partida,
    value: partida.id,
    label: [partida.uom ? `${partida.name} (${partida.uom})` : partida.name, partida.code]
        .filter(Boolean)
        .join(" · "),
});

/** ¿Está respondida la fila, con todos sus datos? */
export function isAnswered(row) {
    if (row.answer === "catalog") {
        return Boolean(row.partida);
    }
    const { name, uom_id, specialty_id, group_id } = row.values;
    return row.answer === "new" && Boolean(name.trim() && uom_id && specialty_id && group_id);
}

/** La respuesta de una fila como la guarda el servidor. */
export function toAnswer(row) {
    const { key, sheet, item, name, uom_id, answer } = row;
    const base = { key, sheet, item, name, uom_id, answer };
    return answer === "catalog"
        ? { ...base, partida_id: row.partida.value, all_partners: row.alias === "all" }
        : { ...base, values: { ...row.values } };
}

export class HomologationDialog extends Component {
    static components = { Dialog, SelectMenu, PartidaSelectMenu };
    static props = {
        data: Object,
        title: { type: String, optional: true },
        backLabel: { type: String, optional: true },
        applyLabel: { type: String, optional: true },
        // Lo que se dice antes de los nombres: [{text, detail}] (CR-221).
        lines: { type: Array, optional: true },
        // Partidas del catálogo sin sub-especialidad: se elige aquí. Quien la pasa
        // recibe lo elegido como segundo dato de ``apply``.
        ungrouped: { type: Array, optional: true },
        apply: Function,
        search: Function,
        close: Function,
    };
    static template = xml`
        <Dialog title="title" size="'lg'" contentClass="'o_cp_homologate'">
            <ul t-if="props.lines" class="o_cp_homologate_lines list-unstyled mb-3">
                <li t-foreach="props.lines" t-as="line" t-key="line_index" class="py-1">
                    <span t-att-class="line.warning ? 'text-warning-emphasis' : ''" t-esc="line.text"/>
                    <details t-if="line.detail" class="d-inline-block ms-2 align-top">
                        <summary>Ver cuáles</summary>
                        <div t-foreach="line.detail" t-as="text" t-key="text_index" class="text-muted small" t-esc="text"/>
                    </details>
                </li>
            </ul>
            <section t-if="ungrouped.length" class="o_cp_ungrouped mb-3">
                <h5 class="fs-6 fw-bold" t-esc="ungroupedTitle"/>
                <div class="o_cp_ungrouped_rows">
                    <div class="o_cp_homologate_head">
                        <span>N°</span><span>Partida del catálogo</span><span>¿En qué título va?</span>
                    </div>
                    <div t-foreach="ungrouped" t-as="partida" t-key="partida.id" class="o_cp_homologate_row">
                        <span t-esc="partida.number"/>
                        <div>
                            <b t-esc="partida.name"/>
                            <div class="text-muted" t-esc="codeAndUnit(partida)"/>
                        </div>
                        <div>
                            <div class="d-flex align-items-center gap-2">
                                <span class="text-nowrap"><t t-esc="partida.specialty"/> ›</span>
                                <SelectMenu choices="partida.groups" value="state.sections[partida.id]" required="true"
                                        placeholder="groupPickLabel" class="'flex-grow-1 o_cp_ungrouped_group'"
                                        onSelect="(value) => { state.sections[partida.id] = value; }"/>
                            </div>
                            <div class="text-muted small">Queda guardada en el catálogo.</div>
                        </div>
                    </div>
                </div>
            </section>
            <div t-if="state.rows.length" class="alert alert-info mb-3" role="status">
                <b t-esc="summary"/> Revise si ya existen en el catálogo antes de crear una partida nueva.
            </div>
            <div t-if="state.rows.length" class="o_cp_homologate_rows">
                <div class="o_cp_homologate_head">
                    <span t-esc="props.lines ? 'N°' : 'Ítem'"/><span>Nombre escrito</span><span>¿Qué es?</span>
                </div>
                <div t-foreach="state.rows" t-as="row" t-key="row.key" class="o_cp_homologate_row" t-att-data-item="row.item">
                    <span t-esc="items(row)"/>
                    <div>
                        <b t-esc="row.name"/>
                        <div class="text-muted" t-esc="row.uom"/>
                        <div t-if="row.reason" class="text-danger small">Fue rechazada: <t t-esc="row.reason"/></div>
                    </div>
                    <div>
                        <label class="form-check">
                            <input type="radio" class="form-check-input" value="catalog" t-att-name="'o_cp_h' + row_index" t-model="row.answer"/>
                            Es una partida del catálogo
                            <span t-if="row.answer !== 'catalog' and row.suggestions.length" class="text-muted">
                                · parecida: <t t-esc="row.suggestions[0].name"/>
                            </span>
                        </label>
                        <div t-if="row.answer === 'catalog'" class="o_cp_homologate_form">
                            <label>Partida</label>
                            <PartidaSelectMenu choices="row.choices" value="row.partida ? row.partida.value : undefined"
                                    required="true" autoSort="false" placeholder="pickLabel" searchPlaceholder="searchLabel"
                                    class="'o_cp_homologate_partida'"
                                    onInput="(term) => this.search(row, term)" onSelect="(value) => this.pick(row, value)">
                                <t t-set-slot="choice" t-slot-scope="choice">
                                    <div><t t-esc="choice.data.name"/> <span t-if="choice.data.uom" class="badge text-bg-light border" t-esc="choice.data.uom"/></div>
                                    <div class="small text-muted" t-esc="choice.data.detail"/>
                                </t>
                            </PartidaSelectMenu>
                            <label>Alias</label>
                            <div class="d-flex flex-wrap align-items-center gap-1">
                                <span>Guardar «<t t-esc="row.name"/>» como alias para</span>
                                <select t-if="props.data.partner" class="form-select form-select-sm w-auto" t-model="row.alias">
                                    <option value="partner" t-esc="props.data.partner"/>
                                    <option value="all">Todos los clientes</option>
                                </select>
                                <span t-else="">todos los clientes</span>
                            </div>
                        </div>
                        <label class="form-check">
                            <input type="radio" class="form-check-input" value="new" t-att-name="'o_cp_h' + row_index" t-model="row.answer"/>
                            Es una partida nueva
                        </label>
                        <div t-if="row.answer === 'new'" class="o_cp_homologate_form">
                            <label>Nombre</label>
                            <input type="text" class="form-control form-control-sm o_cp_homologate_name" t-model="row.values.name"/>
                            <label>Unidad</label>
                            <SelectMenu choices="props.data.uoms" value="row.values.uom_id || undefined" required="true"
                                    disabled="props.data.fixed_uom and !!row.uom_id" placeholder="uomLabel" class="'o_cp_homologate_uom'"
                                    onSelect="(value) => { row.values.uom_id = value; }"/>
                            <label>Especialidad</label>
                            <div class="d-flex gap-2">
                                <SelectMenu choices="props.data.specialties" value="row.values.specialty_id || undefined" required="true"
                                        placeholder="specialtyLabel" class="'flex-grow-1 o_cp_homologate_specialty'"
                                        onSelect="(value) => this.pickSpecialty(row, value)"/>
                                <SelectMenu choices="groupsOf(row)" value="row.values.group_id || undefined" required="true"
                                        placeholder="groupLabel" class="'flex-grow-1 o_cp_homologate_group'"
                                        onSelect="(value) => { row.values.group_id = value; }"/>
                            </div>
                            <span/>
                            <span class="text-muted small" t-esc="props.data.approval_text"/>
                        </div>
                    </div>
                </div>
            </div>
            <t t-set-slot="footer">
                <button type="button" class="btn btn-primary o_cp_homologate_apply" t-att-disabled="state.busy or missing.length or withoutSection.length" t-on-click="apply" t-esc="applyLabel"/>
                <button type="button" class="btn btn-secondary" t-on-click="props.close" t-esc="backLabel"/>
                <span t-if="missing.length" class="text-muted small" t-esc="missingLabel"/>
                <span t-if="withoutSection.length" class="text-muted small o_cp_ungrouped_missing" t-esc="withoutSectionLabel"/>
            </t>
        </Dialog>`;

    setup() {
        this.pickLabel = _t("Elija la partida");
        this.searchLabel = _t("Busque por nombre, alias o código");
        this.uomLabel = _t("Unidad");
        this.specialtyLabel = _t("Especialidad");
        this.groupLabel = _t("Sub-especialidad");
        this.groupPickLabel = _t("Elija la sub-especialidad");
        this.state = useState({
            busy: false,
            sections: {},
            rows: this.props.data.rows.map((row) => {
                const choices = row.suggestions.map(asChoice);
                return {
                    ...row, choices, answer: "", partida: choices[0] || null,
                    alias: this.props.data.partner ? "partner" : "all",
                    values: {
                        name: row.name, uom_id: row.uom_id, specialty_id: row.specialty_id,
                        group_id: row.group_id,
                    },
                };
            }),
        });
    }

    get title() {
        return this.props.title || _t("Homologar partidas");
    }

    get backLabel() {
        return this.props.backLabel || _t("Volver a la hoja");
    }

    get applyLabel() {
        return this.props.applyLabel || _t("Continuar");
    }

    get summary() {
        const { length } = this.state.rows;
        return length === 1 ? _t("1 nombre no se reconoce.") : _t("%s nombres no se reconocen.", length);
    }

    get missing() {
        return this.state.rows.filter((row) => !isAnswered(row));
    }

    get missingLabel() {
        const { length } = this.missing;
        return length === 1 ? _t("Falta responder 1.") : _t("Falta responder %s.", length);
    }

    /** Las del cronograma y las que se acaban de elegir como respuesta. */
    get ungrouped() {
        if (!this.props.ungrouped) {
            return [];
        }
        const found = new Map(this.props.ungrouped.map((partida) => [partida.id, partida]));
        for (const row of this.state.rows) {
            const { partida } = row;
            if (row.answer === "catalog" && partida?.groups?.length && !found.has(partida.id)) {
                found.set(partida.id, { ...partida, number: row.number });
            }
        }
        return [...found.values()];
    }

    get ungroupedTitle() {
        const { length } = this.ungrouped;
        return length === 1
            ? _t("1 partida no tiene sub-especialidad")
            : _t("%s partidas no tienen sub-especialidad", length);
    }

    get withoutSection() {
        return this.ungrouped.filter((partida) => !this.state.sections[partida.id]);
    }

    get withoutSectionLabel() {
        const { length } = this.withoutSection;
        return length === 1
            ? _t("Falta elegir 1 sub-especialidad.")
            : _t("Falta elegir %s sub-especialidades.", length);
    }

    codeAndUnit({ code, uom }) {
        return [code, uom].filter(Boolean).join(" · ");
    }

    items(row) {
        if (row.number) {
            return row.number;
        }
        const items = row.places.map((place) => place.item).filter(Boolean);
        return items.length > 3 ? `${items.slice(0, 3).join(", ")}…` : items.join(", ");
    }

    groupsOf(row) {
        return this.props.data.groups.filter((group) => group.specialty_id === row.values.specialty_id);
    }

    pick(row, value) {
        row.partida = row.choices.find((choice) => choice.value === value) || row.partida;
    }

    pickSpecialty(row, value) {
        row.values.specialty_id = value;
        row.values.group_id = false;
    }

    async search(row, term) {
        const wanted = (row.term = (term || "").trim());
        const found = wanted ? await this.props.search(wanted) : row.suggestions;
        if (row.term !== wanted) {
            return;
        }
        const choices = found.map(asChoice);
        if (row.partida && !choices.some((choice) => choice.value === row.partida.value)) {
            // La elegida sigue en la lista: el campo muestra su nombre.
            choices.push(row.partida);
        }
        row.choices = choices;
    }

    async apply() {
        this.state.busy = true;
        try {
            await this.props.apply(
                this.state.rows.map(toAnswer),
                this.ungrouped.map(({ id }) => ({ partida_id: id, group_id: this.state.sections[id] })));
        } finally {
            this.state.busy = false;
        }
        this.props.close();
    }
}

/** «Homologar partidas» en la revisión del libro de Excel; se abre sola. */
export class HomologateButton extends Component {
    static props = { ...standardWidgetProps };
    static template = xml`
        <button type="button" class="btn btn-primary btn-sm o_cp_homologate_open" t-on-click="open">Homologar partidas</button>`;

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.action = useService("action");
        onMounted(() => this.open());
    }

    async open() {
        const { resModel, resId } = this.props.record;
        const data = await this.orm.call(resModel, "homologation_data", [[resId]]);
        if (!data.rows.length) {
            return;
        }
        this.dialog.add(HomologationDialog, {
            data,
            backLabel: _t("Volver a la revisión"),
            search: (term) => this.orm.call(resModel, "homologation_search", [term, data.company_id, data.partner_id]),
            apply: async (answers) => {
                await this.action.doAction(
                    await this.orm.call(resModel, "homologation_apply", [[resId], answers])
                );
            },
        });
    }
}

registry.category("view_widgets").add("construction_homologate", { component: HomologateButton });
