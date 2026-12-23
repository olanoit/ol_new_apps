/** @odoo-module **/

/**
 * Cronograma valorizado de la obra (P-22).
 *
 * Curva S con costo, ingreso y cobrado acumulados (plan y real) y la tabla
 * semanal de costo, ingreso devengado, margen, valorización, facturado y
 * cobrado. Todo lo calcula el servidor
 * (`construction.schedule.report.get_schedule`), que recalcula la obra al
 * abrirla; el pivote y el gráfico nativos leen las mismas filas.
 */
import { Component, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatFloat } from "@web/core/utils/numbers";

const { DateTime } = luxon;

const REPORT = "construction.schedule.report";
const CHART = { width: 900, height: 260, left: 70, right: 16, top: 12, bottom: 28 };
// Series de la curva S: escenario, columna acumulada, clase y leyenda.
const SERIES = [
    { scenario: "plan", key: "cost_cum", css: "o_cp_s_cost", dashed: true, label: "Costo previsto" },
    { scenario: "plan", key: "revenue_cum", css: "o_cp_s_revenue", dashed: true, label: "Ingreso previsto" },
    { scenario: "plan", key: "collection_cum", css: "o_cp_s_collection", dashed: true, label: "Cobrado previsto, con adelanto y devolución del fondo" },
    { scenario: "real", key: "cost_cum", css: "o_cp_s_cost", label: "Avance valorizado al costo del plan" },
    { scenario: "real", key: "revenue_cum", css: "o_cp_s_revenue", label: "Ingreso real" },
    { scenario: "real", key: "collection_cum", css: "o_cp_s_collection", label: "Cobrado real" },
];

/** Partidas sin fechas en el plan (CR-212). */
export class UndatedPartidasDialog extends Component {
    static template = "al_construction_planner.UndatedPartidasDialog";
    static components = { Dialog };
    static props = ["undated", "close"];

    money(value) {
        return formatFloat(value || 0, { digits: [16, 2] });
    }
}

export class ConstructionScheduleReport extends Component {
    static template = "al_construction_planner.ScheduleReport";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.chart = CHART;
        this.state = useState({
            projects: [],
            projectId: false,
            scenario: "plan",
            data: null,
            loading: false,
        });
        onWillStart(async () => {
            const context = this.props.action?.context || {};
            this.state.projects = await this.orm.call(REPORT, "get_schedule_projects", []);
            const wanted = context.construction_project_id;
            const project = this.state.projects.find((p) => p.id === wanted) || this.state.projects[0];
            if (project) {
                this.state.projectId = project.id;
                await this.load();
            }
        });
    }

    async load() {
        if (!this.state.projectId) {
            return;
        }
        this.state.loading = true;
        try {
            this.state.data = await this.orm.call(REPORT, "get_schedule", [this.state.projectId]);
        } finally {
            this.state.loading = false;
        }
    }

    async onProjectChange(ev) {
        this.state.projectId = parseInt(ev.target.value);
        await this.load();
    }

    setScenario(scenario) {
        this.state.scenario = scenario;
    }

    get rows() {
        return this.state.data?.rows || [];
    }

    get totals() {
        return this.state.data?.totals?.[this.state.scenario] || {};
    }

    get otherTotals() {
        const other = this.state.scenario === "plan" ? "real" : "plan";
        return this.state.data?.totals?.[other] || {};
    }

    // ------------------------------------------------------------------
    // Curva S (SVG)
    // ------------------------------------------------------------------
    get maxValue() {
        let max = 0;
        for (const row of this.rows) {
            for (const serie of SERIES) {
                max = Math.max(max, row[serie.scenario][serie.key]);
            }
        }
        return max || 1;
    }

    /** Semanas desde la primera fila: tras el último cobro faltan semanas. */
    weekOffset(row) {
        const first = DateTime.fromISO(this.rows[0].week_start);
        return Math.round(DateTime.fromISO(row.week_start).diff(first, "days").days / 7);
    }

    x(offset) {
        const rows = this.rows;
        const span = CHART.width - CHART.left - CHART.right;
        const count = Math.max(rows.length ? this.weekOffset(rows[rows.length - 1]) : 1, 1);
        return CHART.left + (span * offset) / count;
    }

    y(value) {
        const span = CHART.height - CHART.top - CHART.bottom;
        return CHART.top + span - (span * value) / this.maxValue;
    }

    get series() {
        const rows = this.rows;
        const realUntil = this.state.data?.real_until;
        return SERIES.map((serie) => {
            // La serie real llega hasta hoy o hasta lo último registrado.
            const points = [];
            let previous = null;
            for (const row of rows) {
                if (serie.scenario === "real" && realUntil && row.week_start > realUntil) {
                    break;
                }
                const current = { offset: this.weekOffset(row), value: row[serie.scenario][serie.key] };
                if (previous && current.offset - previous.offset > 1) {
                    // Semanas sin movimiento que la tabla omite: el acumulado no cambia.
                    points.push({ offset: current.offset - 1, value: previous.value });
                }
                points.push(current);
                previous = current;
            }
            return {
                ...serie,
                points: points.map((p) => `${this.x(p.offset)},${this.y(p.value)}`).join(" "),
            };
        });
    }

    get yTicks() {
        const max = this.maxValue;
        return [0, 0.25, 0.5, 0.75, 1].map((ratio) => ({
            y: this.y(max * ratio),
            label: formatFloat(max * ratio, { digits: [16, 0] }),
        }));
    }

    get xTicks() {
        const rows = this.rows;
        if (!rows.length) {
            return [];
        }
        const weeks = this.weekOffset(rows[rows.length - 1]) + 1;
        const step = Math.max(1, Math.ceil(weeks / 10));
        const first = DateTime.fromISO(rows[0].week_start);
        const ticks = [];
        for (let offset = 0; offset < weeks; offset += step) {
            ticks.push({ x: this.x(offset), label: first.plus({ weeks: offset }).toFormat("dd/MM") });
        }
        return ticks;
    }

    get todayX() {
        const rows = this.rows;
        const today = this.state.data?.today_week;
        if (!rows.length || !today || today < rows[0].week_start || today > rows[rows.length - 1].week_start) {
            return false;
        }
        return this.x(this.weekOffset({ week_start: today }));
    }

    // ------------------------------------------------------------------
    // Acciones
    // ------------------------------------------------------------------
    async exportXlsx() {
        const action = await this.orm.call(REPORT, "action_export_xlsx", [this.state.projectId]);
        await this.action.doAction(action);
    }

    openUndated() {
        this.dialog.add(UndatedPartidasDialog, { undated: this.state.data.undated });
    }

    async openAnalysis() {
        const action = await this.orm.call(REPORT, "action_open_analysis", [this.state.projectId]);
        await this.action.doAction(action);
    }

    // ------------------------------------------------------------------
    // Formato
    // ------------------------------------------------------------------
    money(value) {
        if (!value) {
            return "—";
        }
        return formatFloat(value, { digits: [16, 2] });
    }

    moneyAlways(value) {
        return formatFloat(value || 0, { digits: [16, 2] });
    }

    isTodayWeek(row) {
        return row.week_start === this.state.data?.today_week;
    }
}

registry.category("actions").add("al_construction_planner.schedule_report", ConstructionScheduleReport);
