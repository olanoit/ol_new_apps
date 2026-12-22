/** @odoo-module **/

/**
 * Inicio de la aplicación (P-01) con la cartera de obras (paquete 7 de
 * CREVAL, CR-59) y los pendientes por área (CR-65).
 *
 * El servidor (`construction.planner.home.get_home_data`) trae cada obra con
 * su etapa, favorita, fechas y, si está el puente de ventas, sus indicadores
 * (los mismos de la ficha) con sus señales y semáforo (paquete 23, CR-177).
 * Paquete 23, CR-175: una tabla con la fila fija «Total cartera» y una fila por
 * obra; en cada celda, lo ejecutado arriba y lo presupuestado debajo.
 * Pestañas, filtros, orden y totales se resuelven aquí; el orden elegido se recuerda por usuario en el navegador. Sin
 * indicadores (sin el puente de ventas) queda la tabla de planes de P-01.
 */
import { Component, onMounted, onWillStart, onWillUnmount, status, useRef, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useSetupAction } from "@web/search/action_hook";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { formatFloat } from "@web/core/utils/numbers";
import {
    INDICATOR_BLOCKS,
    formatIndex,
    formatIndicator,
    indicatorClass,
    indicatorHelp,
    monthName,
    toneClass,
} from "@al_construction_planner/core/indicator_blocks";
import { ConstructionPendingStrip } from "@al_construction_planner/home/pending_strip";
import { PlanningStrip } from "@al_construction_planner/planning_parts/planning_parts";

const HOME = "construction.planner.home";
const STATE_BADGES = {
    draft: "text-bg-secondary",
    to_approve: "text-bg-warning",
    approved: "text-bg-info",
    in_progress: "text-bg-success",
    closed: "text-bg-dark",
};
/** Color de la etapa de la obra en su fila. */
const STAGE_BADGES = {
    planning: "text-bg-secondary",
    execution: "text-bg-success",
    postsale: "text-bg-dark",
};
const TABS = [
    { key: "planning", label: _t("En planificación") },
    { key: "execution", label: _t("En ejecución") },
    { key: "postsale", label: _t("Postventa") },
    { key: "all", label: _t("Todas") },
];
const INDEXES = [
    { key: "cpi", label: "CPI", help: _t("Índice de desempeño del costo: valor ganado ÷ costo ejecutado") },
    { key: "spi", label: "SPI", help: _t("Índice de desempeño del plazo: valor ganado ÷ costo programado a hoy") },
];
/** Una obra vencida va antes que cualquier fin estimado («Más atrasadas»). */
const OVERDUE_FIRST = 1e6;

function lateness(work) {
    if (!work.indicators) {
        return -1e9;
    }
    const { overdue_days: overdue, days_late: late } = work.indicators;
    return overdue ? OVERDUE_FIRST + overdue : late || 0;
}

/** Opciones de «⇅ Ordenar»: clave → (obra) → valor; `desc` de mayor a menor. */
const SORTS = [
    { key: "late", label: _t("Más atrasadas"), desc: true, value: lateness },
    { key: "invoiced", label: _t("Mayor facturación"), desc: true, value: (w) => w.indicators?.invoiced || 0 },
    { key: "sale", label: _t("Mayor venta"), desc: true, value: (w) => w.indicators?.budget?.close_sale || 0 },
    { key: "to_value", label: _t("Mayor por valorizar"), desc: true, value: (w) => w.indicators?.executed?.to_value || 0 },
    { key: "margin", label: _t("Menor margen"), desc: false, value: (w) => w.indicators?.executed?.close_margin_pct ?? 1e9 },
    { key: "start", label: _t("Fecha de inicio"), desc: false, value: (w) => w.date_start || "9999" },
    { key: "end", label: _t("Fecha de fin más próxima"), desc: false, value: (w) => w.date_end || "9999" },
    { key: "name", label: _t("Nombre"), desc: false, value: (w) => (w.project_name || "").toLowerCase() },
];

function sum(works, getter) {
    return works.reduce((total, work) => total + (getter(work) || 0), 0);
}

export class ConstructionPlannerHome extends Component {
    static template = "al_construction_planner.Home";
    static components = { ConstructionPendingStrip, Dropdown, DropdownItem, PlanningStrip };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.tabs = TABS;
        this.sorts = SORTS;
        this.indexes = INDEXES;
        this.sortKey = `al_construction_planner.home_sort.${user.userId}`;
        let sort = "name";
        try {
            sort = browser.localStorage.getItem(this.sortKey) || "name";
        } catch {
            // Sin almacenamiento del navegador: orden por nombre.
        }
        this.state = useState({
            data: null,
            loading: false,
            tab: "execution",
            favorites: false,
            mine: false,
            red: false,
            // Al volver desde una obra o un pendiente queda como estaba.
            ...this.props.state?.home,
            sort,
            month: false,
            menuYear: new Date().getFullYear(),
            pendingLoading: false,
        });
        this.root = useRef("root");
        useSetupAction({
            getLocalState: () => {
                const { tab, favorites, mine, red } = this.state;
                return { home: { tab, favorites, mine, red } };
            },
        });
        const observer = new ResizeObserver(() => {
            const el = this.root.el;
            el?.style.setProperty("--o-cp-home-width", `${el.clientWidth}px`);
        });
        onMounted(() => observer.observe(this.root.el));
        onWillUnmount(() => observer.disconnect());
        onWillStart(() => this.load());
    }

    async load() {
        this.state.loading = true;
        try {
            const data = await this.orm.call(HOME, "get_home_data", [], {
                month: this.state.month || false,
                defer: true,
            });
            // Lo que llega aparte (pendientes y franjas) se queda a la vista
            // mientras se actualiza: así la tabla no se mueve.
            const previous = this.state.data;
            if (previous) {
                data.pending = data.pending || previous.pending;
                const bands = new Map(previous.works.map((work) => [work.project_id, work.bands]));
                for (const work of data.works) {
                    work.bands = work.bands?.length ? work.bands : bands.get(work.project_id) || [];
                }
            }
            this.state.data = data;
            this.state.month = data.month;
        } finally {
            this.state.loading = false;
        }
        this.loadDeferred();
    }

    /**
     * Paquete 1.28, M128-13: los pendientes y las franjas de cada obra llegan
     * en llamadas aparte, en paralelo, sin demorar la cartera. Si mientras
     * tanto se recargó la pantalla, la respuesta vieja se descarta.
     */
    loadDeferred() {
        const data = this.state.data;
        const current = () => status(this) !== "destroyed" && this.state.data === data;
        this.state.pendingLoading = true;
        const pending = this.orm.call(HOME, "get_home_pending", []).then((items) => {
            if (current()) {
                data.pending = items;
            }
        });
        pending.finally(() => {
            if (current()) {
                this.state.pendingLoading = false;
            }
        }).catch(() => {});
        const bands = this.orm.call(HOME, "get_home_bands", []).then((byProject) => {
            if (current()) {
                for (const work of data.works) {
                    work.bands = byProject[work.project_id] || [];
                }
            }
        });
        // Paquete 1.30, M130-01: estado de la planificación de las obras por
        // planificar.
        const unplanned = data.unplanned || [];
        const planning = unplanned.length ? this.orm.call(
            HOME, "get_home_planning", [unplanned.map((work) => work.project_id)]
        ).then((byProject) => {
            if (current()) {
                for (const work of unplanned) {
                    work.planning = byProject[work.project_id] || false;
                }
            }
        }) : Promise.resolve();
        return Promise.allSettled([pending, bands, planning]);
    }

    // ------------------------------------------------------------------
    // Cartera
    // ------------------------------------------------------------------
    get works() {
        return this.state.data?.works || [];
    }

    get unplanned() {
        return this.state.data?.unplanned || [];
    }

    get hasIndicators() {
        return this.works.some((work) => work.indicators);
    }

    get showAmounts() {
        return this.state.data?.show_amounts;
    }

    /** Obras con plan y sin plan (estas solo en «En planificación»). */
    get allWorks() {
        return [...this.works, ...this.unplanned.map((work) => ({ ...work, unplanned: true }))];
    }

    tabCount(tab) {
        return this.allWorks.filter((work) => tab === "all" || work.stage === tab).length;
    }

    get filteredWorks() {
        const { tab, favorites, mine, red } = this.state;
        return this.works.filter(
            (work) =>
                (tab === "all" || work.stage === tab) &&
                (!favorites || work.is_favorite) &&
                (!mine || work.mine) &&
                (!red || work.indicators?.light === "red")
        );
    }

    get sortedWorks() {
        const sort = SORTS.find((s) => s.key === this.state.sort) || SORTS.at(-1);
        return [...this.filteredWorks].sort((a, b) => {
            if (a.is_favorite !== b.is_favorite) {
                return a.is_favorite ? -1 : 1;
            }
            const va = sort.value(a);
            const vb = sort.value(b);
            if (va === vb) {
                return (a.project_name || "").localeCompare(b.project_name || "");
            }
            const order = va < vb ? -1 : 1;
            return sort.desc ? -order : order;
        });
    }

    get filteredUnplanned() {
        const { tab, favorites, mine, red } = this.state;
        if (red || !["planning", "all"].includes(tab)) {
            return [];
        }
        return this.unplanned.filter((work) => (!favorites || work.is_favorite) && (!mine || work.mine));
    }

    get sortLabel() {
        return SORTS.find((s) => s.key === this.state.sort)?.label || "";
    }

    setTab(tab) {
        this.state.tab = tab;
    }

    toggleFilter(name) {
        this.state[name] = !this.state[name];
    }

    setSort(key) {
        this.state.sort = key;
        try {
            browser.localStorage.setItem(this.sortKey, key);
        } catch {
            // Sin almacenamiento: el orden vale para esta visita.
        }
    }

    // ------------------------------------------------------------------
    // Encabezado de la tabla (CR-175)
    // ------------------------------------------------------------------
    /** Bloques con sus columnas; sin «Ve montos», solo porcentajes. */
    get blocks() {
        return INDICATOR_BLOCKS.map((block) => ({
            ...block,
            items: block.items.filter((item) => item.pct || this.showAmounts),
        })).filter((block) => block.items.length);
    }

    get columnCount() {
        return 1 + sum(this.blocks, (block) => block.items.length) + INDEXES.length;
    }

    /** Hoy como dd/mm/aaaa. */
    get todayText() {
        return (this.state.data?.today || "").split("-").reverse().join("/");
    }

    blockPeriod(block) {
        return {
            today: _t("Acumulado de la obra al %s", this.todayText),
            progress: _t("Acumulado de la obra al %s", this.todayText),
            month: _t("Solo lo de ese mes"),
            close: _t("Obra completa"),
        }[block.key];
    }

    get monthTitle() {
        return this.state.month ? monthName(this.state.month) : "";
    }

    /** Meses del año elegido en el menú del bloque «Mes». */
    get menuMonths() {
        return Array.from({ length: 12 }, (_, index) => {
            const value = `${this.state.menuYear}-${String(index + 1).padStart(2, "0")}-01`;
            return { value, label: monthName(value).split(" ")[0] };
        });
    }

    openMonthMenu() {
        this.state.menuYear = Number((this.state.month || "").slice(0, 4)) || new Date().getFullYear();
    }

    moveMenuYear(step) {
        this.state.menuYear += step;
    }

    async setMonth(month) {
        if (month !== this.state.month) {
            this.state.month = month;
            await this.load();
        }
    }

    get unitText() {
        const reading = _t(
            "En cada celda, arriba lo ejecutado y debajo, en gris, lo presupuestado para el mismo periodo."
        );
        return this.showAmounts
            ? _t("Miles de %(currency)s, sin IGV. %(reading)s", {
                  currency: this.works[0]?.currency_symbol || "",
                  reading,
              })
            : reading;
    }

    /** «4 obras en ejecución»: las que suma el total. */
    get totalCount() {
        const count = this.filteredWorks.filter((work) => work.indicators).length;
        const works = count === 1 ? _t("1 obra") : _t("%s obras", count);
        const stage = {
            planning: _t("en planificación"),
            execution: _t("en ejecución"),
            postsale: _t("en postventa"),
        }[this.state.tab];
        return stage ? `${works} ${stage}` : works;
    }

    /** Total de la cartera: lo que respetan pestaña y filtros. */
    get totals() {
        const works = this.filteredWorks.filter((work) => work.indicators);
        const side = (name) => {
            const get = (key) => (w) => w.indicators[name][key];
            const sale = sum(works, get("sale"));
            const cost = sum(works, get("cost"));
            const closeSale = sum(works, get("close_sale"));
            // Avance y valorizado: ponderados por la venta; sin montos (sin
            // «Ve montos»), el promedio simple.
            const weighted = (key) => {
                if (closeSale) {
                    return sum(works, (w) => (w.indicators[name][key] || 0) * (w.indicators[name].close_sale || 0)) / closeSale;
                }
                return works.length ? sum(works, (w) => w.indicators[name][key]) / works.length : false;
            };
            const closeCost =
                name === "budget" ? sum(works, (w) => w.indicators.bac) : sum(works, (w) => w.indicators.eac);
            return {
                sale,
                cost,
                margin: sale - cost,
                margin_pct: sale ? (sale - cost) / sale : false,
                physical: weighted("physical"),
                valued: weighted("valued"),
                to_value: sum(works, get("to_value")),
                month_valuation: sum(works, get("month_valuation")),
                month_cost: sum(works, get("month_cost")),
                month_margin: sum(works, get("month_margin")),
                close_sale: closeSale,
                close_margin_pct: closeSale ? (closeSale - closeCost) / closeSale : false,
            };
        };
        const budget = side("budget");
        const executed = side("executed");
        if (!this.showAmounts) {
            for (const values of [budget, executed]) {
                for (const key of ["sale", "cost", "margin", "to_value", "month_valuation", "month_cost", "month_margin", "close_sale"]) {
                    values[key] = false;
                }
                values.margin_pct = false;
                values.close_margin_pct = false;
            }
        }
        return { budget, executed, thresholds: this.state.data?.thresholds };
    }

    // ------------------------------------------------------------------
    // Fila de la obra
    // ------------------------------------------------------------------
    /** Celdas de una fila (la obra o el total): {executed, budget, tone, help}. */
    cell(values, item) {
        const executed = values?.executed?.[item.key];
        const budget = values?.budget?.[item.key];
        return {
            executed: formatIndicator(item, executed),
            budget: item.single ? "" : formatIndicator(item, budget),
            tone: indicatorClass(item, budget, executed, values?.thresholds),
            help: indicatorHelp(item, executed),
            budgetHelp: indicatorHelp(item, budget),
        };
    }

    index(work, key) {
        return formatIndex(work.indicators?.[key]);
    }

    indexClass(work, key) {
        return toneClass(work.indicators?.lights?.[key]);
    }

    signalClass(signal) {
        return `o_cp_signal_${signal.key} ${toneClass(signal.tone)}`;
    }

    lightLabel(light) {
        return {
            red: _t("Semáforo: rojo"),
            amber: _t("Semáforo: ámbar"),
            green: _t("Semáforo: verde"),
        }[light] || _t("Semáforo: sin medir");
    }

    /** Pantallas del menú «⋯» de la obra, según el acceso del usuario. */
    workMenu(work) {
        const { has_schedule: schedule, has_schedule_report: report } = this.state.data;
        return [
            { key: "sheet", label: _t("Ficha de la obra"), show: Boolean(work.indicators), open: () => this.openWork(work) },
            { key: "schedule", label: _t("Cronograma de la obra"), show: schedule, open: () => this.openSiteSchedule(work) },
            { key: "report", label: _t("Cronograma valorizado"), show: report, open: () => this.openSchedule(work) },
            { key: "plan", label: _t("Plan de recursos"), show: true, open: () => this.openPlan(work) },
        ].filter((option) => option.show);
    }

    lightClass(light) {
        return `o_cp_dot o_cp_dot_${light || "none"}`;
    }

    async toggleFavorite(work) {
        work.is_favorite = await this.orm.call(HOME, "toggle_favorite", [work.project_id]);
    }

    async openWork(work) {
        if (work.indicators) {
            await this.action.doAction({
                type: "ir.actions.client",
                tag: "al_construction_planner_sale.indicator_sheet",
                name: _t("Ficha · %s", work.project_name),
                context: { construction_project_id: work.project_id },
            }, { onClose: () => {
                if (status(this) !== "destroyed") {
                    this.load().catch(() => {});
                }
            } });
            return;
        }
        const action = await this.orm.call(HOME, "action_open_plan", [work.plan_id]);
        await this.action.doAction(action);
    }

    async openBand(band) {
        // Paquete 1.27, M127-06: «Ver» de una franja de la obra.
        await this.action.doAction(band.action);
    }

    async openPlan(work) {
        const action = await this.orm.call(HOME, "action_open_plan", [work.plan_id]);
        await this.action.doAction(action);
    }

    async openSiteSchedule(work) {
        const action = await this.orm.call("project.project", "action_construction_open_schedule", [
            [work.project_id],
        ]);
        await this.action.doAction(action);
    }

    async openSchedule(work) {
        await this.action.doAction({
            type: "ir.actions.client",
            tag: "al_construction_planner.schedule_report",
            name: _t("Cronograma valorizado"),
            context: { construction_project_id: work.project_id },
        });
    }

    async runUnplanned(work, action) {
        const result = await this.orm.call("project.project", action.method, [[work.project_id]]);
        await this.action.doAction(result);
    }

    // ------------------------------------------------------------------
    // Pendientes de hoy (CR-65 y paquete 23, CR-176)
    // ------------------------------------------------------------------
    get pending() {
        return this.state.data?.pending || [];
    }

    /** La franja se reserva solo a quien atiende algún pendiente. */
    get showPending() {
        const data = this.state.data;
        if (!data) {
            return false;
        }
        return this.pending.length > 0 || Boolean(this.state.pendingLoading && data.has_pending);
    }

    async openPending(item) {
        await this.action.doAction(item.action, {
            onClose: () => {
                if (status(this) !== "destroyed") {
                    this.load().catch(() => {});
                }
            },
        });
    }

    // ------------------------------------------------------------------
    // Formato (tabla de planes sin el puente de ventas)
    // ------------------------------------------------------------------
    money(value) {
        if (value === false || value === undefined) {
            return "—";
        }
        return formatFloat(value, { digits: [16, 2] });
    }

    pct(value) {
        if (value === false || value === undefined) {
            return "—";
        }
        return `${formatFloat(value * 100, { digits: [16, 1] })} %`;
    }

    stageLabel(stage) {
        return TABS.find((tab) => tab.key === stage)?.label || "";
    }

    stageBadge(stage) {
        return STAGE_BADGES[stage] || "text-bg-light";
    }

    badge(state) {
        return STATE_BADGES[state] || "text-bg-light";
    }
}

registry.category("actions").add("al_construction_planner.home", ConstructionPlannerHome);
