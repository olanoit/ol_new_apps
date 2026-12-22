/** @odoo-module **/

import { expect, test } from "@odoo/hoot";
import { click, queryAllTexts } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { defineModels, fields, models, mountView } from "@web/../tests/web_test_helpers";
import { defineScheduleModels } from "./schedule_helpers";
import "@al_construction_planner/schedule/baseline_choice";

class Wizard extends models.Model {
    baseline_choice = fields.Selection({
        selection: [["keep", "Conservarla"], ["replace", "Reemplazarla por este cronograma"]],
    });
    _records = [{ id: 1, baseline_choice: "keep" }];
}
defineScheduleModels();
defineModels([Wizard]);

test("CR-180: Conservarla o Reemplazarla en la segunda carga", async () => {
    await mountView({
        type: "form", resModel: "wizard", resId: 1,
        arch: `<form><field name="baseline_choice" widget="construction_baseline_choice"/></form>`,
    });
    expect(queryAllTexts(".form-check-label span")).toEqual([
        "El desvío se mide contra el cronograma anterior.",
        "Se envía al coordinador y luego al gerente. Hasta su aprobación rige la anterior.",
    ]);
    expect('input[data-value="keep"]').toBeChecked();
    await click('input[data-value="replace"]');
    await animationFrame();
    expect('input[data-value="replace"]').toBeChecked();
});
