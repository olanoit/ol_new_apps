/**
 * Paquete 22 de CREVAL, CR-167. La sesión que arma o rehace una hoja se cierra sin
 * guardar: Odoo guarda al salir la copia que tiene en memoria, que ya no vale. Y una
 * hoja de planificación a la que le faltan pestañas lo dice al abrir y se completa
 * con un clic.
 */
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { onMounted } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { SpreadsheetCollaborativeChannel } from "@spreadsheet_edition/bundle/o_spreadsheet/collaborative/spreadsheet_collaborative_channel";
import { collectSheets } from "@al_construction_planner_spreadsheet/send_to_planner";

export const PLAN_REQUIRED = ["OBRA", "PRESUPUESTO", "CRONOGRAMA", "CONTRATAS", "CONTROL"];

/** Pestañas que le faltan a una hoja de planificación por niveles. */
export function missingSheets(data, getters) {
    return data?.construction_budget_role === "plan" &&
        data.construction_sheet_layout >= 6 && !data.construction_plan_setup
        ? PLAN_REQUIRED.filter((name) => !getters.getSheetIdByName(name))
        : [];
}

// Contenido con el que nació la hoja rehecha, mientras se atiende su aviso.
let restarted = null;

patch(SpreadsheetCollaborativeChannel.prototype, {
    _handleNotification(payload) {
        restarted = payload.construction_restart ? payload.nextRevisionId : null;
        try {
            super._handleNotification(...arguments);
        } finally {
            restarted = null;
        }
    },
});

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        this.state.constructionMissing = "";
        onMounted(() => {
            if (!this.model) {
                return;
            }
            const { getters } = this.model;
            this.constructionFirstRevision = this.model.session.getRevisionId();
            this.state.constructionMissing = missingSheets(this.data, getters).join(", ");
            const wanted = this.params?.construction_sheet;
            const sheetId = wanted && !this.data?.construction_plan_setup && getters.getSheetIdByName(wanted);
            if (sheetId && sheetId !== getters.getActiveSheetId()) {
                this.model.dispatch("ACTIVATE_SHEET", {
                    sheetIdFrom: getters.getActiveSheetId(), sheetIdTo: sheetId,
                });
            }
        });
    },

    /** Llama a lo que rehace la hoja: desde aquí esta sesión ya no guarda nada. */
    async constructionReplace(method, ...args) {
        this.constructionReplaced = true;
        try {
            return await this.orm.call("documents.document", method, [[this.resId], ...args]);
        } catch (error) {
            this.constructionReplaced = false;
            throw error;
        }
    },

    async constructionRebuild() {
        this.env.services.ui.block({ message: _t("Volviendo a armar la hoja de planificación…") });
        try {
            const action = await this.constructionReplace(
                "construction_plan_rebuild",
                collectSheets(this.model, this.data.construction_send_sheets),
                this.model.exportData()
            );
            await this.actionService.doAction(action, { stackPosition: "replaceCurrentAction" });
        } finally {
            this.env.services.ui.unblock();
        }
    },

    async _leaveSpreadsheet() {
        if (this.constructionReplaced) {
            // Sin datos, la sesión se cierra y no guarda.
            await this.model.session.leave();
            this.model.off("update", this);
            return;
        }
        return super._leaveSpreadsheet(...arguments);
    },

    onUnexpectedRevisionId() {
        // El aviso de la hoja rehecha también le llega a quien la rehízo y a quien
        // ya abrió la nueva.
        if (this.constructionReplaced || (restarted && restarted === this.constructionFirstRevision)) {
            return;
        }
        if (restarted) {
            this.env.services.notification.add(
                _t("Otra persona volvió a armar esta hoja: se carga de nuevo."), { type: "warning" });
        }
        return super.onUnexpectedRevisionId(...arguments);
    },
});
