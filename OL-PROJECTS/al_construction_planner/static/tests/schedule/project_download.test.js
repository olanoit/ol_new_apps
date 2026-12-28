/** @odoo-module **/
/** Paquete 30 de CREVAL, correcciones, puntos 4 y 8. */
import { expect, test } from "@odoo/hoot";
import { click, waitFor } from "@odoo/hoot-dom";
import { browser } from "@web/core/browser/browser";
import { downloadFile } from "@web/core/network/download";
import { makeMockEnv, patchWithCleanup } from "@web/../tests/web_test_helpers";
import { downloadProject } from "@al_project_gantt_base/project_download";
import { defineScheduleModels, openSchedule } from "./schedule_helpers";

defineScheduleModels();

const URL_ = "/web/content/9?download=true";

test("C4 y C8: textos de una obra con un solo cronograma", async () => {
    const load = {
        weeks: [], week_ends: [], week_numbers: [], current_week: -1, rows: [], groups: [], totals: [],
        executed_totals: [], diff: [], total: 0, plan_to_date: 0, plan_this_week: 0, executed_total: 0, pct: false,
        thresholds: { green: 95, amber: 80 },
    };
    await openSchedule("taller", {
        view: { load: true },
        context: { construction_schedule_project_id: false, construction_plan_id: 1 },
        changes: { edit(data) { Object.assign(data.construction, { single_schedule: true, plan_id: 1 }); } },
        answers: { get_schedule_load: () => load },
    });
    expect(".o_cp_schedule_load p").toHaveText("El plan no tiene montos de contratas ni personal propio.");
    expect(".o_cp_load_help").toHaveAttribute("title", /cada partida o subpartida/);
    await click("button:contains(Exportar)");
    await waitFor(".dropdown-item[data-key=project]");
    expect(".dropdown-item[data-key=project] div:first").toHaveText("Project");
});

/** Lo que responde el servidor a la descarga. */
async function answerWith({ status, type, body, name }) {
    // Antes de cambiar la red: aquí se cargan las traducciones.
    await makeMockEnv();
    // Las demás llamadas de la página siguen por su camino.
    class FakeRequest extends browser.XMLHttpRequest {
        open(method, url) {
            this.ours = url === URL_;
            if (!this.ours) {
                return super.open(...arguments);
            }
            expect.step(`${method} ${url}`);
        }
        getResponseHeader() {
            return this.ours ? (name ? `attachment; filename="${name}"` : "") : super.getResponseHeader(...arguments);
        }
        send() {
            if (!this.ours) {
                return super.send(...arguments);
            }
            Object.defineProperty(this, "status", { value: status });
            Object.defineProperty(this, "response", { value: new Blob([body], { type }) });
            this.onload();
        }
    }
    patchWithCleanup(browser, { XMLHttpRequest: FakeRequest });
}

function run() {
    const said = [];
    const env = { services: { notification: { add: (message, options) => said.push([String(message), String(options.title), options.type]) } } };
    const params = { url: URL_, name: "TALLER_Planificar.xml" };
    return downloadProject(env, { params }).then((next) => ({ next, said }));
}

test("C8: el archivo baja, la ventana se cierra y sale el aviso", async () => {
    await answerWith({ status: 200, type: "application/xml", body: "<Project/>", name: "TALLER_Planificar.xml" });
    patchWithCleanup(downloadFile, { _download: () => true });
    const { next, said } = await run();
    expect(next.type).toBe("ir.actions.act_window_close");
    expect(said).toEqual([["TALLER_Planificar.xml", "Cronograma descargado", "success"]]);
    expect.verifySteps(["GET /web/content/9?download=true"]);
});

test("C8: si falla, la ventana queda abierta con el motivo", async () => {
    const error = { message: "Odoo Server Error", data: { message: "El archivo ya no existe." } };
    await answerWith({ status: 500, type: "text/html", body: `<pre>${JSON.stringify(error)}</pre>` });
    const { next, said } = await run();
    expect(next).toBe(undefined);
    expect(said[0].slice(1)).toEqual(["No se descargó el cronograma", "danger"]);
    expect.verifySteps(["GET /web/content/9?download=true"]);
});
