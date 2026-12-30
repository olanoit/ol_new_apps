/**
 * Paquete 30 de CREVAL, CR-226: «Homologar partidas» en la hoja de presupuesto y
 * en la de planificación, y la ventana de «Validar» con las partidas por aprobar.
 */
import { registries } from "@odoo/o-spreadsheet";
import { Component, useState, xml } from "@odoo/owl";
import { HomologationDialog } from "@al_construction_planner_sale/homologation/homologation";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import {
    activateSheet, collectSheets, homologation, keyColumns, locateCell, validate, writeListRows,
} from "@al_construction_planner_spreadsheet/send_to_planner";
import { sheetMarks, withoutHelp } from "@al_construction_planner_spreadsheet/sheet_rows";

const { topbarMenuRegistry } = registries;
const WRITTEN = [
    "name", "partida_catalog", "specialty_catalog", "subspecialty_catalog", "client_description", "save_alias",
];

/** Escribe en sus filas lo que respondió la persona, de una vez. */
export function writeHomologation(model, rows, values) {
    const { getters } = model;
    const marks = sheetMarks(getters);
    const keys = keyColumns(model);
    const commands = [];
    for (const { key, places } of rows) {
        const value = values[key];
        if (!value) {
            continue;
        }
        for (const { sheet, row } of places) {
            const sheetId = getters.getSheetIdByName(sheet);
            const columns = marks[sheet]?.columns || keys[sheet] || {};
            const wanted = value.keep_uom ? WRITTEN : [...WRITTEN, "uom"];
            for (const name of wanted) {
                const col = columns[name];
                if (!sheetId || col === undefined || (name === "client_description" && !value[name])) {
                    continue;
                }
                commands.push(["UPDATE_CELL", { sheetId, col, row: row - 1, content: String(value[name] ?? "") }]);
            }
        }
    }
    if (commands.length) {
        withoutHelp(model, () => model.dispatch("AL_CONSTRUCTION_BATCH", { commands }));
    }
    return commands.length;
}

const isPlan = (env) => env.constructionMetadata("construction_budget_role") === "plan";
const written = (env) => collectSheets(env.model, env.constructionSendSheets());

/** «Validar» con partidas por aprobar: qué falta y a quién le toca. */
export class PendingPartidasDialog extends Component {
    static components = { Dialog };
    static props = ["plan", "pending", "goTo", "remind", "close"];
    static template = xml`
        <Dialog title="title" size="'lg'" contentClass="'o_cp_pending_partidas'">
            <div class="alert alert-warning mb-3" role="status">
                <b t-esc="lead"/> <t t-esc="detail"/>
            </div>
            <div class="overflow-auto" style="max-height: min(480px, 55vh)">
                <table class="table mb-0">
                    <thead class="sticky-top"><tr><th>Hoja</th><th>Fila</th><th>Partida</th><th>Falta</th><th>Le toca a</th><th/></tr></thead>
                    <tbody>
                        <tr t-foreach="props.pending" t-as="row" t-key="row_index">
                            <td t-esc="row.sheet"/><td t-esc="row.row"/><td><t t-esc="row.item"/> <t t-esc="row.name"/></td>
                            <td t-esc="row.missing"/><td t-esc="row.who"/>
                            <td><a href="#" class="o_cp_pending_go" t-on-click.prevent="() => this.go(row)">Ir</a></td>
                        </tr>
                    </tbody>
                </table>
            </div>
            <t t-set-slot="footer">
                <button t-if="approvals.length" type="button" class="btn btn-primary o_cp_pending_remind" t-att-disabled="state.busy" t-on-click="remind">Recordar a quien aprueba</button>
                <button type="button" class="btn btn-secondary" t-on-click="props.close">Cerrar</button>
            </t>
        </Dialog>`;

    setup() {
        this.title = this.props.plan ? _t("Validar · Hoja de planificación") : _t("Validar · Hoja de presupuesto");
        this.lead = this.props.plan
            ? _t("El plan todavía no puede pasar al planificador.")
            : _t("La hoja todavía no puede pasar a la cotización.");
        this.state = useState({ busy: false });
    }

    get approvals() {
        return [...new Set(this.props.pending.map((row) => row.partida_id).filter(Boolean))];
    }

    get detail() {
        const { length } = this.approvals;
        const units = this.props.pending.filter((row) => !row.partida_id).length;
        return [
            length === 1 ? _t("Falta aprobar 1 partida nueva.") : length ? _t("Falta aprobar %s partidas nuevas.", length) : "",
            units ? _t("Hay unidades por corregir.") : "",
            _t("Puede seguir trabajando en ella."),
        ].filter(Boolean).map(String).join(" ");
    }

    go(row) {
        this.props.close();
        this.props.goTo(row);
    }

    async remind() {
        this.state.busy = true;
        try {
            await this.props.remind(this.approvals);
        } finally {
            this.state.busy = false;
        }
        this.props.close();
    }
}

function openPending(env, pending) {
    env.constructionDialog(PendingPartidasDialog, {
        plan: isPlan(env),
        pending,
        goTo: ({ sheet, row }) => {
            const place = locateCell(env.model.getters, sheet, row, "");
            const col = sheetMarks(env.model.getters)[sheet]?.columns.name;
            if (place) {
                activateSheet(env.model, place.sheetId);
                env.model.selection.selectCell(col ?? place.col, place.row);
            }
        },
        remind: async (ids) => {
            const who = await env.constructionCall("construction_homologation_remind", ids);
            env.constructionNotify(_t("Recordatorio enviado a %s.", who));
        },
    });
}

function openHomologation(env, data, after = null) {
    env.constructionDialog(HomologationDialog, {
        data,
        search: (term) => env.constructionCall("construction_homologation_search", term),
        apply: async (answers) => {
            const result = await env.constructionCall("construction_homologation_apply", written(env), answers);
            writeListRows(env.model, result.partidas);
            writeHomologation(env.model, data.rows, result.values);
            if (after) {
                await after();
            } else {
                env.constructionNotify(answers.length === 1
                    ? _t("1 partida homologada.") : _t("%s partidas homologadas.", answers.length));
            }
        },
    });
}

/** Desde «Validar»: primero lo que falta responder; después, lo que falta aprobar. */
homologation.open = (env, data) => {
    if (data.rows.length && !env.model.getters.isReadonly()) {
        openHomologation(env, data, () => validate(env));
    } else {
        openPending(env, data.pending);
    }
};

topbarMenuRegistry.addChild("construction_homologate", ["construction_partidas"], {
    name: _t("Homologar partidas…"),
    sequence: 50,
    isVisible: (env) => Boolean(env.constructionMetadata?.("construction_homologates")),
    isEnabled: (env) => isPlan(env) || !env.constructionOfferLocked?.(),
    execute: async (env) => {
        const data = await env.constructionCall("construction_homologation", written(env));
        if (data.rows.length) {
            openHomologation(env, data);
        } else if (data.pending.length) {
            openPending(env, data.pending);
        } else {
            env.constructionNotify(_t("Todas las partidas de la hoja son del catálogo."));
        }
    },
});
