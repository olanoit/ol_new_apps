/** @odoo-module **/

/**
 * Inicio de «Costos de obra» (paquete 9, CR-90, entrega 1): periodo en curso
 * con sus ocho pasos, «Por hacer (míos)» y estado de las obras.
 *
 * El servidor (`construction.accrual.home.get_data`) aplica el alcance del
 * puesto: trae solo las obras que la persona ve y deja en `null` los montos
 * que no ve. Aquí no se filtra ni se calcula nada.
 */
import { Component, onWillStart, proxy, usePlugin, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatFloat } from "@web/core/utils/numbers";
import { formatDate, deserializeDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

const HOME = "construction.accrual.home";

export class ConstructionAccrualHome extends Component {
    static template = "al_construction_planner_account.Home";
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.state = proxy({ data: null });
        onWillStart(() => this.load());
    }

    get sources() {
        return [
            { key: "labor", label: "Personal" },
            { key: "materials", label: "Materiales" },
            { key: "contracts", label: "Contratas" },
            { key: "other", label: "Otros" },
        ];
    }

    barHeight(col) {
        const rows = this.state.data.charts.cost_by_source || [];
        const total = (c) => this.sources.reduce((s, src) => s + (c[src.key] || 0), 0);
        const max = Math.max(1, ...rows.map(total));
        return Math.max(2, Math.round((120 * total(col)) / max));
    }

    /** Series de «Devengado, facturado y cobrado» (paquete 10, CR-95, b). */
    get billingSeries() {
        return [
            { key: "income", label: _t("Devengado") },
            { key: "invoiced", label: _t("Facturado") },
            { key: "collected", label: _t("Cobrado") },
        ];
    }

    /** Puntos de la serie en el lienzo de 300 × 120 (un periodo: al centro). */
    billingDots(key) {
        const rows = this.state.data.charts.billing || [];
        const max = Math.max(1, ...rows.map((r) => Math.max(r.income || 0, r.invoiced || 0, r.collected || 0)));
        const step = rows.length > 1 ? 280 / (rows.length - 1) : 0;
        return rows.map((row, index) => ({
            x: Math.round(rows.length > 1 ? 10 + index * step : 150),
            y: Math.round(118 - (108 * (row[key] || 0)) / max),
            value: row[key] || 0,
            label: row.label,
        }));
    }

    billingPoints(key) {
        return this.billingDots(key).map((dot) => `${dot.x},${dot.y}`).join(" ");
    }

    billingLast(key) {
        const rows = this.state.data.charts.billing || [];
        return rows.length ? rows[rows.length - 1][key] || 0 : 0;
    }

    async load() {
        this.state.data = await this.orm.call(HOME, "get_data", []);
    }

    date(value) {
        return value ? formatDate(deserializeDate(value)) : "";
    }

    pct(value) {
        return value === null || value === undefined || value === false
            ? "—"
            : `${formatFloat(value * 100, { digits: [false, 2] })} %`;
    }

    amount(value) {
        return value === null || value === undefined || value === false
            ? "—"
            : `${this.state.data.currency} ${formatFloat(value, { digits: [false, 0] })}`;
    }

    index(value) {
        return value ? formatFloat(value, { digits: [false, 2] }) : "—";
    }

    stepClass(step) {
        return {
            done: "o_accrual_step_done",
            running: "o_accrual_step_running",
        }[step.state] || "o_accrual_step_pending";
    }

    async openPeriod() {
        this.action.doAction(await this.orm.call(HOME, "open_period", []));
    }

    async openTodo(row) {
        this.action.doAction(await this.orm.call(HOME, "open_todo", [row.key]));
    }

    async openWork(work) {
        this.action.doAction(await this.orm.call(HOME, "open_work", [work.project_id]));
    }
}

registry.category("actions").add("al_construction_planner_account.home", ConstructionAccrualHome);
