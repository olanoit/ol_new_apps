/** @odoo-module **/

import { expect, test } from "@odoo/hoot";
import { click, edit, press, queryFirst } from "@odoo/hoot-dom";
import { animationFrame, delay } from "@odoo/hoot-mock";
import { contains, openFormView, start, startServer } from "@mail/../tests/mail_test_helpers";
import { defineModels, fields, models, mountView, onRpc } from "@web/../tests/web_test_helpers";
import { defineScheduleModels, openSchedule, row, settle } from "./schedule_helpers";
import { cargaBaseline } from "./schedule_data";

class Settings extends models.Model {
    _name = "res.config.settings";
    construction_auto_baseline = fields.Boolean({ default: true, string: "Línea base automática al aprobar el plan y al cargar de Project" });
    construction_deviation_alert = fields.Boolean({ default: true, string: "Avisar el desvío contra la línea base" });
    construction_deviation_days = fields.Integer({ default: 1 });
    construction_deviation_mail = fields.Boolean({ string: "Enviar también por correo" });
}
defineScheduleModels();
defineModels([Settings]);

const NOTE = `<p>Fin programado: 14/08/2026 → <b>18/08/2026</b><br>Desvío contra «Carga del 22/12/2026»: <b class="text-danger">+2 días hábiles</b><br>Supera el plazo contractual en 2 días calendario.</p>
<p class="mb-0">Cambios del 22/12/2026:</p><ol><li>Tarea 20: fin 21/07/2026 → 24/07/2026, por Residente ZZ. Movió 20 tareas.</li></ol>
<p><a class="btn btn-primary" href="/odoo/5/action-al_construction_planner.action_open_site_schedule_tasks">Abrir cronograma</a></p>`;

test("CR-181: la actividad en la obra, con «Abrir cronograma»", async () => {
    onRpc("res.users", "review_user_count", () => []);
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({ name: "ZZ-TALLER" });
    pyEnv["mail.activity"].create({
        res_id: partnerId, res_model: "res.partner", note: NOTE, summary: "Desvío del cronograma · ZZ-TALLER",
        activity_type_id: pyEnv["mail.activity.type"].create({ name: "Desvío del cronograma", icon: "fa-calendar-times-o" }),
        can_write: true,
    });
    await start();
    await openFormView("res.partner", partnerId);
    await contains(".o-mail-Activity-note", { text: "+2 días hábiles" });
    expect(".o-mail-Activity").toHaveText(/Desvío del cronograma · ZZ-TALLER/);
    expect(".o-mail-Activity-note a.btn-primary").toHaveText("Abrir cronograma");
    expect(queryFirst(".o-mail-Activity-note a.btn-primary").getAttribute("href")).toMatch(/action_open_site_schedule_tasks$/);
    await window.cpShot?.("181_actividad_1280");
});

test("CR-181: la etapa movida dice el desvío y a quién se avisó", async () => {
    await openSchedule("carga", { changes: cargaBaseline(), answers: {
        action_gantt_edit_cell: () => ({
            lines: 1, notified: [], stages: [], notice: "",
            deviation: "Desvío contra la línea base: +5 días hábiles. Se avisó al coordinador y al gerente.",
        }),
    } });
    await click(row("2.1 Instalación").querySelector('[data-cp-cell="end"]'));
    await settle();
    await edit("01/02/2027");
    await press("Enter");
    await delay(250);
    expect(".o_notification").toHaveText(/\+5 días hábiles\. Se avisó al coordinador y al gerente\./);
});

/** El bloque de views/res_config_settings_views.xml. */
const BLOCK = `
<block title="Línea base y avisos" name="construction_planner_baseline">
                        <setting id="construction_auto_baseline" company_dependent="1"
                                 help="Queda como referencia de su cronograma: contra ella se mide el desvío, en días hábiles de la obra.">
                            <field name="construction_auto_baseline"/>
                        </setting>
                        <setting id="construction_deviation_alert" company_dependent="1"
                                 help="Reciben el aviso el Coordinador de obra y el Gerente de operaciones de cada obra.">
                            <field name="construction_deviation_alert"/>
                            <div class="content-group ms-3 mt-2" invisible="not construction_deviation_alert">
                                <div class="d-flex align-items-baseline gap-1">
                                    <label for="construction_deviation_days" string="Desde" class="o_light_label"/>
                                    <field name="construction_deviation_days" class="text-center" style="width: 3rem;" required="construction_deviation_alert"/>
                                    <span invisible="construction_deviation_days != 1">día hábil de desvío</span>
                                    <span invisible="construction_deviation_days == 1">días hábiles de desvío</span>
                                </div>
                                <div class="d-flex align-items-baseline gap-1 mt-2">
                                    <field name="construction_deviation_mail" class="w-auto"/>
                                    <label for="construction_deviation_mail"/>
                                </div>
                            </div>
                        </setting>
                    </block>`;

test("CR-181: Ajustes, con el umbral y el correo si el aviso está encendido", async () => {
    await mountView({
        type: "form", resModel: "res.config.settings",
        arch: `<form js_class="base_settings"><app string="Planificación de obra" name="al_construction_planner">${BLOCK}</app></form>`,
    });
    await window.cpShot?.("181_ajustes_1280");
    expect(".o_settings_container .o_setting_box").toHaveCount(2);
    expect("#construction_deviation_alert").toHaveText(/día hábil de desvío/);
    await click("[name=construction_deviation_days] input");
    await edit("3", { confirm: "blur" });
    await animationFrame();
    expect("#construction_deviation_alert").toHaveText(/días hábiles de desvío/);
    await click("[name=construction_deviation_alert] input");
    await animationFrame();
    expect("[name=construction_deviation_days]").toHaveCount(0);
    expect("[name=construction_deviation_mail]").toHaveCount(0);
});
