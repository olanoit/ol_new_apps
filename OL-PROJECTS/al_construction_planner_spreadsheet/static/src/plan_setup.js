/**
 * Paquete 14 de CREVAL, CR-110: la hoja de planificación de una venta con hoja
 * de presupuesto nace como su copia. Los cambios de la hoja copiada viven en
 * sus revisiones, que solo el navegador aplica: la primera vez que se abre, se
 * envía su contenido con los cambios puestos, el servidor le pone INICIO, PLAN
 * y CONTROL del planificador y la hoja se vuelve a abrir ya armada.
 */
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { onMounted } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { collectSheets } from "@al_construction_planner_spreadsheet/send_to_planner";

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(() => {
            if (this.data?.construction_plan_setup && this.model) {
                this.constructionPlanSetup();
            }
        });
    },

    async constructionPlanSetup() {
        // Con cientos de filas toma varios segundos: que se sepa qué pasa.
        this.env.services.ui.block({
            message: _t("Armando la hoja de planificación con lo del presupuesto…"),
        });
        try {
            await this.constructionPlanSetupRun();
        } finally {
            this.env.services.ui.unblock();
        }
    },

    async constructionPlanSetupRun() {
        const action = await this.orm.call("documents.document", "construction_plan_sheet_setup", [
            [this.resId],
            this.model.exportData(),
            collectSheets(
                this.model,
                // La plantilla 6 (CR-113) se arma con todo lo escrito en ella.
                this.data.construction_sheet_layout >= 6
                    ? this.data.construction_send_sheets
                    : ["PRESUPUESTO", "PLAN", "APU"]
            ),
        ]);
        if (this.params?.construction_cell) {
            action.params = { ...action.params, construction_cell: this.params.construction_cell };
        }
        await this.actionService.doAction(action, { stackPosition: "replaceCurrentAction" });
    },
});
