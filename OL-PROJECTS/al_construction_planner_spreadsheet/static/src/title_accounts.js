/**
 * Paquete 22 de CREVAL, CR-169: «Cuentas de catálogo de los títulos». Se elige la
 * cuenta de cada título que no la tiene por su nombre; al guardar se escribe en
 * PRESUPUESTO (también en la hoja de planificación, donde lo demás sigue de
 * consulta) y la hoja se valida otra vez.
 */
import { registries } from "@odoo/o-spreadsheet";
import { Component, useState, xml } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { collectSheets, titleAccounts, validate } from "@al_construction_planner_spreadsheet/send_to_planner";
import { sheetMarks, withoutHelp } from "@al_construction_planner_spreadsheet/sheet_rows";

const { topbarMenuRegistry } = registries;
const COLUMNS = ["specialty_catalog", "subspecialty_catalog"];

/** Escribe la cuenta de cada título: ``chosen`` = [{items, depth, text}]. */
export function writeTitleAccounts(model, chosen) {
    const { getters } = model;
    const sheetId = getters.getSheetIdByName("PRESUPUESTO");
    const { header, columns } = sheetMarks(getters).PRESUPUESTO;
    const rows = new Map();
    for (let row = header + 1; row < getters.getNumberRows(sheetId); row++) {
        const item = String(getters.getEvaluatedCell({ sheetId, col: columns.item, row }).value ?? "").trim();
        if (item && !rows.has(item)) {
            rows.set(item, row);
        }
    }
    const commands = [];
    for (const { items, depth, text } of chosen) {
        for (const item of items) {
            if (rows.has(item)) {
                commands.push(["UPDATE_CELL", {
                    sheetId, col: columns[COLUMNS[depth]], row: rows.get(item), content: text,
                }]);
            }
        }
    }
    if (commands.length) {
        withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    }
    return commands.length;
}

export class TitleAccountsDialog extends Component {
    static components = { Dialog, SelectMenu };
    static props = ["close", "data", "save"];
    static template = xml`
        <Dialog title="title" size="'lg'" contentClass="'o_cp_title_accounts'">
            <div class="d-flex align-items-start gap-3 mb-3">
                <div class="flex-grow-1 o_cp_title_accounts_summary" t-esc="summary"/>
                <div class="form-check form-switch text-nowrap" t-if="pending.length and pending.length !== state.titles.length">
                    <input type="checkbox" class="form-check-input" id="o_cp_all_titles" t-model="state.all"/>
                    <label class="form-check-label" for="o_cp_all_titles">Ver todos los títulos</label>
                </div>
            </div>
            <div class="overflow-auto" style="max-height: min(520px, 55vh)">
                <table class="table align-middle mb-0">
                    <thead class="sticky-top bg-view">
                        <tr><th>Ítem</th><th>Título del presupuesto</th><th>Nivel</th>
                            <th style="width: 280px">Cuenta del catálogo</th><th style="width: 100px"/></tr>
                    </thead>
                    <tbody>
                        <tr t-foreach="shown" t-as="title" t-key="title.depth + '|' + title.item" t-att-data-item="title.item">
                            <td class="text-nowrap" t-esc="title.item"/>
                            <td t-esc="title.name"/>
                            <td t-esc="title.level"/>
                            <td>
                                <SelectMenu choices="props.data.choices[title.depth]" value="title.chosen || undefined"
                                            required="true" placeholder="placeholder" searchPlaceholder="searchLabel"
                                            onSelect="(value) => this.choose(title, value)"/>
                            </td>
                            <td>
                                <span t-if="!title.account and !title.touched and title.chosen" class="badge rounded-pill"
                                      style="background-color: #FDE9C8; color: #7A4B00">Sugerida</span>
                                <span t-elif="!title.chosen" class="fw-bold small">Por elegir</span>
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>
            <div class="form-check mt-3">
                <input type="checkbox" class="form-check-input" id="o_cp_remember" t-model="state.remember"/>
                <label class="form-check-label" for="o_cp_remember">Recordar estas cuentas para los próximos presupuestos con el mismo título</label>
            </div>
            <t t-set-slot="footer">
                <button class="btn btn-primary o_cp_title_accounts_save" t-att-disabled="state.busy or !changes.length" t-on-click="save">Guardar y validar</button>
                <button class="btn btn-secondary" t-on-click="props.close">Cancelar</button>
            </t>
        </Dialog>
    `;

    setup() {
        this.title = _t("Cuentas de catálogo de los títulos");
        this.placeholder = _t("Elija una cuenta");
        this.searchLabel = _t("Busque por nombre o código");
        const titles = this.props.data.titles.map((title) => ({
            ...title, chosen: title.account || title.suggested || false, touched: false,
        }));
        this.state = useState({ titles, all: !titles.some((title) => !title.account), remember: true, busy: false });
    }

    get pending() {
        return this.state.titles.filter((title) => !title.account);
    }

    get shown() {
        return this.state.all ? this.state.titles : this.pending;
    }

    get summary() {
        const missing = this.pending.length;
        const ready = this.state.titles.length - missing;
        if (!missing) {
            return String(_t("Todos los títulos tienen su cuenta en el catálogo."));
        }
        const first = missing === 1
            ? _t("1 título no tiene cuenta en el catálogo. Elija su cuenta")
            : _t("%s títulos no tienen cuenta en el catálogo. Elija la cuenta de cada uno", missing);
        const rest = !ready ? "." : ready === 1 ? _t("; 1 título ya la tiene.") : _t("; %s títulos ya la tienen.", ready);
        return `${first}${rest}`;
    }

    get changes() {
        return this.state.titles.filter((title) => title.chosen && title.chosen !== title.account);
    }

    choose(title, value) {
        title.chosen = value;
        title.touched = true;
    }

    async save() {
        this.state.busy = true;
        try {
            await this.props.save(this.changes.map((title) => ({
                items: title.items, depth: title.depth, name: title.name, account: title.chosen,
                text: this.props.data.choices[title.depth].find((choice) => choice.value === title.chosen).text,
            })), this.state.remember);
        } finally {
            this.state.busy = false;
        }
        this.props.close();
    }
}

export async function openTitleAccounts(env) {
    const data = await env.constructionCall(
        "construction_catalog_titles", collectSheets(env.model, env.constructionSendSheets())
    );
    if (!data.titles.length) {
        env.constructionNotify(_t("La hoja no tiene títulos con cuenta de catálogo."), "info");
        return;
    }
    env.constructionDialog(TitleAccountsDialog, {
        data,
        save: async (chosen, remember) => {
            writeTitleAccounts(env.model, chosen);
            if (remember) {
                await env.constructionCall("construction_catalog_remember",
                    chosen.map(({ depth, name, account }) => ({ depth, name, account })));
            }
            await validate(env);
        },
    });
}
titleAccounts.open = openTitleAccounts;

topbarMenuRegistry.addChild("construction_title_accounts", ["construction_partidas"], {
    name: _t("Cuentas de catálogo de los títulos…"),
    sequence: 70,
    isVisible: (env) => Boolean(env.constructionMetadata?.("construction_catalog_levels")),
    isEnabled: (env) => !env.constructionOfferLocked?.() || env.constructionMetadata("construction_budget_role") === "plan",
    execute: openTitleAccounts,
});
