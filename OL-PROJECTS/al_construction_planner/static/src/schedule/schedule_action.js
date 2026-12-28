/** @odoo-module **/

/**
 * Cronograma con recursos (P-15).
 *
 * Es el Gantt de proyectos de la suite (`al_project_gantt_backend`) heredado
 * por sus puntos de extensión, sin copiar nada de él:
 *
 * - filas: pisos, departamentos y ambientes con las etapas de cada ambiente
 *   (`construction.space.stage`) como hijas, o las tareas de la obra;
 * - columnas de monto, avance y contrata; barra clara si la etapa no tiene
 *   contrata ni cuadrilla;
 * - casillas en cascada, panel con los recursos de la selección
 *   (`get_selection_summary`, el mismo del árbol) y los botones de los
 *   asistentes W-02 a W-08;
 * - arrastrar una etapa guarda sus fechas (`action_gantt_reschedule`), que
 *   desplaza la necesidad de sus líneas y avisa a Logística;
 * - carga semanal por contrata y etapa debajo del diagrama (la vista de
 *   recursos de dhtmlxGantt es PRO: es una tabla OWL propia).
 *
 * Ids de fila en el modo «Etapas»: `t<id>` para las tareas (de solo lectura:
 * su barra resume sus etapas), `s<id>` para las etapas, para que el editor
 * del Gantt no las confunda con tareas que debe guardar él, y
 * `g<ambiente>_<etapa>` para las etapas padre (v1.8, M18-02): barras resumen
 * de sus sub etapas en el ambiente.
 */
import { status, useExternalListener, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useAutofocus } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { formatFloat } from "@web/core/utils/numbers";
import { GanttAction } from "@al_project_gantt_backend/gantt_action";
import { toPlainDate } from "@al_project_gantt_base/js/gantt_adapter";
import {
    applyZoom, escapeText, scrollableGridLayout, ZOOM_LEVELS,
} from "@al_project_gantt_base/js/gantt_setup";
import { countWorkDays, markToday, shadeDaysOff } from "@al_project_gantt_base/js/gantt_tools";
import { SingleSchedule, StartGuard } from "./single_schedule";
import { ProjectLoadDialog } from "./project_load";
import { baselineBarDates, baselineFields, ScheduleBaseline } from "./schedule_baseline";
import { ScheduleCells } from "./schedule_cells";
import {
    stageNodeState,
    toggleStageNode,
} from "../stage_filter/stage_filter";

const PLAN = "construction.resource.plan";
const STAGE = "construction.space.stage";

/** Color de la barra si la etapa del catálogo no tiene uno propio. */
const DEFAULT_STAGE_COLOR = "#3d85c6";

/** Último día de una barra: el fin de una etapa llega a la medianoche siguiente;
 * el de una tarea es la hora en que termina. */
const lastDay = (end) => new Date(end.getTime() - 1);

/** Paneles de abajo (paquete 23, CR-178): alto al abrir y sus límites. */
const PANEL_HEIGHT = 240;
const PANEL_MIN_HEIGHT = 120;
/** Parte del ancho que siempre queda para el diagrama. */
const MIN_CHART_SHARE = 0.4;
/** El usuario cerró «Recursos de la selección» en esta sesión del navegador. */
const CLOSED_KEY = "al_construction_planner.schedule_resources_closed";

/** Columnas de cada modo: encendidas al abrir (true) o en «Mostrar» (false). */
const COLUMNS = {
    stages: { dates: true, amount: true, progress: true, who: true, current: false, term: false },
    tasks: { dates: true, numbers: true, progress: true, amount: false, who: false, users: false, activity: false },
};
/** Dónde se guardan las preferencias de esta pantalla. */
const VIEW_KEY = "construction_schedule";
const DEFAULT_VIEW = {
    columns: {}, gridWidth: {}, resources: false, load: false, panelHeight: PANEL_HEIGHT,
    showWbs: false,
};

/** Textos cortos de la barra de acciones; el nombre completo va en la ayuda. */
const SHORT_LABELS = {
    "al_construction_planner_purchase.action_plan_purchase_wizard": _t("Compra masiva"),
    "al_construction_planner_purchase.action_plan_request_wizard": _t("Requerimiento de materiales"),
    "al_construction_planner.action_plan_reschedule_wizard": _t("Desplazar fechas"),
};

export function isStageRow(id) {
    return /^s\d+$/.test(String(id));
}

export function isTaskRow(id) {
    return /^t\d+$/.test(String(id));
}

export function isStageGroupRow(id) {
    return /^g\d+_\d+$/.test(String(id));
}

function rowNumber(id) {
    return Number(String(id).replace(/^[ts]/, ""));
}

/** Date local -> «AAAA-MM-DD». */
export function dateKey(date) {
    const pad = (value) => String(value).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function addDays(date, days) {
    const result = new Date(date.getTime());
    result.setDate(result.getDate() + days);
    return result;
}

/** «14–20/12» o «28/12–3/1». */
export function weekText(start, days = 6) {
    const end = addDays(start, days);
    const month = (date) => `/${date.getMonth() + 1}`;
    return start.getMonth() === end.getMonth()
        ? `${start.getDate()}–${end.getDate()}${month(end)}`
        : `${start.getDate()}${month(start)}–${end.getDate()}${month(end)}`;
}

/** Monto con los separadores del idioma del usuario. */
export function formatAmount(value) {
    return formatFloat(value || 0, { digits: [16, 2] });
}

/**
 * Filas del modo «Etapas»: las tareas pasan a `t<id>` y cuelgan de ellas las
 * etapas `s<id>`. Las tareas con etapas en su descendencia son de tipo
 * `project`: la librería deriva su barra de las de sus hijas.
 */
export function buildStageRows(ganttData, payload) {
    const tasks = payload.tasks || [];
    const stages = payload.construction_stages || [];
    const info = new Map(tasks.map((task) => [task.id, task.construction || {}]));
    const parentOf = new Map(tasks.map((task) => [task.id, task.parent_id]));
    const byId = new Map(tasks.map((task) => [task.id, task]));
    const baseline = (item) => ({ ...baselineFields(item), ...baselineBarDates(item) });
    const covered = new Set();
    for (const stage of stages) {
        let node = stage.space_task_id;
        while (node && !covered.has(node)) {
            covered.add(node);
            node = parentOf.get(node);
        }
    }
    const taskId = (value) => (typeof value === "number" && value ? `t${value}` : value);
    const rows = [];
    for (const row of ganttData.data) {
        if (row.al_is_project || row.al_is_milestone_record) {
            rows.push(row);
            continue;
        }
        const newRow = {
            ...row,
            ...infoFields(info.get(row.id)),
            ...baseline(byId.get(row.id)),
            id: `t${row.id}`,
            parent: taskId(row.parent),
            readonly: true,
            cp_task_id: row.id,
        };
        if (covered.has(row.id)) {
            newRow.type = "project";
            newRow.unscheduled = false;
            delete newRow.start_date;
            delete newRow.end_date;
        }
        rows.push(newRow);
    }
    // Etapas padre: barras resumen bajo el ambiente (o bajo otra etapa padre).
    for (const group of payload.construction_stage_groups || []) {
        rows.push({
            ...baseline(group),
            id: group.key,
            text: group.name,
            parent: group.parent_key || `t${group.space_task_id}`,
            type: "project",
            open: true,
            readonly: true,
            unscheduled: false,
            color: (payload.construction?.stage_colors || {})[group.stage] || DEFAULT_STAGE_COLOR,
            cp_stage_group: true,
            cp_stage_key: group.stage,
            cp_group_stages: group.stages,
            cp_space_task_id: group.space_task_id,
            cp_amount: group.amount,
            cp_progress: group.progress,
            cp_partner: "",
            cp_alerts: [],
        });
    }
    for (const stage of stages) {
        const resource = stage.partner_name || stage.role_name || "";
        rows.push({
            ...baseline(stage),
            id: `s${stage.id}`,
            text: stage.name,
            parent: stage.group_key || `t${stage.space_task_id}`,
            type: "task",
            open: true,
            start_date: toPlainDate(stage.start),
            // dhtmlxGantt toma el fin como exclusivo: el día siguiente a las 0 h.
            end_date: addDays(toPlainDate(stage.end), 1),
            progress: (stage.progress || 0) / 100,
            color: (payload.construction?.stage_colors || {})[stage.stage] || DEFAULT_STAGE_COLOR,
            readonly: !stage.editable,
            al_users: resource,
            cp_stage: true,
            cp_stage_id: stage.id,
            al_days: stage.days,
            cp_start: stage.start,
            cp_end: stage.end,
            cp_stage_key: stage.stage,
            cp_space_task_id: stage.space_task_id,
            cp_amount: stage.amount,
            cp_progress: stage.progress,
            cp_partner: resource,
            cp_unassigned: stage.unassigned,
            cp_blocked: stage.blocked,
            cp_alerts: stage.alerts || [],
        });
    }
    const links = [
        ...ganttData.links.map((link) => ({
            ...link,
            source: taskId(Number(link.source)),
            target: taskId(Number(link.target)),
        })),
        ...(payload.construction_stage_links || []).map((link) => ({
            id: link.id,
            source: `s${link.source}`,
            target: `s${link.target}`,
            type: "0",
        })),
    ];
    return { ...ganttData, data: rows, links };
}

function infoFields(info) {
    if (!info || !info.level) {
        return {};
    }
    return {
        cp_level: info.level,
        cp_amount: info.amount,
        cp_progress: info.progress,
        cp_partner: info.partners || "",
        cp_unit_state: info.unit_state || "",
        cp_alerts: info.alerts || [],
        cp_current: info.current || null,
        cp_current_counts: info.current_counts || null,
        cp_worst: info.worst || null,
    };
}

/** Colores del plazo (paquete 1.15, M115-04): el texto va siempre al lado. */
const SCHEDULE_COLORS = {
    late: "#d32f2f",
    risk: "#f9a825",
    on_time: "#2e7d32",
    done: "#2e7d32",
    no_dates: "#9e9e9e",
};

/**
 * Distintivo de la etapa actual: nombre, % y color; borde punteado y «por
 * iniciar» con 0 %; al lado, la mini barra de los estados con el actual
 * marcado. En pisos y departamentos, cuántos ambientes hay en cada estado.
 */
export function currentStageHtml(task, states) {
    const current = task.cp_current;
    if (current) {
        const empty = !current.pct && !current.is_state;
        const text = current.is_state
            ? current.label
            : empty
            ? `${current.label} · ${_t("por iniciar")}`
            : `${current.label} ${Math.round(current.pct)} %`;
        const style = empty
            ? `border:1px dashed ${escapeText(current.color)};color:${escapeText(current.color)}`
            : `background-color:${escapeText(current.color)};color:#fff`;
        const steps = states
            .map((state) => {
                const on = state.code === current.code;
                return `<span class="o_cp_state_step${on ? " o_cp_state_on" : ""}" style="background-color:${escapeText(state.color)}" title="${escapeText(state.label)}"></span>`;
            })
            .join("");
        return `<span class="o_cp_current_badge" style="${style}">${escapeText(text)}</span><span class="o_cp_state_steps">${steps}</span>`;
    }
    const counts = task.cp_current_counts;
    if (counts) {
        const total = Object.values(counts).reduce((sum, value) => sum + value, 0);
        const parts = states
            .filter((state) => counts[state.code])
            .map((state) => {
                const width = Math.max(4, (100 * counts[state.code]) / total);
                return `<span class="o_cp_count_part" style="width:${width}%;background-color:${escapeText(state.color)}" title="${escapeText(`${state.label}: ${counts[state.code]}`)}"></span>`;
            })
            .join("");
        return `<span class="o_cp_count_bar" title="${escapeText(
            states.filter((state) => counts[state.code]).map((state) => `${state.label}: ${counts[state.code]}`).join(" · ")
        )}">${parts}</span>`;
    }
    return "";
}

/** Plazo: punto de color y texto («atrasada 3 d»); en los ancestros, el peor. */
export function scheduleHtml(task) {
    const current = task.cp_current;
    if (current && current.schedule) {
        const color = SCHEDULE_COLORS[current.schedule] || "#9e9e9e";
        return `<span class="o_cp_dot" style="background-color:${color}"></span>${escapeText(current.schedule_label || current.schedule_name)}`;
    }
    const worst = task.cp_worst;
    if (worst) {
        const color = SCHEDULE_COLORS[worst.state] || "#9e9e9e";
        const text = ["late", "risk"].includes(worst.state)
            ? `${worst.count} ${worst.name.toLowerCase()}`
            : worst.name;
        return `<span class="o_cp_dot" style="background-color:${color}"></span>${escapeText(text)}`;
    }
    return "";
}

/** Filas del selector «Ver»: el cronograma de Project, las partidas o todas. */
export function filterRows(ganttData, view) {
    // Las de Project, en el orden de su N°.
    const byNumber = ganttData.data
        .filter((row) => row.al_project_schedule)
        .sort((a, b) => a.al_number - b.al_number);
    const levels = ganttData.data.filter((row) => !row.al_project_schedule);
    if (view === "all") {
        return { ...ganttData, data: [...levels, ...byNumber] };
    }
    const data = view === "project" ? byNumber : levels;
    const ids = new Set(data.map((row) => String(row.id)));
    return {
        ...ganttData,
        data: data.map((row) => (row.parent && !ids.has(String(row.parent)) ? { ...row, parent: 0 } : row)),
        links: ganttData.links.filter((link) => ids.has(String(link.source)) && ids.has(String(link.target))),
    };
}

class ScheduleAction extends ScheduleCells(StartGuard(GanttAction)) {
    setup() {
        super.setup();
        const context = this.props.action?.context || {};
        this.schedule = useState({
            plans: [],
            planGroups: [],
            plansLoaded: false,
            planId: context.construction_plan_id || null,
            // Paquete 20, CR-160: una obra sin plan abre con sus tareas.
            siteId: context.construction_schedule_project_id || null,
            siteName: "",
            canLoadProject: false,
            contractNotice: "",
            // CR-161: «Ver» del modo «Tareas» y plazo del encabezado.
            view: "all",
            hasProjectSchedule: false,
            term: {},
            rows: context.construction_rows || (context.construction_schedule_project_id && !context.construction_plan_id ? "tasks" : "stages"),
            stages: [],
            stageTree: [],
            stageLabels: {},
            buttons: [],
            summary: null,
            load: null,
            // Columnas, anchos y paneles que dejó el usuario (CR-178).
            view_prefs: { ...DEFAULT_VIEW },
            showPanel: false,
            showLoad: false,
            panelByStage: false,
            weeks: {},
            // Etapa actual de los ambientes (paquete 1.15, M115-04).
            spaceStates: [],
            currentStages: [],
            onlyLate: false,
            loadMode: "compare",
            panelFull: false,
            terms: { details: _t("Módulos"), show_ml: true },
            // Paquete 1.29, M129-06: el selector de plan con búsqueda.
            pickerOpen: false,
            planSearch: "",
            projectLabel: _t("Obra"),
        });
        this.planPicker = useRef("planPicker");
        this.planSearchInput = useAutofocus({ refName: "planSearch" });
        useExternalListener(window, "click", (ev) => {
            if (this.schedule.pickerOpen && !this.planPicker.el?.contains(ev.target)) {
                this.schedule.pickerOpen = false;
            }
        }, { capture: true });
        this.summaryRequest = 0;
        this.onPanelResizeStart = this.onPanelResizeStart.bind(this);
    }

    // ------------------------------------------------------------------
    // Datos
    // ------------------------------------------------------------------
    async loadPlans() {
        const [result, buttons, , prefs] = await Promise.all([
            this.orm.call(PLAN, "get_schedule_plans", [this.schedule.planId || false]),
            this.orm.call(PLAN, "get_tree_actions", []),
            user.hasGroup("al_construction_planner.group_planner_plan_planner").then((allowed) => {
                this.schedule.canLoadProject = allowed;
            }),
            this.orm.call("project.project", "get_gantt_view", [VIEW_KEY]),
        ]);
        this.schedule.view_prefs = { ...DEFAULT_VIEW, ...prefs };
        this.schedule.showPanel = this.schedule.view_prefs.resources;
        this.schedule.showLoad = this.schedule.view_prefs.load;
        this.state.showWbs = this.schedule.view_prefs.showWbs;
        // CR-21: agrupados por obra, con versión y estado.
        this.schedule.planGroups = result.groups;
        this.schedule.projectLabel = result.project_label || this.schedule.projectLabel;
        this.schedule.plans = result.groups.flatMap((group) => group.plans);
        this.schedule.buttons = buttons;
        this.schedule.plansLoaded = true;
        const withoutPlan = this.schedule.siteId && !this.schedule.planId;
        this.selectPlan(
            withoutPlan
                ? null
                : this.schedule.plans.find((plan) => plan.id === result.plan_id) || this.schedule.plans[0]
        );
    }

    /** La obra que se ve: la del plan elegido o la que se abrió sin plan. */
    get siteId() {
        return this.currentPlan ? this.currentPlan.project_id[0] : this.schedule.siteId;
    }

    /** «Cargar desde Project» (CR-225): lo trabajado fuera vuelve a esta obra. */
    returnFromProject() {
        this.dialogs.add(ProjectLoadDialog, {
            siteId: this.siteId,
            onDone: () => status(this) !== "destroyed" && this.reloadInPlace(),
        });
    }

    /** «Cargar cronograma de Project»: al volver, se ve lo cargado. */
    async loadProjectSchedule() {
        const action = await this.orm.call("project.project", "action_construction_load_schedule", [
            [this.siteId],
        ]);
        await this.action.doAction(action, {
            onClose: async (infos) => {
                if (!infos?.construction_loaded || status(this) === "destroyed") {
                    return;
                }
                this.notification.add(
                    [
                        _t("Cronograma cargado: %(tasks)s tareas y %(links)s dependencias.", infos),
                        infos.baseline_change &&
                            _t("Se envió el cambio de línea base %s.", infos.baseline_change),
                    ].filter(Boolean).join(" "),
                    { type: "success" }
                );
                this.schedule.rows = "tasks";
                await this.reload();
            },
        });
    }

    selectPlan(plan) {
        this.schedule.planId = plan?.id || null;
        if (plan) {
            [this.schedule.siteId, this.schedule.siteName] = plan.project_id;
        }
        if (this.schedule.planId) {
            this.orm.call(PLAN, "remember_schedule_plan", [plan.id]);
            this.orm.call(PLAN, "get_tree_terms", [[plan.id]]).then((terms) => {
                this.schedule.terms = terms;
            });
        }
        // Una obra por cronograma; sin plan, ningún proyecto.
        this.state.selectedIds = this.siteId ? [this.siteId] : [-1];
        if (!this.schedule.planId && this.siteId) {
            this.schedule.rows = "tasks";
        }
        this.state.pinnedToProject = true;
        this.selection?.clear();
        this.schedule.summary = null;
    }

    async fetchData() {
        if (!this.schedule.plansLoaded) {
            await this.loadPlans();
        }
        await super.fetchData();
        await Promise.all([this.loadWeeklyLoad(), this.refreshSummary()]);
    }

    getOptions() {
        return {
            ...super.getOptions(),
            construction_schedule: true,
            construction_plan_id: this.schedule.planId,
            construction_rows: this.schedule.rows,
            construction_stages: this.schedule.stages,
            construction_current_stages: this.schedule.currentStages,
            construction_only_late: this.schedule.onlyLate,
        };
    }

    transformGanttData(ganttData, payload) {
        this.construction = payload.construction || {};
        const site = (payload.projects || []).find((project) => project.id === this.siteId);
        this.schedule.siteName = site?.name || this.schedule.siteName;
        this.schedule.stageLabels = this.construction.stage_labels || {};
        this.schedule.stageTree = this.construction.stage_tree || [];
        this.schedule.spaceStates = this.construction.space_states || [];
        this.schedule.contractNotice = this.construction.contract_notice || "";
        this.schedule.term = this.construction.term || {};
        this.schedule.weeks = this.construction.weeks || {};
        const hasSchedule = Boolean(this.construction.has_project_schedule);
        if (hasSchedule !== this.schedule.hasProjectSchedule || this.viewSite !== this.siteId) {
            // Con un cronograma cargado, se abre en él.
            this.viewSite = this.siteId;
            this.schedule.hasProjectSchedule = hasSchedule;
            this.schedule.view = hasSchedule ? "project" : "all";
        }
        if (this.construction.rows === "stages") {
            return buildStageRows(ganttData, payload);
        }
        const tasks = new Map((payload.tasks || []).map((task) => [task.id, task]));
        for (const row of ganttData.data) {
            const task = tasks.get(row.id);
            Object.assign(row, infoFields(task?.construction), baselineFields(task), task && {
                cp_preds: task.preds || "", cp_lock: task.cell_lock, cp_required: task.required_start,
                cp_start: task.start_is_inferred ? undefined : task.start, cp_end: task.end,
                cp_start_lock: task.start_lock || "", cp_kind: task.schedule_kind || "",
            });
        }
        return this.construction.single_schedule ? ganttData : filterRows(ganttData, this.schedule.view);
    }

    async loadWeeklyLoad() {
        // También con el panel cerrado: es el resumen de la barra inferior.
        if (!this.schedule.planId || !this.showAmounts) {
            this.schedule.load = null;
            return;
        }
        this.schedule.load = await this.orm.call(PLAN, "get_schedule_load", [
            [this.schedule.planId],
            this.schedule.stages,
        ]);
    }

    configSignature() {
        // Las columnas cambian con el modo de filas: hay que rehacer la instancia.
        return JSON.stringify([
            super.configSignature(),
            this.schedule.rows,
            this.schedule.hasProjectSchedule,
            this.schedule.weeks,
            this.schedule.view_prefs.columns,
        ]);
    }

    // ------------------------------------------------------------------
    // Diagrama
    // ------------------------------------------------------------------
    get showProjectBar() {
        return false;
    }

    get selectionEnabled() {
        return true;
    }

    /** El título va en la primera línea, con el plan y el plazo. */
    get display() {
        return { controlPanel: false };
    }

    get menuToolbar() {
        return true;
    }

    get headerTemplate() {
        return "al_construction_planner.ScheduleHeader";
    }

    get filterMenuTemplate() {
        return "al_construction_planner.ScheduleFilterMenu";
    }

    /** Después de «+ Tarea». */
    get createToolbarTemplate() {
        return "al_construction_planner.ScheduleLoadButton";
    }

    /** Después de «Exportar». */
    get exportToolbarTemplate() {
        return "al_construction_planner.ScheduleReturnButton";
    }

    get bottomPanelTemplate() {
        return "al_construction_planner.ScheduleBottom";
    }

    /** Las acciones aparecen con filas marcadas y un plan de recursos. */
    get showActionBar() {
        return Boolean(this.schedule.planId && this.state.selectionCount);
    }

    /** Volver a la pantalla de la que se vino (el título ya no tiene línea). */
    get previousScreen() {
        const crumbs = this.env.config.breadcrumbs || [];
        return crumbs.length > 1 ? crumbs[crumbs.length - 2] : null;
    }

    /** Sin el grupo de montos (v1.8, M18-10) no hay columnas ni totales en soles. */
    get showAmounts() {
        return this.construction?.show_amounts !== false;
    }

    // ------------------------------------------------------------------
    // Columnas (paquete 23, CR-178)
    // ------------------------------------------------------------------
    get columnPrefs() {
        const rows = this.schedule.rows;
        return { ...COLUMNS[rows], ...(this.schedule.view_prefs.columns[rows] || {}) };
    }

    get columnMenu() {
        const labels = {
            dates: _t("Días, Inicio y Fin"), numbers: _t("N° y Predecesoras"), amount: _t("Plan S/"),
            progress: _t("Avance"), who: _t("Quién"), current: _t("Etapa actual"), term: _t("Plazo"),
            users: _t("Asignadas a"), activity: _t("Actividades"),
        };
        const titles = { stages: _t("Columnas · Etapas"), tasks: _t("Columnas · Tareas") };
        return Object.keys(COLUMNS).map((rows) => {
            const prefs = { ...COLUMNS[rows], ...(this.schedule.view_prefs.columns[rows] || {}) };
            return {
                key: rows, label: titles[rows],
                items: Object.keys(COLUMNS[rows])
                    .filter((key) => key !== "amount" || this.showAmounts)
                    .map((key) => ({ key, label: labels[key], checked: prefs[key] })),
            };
        });
    }

    savePrefs(values) {
        this.schedule.view_prefs = { ...this.schedule.view_prefs, ...values };
        return this.orm.silent.call("project.project", "set_gantt_view", [VIEW_KEY, values]);
    }

    async toggleColumn(rows, column) {
        const columns = this.schedule.view_prefs.columns;
        const prefs = { ...COLUMNS[rows], ...(columns[rows] || {}) };
        // El ancho vuelve a ser el de las columnas que se ven.
        const gridWidth = { ...this.schedule.view_prefs.gridWidth };
        delete gridWidth[rows];
        await this.savePrefs({
            columns: { ...columns, [rows]: { ...prefs, [column]: !prefs[column] } }, gridWidth,
        });
        if (rows === this.schedule.rows) {
            this.rebuildGantt();
        }
    }

    /** Rehace el diagrama con los datos que ya están. */
    rebuildGantt() {
        this.destroyGantt();
        this.mountGantt();
    }

    async resetView() {
        await this.orm.silent.call("project.project", "set_gantt_view", [VIEW_KEY, null]);
        this.schedule.view_prefs = { ...DEFAULT_VIEW };
        this.schedule.showPanel = false;
        this.schedule.showLoad = false;
        await super.resetView();
    }

    async onToggleWbs() {
        this.savePrefs({ showWbs: !this.state.showWbs });
        await super.onToggleWbs();
    }

    planColumns() {
        const text = (value) => (value === undefined || value === null || value === false ? "" : value);
        return {
            cp_number: {
                name: "cp_number", label: _t("N°"), align: "right", width: 38, resize: true,
                template: (task) => `<span class="o_cp_calculated">${task.al_number || ""}</span>`,
            },
            cp_days: {
                name: "cp_days", label: _t("Días"), align: "right", width: 42, resize: true,
                template: (task) => this.cellHtml(task, "days", text(this.rowDays(task))),
            },
            cp_preds: {
                name: "cp_preds", label: _t("Predecesoras"), align: "left", width: 92, resize: true,
                template: (task) => this.cellHtml(task, "preds", task.cp_preds || ""),
            },
            cp_amount: {
                name: "cp_amount", label: _t("Plan S/"), align: "right", width: 68, resize: true,
                template: (task) => task.cp_amount === undefined || task.cp_amount === null || task.cp_amount === false
                    ? "" : this.fmt0(task.cp_amount),
            },
            cp_progress: {
                name: "cp_progress", label: _t("Avance"), align: "right", width: 54, resize: true,
                template: (task) => `${text(task.cp_progress) === "" ? task.al_progress_pct || 0 : task.cp_progress} %`,
            },
            cp_partner: {
                name: "cp_partner", label: _t("Quién"), align: "left", width: 112, resize: true,
                template: (task) => {
                    const alerts = task.cp_alerts || [];
                    const icon = alerts.length
                        ? `<i class="fa fa-exclamation-triangle text-warning me-1" title="${escapeText(alerts.join(" · "))}"></i>`
                        : "";
                    if (task.cp_stage && task.cp_unassigned) {
                        return `${icon}<span class="o_cp_unassigned">${escapeText(_t("Por asignar"))}</span>`;
                    }
                    const extra = task.cp_unit_state ? ` · ${task.cp_unit_state}` : "";
                    const who = escapeText((task.cp_partner || "") + extra);
                    return `${icon}<span title="${who}">${who}</span>`;
                },
            },
            cp_current: {
                name: "cp_current", label: _t("Etapa actual"), align: "left", width: 170, resize: true,
                template: (task) => currentStageHtml(task, this.schedule.spaceStates),
            },
            cp_schedule: {
                name: "cp_schedule", label: _t("Plazo"), align: "left", width: 120, resize: true,
                template: (task) => scheduleHtml(task),
            },
        };
    }

    /** Días hábiles de la fila; los de un resumen, los de sus fechas. */
    rowDays(task) {
        if (task.unscheduled || !task.start_date || !task.end_date) {
            return "";
        }
        if (this.schedule.rows === "tasks") {
            return task.al_days ?? "";
        }
        return task.al_days ?? countWorkDays(this.gantt, task.start_date, lastDay(task.end_date));
    }

    /** Columnas visibles, en su orden, con su ancho de lectura. */
    gridColumns() {
        const gantt = this.gantt;
        const prefs = this.columnPrefs;
        const base = Object.fromEntries(gantt.config.columns.map((column) => [column.name, column]));
        const own = this.planColumns();
        const stages = this.schedule.rows === "stages";
        const shortDate = gantt.date.date_to_str("%d/%m/%Y");
        // Las etapas son de días enteros y la librería guarda el fin como
        // exclusivo: la columna «Fin» muestra el último día de trabajo.
        const endText = (task) => task.end_date ? shortDate(stages ? lastDay(task.end_date) : task.end_date) : "";
        const fields = { start_date: "start", end_date: "end" };
        for (const [name, field] of Object.entries(fields)) {
            Object.assign(base[name], {
                align: "left", width: 84, min_width: 60,
                template: (task) => this.cellHtml(task, field, name === "end_date" ? endText(task)
                    : task.start_date ? shortDate(task.start_date) : ""),
            });
        }
        Object.assign(base.text, { width: stages ? 236 : 214, min_width: 120,
            template: (task) => `<span title="${escapeText(task.text)}">${escapeText(task.text)}</span>` });
        const numbers = this.showProjectColumns && prefs.numbers;
        const names = [
            "al_select", "wbs", numbers && "cp_number", "text",
            ...(prefs.dates ? ["cp_days", "start_date", "end_date", ...this.baselineColumns] : []),
            "al_slack_hours", numbers && "cp_preds", this.showAmounts && prefs.amount && "cp_amount",
            prefs.progress && "cp_progress", prefs.who && "cp_partner", stages && prefs.current && "cp_current",
            stages && prefs.term && "cp_schedule", !stages && prefs.users && "al_users",
            !stages && prefs.activity && "al_activity",
        ];
        return names.map((name) => name && (own[name] || base[name])).filter(Boolean);
    }

    /** «Fin base» y «Desvío» (ver schedule_baseline.js). */
    get baselineColumns() {
        return [];
    }

    /** Ancho de la grilla: el de sus columnas o el que dejó el usuario, sin
     * quitarle al diagrama su parte. */
    gridWidth(columns) {
        const total = columns.reduce((sum, column) => sum + column.width, 0) + 1;
        const available = this.containerRef.el?.clientWidth || 1280;
        const saved = this.schedule.view_prefs.gridWidth[this.schedule.rows];
        const limit = Math.floor(available * (1 - MIN_CHART_SHARE));
        return Math.min(saved || total, total, Math.max(limit, 200));
    }

    // ------------------------------------------------------------------
    // Semanas con número
    // ------------------------------------------------------------------
    /** Unidad «semana de la obra»: empieza el día de liquidación. */
    setupWeeks(gantt) {
        const first = toPlainDate(this.schedule.weeks.first);
        if (!first) {
            return;
        }
        const current = this.schedule.weeks.current;
        gantt.date.algantt_week_start = (date) => {
            const day = new Date(date.getFullYear(), date.getMonth(), date.getDate());
            return addDays(day, -((day.getDay() - first.getDay() + 7) % 7));
        };
        gantt.date.add_algantt_week = (date, count) => addDays(date, 7 * count);
        const week = {
            unit: "algantt_week", step: 1,
            format: (date) => {
                const number = this.weekNumber(date);
                return `<div class="o_cp_week_text">${
                    number > 0 ? `<b>${escapeText(_t("Sem %s", number))}</b><br/>` : ""}${weekText(date)}</div>`;
            },
            css: (date) => "o_cp_week" + (dateKey(date) === current ? " o_cp_week_current" : ""),
        };
        gantt.$algantt_levels = {
            week: { scales: [week], cellWidth: 76, scaleHeight: 36 },
            day: { ...ZOOM_LEVELS.day, scales: [{ ...week, format: (date) =>
                `<b>${escapeText(_t("Sem %s", this.weekNumber(date)))}</b> <span>${weekText(date)}</span>` },
                ZOOM_LEVELS.day.scales[1]], cellWidth: 26, scaleHeight: 36 },
            month: { ...ZOOM_LEVELS.month, scaleHeight: 36 },
            quarter: { ...ZOOM_LEVELS.quarter, scaleHeight: 36 },
        };
    }

    weekNumber(date) {
        const first = toPlainDate(this.schedule.weeks.first);
        return Math.round((date - first) / 604800000) + 1;
    }

    setupGantt() {
        super.setupGantt();
        const gantt = this.gantt;
        // La barra se suelta en el día, no en el inicio de la semana o del mes
        // de la escala; el servidor la lleva a días hábiles completos.
        gantt.config.round_dnd_dates = !this.showProjectColumns;
        gantt.config.row_height = 28;
        gantt.config.bar_height = 16;
        gantt.config.columns = this.gridColumns();
        const width = this.gridWidth(gantt.config.columns);
        gantt.config.grid_width = width;
        gantt.config.layout = scrollableGridLayout(width);
        gantt.config.layout.cols[0].min_width = 200;
        this.setupWeeks(gantt);
        applyZoom(gantt, this.state.zoom, false);
        const taskClass = gantt.templates.task_class;
        gantt.templates.task_class = (start, end, task) => {
            const classes = [taskClass ? taskClass(start, end, task) : ""];
            if (task.cp_stage) {
                classes.push(`o_cp_stage o_cp_stage_${task.cp_stage_key}`);
                if (task.cp_unassigned) {
                    classes.push("o_cp_stage_unassigned");
                }
                if (task.cp_blocked) {
                    classes.push("o_cp_stage_blocked");
                }
            } else if (task.al_project_schedule) {
                classes.push(gantt.hasChild(task.id) ? "o_cp_project_title" : "o_cp_project_task");
            }
            return classes.join(" ");
        };
        const taskText = gantt.templates.task_text;
        gantt.templates.task_text = (start, end, task) => {
            if (!task.cp_stage) {
                return taskText(start, end, task);
            }
            const parts = [task.cp_partner || ""];
            if (task.cp_progress) {
                parts.push(`${task.cp_progress} %`);
            }
            return escapeText(parts.filter(Boolean).join(" · "));
        };
        const tooltip = gantt.templates.tooltip_text;
        gantt.templates.tooltip_text = (start, end, task) => {
            if (!task.cp_stage) {
                return tooltip(start, end, task);
            }
            const format = gantt.date.date_to_str("%d/%m/%Y");
            const lines = [
                `<b>${escapeText(task.text)}</b>`,
                `${_t("Inicio")}: ${format(start)}`,
                `${_t("Fin")}: ${format(addDays(end, -1))}`,
                `${_t("Quién")}: ${escapeText(task.cp_partner || (task.cp_unassigned ? _t("Por asignar") : "—"))}`,
                ...(this.showAmounts ? [`${_t("Plan S/")}: ${formatAmount(task.cp_amount)}`] : []),
                `${_t("Avance")}: ${task.cp_progress || 0} %`,
                ...(task.cp_alerts || []).map((alert) => `<b>${escapeText(alert)}</b>`),
            ];
            return lines.join("<br/>");
        };
    }

    /** N°, Tarea, Días, Inicio, Fin y Predecesoras (CR-161, punto 7). */
    get showProjectColumns() {
        return this.schedule.rows === "tasks" && this.schedule.hasProjectSchedule;
    }

    get viewOptions() {
        return [
            { key: "project", label: _t("Cronograma de Project") },
            { key: "levels", label: _t("Partidas") },
            { key: "all", label: _t("Todas") },
        ].map((option) => ({ ...option, selected: option.key === this.schedule.view }));
    }

    async onViewChange(ev) {
        this.schedule.view = ev.target.value;
        await this.reload();
    }

    onChanged(result) {
        super.onChanged(result);
        if (result?.construction_term) {
            this.schedule.term = result.construction_term;
        }
    }

    editorOptions() {
        return {
            // Solo las barras de las etapas (no su avance, que sale de las líneas).
            canDragRow: (id, mode) =>
                isStageRow(id) && mode !== "progress" && !this.gantt.getTask(id).readonly,
        };
    }

    onGanttReady(gantt) {
        super.onGanttReady(gantt);
        const shade = () => {
            if (this.state.zoom !== "day") {
                shadeDaysOff(gantt);
            }
            markToday(gantt);
        };
        gantt.attachEvent("onGanttRender", shade);
        gantt.attachEvent("onGridResizeEnd", (before, after) => {
            this.savePrefs({ gridWidth: {
                ...this.schedule.view_prefs.gridWidth, [this.schedule.rows]: Math.round(after),
            } });
            return true;
        });
        gantt.render();
        gantt.attachEvent("onAfterTaskUpdate", (id, task) => {
            if (isStageRow(id)) {
                this.saveStage(id, task);
            }
            return true;
        });
        // Doble clic: la ficha de la etapa o de la tarea, no el formulario del
        // diagrama (que guarda tareas).
        gantt.attachEvent("onBeforeLightbox", (id) => {
            if (isStageGroupRow(id)) {
                return false;
            }
            if (isStageRow(id) || isTaskRow(id)) {
                this.openRow(id);
                return false;
            }
            return true;
        });
    }

    async saveStage(id, task) {
        const start = dateKey(task.start_date);
        const end = dateKey(new Date(task.end_date.getTime() - 1));
        this.state.saving = true;
        let result;
        try {
            result = await this.answered((kwargs) => this.orm.call(
                STAGE,
                "action_gantt_reschedule",
                [[rowNumber(id)], start, end],
                { chain: this.state.rescheduleChain, ...kwargs }
            ));
            if (this.isKept(result)) {
                return;
            }
            this.notifyStage(result);
            this.state.lastSavedAt = new Date().toLocaleTimeString();
        } catch (error) {
            this.notification.add(
                error?.data?.message || error?.message || _t("No se pudo mover la etapa."),
                { type: "danger" }
            );
        } finally {
            this.state.saving = false;
            await this.reload();
            if (this.isKept(result)) {
                this.showKept(result);
            }
        }
    }

    notifyStage(result) {
        const notified = result.notified || [];
        const text = notified.length
            ? _t(
                  "Etapa movida: %s línea(s) con nueva fecha de necesidad. Aviso a Logística: %s.",
                  result.lines,
                  notified.join(", ")
              )
            : _t("Etapa movida: %s línea(s) con nueva fecha de necesidad.", result.lines);
        this.notification.add([result.notice, text, result.deviation].filter(Boolean).join(" "), {
            type: notified.length || result.deviation ? "warning" : "success",
        });
    }

    openRow(id) {
        if (isTaskRow(id)) {
            this.openTaskForm(rowNumber(id));
            return;
        }
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: STAGE,
                res_id: rowNumber(id),
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => {
                if (status(this) !== "destroyed") {
                    this.reload().catch(() => {});
                }
            } }
        );
    }

    buildContextActions(taskId, task) {
        if (isStageGroupRow(taskId)) {
            return [];
        }
        if (isStageRow(taskId)) {
            return [
                {
                    label: _t("Abrir etapa"),
                    icon: "fa-external-link",
                    run: () => this.openRow(taskId),
                },
            ];
        }
        if (isTaskRow(taskId)) {
            return [
                {
                    label: _t("Abrir en Odoo"),
                    icon: "fa-external-link",
                    run: () => this.openRow(taskId),
                },
            ];
        }
        return super.buildContextActions(taskId, task);
    }

    // ------------------------------------------------------------------
    // Selección y acciones
    // ------------------------------------------------------------------
    /**
     * La selección en el formato de los asistentes: tareas marcadas (las
     * etapas aportan su ambiente) y etapas. Marcar una tarea entera son todas
     * las etapas, salvo que el filtro de etapa esté puesto.
     */
    selectionPayload() {
        const taskIds = new Set();
        const stages = new Set();
        let allStages = false;
        for (const id of this.selection?.topIds || []) {
            if (isStageGroupRow(id)) {
                // Etapa padre marcada: su ambiente con todas sus sub etapas.
                if (this.gantt?.isTaskExists(id)) {
                    const row = this.gantt.getTask(id);
                    taskIds.add(row.cp_space_task_id);
                    for (const code of row.cp_group_stages || []) {
                        stages.add(code);
                    }
                }
                continue;
            }
            if (isStageRow(id)) {
                if (this.gantt?.isTaskExists(id)) {
                    const row = this.gantt.getTask(id);
                    taskIds.add(row.cp_space_task_id);
                    stages.add(row.cp_stage_key);
                }
                continue;
            }
            const number = isTaskRow(id) ? rowNumber(id) : /^\d+$/.test(id) ? Number(id) : null;
            if (number) {
                taskIds.add(number);
                allStages = true;
            }
        }
        let stageList = [...stages];
        if (this.schedule.stages.length) {
            // El filtro de etapas acota lo marcado (o todas las del filtro si se
            // marcó la tarea entera).
            stageList = stageList.length && !allStages
                ? stageList.filter((code) => this.schedule.stages.includes(code))
                : [...this.schedule.stages];
        } else if (allStages) {
            stageList = [];
        }
        return { taskIds: [...taskIds], stages: stageList };
    }

    onSelectionChange() {
        const count = this.selection.size;
        // Con la primera fila se abren sus recursos, salvo que el usuario los
        // haya cerrado en esta sesión.
        if (count && !this.lastCount && !this.schedule.showPanel && this.schedule.planId) {
            let closed = false;
            try {
                closed = Boolean(window.sessionStorage.getItem(CLOSED_KEY));
            } catch {
                // Sin almacenamiento del navegador.
            }
            this.schedule.showPanel = !closed;
        }
        this.lastCount = count;
        this.refreshSummary();
    }

    async refreshSummary() {
        const request = ++this.summaryRequest;
        const { taskIds, stages } = this.selectionPayload();
        if (!this.schedule.planId || !taskIds.length) {
            this.schedule.summary = null;
            return;
        }
        const summary = await this.orm.call(PLAN, "get_selection_summary", [
            [this.schedule.planId],
            taskIds.map(String),
            stages.length ? { stages } : {},
        ]);
        if (request === this.summaryRequest) {
            this.schedule.summary = summary.empty ? null : summary;
        }
    }

    get extraToolbarButtons() {
        // «Insumo-producto» va en la barra inferior: también sirve sin filas.
        return this.schedule.buttons.map((button) => ({
            key: button.xmlid,
            label: SHORT_LABELS[button.xmlid] ? String(SHORT_LABELS[button.xmlid]) : button.name,
            group: button.group,
            groupLabel: button.group_label,
            title: button.name,
            run: () => this.runPlanAction(button.xmlid),
        }));
    }

    /** Matriz insumo-producto (M18-04) con la selección y el filtro de etapas. */
    async openIoMatrix() {
        const { taskIds, stages } = this.selectionPayload();
        await this.action.doAction({
            type: "ir.actions.client",
            tag: "al_construction_planner.io_matrix",
            name: _t("Insumo-producto"),
            context: {
                construction_plan_id: this.schedule.planId,
                construction_selection_keys: taskIds.length ? taskIds.map(String) : ["p"],
                construction_filters: { stages: stages.length ? stages : this.schedule.stages },
            },
        });
    }

    togglePanelByStage() {
        this.schedule.panelByStage = !this.schedule.panelByStage;
    }

    // ------------------------------------------------------------------
    // Paneles de abajo (paquete 23, CR-178)
    // ------------------------------------------------------------------
    /** Columnas completas (contrata, cantidad, ejecutado y saldo): cuando
     * «Recursos de la selección» tiene toda la pantalla o todo el ancho. */
    get panelWide() {
        return this.schedule.panelFull || !this.loadVisible;
    }

    get loadVisible() {
        return this.schedule.showLoad && this.showAmounts && Boolean(this.schedule.planId);
    }

    get panelVisible() {
        return this.schedule.showPanel && Boolean(this.schedule.planId);
    }

    get selectionTitle() {
        const ids = this.selection?.topIds || [];
        return ids.length === 1 && this.gantt?.isTaskExists(ids[0])
            ? this.gantt.getTask(ids[0]).text
            : _t("%s filas marcadas", ids.length);
    }

    togglePanelFull() {
        this.schedule.panelFull = !this.schedule.panelFull;
    }

    /** Borde de arriba arrastrable: los paneles crecen hacia el diagrama. */
    onPanelResizeStart(event) {
        if (event.button !== 0) {
            return;
        }
        event.preventDefault();
        const startY = event.clientY;
        const startHeight = this.schedule.view_prefs.panelHeight;
        const limit = Math.max(PANEL_MIN_HEIGHT, Math.round(window.innerHeight * 0.6));
        const height = (moveEvent) =>
            Math.min(limit, Math.max(PANEL_MIN_HEIGHT, Math.round(startHeight + startY - moveEvent.clientY)));
        const onMove = (moveEvent) => {
            this.schedule.view_prefs.panelHeight = height(moveEvent);
        };
        const onUp = (upEvent) => {
            window.removeEventListener("mousemove", onMove);
            window.removeEventListener("mouseup", onUp);
            this.savePrefs({ panelHeight: height(upEvent) });
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
    }

    async runPlanAction(xmlid) {
        const { taskIds, stages } = this.selectionPayload();
        await this.action.doAction(xmlid, {
            additionalContext: {
                active_model: PLAN,
                active_id: this.schedule.planId,
                default_plan_id: this.schedule.planId,
                construction_selection_keys: taskIds.map(String),
                construction_selection_task_ids: taskIds,
                construction_selection_project: false,
                construction_selection_stages: stages,
            },
            onClose: () => {
                if (status(this) !== "destroyed") {
                    this.reload().catch(() => {});
                }
            },
        });
    }

    // ------------------------------------------------------------------
    // Barra propia
    // ------------------------------------------------------------------
    stageState(node) {
        return stageNodeState(node, this.schedule.stages);
    }

    get currentPlan() {
        return this.schedule.plans.find((plan) => plan.id === this.schedule.planId);
    }

    get currentPlanTitle() {
        return this.currentPlan?.title || this.currentPlan?.label || (this.schedule.siteId
            ? [this.schedule.siteName, _t("Sin plan de recursos")].filter(Boolean).join(" · ") : "");
    }

    /** Ayuda de «Fin programado»: el texto completo del plazo. */
    get termFinishTitle() {
        const { finish, excess } = this.schedule.term;
        const text = _t("Fin programado %s", finish);
        if (!excess) {
            return text;
        }
        return `${text}. ${excess === 1
            ? _t("Supera el plazo contractual en 1 día calendario")
            : _t("Supera el plazo contractual en %s días calendario", excess)}`;
    }

    get currentStageSummary() {
        const names = this.schedule.spaceStates
            .filter((state) => this.schedule.currentStages.includes(state.code))
            .map((state) => state.label);
        return !names.length ? _t("Todas") : names.length === 1 ? names[0] : String(names.length);
    }

    get loadHelp() {
        const { green, amber } = this.schedule.load.thresholds;
        if (this.construction.single_schedule) {
            return _t(
                "Planificado: el monto de cada partida o subpartida repartido entre sus días hábiles. Ejecutado: los avances validados, por su fecha. Plan a hoy: los días hábiles hasta hoy, incluido. En «Plan vs ejecutado», lo ejecutado arriba y «de» lo planificado de la semana abajo: verde desde %(green)s %, ámbar desde %(amber)s % y rojo debajo. Las semanas futuras muestran solo lo planificado.",
                { green, amber }
            );
        }
        return _t(
            "Planificado: el monto de cada etapa repartido entre sus días hábiles. Ejecutado: los avances validados, por su fecha. Plan a hoy: los días hábiles hasta hoy, incluido. En «Plan vs ejecutado», lo ejecutado arriba y «de» lo planificado de la semana abajo: verde desde %(green)s %, ámbar desde %(amber)s % y rojo debajo. Las semanas futuras muestran solo lo planificado.",
            { green, amber }
        );
    }

    get planSearchPlaceholder() {
        return _t("Buscar %(project)s o plan", { project: this.schedule.projectLabel.toLowerCase() });
    }

    /** Grupos por obra con los planes que casan con lo escrito (obra o número). */
    get filteredPlanGroups() {
        const words = (this.schedule.planSearch || "").toLowerCase().split(/\s+/).filter(Boolean);
        if (!words.length) {
            return this.schedule.planGroups;
        }
        return this.schedule.planGroups.map((group) => ({
            ...group,
            plans: group.plans.filter((plan) => {
                const text = `${group.project} ${plan.label}`.toLowerCase();
                return words.every((word) => text.includes(word));
            }),
        })).filter((group) => group.plans.length);
    }

    togglePlanPicker() {
        this.schedule.pickerOpen = !this.schedule.pickerOpen;
        this.schedule.planSearch = "";
    }

    onPlanSearchKeydown(ev) {
        if (ev.key === "Escape") {
            this.schedule.pickerOpen = false;
        } else if (ev.key === "Enter") {
            const plan = this.filteredPlanGroups[0]?.plans[0];
            if (plan) {
                this.pickPlan(plan);
            }
        }
    }

    /** El plan que se ve; de una obra sin plan (`id` falso), la obra. */
    isPicked(plan) {
        return (plan.id || null) === this.schedule.planId && plan.project_id[0] === this.siteId;
    }

    async pickPlan(plan) {
        this.schedule.pickerOpen = false;
        if (this.isPicked(plan)) {
            return;
        }
        this.selectPlan(plan);
        await this.reload();
    }

    async onRowsChange(rows) {
        if (rows === this.schedule.rows) {
            return;
        }
        this.schedule.rows = rows;
        this.selection?.clear();
        await this.reload();
    }

    /** Filtro de etapas en árbol: la etapa padre marca o desmarca sus sub etapas. */
    async toggleStage(node) {
        this.schedule.stages = toggleStageNode(node, this.schedule.stages);
        await this.reload();
    }

    async clearStages() {
        this.schedule.stages = [];
        await this.reload();
    }

    // ------------------------------------------------------------------
    // Filtros de la etapa actual (paquete 1.15, M115-04)
    // ------------------------------------------------------------------
    /** Cuántos filtros hay puestos (el botón «Filtros» lo muestra). */
    get activeFilterCount() {
        return super.activeFilterCount + (this.schedule.stages.length ? 1 : 0) +
            (this.schedule.currentStages.length ? 1 : 0) + (this.schedule.onlyLate ? 1 : 0);
    }

    /** El filtro de etapas no oculta filas de una selección: la acota. */
    get hasHiddenRows() {
        return Boolean(super.activeFilterCount || this.schedule.currentStages.length || this.schedule.onlyLate);
    }

    async clearFilters() {
        this.schedule.stages = [];
        this.schedule.currentStages = [];
        this.schedule.onlyLate = false;
        await super.clearFilters();
    }

    async toggleCurrentStage(code) {
        const codes = new Set(this.schedule.currentStages);
        if (codes.has(code)) {
            codes.delete(code);
        } else {
            codes.add(code);
        }
        this.schedule.currentStages = [...codes];
        await this.reload();
    }

    async toggleOnlyLate() {
        this.schedule.onlyLate = !this.schedule.onlyLate;
        await this.reload();
    }

    togglePanel() {
        this.schedule.showPanel = !this.schedule.showPanel;
        this.schedule.panelFull = false;
        try {
            window.sessionStorage.setItem(CLOSED_KEY, this.schedule.showPanel ? "" : "1");
        } catch {
            // Sin almacenamiento del navegador: se abrirá con la próxima fila.
        }
        this.savePrefs({ resources: this.schedule.showPanel });
    }

    toggleLoad() {
        this.schedule.showLoad = !this.schedule.showLoad;
        this.savePrefs({ load: this.schedule.showLoad });
    }

    // ------------------------------------------------------------------
    // Formato
    // ------------------------------------------------------------------
    fmt(value) {
        return formatAmount(value);
    }

    pct(value) {
        return `${Math.round((value || 0) * 1000) / 10} %`;
    }

    resourceProgress(resource) {
        if (!["contract", "labor"].includes(resource.resource_type) || !resource.qty) {
            return "—";
        }
        return this.pct(resource.executed / resource.qty);
    }

    // ------------------------------------------------------------------
    // Carga semanal (paquete 1.15, M115-06)
    // ------------------------------------------------------------------
    /** Montos sin decimales. */
    fmt0(value) {
        return formatFloat(Math.round(value || 0), { digits: [16, 0] });
    }

    /** «Sem 3» y su rango: los mismos del diagrama. */
    weekLabel(index) {
        const number = this.schedule.load.week_numbers[index];
        return number > 0 ? _t("Sem %s", number) : "";
    }

    weekRange(index) {
        return weekText(toPlainDate(this.schedule.load.weeks[index]));
    }

    /** Filas de la carga: una por etapa y por quién la hace; con varios en la
     * misma etapa, antes su subtotal. */
    get loadRows() {
        const rows = [];
        for (const group of this.schedule.load.groups) {
            const many = group.rows.length > 1;
            if (many) {
                rows.push({ key: `g${group.stage}`, item: group, stage: group.stage, title: group.stage_label, group: true });
            }
            group.rows.forEach((row, index) => rows.push({
                key: `${group.stage}-${index}`, item: row, stage: group.stage,
                title: many ? "" : group.stage_label, who: row.label, unassigned: row.unassigned, child: many,
            }));
        }
        return rows;
    }

    /** Lo planificado con que se compara la semana: la actual, hasta hoy. */
    weekTarget(item, index) {
        return index === this.schedule.load.current_week ? item.plan_this_week : item.values[index];
    }

    cellTitle(item, index) {
        const planned = this.weekTarget(item, index);
        const done = item.executed[index];
        const text = _t("Ejecutado S/ %(done)s de S/ %(planned)s planificado", {
            done: this.fmt(done), planned: this.fmt(planned) });
        const pct = planned ? ` · ${this.loadPct(done, planned)}` : "";
        return index === this.schedule.load.current_week ? `${text} ${_t("hasta hoy")}${pct}` : text + pct;
    }

    /** Ayuda de cada total: la diferencia entre lo ejecutado y el plan. */
    diffTitle(value) {
        return value === false ? "" : _t("Diferencia ejecutado − plan: S/ %s", this.fmt(value));
    }

    loadPct(done, planned) {
        return planned ? `${Math.round((100 * (done || 0)) / planned)} %` : "";
    }

    /** Verde, ámbar o rojo según los umbrales de Ajustes. */
    loadClass(done, planned) {
        if (!planned) {
            return "";
        }
        const pct = (100 * (done || 0)) / planned;
        const { green, amber } = this.schedule.load.thresholds;
        return pct >= green ? "o_cp_load_good" : pct >= amber ? "o_cp_load_warn" : "o_cp_load_bad";
    }

    get loadTotals() {
        const load = this.schedule.load;
        return {
            values: load.totals,
            executed: load.executed_totals,
            total: load.total,
            plan_to_date: load.plan_to_date,
            executed_total: load.executed_total,
            pct: load.pct,
            plan_this_week: load.plan_this_week,
        };
    }

    setLoadMode(mode) {
        this.schedule.loadMode = mode;
    }
}

/** La línea base se apoya en todo lo anterior (ver schedule_baseline.js). */
export class ConstructionScheduleAction extends ScheduleBaseline(SingleSchedule(ScheduleAction)) {}

registry.category("actions").add("al_construction_planner.schedule", ConstructionScheduleAction);
