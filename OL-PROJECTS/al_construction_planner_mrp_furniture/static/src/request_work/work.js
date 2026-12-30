/** @odoo-module **/

/** Vista de trabajo del requerimiento. Paquete 1.33, M133-08: una sola tabla
 *  editable por parte, los muebles a la izquierda y un botón principal. */
import { Component, onWillStart, useRef, useState } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { BreakdownDialog } from "./breakdown";
import { CancelledRequest } from "./cancelled";
import { ComplementDialog, ComplementStrip } from "./complement";
import { DeriveCutDialog } from "./derive";
import { ConfirmCancelCut } from "./dialogs";
import {
    CopyPanel, HistoryPanel, MergePanel, PendingPanel, RequestPanel, SplitPanel,
} from "./panels";
import { REQUEST, formatQty, materialsText, parseQty } from "./common";

const KEYS = {
    viewBy: "al_construction_request_view_by", measure: "al_construction_request_measure",
    hidden: "al_construction_request_tree_hidden",
};
const NARROW = 1100;
const SPLIT_SHOWN = 8;

const memory = {
    get: (key) => browser.localStorage.getItem(`${KEYS[key]}_${user.userId}`),
    set: (key, value) => browser.localStorage.setItem(`${KEYS[key]}_${user.userId}`, value),
};

/** Buscador, cantidad y «Agregar» (M133-02). */
export class RwAddMaterial extends Component {
    static template = "al_construction_planner_mrp_furniture.RwAddMaterial";
    static props = { requestId: Number, stage: String, target: String, onAdd: Function };
    setup() {
        this.orm = useService("orm");
        this.search = useRef("search");
        this.qty = useRef("qty");
        this.list = useRef("list");
        this.keepLast = new KeepLast();
        this.state = useState({ term: "", found: null, index: 0, product: null, qty: "" });
    }
    /** Los campos guardan lo que se teclea: si los pintara el estado, un lector
     * de códigos o un tecleo rápido perdería letras. */
    setInputs(term, qty) {
        Object.assign(this.state, { term, qty });
        this.search.el.value = term;
        this.qty.el.value = qty;
    }
    get options() {
        return (this.state.found?.groups || []).flatMap((group) => group.rows);
    }
    async onSearch(ev) {
        Object.assign(this.state, { term: ev.target.value, product: null, found: null, index: 0 });
        if (this.state.term.trim().length >= 3) {
            this.searching = this.keepLast.add(this.orm.silent.call(REQUEST, "search_material",
                [this.props.requestId, this.props.stage, this.state.term]));
            this.state.found = await this.searching;
        }
    }
    async onSearchKey(ev) {
        if (!["ArrowDown", "ArrowUp", "Enter", "Escape"].includes(ev.key)) {
            return;
        }
        ev.preventDefault();
        if (ev.key === "Escape") {
            this.state.found = null;
            return;
        }
        if (ev.key === "Enter") {
            // Un lector de códigos envía Intro antes de que llegue la lista.
            if (!this.state.found && this.state.term.trim().length >= 3) {
                await this.searching;
            }
            const product = this.options[this.state.index];
            if (product) {
                this.choose(product);
            }
            return;
        }
        const step = ev.key === "ArrowDown" ? 1 : -1;
        this.state.index = Math.max(0, Math.min(this.state.index + step, this.options.length - 1));
        this.list.el?.querySelectorAll(".o_rw_option")[this.state.index]
            ?.scrollIntoView({ block: "nearest" });
    }
    onBlur(ev) {
        if (!ev.relatedTarget?.closest?.(".o_rw_sug")) {
            this.state.found = null;
        }
    }
    choose(product) {
        Object.assign(this.state, { product, found: null });
        this.setInputs(product.name, this.state.qty);
        this.qty.el.focus();
    }
    onQtyKey(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.state.qty = ev.target.value;
            this.add();
        }
    }
    async add() {
        const qty = parseQty(this.state.qty);
        const product = this.state.product;
        if (!product) {
            this.search.el.focus();
            return;
        }
        if (!(qty > 0)) {
            this.qty.el.focus();
            return;
        }
        Object.assign(this.state, { found: null, index: 0, product: null });
        this.setInputs("", "");
        await this.props.onAdd(product, qty);
        this.search.el?.focus();
    }
}

export class RequestWork extends Component {
    static template = "al_construction_planner_mrp_furniture.RequestWork";
    static components = {
        CancelledRequest, ComplementStrip, CopyPanel, Dropdown, DropdownItem, HistoryPanel, MergePanel, PendingPanel,
        RequestPanel, RwAddMaterial, SplitPanel,
    };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.file = useRef("file");
        this.keepLast = new KeepLast();
        // Los cambios se guardan uno tras otro.
        this.saving = Promise.resolve();
        const action = this.props.action;
        this.requestId = action.params?.request_id || action.context?.active_id
            || this.props.state?.request_id;
        const hidden = memory.get("hidden");
        this.state = useState({
            data: null, tab: action.params?.tab || null, node: action.params?.node || "root", filter: false, open: {}, onlyManual: false,
            viewBy: memory.get("viewBy") || "apartment",
            measure: memory.get("measure") || "qty",
            hidden: hidden === null ? browser.innerWidth < NARROW : hidden === "1",
            panel: null, undo: null, changed: {}, pieces: null, morePieces: false, events: {},
            splitOpen: {}, splitAll: {},
        });
        this.complement = action.params?.complement || false;
        onWillStart(() => this.load());
    }
    async load() {
        if (!this.requestId) {
            await this.action.doAction(
                "al_construction_planner_mrp_furniture.action_construction_request_home",
                { clearBreadcrumbs: true });
            return;
        }
        this.props.updateActionState?.({ request_id: this.requestId });
        this.state.data = await this.orm.call(REQUEST, "get_work_data", [this.requestId]);
        if (this.state.data.cancelled) {
            return;
        }
        const { cut, assembly } = this.stages;
        // Cada encargado abre en su parte.
        this.state.tab ||= !cut.operates && assembly?.operates ? "assembly" : "cut";
        if (!this.loaded) {
            this.loaded = true;
            const first = this.groups[0];
            if (first) {
                this.state.open[first.key] = true;
            }
        }
        if (this.state.node !== "root" && !this.node) {
            this.state.node = "root";
        }
        if (this.state.tab === "progress" && !this.state.data.progress) {
            this.state.tab = "cut";
        }
        await this.loadPieces();
        if (this.complement) {
            this.complement = false;
            this.openComplement();
        }
    }
    update(result) {
        this.state.data.work = result.work;
        return result;
    }

    // ------------------------------------------------------------------
    // Cabecera
    // ------------------------------------------------------------------
    get work() {
        return this.state.data.work;
    }
    get header() {
        return this.work.header;
    }
    get priority() {
        return Number(this.header.priority || 0);
    }
    back() {
        const crumbs = this.env.config.breadcrumbs || [];
        if (crumbs.length > 1) {
            return this.action.restore(crumbs[crumbs.length - 2].jsId);
        }
        return this.action.doAction(
            "al_construction_planner_mrp_furniture.action_construction_request_home",
            { clearBreadcrumbs: true });
    }
    async setPriority(value) {
        if (!this.header.can_priority) {
            return;
        }
        // Otro clic en la misma estrella la quita, como en el resto de Odoo.
        const priority = value === this.priority ? "0" : String(value);
        this.header.priority = await this.orm.call(
            REQUEST, "action_set_priority", [this.requestId, priority]);
    }

    // ------------------------------------------------------------------
    // Muebles
    // ------------------------------------------------------------------
    get hasTypes() {
        return this.state.data.groups.type.length > 0;
    }
    get groups() {
        const view = this.hasTypes && this.state.viewBy === "type" ? "type" : "apartment";
        const groups = this.state.data.groups[view];
        if (!this.state.onlyManual) {
            return groups;
        }
        return groups.map((group) => ({ ...group, items: group.items.filter((i) => i.manual) }))
            .filter((group) => group.items.length);
    }
    get allOpen() {
        return this.groups.every((group) => this.state.open[group.key]);
    }
    get total() {
        return this.state.data.groups.apartment.reduce((sum, g) => sum + g.spaces.length, 0);
    }
    toggleAll() {
        const open = !this.allOpen;
        for (const group of this.groups) {
            this.state.open[group.key] = open;
        }
    }
    setViewBy(mode) {
        this.state.viewBy = mode;
        memory.set("viewBy", mode);
        this.state.open = {};
        this.selectNode("root");
    }
    setHidden(hidden) {
        this.state.hidden = hidden;
        memory.set("hidden", hidden ? "1" : "0");
    }
    toggleManual() {
        this.state.onlyManual = !this.state.onlyManual;
        for (const group of this.groups) {
            this.state.open[group.key] = this.state.onlyManual;
        }
        this.selectNode("root");
    }
    get isRoot() {
        return this.state.node === "root";
    }
    get node() {
        for (const group of this.groups) {
            if (group.key === this.state.node) {
                return group;
            }
            const item = group.items.find((i) => i.key === this.state.node);
            if (item) {
                return item;
            }
        }
        return null;
    }
    selectNode(key) {
        this.state.node = key;
        this.state.morePieces = false;
        if (key === "root" && this.state.tab === "pieces") {
            this.state.tab = "cut";
        }
        return this.loadPieces();
    }
    nodeState(item) {
        return this.state.data.progress?.states?.[item.task_id];
    }

    // ------------------------------------------------------------------
    // Pestañas
    // ------------------------------------------------------------------
    get stages() {
        return this.state.data.work.stages;
    }
    /** La parte de la pestaña: «Avance» y «Piezas» son del corte. */
    get stageKey() {
        return this.state.tab === "assembly" ? "assembly" : "cut";
    }
    get stage() {
        return this.stages[this.stageKey];
    }
    get isTable() {
        return ["cut", "assembly"].includes(this.state.tab);
    }
    get tabs() {
        const count = (stage) => stage.families.reduce((sum, f) => sum + f.rows.length, 0);
        const tabs = [{ key: "cut", label: _t("Para corte"), count: count(this.stages.cut) }];
        if (this.stages.assembly) {
            tabs.push({ key: "assembly", label: _t("Para armado"),
                count: count(this.stages.assembly) });
        }
        if (this.state.data.progress) {
            tabs.push({ key: "progress", label: _t("Avance") });
        }
        if (this.state.data.breakdown.loaded && !this.isRoot) {
            tabs.push({ key: "pieces", label: _t("Piezas") });
        }
        return tabs;
    }
    setTab(tab) {
        Object.assign(this.state, { tab, filter: false });
        return this.loadPieces();
    }
    async loadPieces() {
        this.state.pieces = this.state.tab === "pieces" && this.node
            ? await this.keepLast.add(this.orm.call(
                REQUEST, "get_pieces", [this.requestId, this.node.spaces])) : null;
    }
    get pieceRows() {
        return this.state.morePieces ? this.state.pieces.rows : this.state.pieces.rows.slice(0, 8);
    }

    // ------------------------------------------------------------------
    // Tabla
    // ------------------------------------------------------------------
    get rows() {
        return this.stage.families.flatMap((family) => family.rows);
    }
    get filters() {
        const count = (key) => this.rows.filter((row) => this.matches(row, key)).length;
        const filters = [{ key: "over", label: _t("Exceden %s", count("over")) }];
        if (this.stage.can_transfer || count("transfer")) {
            filters.push({ key: "transfer", label: _t("Traer %s", count("transfer")) });
        }
        if (this.stage.can_buy || count("buy")) {
            filters.push({ key: "buy", label: _t("Comprar %s", count("buy")) });
        }
        return filters;
    }
    matches(row, filter) {
        return filter === "over" ? row.over : Boolean(row.cover && row.cover[filter]);
    }
    toggleFilter(key) {
        this.state.filter = this.state.filter === key ? false : key;
    }
    get editable() {
        return this.stage.editable && !this.soles;
    }
    get soles() {
        return this.work.see_amounts && this.state.measure === "amount";
    }
    /** Las familias de la pestaña; con un nivel elegido, su parte. */
    get families() {
        const families = [];
        for (const family of this.stage.families) {
            let rows = this.state.filter
                ? family.rows.filter((row) => this.matches(row, this.state.filter)) : family.rows;
            if (!this.isRoot) {
                rows = rows.map((row) => ({ ...row, ...this.share(row) }))
                    .filter((row) => row.plan || row.qty);
            }
            if (rows.length) {
                families.push({ ...family, rows, total: this.familyTotal(family, rows) });
            }
        }
        return families;
    }
    share(row) {
        let plan = 0;
        let qty = 0;
        for (const space of this.node.spaces) {
            const own = this.stage.shares[space]?.[row.product_id];
            if (own) {
                plan += own[0];
                qty += own[1];
            }
        }
        return { plan, qty, diff: qty - plan };
    }
    familyTotal(family, rows) {
        const sum = (value) => rows.reduce((total, row) => total + value(row), 0);
        if (this.soles) {
            return this.money(sum((row) => row.qty * row.price));
        }
        const text = [materialsText(rows.length)];
        if (family.kind === "board") {
            const boards = sum((row) => row.qty);
            text.push(Math.abs(boards - 1) < 1e-6 ? _t("1 plancha")
                : _t("%s planchas", this.number(boards)));
        } else if (family.kind === "edge") {
            text.push(`${this.number(sum((row) => row.qty))} m`);
        }
        return text.join(" · ");
    }
    /** Entero sin decimales; si no, con dos. */
    number(value) {
        return formatQty(value, Math.abs(value - Math.round(value)) < 0.005 ? 0 : 2);
    }
    money(value) {
        return `${this.work.currency} ${formatQty(value, 2)}`;
    }
    planText(row) {
        if (row.out) {
            return _t("Fuera del plan");
        }
        if (!row.plan && !this.hasPlan) {
            return "–";
        }
        return this.soles ? this.money(row.plan * row.price) : this.number(row.plan);
    }
    get hasPlan() {
        return this.rows.some((row) => row.plan);
    }
    qtyText(row) {
        return this.soles ? this.money(row.qty * row.price) : this.number(row.qty);
    }
    diffText(row) {
        if (Math.abs(row.diff) < 0.005 || (!row.out && !row.plan && !this.hasPlan)) {
            return "–";
        }
        const value = this.soles ? this.money(Math.abs(row.diff) * row.price)
            : this.number(Math.abs(row.diff));
        return `${row.diff > 0 ? "+" : "−"}${value}`;
    }
    diffClass(row) {
        return this.diffText(row) === "–" ? "" : row.diff > 0 ? "o_rw_more_qty" : "o_rw_less_qty";
    }
    canRestore(row) {
        return row.plan > 0 && Math.abs(row.diff) >= 0.005;
    }
    covers(row) {
        const cover = row.cover;
        if (!cover) {
            return [];
        }
        const tags = [];
        if (cover.transfer) {
            tags.push({ key: "transfer", text: _t("Traer %(qty)s de %(plant)s",
                { qty: this.number(cover.transfer), plant: this.stage.other }) });
        }
        if (cover.buy) {
            tags.push({ key: "buy", text: _t("Comprar %s", this.number(cover.buy)) });
        }
        if (cover.missing) {
            tags.push({ key: "missing", text: _t("Falta sin pedir") });
        }
        return tags;
    }
    canCover(row) {
        return this.editable && (this.stage.can_transfer || this.stage.can_buy);
    }
    splitOf(row) {
        return this.isRoot && this.stageKey === "assembly" ? this.stage.split[row.product_id] : null;
    }
    splitRows(row) {
        const rows = this.splitOf(row).rows;
        return this.state.splitAll[row.product_id] ? rows : rows.slice(0, SPLIT_SHOWN);
    }
    openOrder(id) {
        this.action.doAction({ type: "ir.actions.act_window", res_model: "mrp.production",
            res_id: id, views: [[false, "form"]] });
    }

    // ------------------------------------------------------------------
    // Cambios
    // ------------------------------------------------------------------
    save(method, args) {
        const run = () => this.orm.silent.call(REQUEST, method, [this.requestId, ...args])
            .then((result) => this.update(result));
        const result = this.saving.then(run);
        this.saving = result.catch(() => {});
        return result;
    }
    async setQty(row, ev) {
        const input = ev.target;
        const value = parseQty(input.value);
        const stage = this.stageKey;
        if (Number.isNaN(value) || value < 0 || Math.abs(value - row.qty) < 1e-9) {
            input.value = this.number(row.qty);
            return;
        }
        this.state.undo = null;
        delete this.state.changed[row.product_id];
        try {
            const result = await this.save("action_row_set", [stage, row.product_id, value, row.qty]);
            if (result.changed_at) {
                this.state.changed[row.product_id] =
                    _t("Lo cambió otra persona a las %s", result.changed_at);
            }
        } finally {
            const current = this.stages[stage].families.flatMap((f) => f.rows)
                .find((r) => r.product_id === row.product_id);
            input.value = this.number(current ? current.qty : row.qty);
        }
    }
    onQtyKey(ev) {
        if (ev.key !== "Enter") {
            return;
        }
        ev.preventDefault();
        const inputs = [...ev.target.closest(".o_rw_table").querySelectorAll(".o_rw_qty_input")];
        const next = inputs[inputs.indexOf(ev.target) + 1];
        ev.target.blur();
        next?.focus();
    }
    async addMaterial(product, qty) {
        this.state.undo = null;
        await this.save("action_row_add",
            [this.stageKey, product.product_id, qty, this.isRoot ? false : this.node.task_id]);
    }
    async toPlan(row) {
        this.state.undo = null;
        await this.save("action_row_plan", [this.stageKey, row.product_id]);
    }
    async remove(row) {
        const stage = this.stageKey;
        const result = await this.save("action_row_remove", [stage, row.product_id]);
        this.state.undo = { stage, data: result.undo, text: _t("Quitaste %s.", row.name) };
    }
    async undo() {
        const { stage, data } = this.state.undo;
        this.state.undo = null;
        await this.save("action_stage_restore", [stage, data]);
    }
    async setCover(row, mode) {
        this.state.undo = null;
        await this.save("action_row_cover", [this.stageKey, row.product_id, mode]);
    }

    // ------------------------------------------------------------------
    // Botón principal
    // ------------------------------------------------------------------
    get main() {
        return this.stage.main;
    }
    async runMain() {
        // El clic llega mientras se guarda la última cantidad.
        await this.saving;
        const main = this.main;
        if (!main || main.disabled) {
            return;
        }
        switch (main.action) {
            case "approve":
            case "send":
            case "request":
            case "assembly":
                this.openPanel("request");
                break;
            case "approval":
                if (main.approval_id) {
                    this.action.doAction({ type: "ir.actions.act_window",
                        res_model: "approval.request", res_id: main.approval_id,
                        views: [[false, "form"]] });
                } else {
                    this.openPanel("pending");
                }
                break;
            case "approve_excess":
                await this.orm.call(REQUEST, "action_analysis_approve_deviation", [this.requestId]);
                await this.load();
                break;
            case "cut_excess":
                await this.orm.call(REQUEST, "action_approve_cut_excess", [this.requestId]);
                await this.load();
                break;
            case "delivery":
                this.action.doAction({ type: "ir.actions.client",
                    tag: "al_construction_request_prepare", context: { active_id: main.delivery_id },
                    params: { picking_id: main.delivery_id } });
                break;
            case "screen":
                this.action.doAction({ type: "ir.actions.client", tag: main.tag,
                    context: { active_id: this.requestId },
                    params: { request_id: this.requestId } });
        }
    }
    openPanel(name) {
        this.state.panel = name;
    }
    get panelProps() {
        return {
            requestId: this.requestId, stage: this.stageKey,
            close: () => (this.state.panel = null), onDone: () => this.load(),
        };
    }
    get splitProps() {
        return { ...this.panelProps, onDone: async (result) => {
            this.notification.add(_t("Se creó %s.", result.number), { type: "success", buttons: [{
                name: _t("Abrir"), onClick: () => this.openRequest(result) }] });
            this.state.node = "root";
            await this.load();
        } };
    }
    get mergeProps() {
        return { ...this.panelProps, onDone: async (result) => {
            this.notification.add(_t("%s se fusionó aquí.", result.number), { type: "success" });
            this.state.node = "root";
            await this.load();
        } };
    }
    openRequest(request) {
        return this.action.doAction({
            type: "ir.actions.client", tag: "al_construction_request_work", name: request.number,
            context: { active_id: request.id }, params: { request_id: request.id },
        });
    }
    get copyProps() {
        const stage = this.stageKey;
        return { ...this.panelProps, onDone: (result) => {
            this.update(result);
            this.state.undo = { stage, data: result.undo,
                text: _t("Copiaste el material de %s.", result.number) };
        } };
    }
    get pendingProps() {
        const menu = this.work.menu;
        return { ...this.panelProps, text: this.main?.why || "",
            withdraw: menu.withdraw_assembly ? "action_assembly_withdraw"
                : menu.withdraw && "action_analysis_reopen" };
    }

    // ------------------------------------------------------------------
    // Más
    // ------------------------------------------------------------------
    get menu() {
        const menu = this.work.menu;
        const editable = this.isTable && this.stage.editable;
        return [
            menu.breakdown && { key: "breakdown", run: () => this.openBreakdown(),
                label: this.state.data.progress ? _t("Cargar despiece nuevo") : _t("Cargar despiece") },
            menu.attach && { key: "attach", label: _t("Adjuntar orden impresa"),
                run: () => this.file.el.click() },
            editable && { key: "copy", label: _t("Copiar material de otro"),
                run: () => this.openPanel("copy") },
            menu.split && { key: "split", label: _t("Partir requerimiento"),
                run: () => this.openPanel("split") },
            menu.merge && { key: "merge", label: _t("Fusionar con otro"),
                run: () => this.openPanel("merge") },
            this.work.see_amounts && { key: "measure", run: () => this.toggleMeasure(),
                label: this.soles ? _t("Ver en cantidad") : _t("Ver en soles") },
            { key: "history", label: _t("Historial"), run: () => this.openPanel("history") },
            { key: "native", label: _t("Ver en Odoo"), run: () => this.openNative() },
            menu.withdraw_assembly && { key: "withdraw_assembly", run: () => this.call("action_assembly_withdraw"),
                label: _t("Retirar la solicitud del armado") },
            menu.withdraw && { key: "withdraw", label: _t("Retirar la solicitud"),
                run: () => this.call("action_analysis_reopen") },
            menu.reopen && { key: "reopen", label: _t("Volver a analizar"),
                run: () => this.call("action_analysis_reopen") },
            menu.complement && { key: "complement", label: _t("Pedido complementario"),
                run: () => this.openComplement() },
            menu.derive && { key: "derive", label: _t("Derivar el corte a otra planta"),
                run: () => this.dialog.add(DeriveCutDialog, {
                    requestId: this.requestId, onDone: () => this.load() }) },
            menu.cancel && { key: "cancel_cut", label: _t("Anular pedido para corte"),
                run: () => this.cancelCut() },
        ].filter(Boolean);
    }
    async call(method) {
        await this.orm.call(REQUEST, method, [this.requestId]);
        await this.load();
    }
    toggleMeasure() {
        this.state.measure = this.soles ? "qty" : "amount";
        memory.set("measure", this.state.measure);
    }
    onAttach(ev) {
        const file = ev.target.files[0];
        ev.target.value = "";
        if (!file) {
            return;
        }
        const reader = new FileReader();
        reader.onload = async () => {
            await this.orm.call(REQUEST, "action_attach_printed",
                [this.requestId, file.name, reader.result.split(",")[1]]);
            this.notification.add(_t("%s quedó en el requerimiento.", file.name), { type: "success" });
        };
        reader.readAsDataURL(file);
    }
    openBreakdown() {
        this.dialog.add(BreakdownDialog, {
            requestId: this.requestId, title: this.state.data.header.title,
            onDone: async (result) => {
                await this.load();
                if (result.less.length) {
                    this.notification.add(result.less.map((r) => `${r.name}: ${formatQty(r.qty, 2)} ${r.unit}`
                        + (r.returned ? _t(" (devolver al almacén)") : "")).join(", "),
                    { title: _t("El despiece nuevo pide menos material"), type: "info", sticky: true });
                }
                if (result.extra.length) {
                    this.openComplement({ reason: "breakdown", materials: result.extra });
                }
            },
        });
    }
    openComplement(props = {}) {
        const bad = Object.values(this.state.data.progress?.states || {})
            .some((state) => state.tone === "error");
        this.dialog.add(ComplementDialog, {
            requestId: this.requestId, onDone: () => this.load(),
            ...(bad && !props.reason ? { reason: "damaged" } : {}), ...props,
        });
    }
    cancelCut() {
        this.dialog.add(ConfirmCancelCut, { requestId: this.requestId, onDone: () => this.load() });
    }
    async openNative() {
        this.action.doAction(await this.orm.call(REQUEST, "get_native_action", [this.requestId]));
    }
}
registry.category("actions").add("al_construction_request_work", RequestWork);
