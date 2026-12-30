/**
 * Paquete 32 de CREVAL, CR-236: «Guardar APU en el catálogo…» toma la ficha donde
 * está el cursor y crea un APU nuevo; el APU base y la ficha no cambian.
 */
import { registries } from "@odoo/o-spreadsheet";
import { Component, onMounted, useRef, useState, xml } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { RecordSelector } from "@web/core/record_selectors/record_selector";
import { collectSheets } from "@al_construction_planner_spreadsheet/send_to_planner";
import { byCards, cardAt } from "@al_construction_planner_spreadsheet/sheet_cards";
import { RowWriter } from "@al_construction_planner_spreadsheet/sheet_rows";

const { topbarMenuRegistry } = registries;
const ARMAR = "ARMAR APU";
const SHEETS = ["APU", "APU_DETALLE", "INSUMOS", "PRESUPUESTO", ARMAR, "_CLAVES"];

/** El código del APU de la ficha donde está el cursor, o "". */
export function currentCard(model) {
    const { getters } = model;
    const { sheetId, row } = getters.getActivePosition();
    if (getters.getSheetName(sheetId) !== ARMAR) {
        return "";
    }
    const writer = new RowWriter(getters, () => {});
    const marks = writer.marks[ARMAR];
    const card = byCards(marks) && cardAt(writer, sheetId, marks, row);
    return card
        ? String(getters.getEvaluatedCell({ sheetId, col: marks.columns.code, row: card.bar }).value ?? "").trim() : "";
}

export class ApuCatalogDialog extends Component {
    static components = { Dialog, RecordSelector };
    static props = ["close", "data", "save"];
    static template = xml`
        <Dialog title="title">
            <div t-ref="body" class="o_construction_apu_save">
                <p t-esc="intro"/>
                <div class="row mb-2 align-items-center">
                    <label class="col-2 fw-bold" for="apu_save_code">Código</label>
                    <div class="col-3"><input id="apu_save_code" class="form-control" t-model="state.code"/></div>
                </div>
                <div class="row mb-2 align-items-center">
                    <label class="col-2 fw-bold" for="apu_save_name">Nombre</label>
                    <div class="col-10"><input id="apu_save_name" class="form-control" t-model="state.name"/></div>
                </div>
                <div class="row mb-3 align-items-center">
                    <span class="col-2 fw-bold">Partida</span>
                    <div class="col-10 o_construction_apu_partida">
                        <RecordSelector resModel="'construction.partida'" resId="state.partida_id"
                                        domain="[['company_id', '=', props.data.company_id]]"
                                        context="{ construction_partida_uom: true }"
                                        update="(id) => this.state.partida_id = id"/>
                    </div>
                </div>
                <h5 t-if="props.data.base" t-esc="differences"/>
                <table class="table table-sm mb-2">
                    <thead>
                        <tr><th>Dato</th><th t-if="props.data.base" class="text-end">Catálogo</th><th class="text-end">Esta ficha</th></tr>
                    </thead>
                    <tbody>
                        <tr t-foreach="props.data.rows" t-as="row" t-key="row_index" class="o_construction_apu_difference">
                            <td t-esc="row[0]"/><td class="text-end" t-esc="row[1]"/><td class="text-end" t-esc="row[2]"/>
                        </tr>
                        <tr t-if="props.data.base and !props.data.rows.length">
                            <td colspan="3" class="text-muted">Sin diferencias con el catálogo.</td>
                        </tr>
                        <tr class="fw-bold o_construction_apu_costs">
                            <td t-esc="costLabel"/><td t-if="props.data.base" class="text-end" t-esc="props.data.base_cost"/>
                            <td class="text-end" t-esc="props.data.cost"/>
                        </tr>
                    </tbody>
                </table>
                <div t-if="state.error" class="alert alert-danger py-2 mb-0" t-esc="state.error"/>
            </div>
            <t t-set-slot="footer">
                <button class="btn btn-primary o_construction_apu_save_button" t-att-disabled="!ready" t-on-click="save">Guardar en el catálogo</button>
                <button class="btn btn-secondary" t-on-click="() => this.props.close()">Cancelar</button>
            </t>
        </Dialog>
    `;

    setup() {
        const { code, name, partida_id, base, uom } = this.props.data;
        this.title = _t("Guardar APU en el catálogo");
        this.intro = base
            ? _t("Se guarda como un APU nuevo. El %s no cambia.", base) : _t("Se guarda como un APU nuevo.");
        this.differences = _t("Diferencias con %s", base);
        this.costLabel = _t("Costo hoy por %s", uom);
        this.state = useState({ code, name, partida_id: partida_id || false, busy: false, error: "" });
        const body = useRef("body");
        onMounted(() => {
            const dialog = body.el.closest(".modal-dialog");
            if (dialog) {
                dialog.style.maxWidth = "760px";
            }
        });
    }

    get ready() {
        return Boolean(!this.state.busy && this.state.code.trim() && this.state.name.trim());
    }

    /** El motivo de un rechazo se lee en la misma ventana. */
    async save() {
        const { code, name, partida_id } = this.state;
        Object.assign(this.state, { busy: true, error: "" });
        try {
            await this.props.save({ code, name, partida_id });
        } catch (error) {
            if (!error?.data?.message) {
                throw error;
            }
            this.state.error = error.data.message;
            return;
        } finally {
            this.state.busy = false;
        }
        this.props.close();
    }
}

export async function openApuCatalog(env) {
    const card = currentCard(env.model);
    if (!card) {
        env.constructionNotify(_t("Ponga el cursor en una ficha de ARMAR APU que tenga partida."), "info");
        return;
    }
    const sheets = collectSheets(env.model, SHEETS);
    const data = await env.constructionCall("construction_catalog_preview", sheets, card);
    env.constructionDialog(ApuCatalogDialog, {
        data,
        save: async (values) => {
            const saved = await env.constructionCall("construction_catalog_save", sheets, card, values);
            env.constructionNotify(_t("«%s» está en el catálogo. Con «Traer de Odoo» aparece en «APU base».", saved.name));
        },
    });
}

topbarMenuRegistry.addChild("construction_apu_catalog", ["construction_apu"], {
    name: _t("Guardar APU en el catálogo…"),
    sequence: 10,
    isVisible: (env) => ["sale", "plan"].includes(env.constructionMetadata?.("construction_budget_role")) &&
        byCards(new RowWriter(env.model.getters, () => {}).marks[ARMAR]),
    execute: openApuCatalog,
    separator: true,
});
