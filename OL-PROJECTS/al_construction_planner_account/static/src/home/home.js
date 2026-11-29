/** @odoo-module **/

/**
 * Inicio de «Costos de obra» (paquete 9, CR-90, entrega 1): periodo en curso
 * con sus ocho pasos, «Por hacer (míos)» y estado de las obras.
 *
 * El servidor (`construction.accrual.home.get_data`) aplica el alcance del
 * puesto: trae solo las obras que la persona ve y deja en `null` los montos
 * que no ve. Aquí no se filtra ni se calcula nada.
 */
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatFloat, formatPercentage } from "@web/core/utils/numbers";
import { formatDate, deserializeDate } from "@web/core/l10n/dates";

const HOME = "construction.accrual.home";

export class ConstructionAccrualHome extends Component {
    static template = "al_construction_planner_account.Home";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null });
        onWillStart(() => this.load());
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
            : formatPercentage(value, { digits: [false, 2] });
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
