/** @odoo-module **/

/** Pantallas 7 a 13: cortar, piezas, llegada, armado y terminados. */
import { Component, onWillStart, onWillUnmount, useState } from "@odoo/owl";
import { scanBarcode } from "@web/core/barcode/barcode_dialog";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { getDataURLFromFile } from "@web/core/utils/urls";
import { _t } from "@web/core/l10n/translation";
import { REQUEST, RwStepper, RwSteps, nodeIcon } from "./common";
import {
    AssemblePendingDialog, PackArrival, PackFinished, PackPieces, PendingPieces, ReplacementsBox,
    openReplacement,
} from "./packing";

/** Base: elige el requerimiento y carga los datos de la pantalla. */
class RequestScreen extends Component {
    static components = { RwSteps, RwStepper };
    static props = ["*"];
    screen = "";
    method = "";
    heading = "";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.nodeIcon = nodeIcon;
        const action = this.props.action;
        this.state = useState({
            id: action.params?.request_id || action.context?.active_id
                || this.props.state?.request_id || false,
            productionId: action.params?.production_id || this.props.state?.production_id || false,
            data: null, list: [], busy: false,
        });
        onWillStart(() => this.load());
    }
    get args() {
        return [this.state.id];
    }
    async load() {
        if (!this.state.id) {
            this.state.list = await this.orm.call(REQUEST, "get_screen_list", [this.screen]);
            return;
        }
        this.props.updateActionState?.({
            request_id: this.state.id, production_id: this.state.productionId });
        this.state.data = await this.orm.call(REQUEST, this.method, this.args);
        this.onLoaded();
    }
    onLoaded() {}
    open(item) {
        this.state.id = item.id;
        this.state.productionId = item.production_id || false;
        return this.load();
    }
    /** Llama, recarga y no deja repetir el toque. */
    async run(method, args) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const result = await this.orm.call(REQUEST, method, [this.state.id, ...args]);
            await this.load();
            return result;
        } finally {
            this.state.busy = false;
        }
    }
    get groups() {
        const groups = new Map();
        for (const unit of this.units) {
            if (!groups.has(unit.group)) {
                groups.set(unit.group, []);
            }
            groups.get(unit.group).push(unit);
        }
        return [...groups].sort((a, b) => a[0].localeCompare(b[0], undefined, { numeric: true }))
            .map(([name, units]) => ({ name, units }));
    }
    get units() {
        return this.state.data.units;
    }
    packages(count) {
        return count === 1 ? _t("1 bulto") : _t("%s bultos", count);
    }
    /** Lo que reciben las pantallas del paquete 1.34. */
    get packProps() {
        return {
            data: this.state.data, busy: this.state.busy, run: this.run.bind(this),
            reload: this.load.bind(this), openNative: this.openNative.bind(this),
        };
    }
    async openNative() {
        this.action.doAction(await this.orm.call(REQUEST, "get_native_action", [this.state.id]));
    }
}

// ---------------------------------------------------------------------------
// 7 y 8 · Cortar
// ---------------------------------------------------------------------------
export class FinishCutDialog extends Component {
    static template = "al_construction_planner_mrp_furniture.FinishCutDialog";
    static components = { Dialog, RwStepper };
    static props = { data: Object, onFinish: Function, close: Function };
    setup() {
        this.state = useState({ remnants: [], busy: false });
        this.now = new Date().toLocaleTimeString("es-PE", { hour: "2-digit", minute: "2-digit" });
    }
    add() {
        this.state.remnants.push({
            product_id: this.props.data.boards[0].id, length_mm: 0, width_mm: 0, qty: 1 });
    }
    color(row) {
        return this.props.data.boards.find((b) => b.id === Number(row.product_id))?.color;
    }
    get count() {
        return this.state.remnants.reduce((sum, row) => sum + row.qty, 0);
    }
    get expectedText() {
        const { expected } = this.props.data.finish;
        return expected === null ? "" : _t("La optimización esperaba %(expected)s; declaraste %(count)s.", {
            expected, count: this.count });
    }
    get invalid() {
        return this.state.remnants.some((r) => !(r.length_mm > 0 && r.width_mm > 0 && r.qty > 0));
    }
    async confirm() {
        if (this.state.busy || this.invalid) {
            return;
        }
        this.state.busy = true;
        try {
            await this.props.onFinish(this.state.remnants.map((r) => ({
                ...r, product_id: Number(r.product_id) })));
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
    }
}

export class RequestCut extends RequestScreen {
    static template = "al_construction_planner_mrp_furniture.RequestCut";
    screen = "cut";
    method = "get_cut_data";
    heading = _t("Corte");

    setup() {
        super.setup();
        this.clock = useState({ seconds: 0 });
        const timer = setInterval(() => {
            if (this.state.data?.running) {
                this.clock.seconds++;
            }
        }, 1000);
        onWillUnmount(() => clearInterval(timer));
    }
    get args() {
        return [this.state.id, this.state.productionId];
    }
    onLoaded() {
        this.state.productionId = this.state.data.production_id;
        this.clock.seconds = this.state.data.seconds;
    }
    get time() {
        const s = this.clock.seconds;
        return [s / 3600, (s / 60) % 60, s % 60]
            .map((n) => String(Math.floor(n)).padStart(2, "0")).join(":");
    }
    start() {
        return this.run("action_cut_start", [this.state.productionId]);
    }
    pause() {
        return this.run("action_cut_pause", [this.state.productionId]);
    }
    finish() {
        this.dialog.add(FinishCutDialog, {
            data: this.state.data,
            onFinish: async (remnants) => {
                await this.orm.call(REQUEST, "action_cut_finish",
                    [this.state.id, remnants, this.state.productionId]);
                await this.load();
            },
        });
    }
}

// ---------------------------------------------------------------------------
// 9 y 10 · Piezas cortadas
// ---------------------------------------------------------------------------
export class DispatchDialog extends Component {
    static template = "al_construction_planner_mrp_furniture.DispatchDialog";
    static components = { Dialog };
    static props = { data: Object, onDispatch: Function, close: Function };
    setup() {
        const ready = this.props.data.units.filter((u) => u.state === "received");
        this.state = useState({
            assembly: ready.filter((u) => u.assembly), assemblyOn: true, busy: false,
            solo: ready.filter((u) => !u.assembly).map((u) => ({ ...u, on: true })),
            vehicle: "", driver: "", route: "",
        });
    }
    get chosen() {
        return [
            ...(this.state.assemblyOn ? this.state.assembly.map((u) => ({ ...u, destination: "assembly" })) : []),
            ...this.state.solo.filter((u) => u.on),
        ];
    }
    count(destination) {
        return this.chosen.filter((u) => u.destination === destination).length;
    }
    packages(units) {
        return units.reduce((sum, u) => sum + u.packages, 0);
    }
    get guides() {
        const parts = [];
        const noun = (n) => n === 1 ? _t("1 mueble") : _t("%s muebles", n);
        if (this.count("assembly")) {
            parts.push(_t("una a %(where)s (%(count)s)", {
                where: this.props.data.assembly_warehouse, count: noun(this.count("assembly")) }));
        }
        if (this.count("site")) {
            parts.push(_t("una a la obra %(where)s (%(count)s)", {
                where: this.props.data.site, count: noun(this.count("site")) }));
        }
        return parts.length ? _t("Salidas con guía: %s.", parts.join(_t(" y ")))
            : _t("Marca al menos un mueble para despachar.");
    }
    async confirm() {
        if (this.state.busy || !this.chosen.length) {
            return;
        }
        this.state.busy = true;
        try {
            await this.props.onDispatch(
                this.chosen.map((u) => ({ unit_id: u.id, destination: u.destination })),
                { vehicle: this.state.vehicle, driver: this.state.driver, route: this.state.route });
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
    }
}

export class RequestPieces extends RequestScreen {
    static template = "al_construction_planner_mrp_furniture.RequestPieces";
    static components = { ...RequestScreen.components, PackPieces, ReplacementsBox };
    screen = "pieces";
    method = "get_pieces_screen";
    heading = _t("Packing de piezas");

    setup() {
        super.setup();
        this.edit = useState({ id: false, count: 1, printed: [] });
    }
    received(unit) {
        return !["waiting", "cut"].includes(unit.state);
    }
    startReceive(unit) {
        Object.assign(this.edit, { id: unit.id, count: unit.packages || 1 });
    }
    async receive(unit) {
        await this.run("action_receive_piece", [unit.id, this.edit.count]);
        this.edit.id = false;
    }
    async print(unit) {
        this.action.doAction(await this.orm.call(REQUEST, "action_print_labels",
            [this.state.id, [unit.id]]));
    }
    get canDispatch() {
        return this.state.data.can_edit && this.units.some((u) => u.state === "received");
    }
    dispatch() {
        this.dialog.add(DispatchDialog, {
            data: this.state.data,
            onDispatch: async (lines, transport) => {
                await this.orm.call(REQUEST, "action_dispatch_pieces", [this.state.id, lines, transport]);
                await this.load();
            },
        });
    }
}

// ---------------------------------------------------------------------------
// 11 · Llegada de piezas
// ---------------------------------------------------------------------------
export class RequestArrival extends RequestScreen {
    static template = "al_construction_planner_mrp_furniture.RequestArrival";
    static components = { ...RequestScreen.components, PackArrival, PendingPieces };
    screen = "arrival";
    method = "get_arrival_screen";
    heading = _t("Llegada de piezas");

    setup() {
        super.setup();
        this.arrival = useState({ guide: null, lines: {}, scanned: {}, scanning: false });
        useBus(this.env.services.barcode.bus, "barcode_scanned", (ev) =>
            this.onScan(ev.detail.barcode));
    }
    onLoaded() {
        const { guides, pendings } = this.state.data;
        if (this.arrival.guide !== "pending" && !guides.some((g) => g.id === this.arrival.guide)) {
            this.arrival.guide = guides.length ? guides[0].id : pendings.length ? "pending" : null;
        }
        for (const unit of this.state.data.units) {
            this.arrival.lines[unit.id] ||= {
                state: "ok", counted: unit.packages, note: "", photo: false, photo_name: "" };
        }
    }
    get units() {
        return this.state.data.units.filter((u) =>
            u.state === "dispatched" && u.guide === this.arrival.guide);
    }
    get incidents() {
        return this.state.data.units.filter((u) => ["incomplete", "damaged"].includes(u.state));
    }
    get expected() {
        return this.units.reduce((sum, u) => sum + u.packages, 0);
    }
    counted(unit) {
        const line = this.arrival.lines[unit.id];
        if (this.arrival.scanning) {
            return (this.arrival.scanned[unit.id] || []).length;
        }
        return line.state === "missing" ? line.counted : unit.packages;
    }
    get totalCounted() {
        return this.units.reduce((sum, u) => sum + this.counted(u), 0);
    }
    get why() {
        const lines = this.units.map((u) => this.arrival.lines[u.id].state);
        const missing = lines.filter((s) => s === "missing").length;
        const damaged = lines.filter((s) => s === "damaged").length;
        return [missing && _t("%s con faltante", missing), damaged && _t("%s con daño", damaged)]
            .filter(Boolean).join(", ");
    }
    setState(unit, state) {
        const line = this.arrival.lines[unit.id];
        line.state = state;
        line.counted = state === "missing" ? Math.max(unit.packages - 1, 0) : unit.packages;
    }
    async photo(unit, ev) {
        const file = ev.target.files[0];
        if (file) {
            const line = this.arrival.lines[unit.id];
            line.photo = (await getDataURLFromFile(file)).split(",")[1];
            line.photo_name = file.name;
        }
    }
    async scan() {
        const code = await scanBarcode(this.env);
        if (code) {
            this.onScan(code);
        }
    }
    onScan(code) {
        if (!this.state.data || this.state.data.packing) {
            return;
        }
        const [name, unitId, number] = String(code).split("|");
        const id = this.state.data.labels[`${name}|${unitId}`];
        const unit = this.units.find((u) => u.id === id);
        if (!unit) {
            const other = this.state.data.units.find((u) => u.id === id);
            return this.warn(other
                ? _t("Este bulto es de la guía %s, no de esta.", other.guide_name)
                : _t("Este bulto no es de este requerimiento."));
        }
        this.arrival.scanning = true;
        const seen = (this.arrival.scanned[unit.id] ||= []);
        if (seen.includes(number)) {
            return this.warn(_t("Ese bulto ya se contó."));
        }
        seen.push(number);
        const line = this.arrival.lines[unit.id];
        if (line.state !== "damaged") {
            line.counted = seen.length;
            line.state = seen.length >= unit.packages ? "ok" : "missing";
        }
    }
    warn(text) {
        this.notification.add(text, { type: "danger" });
        try {
            const audio = new AudioContext();
            const tone = audio.createOscillator();
            tone.connect(audio.destination);
            tone.start();
            tone.stop(audio.currentTime + 0.2);
        } catch {
            // Sin sonido: queda el aviso.
        }
    }
    async confirm() {
        if (this.arrival.scanning) {
            // Lo que no se leyó en la guía falta.
            for (const unit of this.units) {
                const seen = (this.arrival.scanned[unit.id] || []).length;
                const line = this.arrival.lines[unit.id];
                if (seen < unit.packages && line.state === "ok") {
                    Object.assign(line, { state: "missing", counted: seen });
                }
            }
        }
        const lines = this.units.map((u) => ({ unit_id: u.id, ...this.arrival.lines[u.id] }));
        await this.run("action_confirm_arrival", [this.arrival.guide, lines]);
        Object.assign(this.arrival, { scanning: false, scanned: {} });
    }
    resolve(unit) {
        return this.run("action_resolve_incident", [unit.id]);
    }
}

// ---------------------------------------------------------------------------
// 12 · Armar por contrata
// ---------------------------------------------------------------------------
export class RequestAssembly extends RequestScreen {
    static template = "al_construction_planner_mrp_furniture.RequestAssembly";
    screen = "assembly";
    method = "get_assembly_screen";
    heading = _t("Armado");

    setup() {
        super.setup();
        this.filter = useState({ workcenter: "", contract: null, more: false, figure: "" });
    }
    onLoaded() {
        const { contracts } = this.state.data;
        if (this.filter.contract === null) {
            this.filter.contract = contracts.length ? contracts[0].id : false;
        }
    }
    get workcenters() {
        return [...new Set(this.state.data.units.map((u) => u.workcenter).filter(Boolean))];
    }
    get contracts() {
        const contracts = [...this.state.data.contracts];
        if (this.state.data.units.some((u) => !u.contract)) {
            contracts.push({ id: false, name: _t("Sin contrata") });
        }
        return contracts.map((c) => {
            const own = this.state.data.units.filter((u) => u.contract === c.id);
            return { ...c, total: own.length,
                done: own.filter((u) => u.assembled).length };
        });
    }
    get units() {
        return this.state.data.units.filter((u) => u.contract === this.filter.contract
            && (!this.filter.workcenter || u.workcenter === this.filter.workcenter)
            && (!this.filter.figure || this.filter.figure === "all"
                || (this.filter.figure === "done" ? u.assembled : u.waiting)));
    }
    get figures() {
        const { units } = this.state.data;
        return [
            { key: "all", label: _t("Muebles"), count: units.length },
            { key: "done", label: _t("Armados"), count: units.filter((u) => u.assembled).length },
            { key: "waiting", label: _t("Con pieza pendiente"), count: units.filter((u) => u.waiting).length },
        ];
    }
    get accessories() {
        return this.state.data.accessories[this.filter.contract] || [];
    }
    detail(unit) {
        if (unit.state === "assembling" && unit.started) {
            return _t("armando desde %s", unit.started);
        }
        if (["incomplete", "damaged"].includes(unit.state)) {
            return unit.pendings.filter((p) => p.supply !== "received").length > 1
                ? _t("Le faltan piezas") : _t("Le falta una pieza");
        }
        return unit.time || (unit.state === "arrived" ? _t("Piezas completas")
            : unit.state === "assembled" ? "" : unit.state_label);
    }
    locked(unit) {
        return !this.state.data.can_edit || unit.blocked
            || !["arrived", "assembling", "assembled", "incomplete", "damaged"].includes(unit.state);
    }
    set(unit, state) {
        if (state === "doing" && unit.waiting && unit.state !== "assembling") {
            this.dialog.add(AssemblePendingDialog, {
                unit, onStart: async (pendingIds) => {
                    await this.run("action_assembly_set", [unit.id, state]);
                    if (pendingIds.length) {
                        await this.replace(pendingIds);
                    }
                },
            });
            return;
        }
        return this.run("action_assembly_set", [unit.id, state]);
    }
    replace(ids) {
        return openReplacement(this.orm, this.dialog, this.state.id, ids, () => this.load());
    }
    openDocument(document) {
        this.action.doAction({
            type: "ir.actions.act_window", res_model: document.model, res_id: document.id,
            views: [[false, "form"]] });
    }
    async print() {
        this.action.doAction(await this.orm.call(REQUEST, "action_print_contract",
            [this.state.id, this.filter.contract]));
    }
}

// ---------------------------------------------------------------------------
// 13 · Packing y despacho (paquete 1.34)
// ---------------------------------------------------------------------------
export class RequestFinished extends RequestScreen {
    static template = "al_construction_planner_mrp_furniture.RequestFinished";
    static components = { ...RequestScreen.components, PackFinished };
    screen = "finished";
    method = "get_finished_screen";
    heading = _t("Packing y despacho");
}

const actions = registry.category("actions");
actions.add("al_construction_request_cut", RequestCut);
actions.add("al_construction_request_pieces", RequestPieces);
actions.add("al_construction_request_arrival", RequestArrival);
actions.add("al_construction_request_assembly", RequestAssembly);
actions.add("al_construction_request_finished", RequestFinished);
