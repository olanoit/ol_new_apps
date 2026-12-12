/** @odoo-module **/

/** M126-01 y M126-02 · Vista de trabajo del requerimiento (pantallas 2 y 3). */
import { Component, onWillStart, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { user } from "@web/core/user";
import { BreakdownDialog, ComplementDialog } from "./breakdown";
import { AnalysisDialog, AssemblyDialog, ConfirmCancelCut, CutDialog } from "./dialogs";
import {
    REQUEST, RwStepper, RwSteps, formatQty, materialsText, nodeIcon, parseQty, productsText, sheetsDiff,
    wholeSheets,
} from "./common";

const SHOWN = 8;
const VIEW_BY_KEY = "al_construction_request_view_by";
const MEASURE_KEY = "al_construction_request_measure";
const STATES = {
    todo: _t("por pedir"), ordered: _t("pedido"), delivered: _t("entregado"), partial: _t("parcial"),
};

export class RequestWork extends Component {
    static template = "al_construction_planner_mrp_furniture.RequestWork";
    static components = { RwStepper, RwSteps };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.search = useRef("search");
        this.qty = useRef("qty");
        this.keepLast = new KeepLast();
        const action = this.props.action;
        this.requestId = action.params?.request_id || action.context?.active_id
            || this.props.state?.request_id;
        this.nodeIcon = nodeIcon;
        this.tabs = {};
        this.state = useState({
            data: null, stage: "cut", node: "root", menu: false, adding: false, more: {},
            changed: {}, term: "", found: [], index: 0, product: null, qty: "",
            tab: "material", pieces: null, morePieces: false, progress: false, events: {},
            // M127-07: «Ver por» se recuerda mientras dura la sesión.
            viewBy: browser.sessionStorage.getItem(VIEW_BY_KEY) || "apartment",
            // M127-02: «Soles · Cantidad» se recuerda por usuario.
            versus: null, totals: null, manual: false, loadMenu: false, attach: null,
            attachName: "", busy: false,
            // Paquete 1.29, M129-04: «Ver los N muebles» sin lista por etapa.
            onlyManual: false,
            // Paquete 1.31, M131-03: reparto de cada accesorio entre los muebles.
            split: null, splitOpen: {},
            measure: browser.localStorage.getItem(`${MEASURE_KEY}_${user.userId}`) || "amount",
        });
        this.complement = action.params?.complement || false;
        // Paquete 1.27, M127-06: desde el tablero, solo lectura y en el versus.
        this.readonly = Boolean(action.params?.readonly || action.context?.construction_board_readonly);
        onWillStart(() => this.load());
    }
    async load() {
        if (!this.requestId) {
            await this.action.doAction("al_construction_planner_mrp_furniture.action_construction_request_home",
                { clearBreadcrumbs: true });
            return;
        }
        this.props.updateActionState?.({ request_id: this.requestId });
        this.state.data = await this.orm.call(REQUEST, "get_work_data", [this.requestId]);
        if (this.readonly) {
            const data = this.state.data;
            Object.assign(data, { can_edit: false, can_cancel: false, can_complement: false,
                                  excess_approval: false, progress: false });
            if (data.analysis) {
                Object.assign(data.analysis, { can_approve: false, can_reopen: false,
                                               can_approve_deviation: false, can_manual: false });
            }
            this.state.tab = "versus";
            this.versusOpened = true;
            this.loaded = true;
        }
        if (this.state.data.progress && this.state.progress === false && !this.loaded) {
            // Después del pedido para corte se abre en el avance (M126-11).
            this.state.progress = true;
        }
        this.loaded = true;
        if (this.analysis.active && !this.versusOpened) {
            // En análisis se abre en el versus (pantalla 20).
            this.versusOpened = true;
            this.state.tab = "versus";
        }
        await this.loadVersus();
        await this.loadSplit();
        if (this.complement) {
            this.complement = false;
            this.openComplement();
        }
    }

    // ------------------------------------------------------------------
    // Lo elegido
    // ------------------------------------------------------------------
    get stages() {
        return [["cut", _t("Para corte"), _t("Tableros y cantos")],
            ["assembly", _t("Para armado"), _t("Accesorios y herrajes")]]
            .filter(([key]) => this.state.data.stages[key])
            .map(([key, label, what]) => ({
                key, label, head: this.state.data.stages[key].head,
                text: [what, this.state.data.stages[key].warehouse,
                    // Paquete 1.31, M131-04: de dónde sale el material.
                    key === "cut" ? this.breakdown.origin : "",
                    key === "cut" && this.analysis.active ? _t("en análisis")
                        : STATES[this.state.data.stages[key].state]].filter(Boolean).join(" · "),
            }));
    }
    get stage() {
        return this.state.data.stages[this.state.stage];
    }
    /** Paquete 1.27, M127-07: «Ver por» solo con tipos de ambiente. */
    get hasTypes() {
        return (this.state.data.tree_type || []).some((n) => n.virtual);
    }
    get viewBy() {
        return this.hasTypes ? this.state.viewBy : "apartment";
    }
    get tree() {
        const nodes = this.viewBy === "type" ? this.state.data.tree_type : this.state.data.tree;
        if (!this.state.onlyManual) {
            return nodes;
        }
        // Los muebles «A mano» y los niveles de los que cuelgan.
        const byKey = Object.fromEntries(nodes.map((n) => [n.key, n]));
        const keep = new Set(["root"]);
        for (const node of nodes.filter((n) => n.manual)) {
            let current = node;
            while (current && !keep.has(current.key)) {
                keep.add(current.key);
                current = byKey[current.parent];
            }
        }
        return nodes.filter((n) => keep.has(n.key));
    }
    toggleManual() {
        this.state.onlyManual = !this.state.onlyManual;
        this.selectNode("root");
    }
    setViewBy(mode) {
        this.state.viewBy = mode;
        browser.sessionStorage.setItem(VIEW_BY_KEY, mode);
        this.selectNode("root");
    }
    get node() {
        return this.tree.find((n) => n.key === this.state.node) || this.tree[0];
    }
    get isRoot() {
        return this.state.node === "root";
    }
    get editable() {
        // Un tipo de ambiente agrupa ambientes, no es un nivel donde cargar.
        return this.state.data.can_edit && !this.stage.requested && !this.stage.locked
            && !this.stage.foreign
            && !(this.loadMode && this.node.virtual);
    }
    /** Sin material del plan en la etapa se carga por nivel (M126-02). */
    get loadMode() {
        return !this.stage.has_plan;
    }
    get panelTitle() {
        const node = this.node;
        if (this.isRoot) {
            return this.loadMode ? node.name : _t("Todo el %s", node.name);
        }
        if (node.title) {
            return node.title;
        }
        return node.group ? `${node.name} · ${node.group}` : node.name;
    }
    get panelText() {
        if (this.loadMode) {
            return this.node.space
                ? _t("Lo que cargues aquí es solo para este nivel.")
                : _t("Lo que cargues aquí es para todo el nivel. Para un mueble, tócalo a la izquierda.");
        }
        if (!this.isRoot) {
            return _t("Material del plan para lo seleccionado. El pedido se hace para todo el piso.");
        }
        return this.state.stage === "cut"
            ? _t("Material de corte de todo el requerimiento: un solo despacho para el piso.")
            : _t("Material de armado de todo el requerimiento: un solo pedido al almacén. Se puede pedir en cualquier momento.");
    }
    selectStage(key) {
        if (key !== this.state.stage) {
            // Paquete 1.31, M131-02: cada parte recuerda si se veía el versus.
            this.tabs[this.state.stage] = this.state.tab;
            this.state.stage = key;
            this.state.tab = this.tabs[key] || "material";
            this.loadPieces();
            this.loadVersus();
        }
        this.resetQuick();
        this.loadSplit();
    }
    // Paquete 1.31, M131-03 · reparto de los accesorios entre los muebles
    async loadSplit() {
        this.state.split = this.state.stage === "assembly"
            ? await this.orm.silent.call(REQUEST, "get_assembly_split", [this.requestId]) : null;
    }
    splitOf(row) {
        return this.state.split?.lines[row.id];
    }
    toggleSplit(row) {
        this.state.splitOpen[row.id] = !this.state.splitOpen[row.id];
    }
    splitMoney(value) {
        return `${this.state.split.currency} ${formatQty(value, 2)}`;
    }
    selectNode(key) {
        this.state.node = key;
        this.resetQuick();
        this.state.morePieces = false;
        this.loadPieces();
        this.loadVersus();
    }
    // ------------------------------------------------------------------
    // Piezas (M126-13) y avance (M126-11)
    // ------------------------------------------------------------------
    get breakdown() {
        return this.state.data.breakdown;
    }
    get hasPieces() {
        return this.breakdown.loaded && !this.isRoot && this.state.stage === "cut";
    }
    get showPieces() {
        return this.hasPieces && this.state.tab === "pieces";
    }
    async setTab(tab) {
        this.state.tab = tab;
        await this.loadPieces();
        await this.loadVersus();
    }

    // ------------------------------------------------------------------
    // Paquete 1.27 · análisis (M127-01) y versus (M127-02)
    // ------------------------------------------------------------------
    get analysis() {
        return this.state.data.analysis || {};
    }
    get analyzing() {
        return this.analysis.active && this.state.stage === "cut";
    }
    get analysisLabel() {
        return this.analysis.state === "pending" ? _t("Por aprobar desvío") : this.analysis.button;
    }
    get hasVersus() {
        // M131-02: las dos partes en un versus; basta que una tenga plan.
        return Object.values(this.state.data.stages).some((stage) => stage.has_plan);
    }
    get showVersus() {
        return this.hasVersus && this.state.tab === "versus";
    }
    get measure() {
        return this.state.versus && this.state.versus.see_amounts ? this.state.measure : "qty";
    }
    setMeasure(measure) {
        this.state.measure = measure;
        browser.localStorage.setItem(`${MEASURE_KEY}_${user.userId}`, measure);
    }
    async loadVersus() {
        // El pie en análisis lleva el total del requerimiento; el panel, el nivel.
        this.state.totals = this.analyzing && (!this.state.totals || !this.isRoot || !this.showVersus)
            ? await this.orm.call(REQUEST, "get_versus", [this.requestId, false]) : this.state.totals;
        if (!this.showVersus) {
            this.state.versus = null;
            return;
        }
        const spaces = this.isRoot ? false : this.node.spaces;
        this.state.versus = await this.keepLast.add(
            this.orm.call(REQUEST, "get_versus", [this.requestId, spaces]));
        if (this.isRoot) {
            this.state.totals = this.state.versus;
        }
    }
    money(value, sign = false) {
        const text = formatQty(Math.abs(value || 0), 2);
        const prefix = sign && value > 0 ? "+" : sign && value < 0 ? "−" : "";
        return `${prefix}${(this.state.versus || this.state.totals)?.currency || ""} ${text}`.trim();
    }
    pctText(value) {
        const sign = value > 0 ? "+" : value < 0 ? "−" : "";
        return `${sign}${formatQty(Math.abs(value || 0), 1)} %`;
    }
    vsValue(row, key, sign = false) {
        if (this.measure === "amount") {
            return this.money(row[`${key}_amount`], sign);
        }
        if (key === "diff" && row.plan_whole !== false && row.plan_whole !== undefined) {
            return sheetsDiff(row.diff_whole);
        }
        const value = row[key];
        const prefix = sign && value > 0 ? "+" : sign && value < 0 ? "−" : "";
        return `${prefix}${formatQty(Math.abs(value), row.decimals ?? 2)} ${row.unit}`;
    }
    // Paquete 1.28, M128-05: la solicitud de Aprobaciones que espera.
    get pendingInfo() {
        if (this.state.stage === "assembly" && this.analysis.assembly_pending) {
            return this.analysis.assembly_pending;
        }
        return this.analyzing && this.analysis.state === "pending" ? this.analysis.pending_info : null;
    }
    get pendingApproval() {
        return this.pendingInfo?.approval_id;
    }
    openApproval() {
        this.action.doAction({ type: "ir.actions.act_window", res_model: "approval.request",
            res_id: this.pendingInfo.approval_id, views: [[false, "form"]] });
    }
    // Paquete 1.31, M131-02: el pedido de armado que espera la aprobación.
    async withdrawAssembly() {
        this.state.menu = false;
        await this.orm.call(REQUEST, "action_assembly_withdraw", [this.requestId]);
        await this.load();
    }
    get overText() {
        const over = this.state.versus.all.over;
        return over === 1 ? _t("1 material sobre la tolerancia")
            : _t("%s materiales sobre la tolerancia", over);
    }
    // M127-03 · registro manual desde la orden impresa
    async startManual() {
        await this.orm.call(REQUEST, "action_manual_start", [this.requestId]);
        Object.assign(this.state, { manual: true, attach: null, attachName: "", tab: "material" });
        this.selectNode("root");
    }
    onAttach(ev) {
        const file = ev.target.files[0];
        if (!file) {
            return;
        }
        const reader = new FileReader();
        reader.onload = () => {
            this.state.attach = reader.result.split(",")[1];
            this.state.attachName = file.name;
        };
        reader.readAsDataURL(file);
    }
    async finishManual() {
        this.state.busy = true;
        try {
            await this.orm.call(REQUEST, "action_manual_finish",
                [this.requestId, this.state.attachName || false, this.state.attach || false]);
        } finally {
            this.state.busy = false;
        }
        Object.assign(this.state, { manual: false, attach: null, attachName: "" });
        await this.load();
    }
    openAnalysis() {
        this.dialog.add(AnalysisDialog, { requestId: this.requestId, onDone: () => this.load() });
    }
    async reopen() {
        this.state.menu = false;
        await this.orm.call(REQUEST, "action_analysis_reopen", [this.requestId]);
        await this.load();
    }
    async approveDeviation() {
        await this.orm.call(REQUEST, "action_analysis_approve_deviation", [this.requestId]);
        await this.load();
    }
    async loadPieces() {
        this.state.pieces = this.showPieces ? await this.keepLast.add(this.orm.call(
            REQUEST, "get_pieces", [this.requestId, this.node.spaces])) : null;
    }
    get pieceRows() {
        return this.state.morePieces ? this.state.pieces.rows : this.state.pieces.rows.slice(0, 8);
    }
    nodeSub(node) {
        if (node.key === "root") {
            if (this.state.progress && this.state.data.progress) {
                return this.state.data.progress.summary;
            }
            return this.breakdown.loaded ? _t("despiece cargado %s", this.breakdown.loaded)
                : this.breakdown.origin || node.sub;
        }
        if (node.space && this.breakdown.loaded && node.measured) {
            return [node.sub.split(" · ")[0], node.measured].join(" · ");
        }
        return node.sub;
    }
    nodePieces(node) {
        if (!this.breakdown.loaded) {
            return "";
        }
        const total = this.state.data.tree.filter((n) => n.space && node.spaces.includes(n.task_id))
            .reduce((sum, n) => sum + n.pieces, 0);
        return node.space ? String(total) : _t("%s piezas", total);
    }
    nodeState(node) {
        const state = node.space && this.state.data.progress
            ? this.state.data.progress.states[node.task_id] : null;
        if (!state && node.manual) {
            return { tone: "manual", label: _t("A mano") };
        }
        return state;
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
        this.state.menu = false;
        const bad = this.state.data.tree.filter((n) => ["incomplete", "damaged"].includes(n.state));
        this.dialog.add(ComplementDialog, {
            requestId: this.requestId, onDone: () => this.load(),
            ...(bad.length && !props.reason ? { reason: "damaged" } : {}), ...props,
        });
    }
    openScreen(tag) {
        return this.action.doAction({ type: "ir.actions.client", tag,
            context: { active_id: this.requestId }, params: { request_id: this.requestId } });
    }
    get nextScreen() {
        return {
            1: [_t("Ver entrega"), "al_construction_request_prepare"],
            2: [_t("Ver corte"), "al_construction_request_cut"],
            3: [_t("Ver piezas"), "al_construction_request_pieces"],
            4: [_t("Ver armado"), "al_construction_request_assembly"],
        }[this.state.data.step];
    }
    /** Paquete 1.28, M128-08: la acción del paso en curso, o ninguna. */
    get stepAction() {
        if (!this.stage.requested || !this.nextScreen) {
            return null;
        }
        if (this.state.data.step === 1 && !this.state.data.delivery_id) {
            return null;
        }
        return this.nextScreen;
    }
    runStep() {
        const [, tag] = this.stepAction;
        if (tag === "al_construction_request_prepare") {
            return this.action.doAction({ type: "ir.actions.client", tag,
                context: { active_id: this.state.data.delivery_id },
                params: { picking_id: this.state.data.delivery_id } });
        }
        return this.openScreen(tag);
    }
    nodeStyle(node) {
        return `padding-left: ${[10, 10, 24, 44][node.level] ?? 44 + 14 * (node.level - 3)}px`;
    }
    nodeCount(node) {
        if (!this.loadMode || node.virtual) {
            return null;
        }
        return this.stage.lines.filter((l) => l.task_key === node.key).length;
    }

    // ------------------------------------------------------------------
    // Filas
    // ------------------------------------------------------------------
    get families() {
        const rows = this.rows;
        return this.stage.families.map((family) => {
            const own = rows.filter((r) => r.family === family.id)
                .sort((a, b) => b.qty - a.qty);
            const limit = family.kind === "accessory" && !this.state.more[family.id]
                ? SHOWN : own.length;
            return { ...family, all: own, rows: own.slice(0, limit),
                hidden: own.length - Math.min(limit, own.length), total: this.familyTotal(family, own) };
        }).filter((family) => family.all.length);
    }
    get rows() {
        if (this.loadMode) {
            return this.stage.lines.filter((l) => l.task_key === this.state.node);
        }
        if (this.isRoot) {
            return this.stage.lines.filter((l) => l.task_key === "root");
        }
        const spaces = new Set(this.node.spaces);
        const totals = {};
        for (const row of this.stage.plan) {
            if (spaces.has(row.space)) {
                totals[row.product_id] = (totals[row.product_id] || 0) + row.qty;
            }
        }
        return Object.entries(totals).map(([id, qty]) => ({
            ...this.stage.products[id], id: `p${id}`, qty, plan: qty }));
    }
    get childRows() {
        if (!this.loadMode || this.node.space) {
            return [];
        }
        const below = this.tree.filter((n) => n.key !== this.state.node
            && n.spaces.every((id) => this.node.spaces.includes(id)));
        return below.flatMap((n) => this.stage.lines.filter((l) => l.task_key === n.key)
            .map((l) => ({ ...l, node: n })));
    }
    familyTotal(family, rows) {
        if (family.kind === "accessory") {
            return productsText(rows.length);
        }
        if (family.kind === "board") {
            const total = this.isRoot && !this.loadMode
                ? rows.reduce((s, r) => s + wholeSheets(r.qty), 0)
                : rows.reduce((s, r) => s + r.qty, 0);
            return _t("%s planchas", formatQty(total, this.isRoot && !this.loadMode ? 0 : 2));
        }
        return `${formatQty(rows.reduce((s, r) => s + r.qty, 0), 0)} m`;
    }
    format(qty, decimals) {
        return formatQty(qty, decimals);
    }
    barWidth(row) {
        return Math.min(row.plan ? row.qty / row.plan : 1.25, 1.25) / 1.25 * 100;
    }
    isOver(row) {
        // Paquete 1.28, M128-02: el tablero en planchas enteras, contra su plan en planchas.
        const plan = row.plan_whole || row.plan;
        const qty = row.plan_whole ? row.qty_whole || row.qty : row.qty;
        return plan
            ? (qty - plan) / plan * 100 > (this.stage.tolerance || 0) + 1e-6
            : row.qty > 0;
    }
    wholeText(row) {
        return _t("%s en planchas", formatQty(row.plan_whole, 0));
    }
    planText(row) {
        if (!row.plan) {
            return _t("fuera del plan");
        }
        if (!row.qty) {
            return this.breakdown.loaded ? _t("no viene en el despiece") : _t("plan %s", formatQty(row.plan, row.decimals));
        }
        if (row.plan_whole) {
            const plan = _t("plan %(plan)s · %(whole)s", {
                plan: formatQty(row.plan, row.decimals), whole: this.wholeText(row) });
            return `${sheetsDiff((row.qty_whole || row.qty) - row.plan_whole)} · ${plan}`;
        }
        if (this.isOver(row)) {
            return _t("+%s % sobre plan", formatQty((row.qty - row.plan) / row.plan * 100, 0));
        }
        return _t("plan %s", formatQty(row.plan, row.decimals));
    }
    sheetText(row) {
        if (row.kind !== "board") {
            return "";
        }
        if (row.remnant) {
            return _t("sale de retazo");
        }
        const sheets = wholeSheets(row.qty);
        return sheets === 1 ? _t("sale 1 plancha") : _t("salen %s planchas", sheets);
    }
    get footer() {
        if (this.analyzing && this.state.totals) {
            // M127-01: en análisis, plan contra real del requerimiento.
            const vs = { ...this.state.totals, ...this.state.totals.all };
            if (vs.no_budget) {
                // Paquete 1.30, M130-03: sin plan, el costo real y el aviso.
                return [[_t("Plan"), "—"], [_t("Real"), vs.see_amounts ? this.money(vs.real_amount)
                    : String(vs.count)], [_t("Sin presupuesto: solo alerta"), ""]];
            }
            // Paquete 1.28, M128-02: los tableros cuentan contra su plan en planchas.
            const over = [_t("Sobre la tolerancia"), materialsText(vs.over), vs.over > 0];
            if (vs.see_amounts) {
                return [[_t("Plan"), this.money(vs.plan_amount)], [_t("Real"), this.money(vs.real_amount)],
                    [_t("Desvío"), this.pctText(vs.pct), vs.over > 0], over];
            }
            return [[_t("Materiales"), String(vs.count)], over];
        }
        const lines = this.stage.lines;
        const sum = (kind, value) => lines.filter((l) => l.kind === kind)
            .reduce((total, l) => total + value(l), 0);
        const items = [];
        if (this.loadMode) {
            items.push([_t("Cargado en"), ((n) => n === 1 ? _t("1 nivel") : _t("%s niveles", n))(
                new Set(lines.map((l) => l.task_key)).size)]);
        }
        const boards = {};
        for (const line of lines.filter((l) => l.kind === "board")) {
            boards[line.product_id] = (boards[line.product_id] || 0) + line.qty;
        }
        if (Object.keys(boards).length) {
            // El pedido sale en planchas enteras: el retazo lo cubre después el almacén.
            const total = Object.values(boards).reduce((s, qty) => s + wholeSheets(qty), 0);
            items.push([_t("Tableros"), _t("%s planchas", total)]);
        }
        if (lines.some((l) => l.kind === "edge")) {
            items.push([_t("Cantos"), `${formatQty(sum("edge", (l) => l.qty), 0)} m`]);
        }
        const accessories = new Set(lines.filter((l) => l.kind === "accessory").map((l) => l.product_id));
        if (accessories.size) {
            items.push([_t("Accesorios"), productsText(accessories.size)]);
        }
        if (this.state.stage === "assembly") {
            items.push([_t("Para armar"), String(this.state.data.tree.filter((n) => n.assembly).length)]);
        }
        const over = this.overCount;
        if (over) {
            items.push([_t("Sobre el plan"), String(over), true]);
        }
        return items;
    }
    get overCount() {
        return this.loadMode ? 0 : this.stage.lines.filter((l) => this.isOver(l)).length;
    }
    get mainLabel() {
        if (this.state.stage === "assembly" && this.analysis.assembly_pending) {
            return _t("Por aprobar desvío");
        }
        return this.state.stage === "cut"
            ? _t("Pedir material para corte") : _t("Pedir material para armado");
    }
    get why() {
        if (this.stage.foreign) {
            return "";
        }
        if (this.analyzing) {
            return this.analysis.state === "pending"
                ? (this.analysis.pending_info?.text || _t("El desvío espera la aprobación de la jefatura"))
                : this.analysis.notice;
        }
        if (this.state.stage === "assembly" && this.analysis.assembly_pending) {
            return this.analysis.assembly_pending.text;
        }
        if (this.state.stage === "cut" && this.analysis.approved && !this.stage.requested) {
            return this.analysis.approved;
        }
        if (this.stage.requested) {
            return _t("Ya se pidió");
        }
        const over = this.overCount;
        if (over && !this.blocked) {
            return over === 1 ? _t("1 material va sobre el plan: lo aprueba Jefatura")
                : _t("%s materiales van sobre el plan: lo aprueba Jefatura", over);
        }
        if (this.state.stage === "cut") {
            if (this.blocked) {
                return _t("Falta cargar el despiece");
            }
            if (this.breakdown.loaded) {
                return _t("Despiece cargado");
            }
            return this.loadMode ? _t("Sin receta: el material se carga a mano")
                : _t("Sin despiece: se pide con el plan");
        }
        return "";
    }
    get blocked() {
        return this.state.stage === "cut" && this.breakdown.use && this.breakdown.required
            && !this.breakdown.loaded && !this.breakdown.manual;
    }
    get canRequest() {
        return this.editable && !this.blocked && this.stage.lines.some((l) => l.qty > 0);
    }

    // ------------------------------------------------------------------
    // Cambios
    // ------------------------------------------------------------------
    async setQty(row, value) {
        const line = this.stage.lines.find((l) => l.id === row.id);
        const known = line.qty;
        line.qty = value;
        delete this.state.changed[line.id];
        try {
            const result = await this.orm.silent.call(
                REQUEST, "action_material_set", [this.requestId, line.id, value, known]);
            if (result.changed_at) {
                line.qty = result.qty;
                this.state.changed[line.id] = _t("Lo cambió otra persona a las %s", result.changed_at);
            }
        } catch (error) {
            line.qty = known;
            throw error;
        }
        if (this.analyzing) {
            // Paquete 1.28, M128-04: el pie se recalcula con cada cantidad.
            this.state.totals = null;
            await this.loadVersus();
        }
        if (this.analysis.active) {
            // Paquete 1.31, M131-02: el botón y el aviso cuentan las dos partes.
            const data = await this.orm.silent.call(REQUEST, "get_work_data", [this.requestId]);
            this.state.data.analysis = data.analysis;
        }
        await this.loadSplit();
    }
    async remove(row) {
        await this.orm.call(REQUEST, "action_material_remove", [this.requestId, row.id]);
        await this.load();
    }
    resetQuick() {
        Object.assign(this.state, { adding: false, term: "", found: [], index: 0, product: null, qty: "" });
    }
    startAdding() {
        this.state.adding = true;
        setTimeout(() => this.search.el?.focus());
    }
    async onSearch(ev) {
        this.state.term = ev.target.value;
        this.state.product = null;
        this.state.found = [];
        if (this.state.term.trim().length < 3) {
            return;
        }
        this.state.found = await this.keepLast.add(this.orm.silent.call(
            REQUEST, "search_material", [this.requestId, this.state.stage, this.state.term]));
        this.state.index = 0;
    }
    onSearchKey(ev) {
        const last = this.state.found.length - 1;
        if (ev.key === "ArrowDown") {
            this.state.index = Math.min(this.state.index + 1, last);
        } else if (ev.key === "ArrowUp") {
            this.state.index = Math.max(this.state.index - 1, 0);
        } else if (ev.key === "Enter" && this.state.found[this.state.index]) {
            this.choose(this.state.found[this.state.index]);
        } else if (ev.key === "Escape") {
            this.state.found = [];
        } else {
            return;
        }
        ev.preventDefault();
    }
    choose(product) {
        this.state.product = product;
        this.state.term = product.name;
        this.state.found = [];
        setTimeout(() => this.qty.el?.focus());
    }
    onQtyKey(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.state.qty = ev.target.value;
            return this.add();
        }
    }
    async add() {
        const qty = parseQty(this.state.qty);
        if (!this.state.product || !(qty > 0)) {
            return;
        }
        const product = this.state.product;
        const result = await this.orm.call(REQUEST, "action_material_add",
            [this.requestId, this.state.stage, product.product_id, qty, this.node.task_id && this.loadMode
                && !this.isRoot ? this.node.task_id : false]);
        if (result.added) {
            this.notification.add(_t("%s ya estaba en este nivel: se sumó.", product.name), { type: "info" });
        }
        const adding = this.state.adding;
        this.resetQuick();
        this.state.adding = adding;
        await this.load();
        setTimeout(() => this.search.el?.focus());
    }

    // ------------------------------------------------------------------
    // Pedidos
    // ------------------------------------------------------------------
    openRequest() {
        const props = { requestId: this.requestId, onDone: () => this.load() };
        if (this.state.stage === "cut") {
            props.onVersus = () => this.setTab("versus");
        }
        this.dialog.add(this.state.stage === "cut" ? CutDialog : AssemblyDialog, props);
    }
    cancelCut() {
        this.state.menu = false;
        this.dialog.add(ConfirmCancelCut, { requestId: this.requestId, onDone: () => this.load() });
    }
    async approveExcess() {
        await this.orm.call(REQUEST, "action_approve_cut_excess", [this.requestId]);
        await this.load();
    }
    async openNative() {
        this.action.doAction(await this.orm.call(REQUEST, "get_native_action", [this.requestId]));
    }
}
registry.category("actions").add("al_construction_request_work", RequestWork);
