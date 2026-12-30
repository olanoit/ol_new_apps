/** Paquete 1.36: el packing sin despiece no pierde lo escrito (M136-07) y el
 *  diálogo para derivar el corte (M136-05), a 1280 × 720. */
import { beforeEach, describe, expect, test } from "@odoo/hoot";
import { click, edit, queryAllTexts, queryFirst, queryOne, resize, waitFor } from "@odoo/hoot-dom";
import { animationFrame, Deferred } from "@odoo/hoot-mock";
import { Component, useState, xml } from "@odoo/owl";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { getService, makeMockEnv, mockService, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { DeriveCutDialog } from "@al_construction_planner_mrp_furniture/request_work/derive";
import { PackPieces } from "@al_construction_planner_mrp_furniture/request_work/packing";

describe.current.tags("desktop");
defineMailModels();

const REQUEST = "construction.manufacturing.request";
const PACKS = "input[aria-label='Bultos de Lateral']";
const PIECES = "input[aria-label='Piezas de Lateral']";

beforeEach(async () => {
    mockService("action", { doAction: () => {} });
    await resize({ width: 1280, height: 720 });
});

/** La pantalla con un servidor lento: guarda, y vuelve a dibujar. */
async function mountPacking() {
    const server = { packs: 0, pieces: 0, closed: null };
    const gates = [];
    const group = () => ({ id: 1, name: "Lateral", destination: "assembly", counted: server.pieces,
        packs: [], state: "todo", removable: true, manual_packs: server.packs, manual_pieces: server.pieces });
    const data = () => ({ id: 7, context: "", number: "RQF/1", title: "Obra", stages: [], can_edit: true,
        replacements: [], units: [], packing: { manual: true, can_count: true, target: "Armado", packs: server.packs,
            can_close: Boolean(server.packs && server.pieces), why: "", types: [], solo: [], groups: [group()] } });
    class Parent extends Component {
        static components = { PackPieces };
        static props = ["*"];
        static template = xml`<PackPieces data="state.data" busy="state.busy" run="run" reload="() => {}" openNative="() => {}"/>`;
        setup() {
            this.state = useState({ data: data(), busy: false });
            this.run = async (method, args) => {
                expect.step(method === "action_packing_close" ? "close" : JSON.stringify(args[0]));
                if (method === "action_packing_close") {
                    server.closed = { packs: server.packs, pieces: server.pieces };
                    return;
                }
                this.state.busy = true;
                const gate = new Deferred();
                gates.push(gate);
                await gate;
                Object.assign(server, args[0]);
                this.state.data = data();
                this.state.busy = false;
            };
        }
    }
    await makeMockEnv();
    await mountWithCleanup(Parent);
    return { server, gates };
}

test("bultos y piezas escritos sin pausa, y «Cerrar packing» enseguida", async () => {
    const { server, gates } = await mountPacking();
    await click(PACKS);
    await edit("3");
    await click(PIECES);
    await edit("21");
    await animationFrame();
    // El primero todavía no se guarda: los dos siguen a la vista.
    expect(PACKS).toHaveValue("3");
    expect(PIECES).toHaveValue("21");
    await click(".o_rw_close_packing");
    await animationFrame();
    expect.verifySteps(['{"group_id":1,"packs":3}']);
    gates[0].resolve();
    await animationFrame();
    await animationFrame();
    expect(PIECES).toHaveValue("21");
    expect.verifySteps(['{"group_id":1,"pieces":21}']);
    gates[1].resolve();
    await animationFrame();
    await animationFrame();
    expect.verifySteps(["close"]);
    expect(server.closed).toEqual({ packs: 3, pieces: 21 });
});

async function openDerive(count = 2) {
    const plants = [
        { id: 1, name: "ALMACEN SUR", short: "SUR", operation: "Corte", current: true, is_assembly: false, cutting: 8 },
        { id: 2, name: "ALMACEN NORTE", short: "NORTE", operation: "Corte y armado", current: false, is_assembly: true, cutting: 1 },
        { id: 3, name: "ALMACEN ESTE", short: "ESTE", operation: "Corte", current: false, is_assembly: false, cutting: 0 }];
    onRpc(REQUEST, "get_derive_data", () => ({ number: "RQF/1", assembly: "NORTE", plants: plants.slice(0, count) }));
    onRpc(REQUEST, "action_derive_cut", ({ args }) => {
        expect.step(args);
        return true;
    });
    await mountWithCleanup(MainComponentsContainer);
    getService("dialog").add(DeriveCutDialog, { requestId: 7, onDone: () => expect.step("done") });
    await waitFor(".o_rw_derive .o_rw_plants");
}

test("derivar: carga de cada planta, efecto y motivo obligatorio", async () => {
    await openDerive();
    expect(queryAllTexts(".o_rw_derive .o_rw_plant small")).toEqual([
        "Planta de corte de hoy · 8 requerimientos en corte", "Corte y armado · 1 requerimiento en corte"]);
    expect(".o_rw_plant[data-plant='1']").not.toBeEnabled();
    expect(".o_rw_plant.o_rw_on b").toHaveText("ALMACEN NORTE");
    expect(".o_rw_derive_effect").toHaveText(/no hay traslado entre plantas/);
    expect(".o_rw_derive_confirm").not.toBeEnabled();
    await click("#o_rw_derive_reason");
    await edit("Máquina parada");
    await animationFrame();
    const dialog = queryOne(".modal-content").getBoundingClientRect();
    expect(dialog.bottom).toBeLessThan(721);
    await click(".o_rw_derive_confirm");
    await animationFrame();
    expect.verifySteps([[7, 2, "Máquina parada"], "done"]);
});

test("derivar a una planta que no arma: avisa el traslado", async () => {
    await openDerive(3);
    expect(".o_rw_plant.o_rw_on").toHaveCount(0);
    await click(queryFirst(".o_rw_plant[data-plant='3']"));
    await animationFrame();
    expect(".o_rw_derive_effect").toHaveText(/las piezas se trasladan desde ESTE/);
});
