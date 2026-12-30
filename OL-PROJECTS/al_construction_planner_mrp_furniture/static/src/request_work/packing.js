/** @odoo-module **/

/** Paquete 1.34: packing de piezas (M134-02), recepción por bulto (M134-03),
 *  piezas pendientes (M134-07), packing de muebles (M134-04) y despacho a obra
 *  (M134-05). */
import { Component, onWillStart, onWillUpdateProps, useState } from "@odoo/owl";
import { scanBarcode } from "@web/core/barcode/barcode_dialog";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dialog } from "@web/core/dialog/dialog";
import { useBus, useService } from "@web/core/utils/hooks";
import { getDataURLFromFile } from "@web/core/utils/urls";
import { _t } from "@web/core/l10n/translation";
import { ComplementDialog } from "./complement";
import { REQUEST, RwSteps } from "./common";

const T = "al_construction_planner_mrp_furniture.";

export function packsText(count) {
    return count === 1 ? _t("1 bulto") : _t("%s bultos", count);
}
export function piecesText(count) {
    return count === 1 ? _t("1 pieza") : _t("%s piezas", count);
}
export function beep() {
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
async function readPhoto(ev) {
    const file = ev.target.files[0];
    return file && { photo: (await getDataURLFromFile(file)).split(",")[1], photo_name: file.name };
}
/** «Pedido complementario»: el complementario con el mueble y la pieza cargados. */
export async function openReplacement(orm, dialog, requestId, pendingIds, onDone) {
    const data = await orm.call(REQUEST, "get_replacement_data", [requestId, pendingIds]);
    dialog.add(ComplementDialog, {
        requestId, reason: data.reason, unitIds: data.unit_ids, materials: data.materials,
        pendingIds: data.pending_ids, note: data.note, onDone,
    });
}

/** Lo común: la pantalla que las contiene llama y recarga. */
class PackScreen extends Component {
    static props = { data: Object, busy: Boolean, run: Function, reload: Function, openNative: Function };
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.packsText = packsText;
        this.piecesText = piecesText;
    }
    get id() {
        return this.props.data.id;
    }
    number(value) {
        return Number(value || 0).toLocaleString("en-US");
    }
    async print(method, ids) {
        this.action.doAction(await this.orm.call(REQUEST, method, [this.id, ids]));
    }
    replace(ids) {
        return openReplacement(this.orm, this.dialog, this.id, ids, () => this.props.reload());
    }
    openDocument(document) {
        if (document) {
            this.action.doAction({
                type: "ir.actions.act_window", res_model: document.model, res_id: document.id,
                views: [[false, "form"]] });
        }
    }
}

// ---------------------------------------------------------------------------
// Transporte: despachar bultos, reposiciones y a obra
// ---------------------------------------------------------------------------
export class PackDispatchDialog extends Component {
    static template = T + "PackDispatchDialog";
    static components = { Dialog };
    static props = { title: String, rows: Array, effect: Function, onDispatch: Function, close: Function,
        contentClass: { type: String, optional: true } };
    setup() {
        this.state = useState({
            rows: this.props.rows.map((row) => ({ ...row, on: true })),
            vehicle: "", driver: "", route: "", busy: false });
    }
    get chosen() {
        return this.state.rows.filter((row) => row.on);
    }
    async confirm() {
        if (this.state.busy || !this.chosen.length) {
            return;
        }
        this.state.busy = true;
        try {
            await this.props.onDispatch(this.chosen, {
                vehicle: this.state.vehicle, driver: this.state.driver, route: this.state.route });
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
    }
}

// ---------------------------------------------------------------------------
// M134-02 · Packing de piezas
// ---------------------------------------------------------------------------
export class ReplacementsBox extends PackScreen {
    static template = T + "ReplacementsBox";
    dispatch() {
        const rows = this.props.data.replacements;
        this.dialog.add(PackDispatchDialog, {
            title: _t("Despachar reposición"),
            rows: rows.map((p) => ({ id: p.id, name: p.text, detail: p.unit })),
            effect: () => _t("La pieza queda «En camino» hasta que el almacén la reciba."),
            onDispatch: async (chosen, transport) => {
                await this.props.run("action_dispatch_replacements", [chosen.map((r) => r.id), transport]);
            },
        });
    }
}

export class PackPieces extends PackScreen {
    static template = T + "PackPieces";
    static components = { ReplacementsBox, RwSteps };
    setup() {
        super.setup();
        const groups = this.props.data.packing.groups;
        this.state = useState({ group: (groups.find((g) => g.state !== "done") || groups[0])?.id,
            editing: false, adding: false, drafts: {} });
        this.saving = Promise.resolve();
    }
    get packing() {
        return this.props.data.packing;
    }
    get group() {
        return this.packing.groups.find((g) => g.id === this.state.group) || this.packing.groups[0];
    }
    /** Lo que va a obra se cuenta aparte; el rótulo solo si hay las dos. */
    get split() {
        return new Set(this.packing.groups.map((g) => g.destination)).size > 1;
    }
    destination(group) {
        return group.destination === "site" ? _t("a obra") : _t("a %s", this.packing.target);
    }
    get totalPieces() {
        return this.packing.groups.reduce((sum, g) => sum + g.counted, 0);
    }
    /** Entero escrito; vacío o texto devuelve el valor anterior. */
    whole(ev, previous) {
        const text = ev.target.value.trim();
        if (!/^\d+$/.test(text) || Number(text) === previous) {
            ev.target.value = previous ?? "";
            return null;
        }
        return Number(text);
    }
    async count(line, ev) {
        const value = this.whole(ev, line.counted);
        if (value === null) {
            return;
        }
        try {
            await this.props.run("action_packing_count", [line.id, value]);
        } catch (error) {
            ev.target.value = line.counted ?? "";
            throw error;
        }
    }
    all() {
        return this.props.run("action_packing_all", [this.group.id]);
    }
    waiting(pending, ev) {
        return this.props.run("action_packing_waiting", [pending.id, Number(ev.target.value)]);
    }
    addPack() {
        return this.props.run("action_packing_add_pack", [this.group.id]);
    }
    async setPack(pack, ev) {
        const value = this.whole(ev, pack.qty);
        this.state.editing = false;
        if (value !== null) {
            await this.props.run("action_packing_set_pack", [pack.id, value]);
        }
    }
    /** Sin despiece: lo escrito que todavía no se guarda manda sobre lo
        guardado, aunque la pantalla se vuelva a dibujar (M136-07). */
    manualText(group, name) {
        return this.state.drafts[`${group.id}|${name}`] ?? (group[`manual_${name}`] || "");
    }
    type(group, name, ev) {
        this.state.drafts[`${group.id}|${name}`] = ev.target.value;
    }
    /** Guarda al salir del campo, uno detrás de otro. */
    async manual(group, name, ev) {
        const key = `${group.id}|${name}`;
        const value = this.whole(ev, group[`manual_${name}`] || null);
        if (value === null) {
            delete this.state.drafts[key];
            return;
        }
        const job = this.saving.then(() =>
            this.props.run("action_packing_manual", [{ group_id: group.id, [name]: value }]));
        this.saving = job.catch(() => {});
        await job;
        if (this.state.drafts[key] === String(value)) {
            delete this.state.drafts[key];
        }
    }
    /** Con algo por guardar se puede pulsar: se guarda y después se cierra. */
    get closeDisabled() {
        return !Object.keys(this.state.drafts).length && (this.props.busy || !this.packing.can_close);
    }
    removeGroup(group) {
        return this.props.run("action_packing_manual", [{ group_id: group.id, remove: true }]);
    }
    async addType(ev) {
        const [type, destination] = ev.target.value.split("|");
        this.state.adding = false;
        if (type) {
            await this.props.run("action_packing_manual", [{ piece_type_id: Number(type), destination }]);
        }
    }
    get destinations() {
        const own = new Set(this.packing.solo.map((u) => u.destination));
        if (this.props.data.units.some((u) => u.assembly)) {
            own.add("assembly");
        }
        return [...own].map((key) => ({ key, name: this.destination({ destination: key }) }));
    }
    setDestination(unit, ev) {
        return this.props.run("action_packing_destination", [unit.id, ev.target.value]);
    }
    async close() {
        await this.saving;
        return this.props.run("action_packing_close", []);
    }
    reopen() {
        return this.props.run("action_packing_reopen", []);
    }
    dispatch() {
        const rows = this.packing.groups.flatMap((group) => group.packs.filter((p) => p.state === "packed")
            .map((pack) => ({
                id: pack.id, name: _t("%(type)s · bulto %(number)s", { type: group.name, number: pack.number }),
                detail: piecesText(pack.qty), destination: group.destination, qty: pack.qty,
                badge: this.destination(group) })));
        this.dialog.add(PackDispatchDialog, {
            title: _t("Despachar piezas · %s", this.props.data.title), rows,
            effect: (chosen) => chosen.length ? _t("%(packs)s con %(pieces)s. Cada mueble sale con el viaje que lleva su último bulto.", {
                packs: packsText(chosen.length), pieces: piecesText(chosen.reduce((s, r) => s + r.qty, 0)) })
                : _t("Marca al menos un bulto para despachar."),
            onDispatch: async (chosen, transport) => {
                await this.props.run("action_dispatch_packs", [chosen.map((r) => r.id), transport]);
            },
        });
    }
}

// ---------------------------------------------------------------------------
// M134-07 · Piezas pendientes en «Llegada de piezas»
// ---------------------------------------------------------------------------
export class PendingPieces extends PackScreen {
    static template = T + "PendingPieces";
    receive(pending) {
        return this.props.run("action_receive_pending", [pending.id]);
    }
    found(pending) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Apareció la pieza"),
            body: _t("%(piece)s queda recibida para %(unit)s y se guarda en el historial.", {
                piece: pending.text, unit: pending.unit }),
            confirmLabel: _t("Apareció la pieza"), cancelLabel: _t("Volver"),
            confirm: () => this.props.run("action_found_pending", [pending.id]),
            cancel: () => {},
        });
    }
}

// ---------------------------------------------------------------------------
// M134-03 · Recepción por bulto
// ---------------------------------------------------------------------------
export class PackArrival extends PackScreen {
    static template = T + "PackArrival";
    static components = { PendingPieces, RwSteps };
    setup() {
        super.setup();
        this.state = useState({ tab: null, lines: {}, seen: [], scanning: false, open: {}, figure: "",
            preview: null });
        useBus(this.env.services.barcode.bus, "barcode_scanned", (ev) => this.onScan(ev.detail.barcode));
        onWillStart(() => this.start(this.props.data));
        onWillUpdateProps((next) => next.data !== this.props.data && this.start(next.data));
    }
    get guides() {
        return this.props.data.packing.guides;
    }
    get guide() {
        return this.guides.find((g) => g.id === this.state.tab);
    }
    get packs() {
        return (this.guide?.groups || []).flatMap((g) => g.packs);
    }
    async start(data) {
        const guides = data.packing.guides;
        if (this.state.tab === null || this.state.tab !== "pending" && !guides.some((g) => g.id === this.state.tab)) {
            this.state.tab = guides.length ? guides[0].id : "pending";
        }
        await this.select(this.state.tab, guides);
    }
    async select(tab, guides = this.guides) {
        Object.assign(this.state, { tab, seen: [], scanning: false, open: {}, preview: null });
        const guide = guides.find((g) => g.id === tab);
        this.state.lines = Object.fromEntries((guide?.groups || []).flatMap((g) => g.packs).map((pack) => [
            pack.id, { pack_id: pack.id, state: "ok", arrived: pack.qty, missing: [], note: "", photo: false, photo_name: "" }]));
        await this.refresh();
    }
    get lines() {
        return Object.values(this.state.lines).map((line) => ({
            ...line, missing: line.missing.map((m) => ({ line_id: m.line_id, unit_id: m.unit_id, qty: m.qty })) }));
    }
    async refresh() {
        if (!this.packs.length) {
            return;
        }
        const token = (this.token = {});
        const preview = await this.orm.call(REQUEST, "get_arrival_preview", [this.id, this.state.tab, this.lines]);
        if (this.token === token) {
            this.state.preview = preview;
            for (const [id, row] of Object.entries(preview.lines)) {
                Object.assign(this.state.lines[id], { arrived: row.arrived, missing: row.missing });
            }
        }
    }
    groupState(group) {
        const states = group.packs.map((p) => this.state.lines[p.id]?.state);
        return states.includes("damaged") ? "damaged" : states.includes("missing") ? "missing" : "ok";
    }
    arrived(packs) {
        return packs.reduce((sum, p) => sum + (this.state.lines[p.id]?.arrived ?? p.qty), 0);
    }
    sent(packs) {
        return packs.reduce((sum, p) => sum + p.qty, 0);
    }
    /** El estado del tipo cae en su primer bulto; los demás se abren con la fila. */
    setGroup(group, state) {
        if (state === "ok") {
            group.packs.forEach((p) => this.setLine(p, "ok"));
        } else {
            this.setLine(group.packs.find((p) => this.state.lines[p.id].state !== "ok") || group.packs[0], state);
        }
        return this.refresh();
    }
    setLine(pack, state) {
        const line = this.state.lines[pack.id];
        if (state === "ok") {
            Object.assign(line, { state, arrived: pack.qty, missing: [] });
        } else {
            Object.assign(line, { state, arrived: line.arrived < pack.qty ? line.arrived : pack.qty - 1 });
        }
    }
    setPackState(pack, state) {
        this.setLine(pack, state);
        return this.refresh();
    }
    setArrived(pack, ev) {
        const line = this.state.lines[pack.id];
        const text = ev.target.value.trim();
        if (!/^\d+$/.test(text) || Number(text) >= pack.qty) {
            ev.target.value = line.arrived;
            return;
        }
        Object.assign(line, { arrived: Number(text), missing: [] });
        return this.refresh();
    }
    setMissing(row, name, ev) {
        row[name] = Number(ev.target.value);
        if (name === "line_id") {
            row.unit_id = false;
        }
        return this.refresh();
    }
    async photo(line, ev) {
        Object.assign(line, await readPhoto(ev));
    }
    get why() {
        const states = Object.values(this.state.lines).map((l) => l.state);
        const missing = states.filter((s) => s === "missing").length;
        const damaged = states.filter((s) => s === "damaged").length;
        return [missing && _t("%s con faltante", missing), damaged && _t("%s con daño", damaged)]
            .filter(Boolean).join(", ");
    }
    async scan() {
        const code = await scanBarcode(this.env);
        if (code) {
            this.onScan(code);
        }
    }
    warn(text) {
        this.notification.add(text, { type: "danger" });
        beep();
    }
    onScan(code) {
        const found = this.props.data.codes?.[String(code)];
        if (!found) {
            return this.warn(_t("Este bulto no es de este requerimiento."));
        }
        const pack = this.packs.find((p) => p.id === found.pack);
        if (!pack) {
            const other = this.guides.find((g) => g.id === found.trip && found.state === "dispatched");
            return this.warn(other ? _t("Este bulto es de la guía %s, no de esta.", other.name)
                : found.state === "received" ? _t("Ese bulto ya se recibió.") : _t("Ese bulto no se despachó."));
        }
        if (this.state.seen.includes(pack.id)) {
            return this.warn(_t("Ese bulto ya se contó."));
        }
        if (!this.state.scanning) {
            // Desde el primer bulto leído, lo que no se lea falta.
            this.state.scanning = true;
            for (const other of this.packs) {
                Object.assign(this.state.lines[other.id], { state: "missing", arrived: 0, missing: [] });
            }
        }
        this.state.seen.push(pack.id);
        this.setLine(pack, "ok");
        return this.refresh();
    }
    async confirm() {
        await this.props.run("action_confirm_packs", [this.state.tab, this.lines]);
    }
}

// ---------------------------------------------------------------------------
// M134-07 · Aviso al empezar a armar
// ---------------------------------------------------------------------------
export class AssemblePendingDialog extends Component {
    static template = T + "AssemblePendingDialog";
    static components = { Dialog };
    static props = { unit: Object, onStart: Function, close: Function };
    setup() {
        this.state = useState({ replace: true, busy: false });
    }
    get none() {
        return this.props.unit.pendings.filter((p) => p.supply === "none");
    }
    async start() {
        this.state.busy = true;
        try {
            await this.props.onStart(this.state.replace ? this.none.map((p) => p.id) : []);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
    }
}

// ---------------------------------------------------------------------------
// M134-04 · Packing de muebles armados y conformidad
// ---------------------------------------------------------------------------
export class ObserveDialog extends Component {
    static template = T + "ObserveDialog";
    static components = { Dialog };
    static props = { unit: Object, onObserve: Function, close: Function };
    setup() {
        this.state = useState({ note: "", photo: false, photo_name: "", busy: false });
    }
    async photo(ev) {
        Object.assign(this.state, await readPhoto(ev));
    }
    async confirm() {
        this.state.busy = true;
        try {
            await this.props.onObserve(this.state.note, this.state.photo, this.state.photo_name);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
    }
}

export class PackFinished extends PackScreen {
    static template = T + "PackFinished";
    static components = { RwSteps };
    setup() {
        super.setup();
        this.state = useState({ filter: "", marked: {}, packages: {} });
    }
    get groups() {
        const groups = new Map();
        for (const unit of this.props.data.units) {
            if (!this.state.filter || unit.stage === this.state.filter) {
                groups.set(unit.group, [...(groups.get(unit.group) || []), unit]);
            }
        }
        return [...groups].sort((a, b) => a[0].localeCompare(b[0], undefined, { numeric: true }))
            .map(([name, units]) => ({ name, units }));
    }
    get conform() {
        const waiting = this.props.data.units.filter((u) => u.can_conform);
        const marked = waiting.filter((u) => this.state.marked[u.id]);
        return (marked.length ? marked : waiting).map((u) => u.id);
    }
    get ready() {
        return this.props.data.units.filter((u) => u.stage === "ready").length;
    }
    count(unit) {
        return this.state.packages[unit.id] ?? 1;
    }
    async pack(unit) {
        const count = Number(this.count(unit));
        await this.props.run("action_pack_finished", [unit.id, count]);
        await this.print("action_print_finished", [unit.id]);
    }
    async giveConformity() {
        await this.props.run("action_conform_finished", [this.conform]);
        this.state.marked = {};
    }
    observe(unit) {
        this.dialog.add(ObserveDialog, {
            unit, onObserve: (note, photo, name) =>
                this.props.run("action_observe_finished", [unit.id, note, photo, name]),
        });
    }
    openUnit(unit) {
        this.action.doAction({
            type: "ir.actions.client", tag: "al_construction_request_work", name: this.props.data.title,
            context: { active_id: this.id }, params: { request_id: this.id, node: String(unit.task_id) } });
    }
    dispatch() {
        this.dialog.add(PackDispatchDialog, {
            title: _t("Despachar a obra · %s", this.props.data.title), contentClass: "o_rw_site_dialog",
            rows: this.props.data.site_dispatch.map((row) => ({
                id: String(row.id), unit_ids: row.unit_ids, name: row.name,
                detail: _t("%(units)s · %(packs)s", {
                    units: row.units === 1 ? _t("1 mueble") : _t("%s muebles", row.units),
                    packs: packsText(row.packages) }) })),
            effect: (chosen) => !chosen.length ? _t("Marca al menos un departamento.") : chosen.length === 1
                ? _t("Se crea 1 despacho con su guía. Los muebles quedan «En camino a obra» hasta que la obra los reciba en el portal.")
                : _t("Se crean %s despachos, uno por departamento, con su guía. Los muebles quedan «En camino a obra» hasta que la obra los reciba en el portal.", chosen.length),
            onDispatch: async (chosen, transport) => {
                await this.props.run("action_dispatch_site", [chosen.flatMap((r) => r.unit_ids), transport]);
            },
        });
    }
}
