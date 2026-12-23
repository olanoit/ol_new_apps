/**
 * Paquete 22 de CREVAL, CR-172: «Unidades sin equivalencia» al validar la hoja de
 * presupuesto o la de planificación. Cada texto se resuelve una vez y queda como
 * equivalencia de la compañía.
 */
import { Component, useState, xml } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { afterValidateHooks, validate } from "@al_construction_planner_spreadsheet/send_to_planner";

export class UnknownUomsDialog extends Component {
    static components = { Dialog, SelectMenu };
    static props = ["close", "units", "choices", "save"];
    static template = xml`
        <Dialog title="title" size="'lg'" contentClass="'o_cp_unknown_uoms'">
            <p class="text-muted">Elija la unidad de Odoo de cada una. Se guarda para los próximos archivos.</p>
            <table class="table align-middle mb-0">
                <thead>
                    <tr><th>Escrito en la hoja</th><th>Primera partida</th><th class="text-end">Partidas</th>
                        <th style="width: 220px">Unidad de Odoo</th><th style="width: 100px"/></tr>
                </thead>
                <tbody>
                    <tr t-foreach="state.units" t-as="unit" t-key="unit.name" t-att-data-unit="unit.name">
                        <td class="fw-bold" t-esc="unit.name"/>
                        <td t-esc="unit.first_row"/>
                        <td class="text-end" t-esc="unit.line_count"/>
                        <td><SelectMenu choices="props.choices" value="unit.uom || undefined" required="true"
                                        placeholder="placeholder" onSelect="(value) => { unit.uom = value; }"/></td>
                        <td>
                            <span t-if="unit.uom and unit.uom === unit.suggested_id" class="badge rounded-pill"
                                  style="background-color: #FDE9C8; color: #7A4B00">Sugerida</span>
                            <span t-elif="!unit.uom" class="fw-bold small">Por elegir</span>
                        </td>
                    </tr>
                </tbody>
            </table>
            <t t-set-slot="footer">
                <button class="btn btn-primary o_cp_unknown_uoms_save" t-att-disabled="state.busy or state.units.some((unit) => !unit.uom)" t-on-click="save">Guardar y validar</button>
                <button class="btn btn-secondary" t-on-click="props.close">Cancelar</button>
            </t>
        </Dialog>
    `;

    setup() {
        this.title = _t("Unidades sin equivalencia");
        this.placeholder = _t("Elija la unidad");
        this.state = useState({
            busy: false, units: this.props.units.map((unit) => ({ ...unit, uom: unit.suggested_id || false })),
        });
    }

    async save() {
        this.state.busy = true;
        try {
            await this.props.save(this.state.units.map((unit) => ({ text: unit.name, uom: unit.uom })));
        } finally {
            this.state.busy = false;
        }
        this.props.close();
    }
}

export async function openUnknownUoms(env, units) {
    const choices = await env.constructionCall("construction_uom_choices");
    env.constructionDialog(UnknownUomsDialog, {
        units, choices,
        save: async (chosen) => {
            await env.constructionCall("construction_uom_remember", chosen);
            await validate(env);
        },
    });
}

afterValidateHooks.push((env, { unknown_uoms: units = [] }) => {
    if (units.length) {
        env.constructionNotify(
            units.length === 1
                ? _t("La unidad «%s» no tiene equivalencia.", units[0].name)
                : _t("%s unidades no tienen equivalencia.", units.length),
            "warning",
            { sticky: true, buttons: [{ name: _t("Elegir unidades"), primary: true, onClick: () => openUnknownUoms(env, units) }] }
        );
    }
});
