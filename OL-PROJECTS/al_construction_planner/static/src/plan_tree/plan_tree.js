/** @odoo-module **/

/**
 * Árbol de recursos del plan (P-02): obra › piso › departamento › ambiente ›
 * módulo, cargado por niveles a demanda, con lo acumulado de cada nodo, la
 * selección en cascada y el panel de recursos de la selección.
 *
 * Todo lo acumulado lo calcula el servidor
 * (`construction.resource.plan.get_tree_nodes` y `get_selection_summary`).
 */
import { Component, onWillStart, status, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatFloat } from "@web/core/utils/numbers";
import { _t } from "@web/core/l10n/translation";
import { checkState, effectiveSelection, toggleNode } from "./selection";
import { stageNodeState, toggleStageNode } from "../stage_filter/stage_filter";
import { PlanningStrip } from "@al_construction_planner/planning_parts/planning_parts";

const PLAN = "construction.resource.plan";
const ROOT_KEY = "p";

export class ConstructionPlanTree extends Component {
    static template = "al_construction_planner.PlanTree";
    static components = { PlanningStrip };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            plans: [],
            planId: false,
            site: null,
            options: { stages: [], stage_tree: [], resource_types: [], unit_states: [], levels: {} },
            filters: { stages: [], resource_types: [], unit_states: [], space_types: [], partner: "" },
            measure: "amount",
            partners: [],
            nodes: {},
            expanded: {},
            selected: {},
            summary: null,
            actions: [],
            loading: false,
            // Términos de la vertical (v1.8, M18-01) y vista del panel (M18-03).
            terms: {
                details: _t("Módulos"),
                spaces: _t("Ambientes"),
                show_ml: true,
                show_typology: true,
                show_amounts: false,
            },
            panelByStage: false,
        });
        onWillStart(async () => {
            const context = this.props.action?.context || {};
            const [plans, options, actions] = await Promise.all([
                this.orm.searchRead(
                    PLAN,
                    [["state", "not in", ["cancel", "replaced"]]],
                    ["display_name", "project_id", "state"],
                    // M125-05: el selector suma la obra; el plan va con su nombre corto.
                    { order: "id desc", context: { construction_plan_short_name: true } }
                ),
                this.orm.call(PLAN, "get_tree_filters", []),
                this.orm.call(PLAN, "get_tree_actions", []),
            ]);
            this.state.plans = plans;
            this.state.options = options;
            this.state.actions = actions;
            const wanted = context.construction_plan_id || context.active_id;
            // El plan pedido se abre aunque esté reemplazado o cancelado (su
            // historia); sin él, el árbol abría el plan más reciente de otra obra.
            if (wanted && !plans.some((p) => p.id === wanted)) {
                const requested = await this.orm.searchRead(
                    PLAN,
                    [["id", "=", wanted]],
                    ["display_name", "project_id", "state"]
                );
                plans.unshift(...requested);
            }
            if (context.construction_tree_project_id) {
                await this.loadSite(context.construction_tree_project_id);
                return;
            }
            const plan = plans.find((p) => p.id === wanted) || plans[0];
            if (plan) {
                await this.loadPlan(plan.id);
            }
        });
    }

    // ------------------------------------------------------------------
    // Carga
    // ------------------------------------------------------------------
    /**
     * Paquete 1.30, M130-03: sin plan, los métodos del árbol trabajan sobre
     * la obra del contexto (``construction_tree_project_id``).
     */
    treeCall(method, args = []) {
        const ids = this.state.planId ? [this.state.planId] : [];
        const context = !this.state.planId && this.state.site
            ? { construction_tree_project_id: this.state.site.project_id } : {};
        return this.orm.call(PLAN, method, [ids, ...args], { context });
    }

    get withoutPlan() {
        return !this.state.planId && Boolean(this.state.site);
    }

    /** Sin plan, la barra solo ofrece las acciones que no necesitan líneas. */
    get visibleActions() {
        if (!this.withoutPlan) {
            return this.state.actions;
        }
        return this.state.actions.filter((act) => this.state.site.actions.includes(act.xmlid));
    }
    get serverFilters() {
        const f = this.state.filters;
        const filters = {
            stages: f.stages,
            resource_types: f.resource_types,
            unit_states: f.unit_states,
            space_types: f.space_types,
        };
        if (f.partner === "none") {
            filters.partner_ids = [0];
        } else if (f.partner) {
            filters.partner_ids = [parseInt(f.partner)];
        }
        return filters;
    }

    async loadSite(projectId) {
        this.state.planId = false;
        this.state.site = { project_id: projectId, actions: [] };
        this.state.site = await this.orm.call(PLAN, "get_tree_site", [], {
            context: { construction_tree_project_id: projectId },
        });
        await this.loadPlan(false);
    }

    async loadPlan(planId) {
        this.state.planId = planId;
        this.state.selected = {};
        // Los tipos de ambiente son los de la obra del plan.
        this.state.filters.space_types = [];
        this.state.summary = null;
        this.state.expanded = { [ROOT_KEY]: true };
        let site;
        [this.state.partners, this.state.terms, site] = await Promise.all([
            this.treeCall("get_tree_partners"),
            this.treeCall("get_tree_terms"),
            // M130-03: la obra que no exige Costo ofrece también «Sin plan».
            planId ? this.orm.call(PLAN, "get_tree_site_option", [[planId]]) : this.state.site,
        ]);
        this.state.site = site || null;
        // Paquete 14, CR-118: solo las etapas del perfil de la obra del plan.
        if (this.state.terms.stage_tree) {
            this.state.options.stage_tree = this.state.terms.stage_tree;
            const offered = new Set(this.state.terms.stage_tree.flatMap((node) => node.leaves));
            this.state.filters.stages = this.state.filters.stages.filter((code) => offered.has(code));
        }
        // Sin el grupo de montos (v1.8, M18-10) el árbol abre en cantidades.
        if (!this.state.terms.show_amounts && this.state.measure === "amount") {
            this.state.measure = "driver";
        }
        await this.reload();
    }

    /** Vuelve a cargar los nodos visibles (al cambiar de plan o de filtros). */
    async reload() {
        if (!this.state.planId && !this.state.site) {
            return;
        }
        this.state.loading = true;
        const expanded = Object.keys(this.state.expanded);
        const [root] = await this.treeCall("get_tree_nodes", [
            "root",
            this.serverFilters,
        ]);
        const nodes = { [ROOT_KEY]: { ...root, path: [], children: null } };
        // Recarga por niveles: primero la obra, luego cada nodo abierto.
        const queue = [ROOT_KEY];
        while (queue.length) {
            const key = queue.shift();
            if (!expanded.includes(key) || !nodes[key]?.has_children) {
                continue;
            }
            await this.loadChildren(key, nodes);
            queue.push(...nodes[key].children);
        }
        this.state.nodes = nodes;
        this.state.loading = false;
        await this.refreshSummary();
    }

    async loadChildren(key, nodes = this.state.nodes) {
        const parent = nodes[key];
        const children = await this.treeCall("get_tree_nodes", [key, this.serverFilters]);
        const path = [...parent.path, key];
        for (const child of children) {
            nodes[child.key] = { ...child, path, children: null };
        }
        parent.children = children.map((child) => child.key);
    }

    async toggleExpand(key) {
        const node = this.state.nodes[key];
        if (!node?.has_children) {
            return;
        }
        if (this.state.expanded[key]) {
            delete this.state.expanded[key];
            return;
        }
        if (!node.children) {
            await this.loadChildren(key);
        }
        this.state.expanded[key] = true;
    }

    async refreshSummary() {
        const keys = effectiveSelection(this.state.nodes, this.state.selected);
        if (!keys.length) {
            this.state.summary = null;
            return;
        }
        this.state.summary = await this.treeCall("get_selection_summary", [keys, this.serverFilters]);
    }

    // ------------------------------------------------------------------
    // Selección
    // ------------------------------------------------------------------
    checkState(key) {
        return checkState(this.state.nodes, this.state.selected, key);
    }

    async toggleCheck(key) {
        this.state.selected = toggleNode(this.state.nodes, this.state.selected, key);
        await this.refreshSummary();
    }

    async clearSelection() {
        this.state.selected = {};
        await this.refreshSummary();
    }

    get selectionKeys() {
        return effectiveSelection(this.state.nodes, this.state.selected);
    }

    /** Acciones de la barra en filas por grupo (paquete 1.15, M115-02). */
    get actionRows() {
        const rows = [];
        const byKey = new Map();
        for (const act of this.visibleActions) {
            if (!byKey.has(act.group)) {
                const row = { key: act.group, label: act.group_label, actions: [] };
                byKey.set(act.group, row);
                rows.push(row);
            }
            byKey.get(act.group).actions.push(act);
        }
        return rows;
    }

    async runAction(xmlid) {
        let keys = this.selectionKeys;
        const spaceTypes = this.state.filters.space_types;
        if (spaceTypes.length) {
            // Paquete 1.27, M127-07: con el filtro de tipo, las acciones
            // reciben solo los ambientes de esos tipos dentro de lo marcado.
            const spaces = await this.treeCall("get_selection_spaces", [keys, this.serverFilters]);
            keys = spaces.map(String);
        }
        // Paquete 1.30, M130-02: si a lo elegido le falta una parte que la
        // empresa exige, el diálogo detiene la acción.
        const blocked = await this.treeCall("check_tree_action", [xmlid, keys]);
        if (blocked) {
            await this.action.doAction(blocked);
            return;
        }
        await this.action.doAction(xmlid, {
            additionalContext: {
                active_model: this.state.planId ? PLAN : "project.project",
                active_id: this.state.planId || this.state.site?.project_id,
                default_plan_id: this.state.planId,
                // M130-03: sin plan, el asistente trabaja sobre la obra.
                ...(this.withoutPlan ? { default_project_id: this.state.site.project_id } : {}),
                construction_selection_keys: keys,
                construction_selection_task_ids: keys
                    .filter((key) => key !== ROOT_KEY)
                    .map((key) => parseInt(key)),
                construction_selection_project: keys.includes(ROOT_KEY),
                construction_selection_space_types: spaceTypes,
            },
            // Sin devolver la promesa: si el asistente abre otra pantalla
            // (p. ej. el requerimiento de fabricación), el árbol ya no existe,
            // su recarga nunca termina y el cliente web, que espera a onClose
            // para cerrar el diálogo, lo dejaba abierto y la navegación rota.
            onClose: () => {
                if (status(this) !== "destroyed") {
                    this.reload().catch(() => {});
                }
            },
        });
    }

    // ------------------------------------------------------------------
    // Filtros y medida
    // ------------------------------------------------------------------
    async onPlanChange(ev) {
        if (ev.target.value === "site") {
            await this.loadSite(this.state.site.project_id);
            return;
        }
        await this.loadPlan(parseInt(ev.target.value));
    }

    async toggleFilter(group, value) {
        const values = this.state.filters[group];
        const index = values.indexOf(value);
        if (index >= 0) {
            values.splice(index, 1);
        } else {
            values.push(value);
        }
        await this.reload();
    }

    stageState(node) {
        return stageNodeState(node, this.state.filters.stages);
    }

    /** Filtro de etapas en árbol: la etapa padre marca o desmarca sus sub etapas. */
    async toggleStage(node) {
        this.state.filters.stages = toggleStageNode(node, this.state.filters.stages);
        await this.reload();
    }

    async onPartnerChange(ev) {
        this.state.filters.partner = ev.target.value;
        await this.reload();
    }

    setMeasure(measure) {
        this.state.measure = measure;
    }

    // ------------------------------------------------------------------
    // Presentación
    // ------------------------------------------------------------------
    get rows() {
        const rows = [];
        const visit = (key, depth) => {
            const node = this.state.nodes[key];
            if (!node) {
                return;
            }
            rows.push({ node, depth });
            if (this.state.expanded[key] && node.children) {
                for (const child of node.children) {
                    visit(child, depth + 1);
                }
            }
        };
        visit(ROOT_KEY, 0);
        return rows;
    }

    get columns() {
        if (this.state.measure === "driver") {
            return [
                { field: "qty_material", label: _t("Material (cant.)") },
                { field: "qty_contract", label: _t("Driver contratas") },
                { field: "qty_total", label: _t("Cantidad total") },
            ];
        }
        return [
            { field: "material", label: _t("Material") },
            { field: "contract", label: _t("Contrata") },
            { field: "total", label: _t("Total") },
        ];
    }

    levelLabel(level) {
        if (level === "project") {
            return _t("Obra");
        }
        return this.state.options.levels[level] || "";
    }

    fmt(value, digits = 2) {
        return formatFloat(value || 0, { digits: [16, digits] });
    }

    progressLabel(node) {
        if (node.level === "module") {
            return node.unit_state_label || "";
        }
        return `${this.fmt((node.progress || 0) * 100, 1)} %`;
    }

    openTask(node) {
        if (!node.task_id) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "project.task",
            res_id: node.task_id,
            views: [[false, "form"]],
        });
    }

    togglePanelByStage() {
        this.state.panelByStage = !this.state.panelByStage;
    }

    /** Matriz insumo-producto (M18-04) de la selección (o de toda la obra). */
    async openIoMatrix() {
        const keys = this.selectionKeys;
        await this.action.doAction({
            type: "ir.actions.client",
            tag: "al_construction_planner.io_matrix",
            name: _t("Insumo-producto"),
            context: {
                construction_plan_id: this.state.planId,
                construction_selection_keys: keys.length ? keys : [ROOT_KEY],
                construction_filters: this.serverFilters,
            },
        });
    }

    async filterUnassigned() {
        this.state.filters.partner = "none";
        this.state.filters.resource_types = ["contract", "labor"];
        await this.reload();
    }
}

registry.category("actions").add("al_construction_planner.plan_tree", ConstructionPlanTree);
