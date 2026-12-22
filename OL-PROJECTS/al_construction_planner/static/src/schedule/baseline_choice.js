/** @odoo-module **/

import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { RadioField, radioField } from "@web/views/fields/radio/radio_field";

/** Qué hacer con la línea base en la segunda carga de Project (CR-180). */
export class BaselineChoiceField extends RadioField {
    static template = "al_construction_planner.BaselineChoice";

    get help() {
        return {
            keep: _t("El desvío se mide contra el cronograma anterior."),
            replace: _t("Se envía al coordinador y luego al gerente. Hasta su aprobación rige la anterior."),
        };
    }
}

registry.category("fields").add("construction_baseline_choice", {
    ...radioField, component: BaselineChoiceField,
});
