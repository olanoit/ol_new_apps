/** @odoo-module **/
/** Paquete 24 de CREVAL, CR-185: las tres ventanas del envío del plan. */
import { expect, test } from "@odoo/hoot";
import { click, queryAllTexts, queryRect } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { getService, mountWithCleanup } from "@web/../tests/web_test_helpers";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { PlanSendDialog } from "@al_construction_planner_spreadsheet/plan_send";

defineSpreadsheetModels();

const row = (part, item, name, text, key) => ({ part, item, name, text, cell: { item, key, apu: false } });
const WARNINGS = [
    { part: "labor", name: "Mano de obra", text: "3 partidas sin contratista",
      rows: ["02.01.01", "03.01.01", "04.01.01"].map((item) => row("labor", item, "Partida", "Falta contratista", "partner")) },
    { part: "time", name: "Tiempo", text: "5 partidas con fechas por confirmar",
      rows: [row("time", "01.03.01", "Partida", "Fechas por confirmar", "confirmed")] },
];
const content = (extra = {}) => ({
    blocking: [], warnings: WARNINGS, partidas: 7, outside_count: 1, cost: "S/ 115,294.48",
    outside: ["01.02.02 Contrapiso nivelado · 500.00 m² · S/ 11,000.00"], ...extra,
});

async function open(extra) {
    await mountWithCleanup(MainComponentsContainer);
    getService("dialog").add(PlanSendDialog, {
        content: content(extra),
        send: async () => expect.step("send"),
        goTo: (entry) => expect.step(`${entry.cell.item}/${entry.cell.key}`),
    });
    await animationFrame();
}

test("CR-185: con faltantes, no se envía", async () => {
    await open({
        blocking: [
            { ...row("scope", "01.01.01", "Falso cielo raso", "Las subpartidas suman 560.00 de 600.00 m²", "qty"), part_name: "Alcance" },
            { ...row("time", "01.02.02", "Contrapiso nivelado", "Falta fecha", "start"), part_name: "Tiempo" },
        ],
    });
    expect(".modal-title").toHaveText("Falta completar el plan");
    expect(".o_cp_send_stop .o_cp_send_row").toHaveCount(2);
    expect(queryAllTexts(".o_cp_send_warn .o_cp_send_row span")).toEqual(["3 partidas sin contratista", "5 partidas con fechas por confirmar"]);
    expect(".o_cp_send_confirm").toHaveText("Enviar plan");
    expect(".o_cp_send_confirm").not.toBeEnabled();
    expect(Math.round(queryRect(".modal-dialog").width)).toBe(880);
    await click(".o_cp_send_stop .o_cp_send_row:last .o_cp_send_go");
    await animationFrame();
    expect.verifySteps(["01.02.02/start"]);
    expect(".modal").toHaveCount(0);
});

test("CR-185: con avisos se envía y se ven las partidas", async () => {
    await open();
    expect(".modal-title").toHaveText("Enviar al planificador: plan");
    expect(".o_cp_send_totals").toHaveText(/7 · 6 de la venta y 1 fuera de la venta/);
    expect(".o_cp_send_plan .o_cp_outside").toHaveText(/Contrapiso nivelado · 500.00 m² · S\/ 11,000.00/);
    await click(".o_cp_send_see:first");
    await animationFrame();
    expect(".o_cp_send_detail .o_cp_send_row").toHaveCount(3);
    expect(".o_cp_send_confirm").toHaveText("Enviar plan con avisos");
    await click(".o_cp_send_confirm");
    await animationFrame();
    expect.verifySteps(["send"]);
});

test("CR-185: completo y sin «Ve montos»", async () => {
    await open({ warnings: [], outside: [], outside_count: 0, cost: false, partidas: 6 });
    expect(".o_cp_send_confirm").toHaveText("Enviar plan");
    expect(".o_cp_send_box").toHaveCount(0);
    expect(".o_cp_send_totals").toHaveText("Partidas6");
});
