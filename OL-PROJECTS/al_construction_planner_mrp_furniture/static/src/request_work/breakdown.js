/** @odoo-module **/

/** M126-12 · Cargar despiece (pantallas 15 a 17) y M126-14 (pantalla 19). */
import { Component, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { getDataURLFromFile } from "@web/core/utils/urls";
import { downloadFile } from "@web/core/network/download";
import { _t } from "@web/core/l10n/translation";
import { REQUEST, RwStepper, formatQty, wholeSheets } from "./common";

const ORDER = { none: 0, review: 1, suggested: 2, confirmed: 3 };

export class BreakdownDialog extends Component {
    static template = "al_construction_planner_mrp_furniture.BreakdownDialog";
    static components = { Dialog };
    static props = { requestId: Number, title: String, onDone: Function, close: Function };

    setup() {
        this.orm = useService("orm");
        this.steps = [_t("Archivo"), _t("Emparejar materiales"), _t("Revisar y aplicar")];
        this.labels = { none: _t("Sin coincidencia"), review: _t("Revisar"),
            suggested: _t("Sugerido"), confirmed: _t("Confirmado") };
        this.state = useState({
            step: 0, file: null, rows: [], picks: {}, filter: "all", opened: false, term: "",
            found: [], review: null, busy: false, all: false, shown: {},
            typing: false, types: null, creating: false,
        });
        this.format = formatQty;
    }
    call(method, args = []) {
        return this.orm.call(REQUEST, method, [this.props.requestId, ...args]);
    }
    async guard(callback) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            return await callback();
        } finally {
            this.state.busy = false;
        }
    }
    // Paso 1
    onDrop(ev) {
        this.read(ev.dataTransfer.files[0]);
    }
    read(file) {
        if (!file) {
            return;
        }
        return this.guard(async () => {
            const content = (await getDataURLFromFile(file)).split(",")[1];
            this.state.file = await this.call("breakdown_read", [file.name, content]);
        });
    }
    async template() {
        const content = await this.call("breakdown_template");
        const bytes = Uint8Array.from(atob(content), (c) => c.charCodeAt(0));
        downloadFile(new Blob([bytes]), "Formato_carga_despiece_v1.0.xlsx");
    }
    async assign(key, ev) {
        this.state.file = await this.call("breakdown_assign",
            [this.state.file.load_id, key, Number(ev.target.value) || false]);
    }
    // Paquete 1.34, M134-01: solo si hay textos sin tipo.
    get pendingTypes() {
        return this.state.types.rows.filter((row) => !row.type_id).length;
    }
    chooseType(row, ev) {
        if (ev.target.value === "new") {
            this.state.creating = row.key;
        } else {
            row.type_id = Number(ev.target.value) || false;
        }
    }
    createType(row, name) {
        if (!name.trim() || this.state.creating !== row.key) {
            return;
        }
        this.state.creating = false;
        return this.guard(async () => {
            const type = await this.call("breakdown_create_type", [this.state.file.load_id, name]);
            if (!this.state.types.options.some((o) => o.id === type.id)) {
                this.state.types.options.push(type);
            }
            row.type_id = type.id;
        });
    }
    async saveTypes() {
        const done = await this.guard(async () => {
            const choices = Object.fromEntries(this.state.types.rows.map((r) => [r.key, r.type_id]));
            this.state.file.types = await this.call("breakdown_types", [this.state.file.load_id, choices]);
            this.state.typing = false;
            return true;
        });
        return done && this.toMatch();
    }
    // Paso 2
    toMatch() {
        const { types } = this.state.file;
        if (types?.pending) {
            this.state.types = { rows: types.rows.map((r) => ({ ...r })), options: [...types.options] };
            this.state.typing = true;
            return;
        }
        return this.guard(async () => {
            const { rows } = await this.call("breakdown_match", [this.state.file.load_id]);
            this.state.rows = rows;
            for (const row of rows) {
                if (row.state === "confirmed") {
                    this.state.picks[row.code] = row.product.id;
                }
            }
            this.state.step = 1;
        });
    }
    get visible() {
        return this.state.rows.filter((r) => this.state.filter === "all"
            || (this.state.filter === "pending" ? ["none", "review"].includes(r.state) : r.state === "suggested"));
    }
    count(...states) {
        return this.state.rows.filter((r) => states.includes(r.state)).length;
    }
    get pendingText() {
        const resolve = this.count("none", "review");
        const accept = this.count("suggested");
        return resolve + accept ? _t("Faltan %(resolve)s por resolver y %(accept)s por aceptar", { resolve, accept }) : "";
    }
    pick(row, product) {
        Object.assign(row, { product, state: "confirmed", why: _t("elegido"), score: 100 });
        this.state.picks[row.code] = product.id;
        this.state.opened = false;
    }
    acceptAll() {
        for (const row of this.state.rows.filter((r) => r.state === "suggested")) {
            this.pick(row, row.product);
        }
        this.sort();
    }
    sort() {
        this.state.rows.sort((a, b) => ORDER[a.state] - ORDER[b.state]);
    }
    toggle(row) {
        Object.assign(this.state, { opened: this.state.opened === row.code ? false : row.code, term: "", found: [] });
    }
    onKey(row, ev) {
        const rows = [...ev.target.closest(".o_rw_match").querySelectorAll(".o_rw_pickbtn")];
        const index = rows.indexOf(ev.target);
        if (ev.key === "ArrowDown") {
            rows[index + 1]?.focus();
        } else if (ev.key === "ArrowUp") {
            rows[index - 1]?.focus();
        } else if (ev.key === "Enter" && row.state === "suggested") {
            this.pick(row, row.product);
        } else {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
    }
    async search(row, ev) {
        this.state.term = ev.target.value;
        this.state.found = this.state.term.length < 3 ? [] : await this.call(
            "breakdown_search", [this.state.file.load_id, row.kind, this.state.term]);
    }
    // Paso 3
    toReview() {
        return this.guard(async () => {
            await this.call("breakdown_confirm", [this.state.file.load_id, this.state.picks]);
            this.state.review = await this.call("breakdown_review", [this.state.file.load_id]);
            this.state.step = 2;
        });
    }
    get reviewRows() {
        const rows = this.state.review.rows;
        return this.state.all ? rows : rows.filter((r) => r.kind === "board");
    }
    over(row) {
        return row.plan ? (row.qty - row.plan) / row.plan * 100 > (this.state.review.tolerance || 0) + 1e-6
            : row.qty > 0;
    }
    width(row) {
        return Math.min(row.plan ? row.qty / row.plan : 1.25, 1.25) / 1.25 * 100;
    }
    note(row) {
        if (!row.qty) {
            return _t("no viene en el despiece");
        }
        return row.plan ? _t("plan %s", formatQty(row.plan, row.decimals)) : _t("fuera del plan");
    }
    get overCount() {
        return this.state.review.rows.filter((r) => this.over(r)).length;
    }
    apply() {
        return this.guard(async () => {
            const result = await this.call("breakdown_apply", [this.state.file.load_id]);
            this.props.close();
            this.props.onDone(result);
        });
    }
}

export class ComplementDialog extends Component {
    static template = "al_construction_planner_mrp_furniture.ComplementDialog";
    static components = { Dialog, RwStepper };
    static props = {
        requestId: Number, onDone: Function, close: Function,
        reason: { type: String, optional: true }, unitIds: { type: Array, optional: true },
        materials: { type: Array, optional: true },
        // Paquete 1.34: la reposición de piezas pendientes.
        pendingIds: { type: Array, optional: true }, note: { type: String, optional: true },
    };
    setup() {
        this.orm = useService("orm");
        this.state = useState({
            data: null, reason: this.props.reason || "", units: [...(this.props.unitIds || [])],
            materials: (this.props.materials || []).map((m) => ({ ...m })), note: this.props.note || "", date: "",
            adding: false, term: "", found: [], busy: false,
        });
        onWillStart(async () => {
            this.state.data = await this.orm.call(REQUEST, "get_complement_data",
                [this.props.requestId, this.props.pendingIds || false]);
            this.state.date = this.state.data.date;
            if (this.state.reason === "damaged" && !this.props.unitIds) {
                this.state.units = this.state.data.units.filter((u) => u.bad).map((u) => u.id);
            }
        });
    }
    get chosen() {
        return this.state.data.units.filter((u) => this.state.units.includes(u.id));
    }
    get rest() {
        return this.state.data.units.filter((u) => !this.state.units.includes(u.id));
    }
    addUnit(ev) {
        const id = Number(ev.target.value);
        if (id) {
            this.state.units.push(id);
        }
        ev.target.value = "";
    }
    removeUnit(id) {
        this.state.units = this.state.units.filter((u) => u !== id);
    }
    async search(ev) {
        this.state.term = ev.target.value;
        const found = this.state.term.trim().length < 3 ? { groups: [] } : await this.orm.silent.call(
            REQUEST, "search_material", [this.props.requestId, "cut", this.state.term]);
        this.state.found = found.groups.flatMap((group) => group.rows);
    }
    addMaterial(product) {
        if (!this.state.materials.some((m) => m.product_id === product.product_id)) {
            this.state.materials.push({ ...product, qty: 1 });
        }
        Object.assign(this.state, { adding: false, term: "", found: [] });
    }
    sheets(row) {
        if (row.kind !== "board") {
            return "";
        }
        const n = wholeSheets(row.qty);
        return n === 1 ? _t("sale 1 plancha") : _t("salen %s planchas", n);
    }
    get disabled() {
        return this.state.busy || !this.state.reason || !this.state.units.length || !this.state.date
            || !this.state.materials.some((m) => m.qty > 0)
            || (this.state.reason === "other" && !this.state.note.trim());
    }
    async confirm() {
        if (this.disabled) {
            return;
        }
        this.state.busy = true;
        try {
            await this.orm.call(REQUEST, "action_request_complement", [
                this.props.requestId, this.state.reason, this.state.units,
                this.state.materials.map((m) => ({ product_id: m.product_id, qty: m.qty })),
                this.state.date, this.state.note, this.props.pendingIds || false]);
        } catch (error) {
            this.state.busy = false;
            throw error;
        }
        this.props.close();
        this.props.onDone();
    }
}
