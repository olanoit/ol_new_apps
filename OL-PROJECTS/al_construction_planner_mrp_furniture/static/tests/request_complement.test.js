/** Paquete 1.36, M136-03: el diálogo del complementario y la franja, a 1280 × 720. */
import { beforeEach, describe, expect, test } from "@odoo/hoot";
import { click, edit, queryAllTexts, queryOne, resize, select, waitFor } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { getService, makeMockEnv, mockService, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { ComplementDialog } from "@al_construction_planner_mrp_furniture/request_work/complement";
import { RequestWork } from "@al_construction_planner_mrp_furniture/request_work/work";
import { DATA } from "./request_135_data";

describe.current.tags("desktop");
defineMailModels();

const REQUEST = "construction.manufacturing.request";
const BOARD = { product_id: 5, name: "Melamina blanca", detail: "18 mm", color: "#fff", kind: "board",
    qty: 0.2, decimals: 2, unit: "planchas" };
const COMPLEMENT = {
    title: "Obra de prueba · Piso 5",
    reasons: [["damaged", "Pieza dañada o mal cortada"], ["breakdown", "Despiece nuevo"],
        ["customer", "Cambio del cliente"], ["other", "Otro"]].map(([key, label]) => ({ key, label })),
    motives: [
        { id: 1, name: "Falla de fabricación", proposed: "damaged", analytic: "[REP] 3 · Reproceso" },
        { id: 2, name: "Cambio pedido por el cliente", proposed: "customer", analytic: "" },
    ],
    plants: [
        { id: 10, name: "ALMACEN SUR", is_cut: true, is_assembly: false, accepts: true },
        { id: 20, name: "ALMACEN NORTE", is_cut: false, is_assembly: true, accepts: false },
    ],
    date: "2026-12-30", can_search: true,
    units: [
        { id: 1, name: "Estudio · CLOSET", bad: true, left: true, moving: false, state: "Piezas incompletas" },
        { id: 2, name: "Cocina · COCINA", bad: false, left: false, moving: false, state: "Por cortar" },
    ],
};
const press = async (selector) => {
    await click(selector);
    await animationFrame();
};

beforeEach(async () => {
    mockService("action", { doAction: () => {} });
    await resize({ width: 1280, height: 720 });
});

async function openDialog(props = {}) {
    onRpc(REQUEST, "get_complement_data", () => COMPLEMENT);
    onRpc(REQUEST, "action_request_complement", ({ args }) => {
        expect.step(args.slice(1));
        return 99;
    });
    await mountWithCleanup(MainComponentsContainer);
    getService("dialog").add(ComplementDialog, { requestId: 7, onDone: () => expect.step("done"), ...props });
    await waitFor(".o_rw_complement .o_rw_plants");
}

test("la planta sigue a las piezas y el pie dice la elegida", async () => {
    await openDialog({ reason: "damaged", materials: [BOARD] });
    expect(".o_rw_chosen").toHaveText(/Estudio · CLOSET/);
    expect(".o_rw_plant.o_rw_on b").toHaveText("ALMACEN NORTE");
    expect(".o_rw_plant.o_rw_on").toHaveStyle({ borderColor: "rgb(113, 75, 103)" });
    expect(queryAllTexts(".o_rw_plant small")).toEqual([
        "Planta de corte del requerimiento", "Las piezas del mueble ya están aquí · Piezas incompletas"]);
    expect(".o_rw_complement_foot").toHaveText("Crea una orden de corte corta y una entrega en ALMACEN NORTE");
    expect(".o_rw_accept_note").toHaveText("Lo acepta el encargado de producción de ALMACEN NORTE. "
        + "Avisamos al jefe de producción y al supervisor de la obra. El costo va a los muebles elegidos y a la etapa del motivo.");
    expect(".o_rw_accept_note").toHaveStyle({ backgroundColor: "rgb(255, 248, 230)" });

    // El mueble por cortar tiene sus piezas en la planta de corte.
    await press(".o_rw_chosen button");
    await click("select[aria-label='Agregar mueble']");
    await select("2");
    await animationFrame();
    expect(".o_rw_plant.o_rw_on b").toHaveText("ALMACEN SUR");
    expect(".o_rw_accept_note").toHaveText(/^Al pedirlo queda aceptado\./);

    // Lo que se elige a mano manda.
    await press(".o_rw_plant[data-plant='20']");
    expect(".o_rw_complement_foot").toHaveText(/ALMACEN NORTE$/);
    expect(".o_rw_plant.o_rw_on small").toHaveText("Las piezas no están aquí");
    await press(".o_rw_confirm");
    expect.verifySteps([
        ["damaged", [2], [{ product_id: 5, qty: 0.2 }], "2026-12-30", "", false, 1, 20], "done"]);
});

test("el motivo se propone según «¿Por qué?» y es obligatorio", async () => {
    await openDialog({ reason: "damaged", materials: [BOARD] });
    expect(".o_rw_motive select").toHaveValue("1");
    expect(".o_rw_motive .o_rw_cap").toHaveText("etapa analítica [REP] 3 · Reproceso");
    await press(".o_rw_seg button:contains(Cambio del cliente)");
    expect(".o_rw_motive select").toHaveValue("2");
    await press(".o_rw_seg button:contains(Despiece nuevo)");
    expect(".o_rw_motive select").toHaveValue("0");
    expect(".o_rw_confirm").not.toBeEnabled();
    await click(".o_rw_motive select");
    await select("1");
    await animationFrame();
    expect(".o_rw_confirm").toBeEnabled();
    await press(".o_rw_seg button:contains(Cambio del cliente)");
    expect(".o_rw_motive select").toHaveValue("1", { message: "lo elegido a mano no se pierde" });
});

test("el diálogo entra en la pantalla con el pie a la vista", async () => {
    await openDialog({ reason: "damaged",
        materials: Array.from({ length: 12 }, (_, i) => ({ ...BOARD, product_id: 100 + i })) });
    const box = queryOne(".o_rw_complement").getBoundingClientRect();
    const foot = queryOne(".o_rw_confirm").getBoundingClientRect();
    expect(box.bottom).toBeLessThan(721);
    expect(foot.bottom).toBeLessThan(721);
    const body = queryOne(".o_rw_complement .modal-body");
    expect(body.scrollHeight).toBeGreaterThan(body.clientHeight);
});

async function mountStrip(item) {
    const data = JSON.parse(JSON.stringify(DATA.screens.requested));
    data.work.complements = [{ id: 41, name: "NOR/MO/00412", origin: "SUR", plant: "NORTE",
        text: "Estudio · CLOSET · 1 plancha de Melamina blanca · Falla de fabricación", note: "",
        can_accept: false, can_cancel: false, ...item }];
    let left = true;
    onRpc(REQUEST, "get_work_data", () => ({
        ...data, work: { ...data.work, complements: left ? data.work.complements : [] } }));
    for (const method of ["action_accept_complement", "action_reject_complement", "action_cancel_complement"]) {
        onRpc(REQUEST, method, ({ args }) => {
            left = false;
            expect.step([method, ...args.slice(1)]);
            return true;
        });
    }
    await makeMockEnv({ config: { breadcrumbs: [] } });
    await mountWithCleanup(RequestWork, { props: { action: { params: { request_id: 7 } } } });
    await waitFor(".o_rw_strip");
}

test("franja: aceptar", async () => {
    await mountStrip({ can_accept: true });
    expect(".o_rw_strip").toHaveText(/Por aceptar\s*Pedido complementario NOR\/MO\/00412 de SUR · Estudio · CLOSET · 1 plancha/);
    expect(".o_rw_strip").toHaveStyle({ backgroundColor: "rgb(240, 231, 238)" });
    const head = queryOne(".o_rw_top").getBoundingClientRect();
    expect(queryOne(".o_rw_strip").getBoundingClientRect().top).toBeWithin(head.bottom - 1, head.bottom + 1);
    await press(".o_rw_strip_ok");
    await animationFrame();
    expect.verifySteps([["action_accept_complement", 41]]);
    expect(".o_rw_strip").toHaveCount(0);
});

test("franja: rechazar pide el motivo", async () => {
    await mountStrip({ can_accept: true });
    await press(".o_rw_strip_no");
    await waitFor(".o_rw_reject_confirm");
    expect(".o_rw_reject_confirm").not.toBeEnabled();
    await click("#o_rw_reject_reason");
    await edit("Hay uno en el almacén");
    await animationFrame();
    await press(".o_rw_reject_confirm");
    await animationFrame();
    expect.verifySteps([["action_reject_complement", 41, "Hay uno en el almacén"]]);
    expect(".modal").toHaveCount(0);
});

test("franja: quien pidió solo cancela", async () => {
    await mountStrip({ can_cancel: true });
    expect(".o_rw_strip_ok").toHaveCount(0);
    expect(".o_rw_strip_who").toHaveText("Lo acepta el encargado de NORTE");
    await press(".o_rw_strip_cancel");
    expect.verifySteps([["action_cancel_complement", 41]]);
});
