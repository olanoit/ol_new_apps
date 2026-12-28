/** Paquete 30 de CREVAL, CR-225: homologar lo nuevo de un archivo de Project. */
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { HomologationDialog } from "./homologation";

const LOAD = "construction.project.load";

registry.category("construction_project_homologation").add("open", async (env, loadId, done) => {
    const { orm, dialog } = env.services;
    const data = await orm.call(LOAD, "homologation_data", [[loadId]]);
    dialog.add(HomologationDialog, {
        data,
        backLabel: String(_t("Volver a la carga")),
        search: (term) => orm.call("construction.budget.book.wizard", "homologation_search", [
            term, data.company_id, data.partner_id]),
        apply: async (answers) => {
            done(await orm.call(LOAD, "homologation_apply", [[loadId], answers]));
        },
    });
});
