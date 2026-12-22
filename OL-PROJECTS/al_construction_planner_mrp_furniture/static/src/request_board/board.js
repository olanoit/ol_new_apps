/** @odoo-module **/
/* Paquete 1.27, M127-06: tablero de requerimientos de fabricación en bloque. */

import { Component, onWillStart, reactive, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { getCurrency } from "@web/core/currency";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { formatFloat } from "@web/views/fields/formatters";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { KanbanHeader } from "@web/views/kanban/kanban_header";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

const REQUEST = "construction.manufacturing.request";
// La misma elección que el versus de la vista de trabajo (M127-02).
const MEASURE_KEY = "al_construction_request_measure";

export const boardInfo = reactive({
    columns: {}, seeAmounts: false,
    measure: browser.localStorage.getItem(`${MEASURE_KEY}_${user.userId}`) || "amount",
});

function setMeasure(measure) {
    boardInfo.measure = measure;
    browser.localStorage.setItem(`${MEASURE_KEY}_${user.userId}`, measure);
}

function useBoardInfo() {
    const orm = useService("orm");
    onWillStart(async () => {
        const data = await orm.call(REQUEST, "get_board_columns", []);
        Object.assign(boardInfo, { columns: data.columns, seeAmounts: data.see_amounts });
    });
    return useState(boardInfo);
}

/** «S/ 8.2 mil»: miles con un decimal; por debajo de mil, sin decimales. */
export function shortAmount(value) {
    if (Math.abs(value) >= 1000) {
        return _t("%s mil", formatFloat(value / 1000, { digits: [false, 1] }));
    }
    return formatFloat(value, { digits: [false, 0] });
}

function pctText(value) {
    const sign = value > 0.05 ? "+" : "";
    return `${sign}${formatFloat(value, { digits: [false, 1] })} %`;
}

// ----------------------------------------------------------------------
// Selector «Soles · Cantidad»
// ----------------------------------------------------------------------
export class BoardMeasure extends Component {
    static template = "al_construction_planner_mrp_furniture.BoardMeasure";
    static props = {};
    setup() {
        this.info = useState(boardInfo);
    }
    set(measure) {
        setMeasure(measure);
    }
}

// ----------------------------------------------------------------------
// Campos de la tarjeta y la lista
// ----------------------------------------------------------------------
export class BoardFigures extends Component {
    static template = "al_construction_planner_mrp_furniture.BoardFigures";
    static props = { ...standardFieldProps, part: { type: String, optional: true } };
    setup() {
        this.info = useState(boardInfo);
    }
    get data() {
        return this.props.record.data;
    }
    get amounts() {
        return this.data.board_see_amounts && this.info.measure === "amount";
    }
    get currencySymbol() {
        const id = this.data.currency_id?.id;
        return (id && getCurrency(id)?.symbol) || "";
    }
    get real() {
        return this.amounts ? `${this.currencySymbol} ${shortAmount(this.data.board_real)}`
            : this.qty(this.data.board_real_qty);
    }
    get plan() {
        return this.amounts ? shortAmount(this.data.board_plan) : this.qty(this.data.board_plan_qty);
    }
    get planFull() {
        return this.amounts ? `${this.currencySymbol} ${shortAmount(this.data.board_plan)}`
            : this.qty(this.data.board_plan_qty);
    }
    get pct() {
        return this.amounts ? this.data.board_pct : this.data.board_pct_qty;
    }
    get pctText() {
        return pctText(this.pct);
    }
    get tone() {
        if (!this.data.board_has_real) {
            return "none";
        }
        if (this.pct <= 0.05) {
            return "green";
        }
        return this.pct > this.data.board_tolerance + 1e-6 ? "red" : "amber";
    }
    qty(value) {
        const text = formatFloat(value, { digits: [false, 1] });
        return Math.abs(value - 1) < 1e-9 ? _t("%s plancha", text) : _t("%s planchas", text);
    }
}

export const boardFigures = {
    component: BoardFigures,
    extractProps: ({ options }) => ({ part: options.part }),
    fieldDependencies: [
        { name: "board_see_amounts", type: "boolean" }, { name: "board_has_real", type: "boolean" },
        { name: "board_plan", type: "monetary" }, { name: "board_real", type: "monetary" },
        { name: "board_pct", type: "float" }, { name: "board_plan_qty", type: "float" },
        { name: "board_real_qty", type: "float" }, { name: "board_pct_qty", type: "float" },
        { name: "board_tolerance", type: "float" },
        { name: "currency_id", type: "many2one", relation: "res.currency" },
    ],
};
registry.category("fields").add("construction_board_figures", boardFigures);

export class BoardStatus extends Component {
    static template = "al_construction_planner_mrp_furniture.BoardStatus";
    static props = { ...standardFieldProps };
    get value() {
        return this.props.record.data[this.props.name];
    }
    get label() {
        const selection = this.props.record.fields[this.props.name].selection || [];
        return (selection.find(([key]) => key === this.value) || [])[1] || "";
    }
}
registry.category("fields").add("construction_board_status", { component: BoardStatus });

/** Las estrellas de Odoo; la prioridad la cambia el servidor, que comprueba el
 *  rol, y la tarjeta se reordena en su columna (M133-01). */
export class BoardPriority extends Component {
    static template = "al_construction_planner_mrp_furniture.BoardPriority";
    static props = { ...standardFieldProps };
    setup() {
        this.orm = useService("orm");
        this.state = useState({ hover: 0 });
    }
    get stars() {
        return this.props.record.fields.priority.selection.slice(1)
            .map(([key, label]) => ({ level: Number(key), label }));
    }
    get value() {
        return Number(this.props.record.data.priority || 0);
    }
    get editable() {
        return this.props.record.data.board_can_priority;
    }
    async set(star) {
        const record = this.props.record;
        // Otra vez en la misma estrella: la quita.
        const value = star === this.value ? 0 : star;
        this.state.hover = 0;
        await this.orm.call(REQUEST, "action_set_priority", [record.resId, String(value)]);
        await record.model.load();
    }
}
registry.category("fields").add("construction_board_priority", {
    component: BoardPriority,
    supportedTypes: ["selection"],
    fieldDependencies: [{ name: "board_can_priority", type: "boolean" }],
});

/** Tipo de la etapa con su color, como en el tablero (M134-06). */
export class StageKind extends Component {
    static template = "al_construction_planner_mrp_furniture.StageKind";
    static props = { ...standardFieldProps };
    get value() {
        return this.props.record.data[this.props.name];
    }
    get label() {
        const { selection } = this.props.record.fields[this.props.name];
        return (selection.find(([key]) => key === this.value) || [])[1] || "";
    }
}
registry.category("fields").add("construction_stage_kind", {
    component: StageKind, supportedTypes: ["selection"],
});

// ----------------------------------------------------------------------
// Vistas
// ----------------------------------------------------------------------
export class BoardHeader extends KanbanHeader {
    static template = "al_construction_planner_mrp_furniture.BoardHeader";
    setup() {
        super.setup();
        this.info = useState(boardInfo);
    }
    get subtitle() {
        return this.info.columns[this.group.value]?.subtitle || "";
    }
}

export class BoardRenderer extends KanbanRenderer {
    static components = { ...KanbanRenderer.components, KanbanHeader: BoardHeader };
    /** Paquete 1.34, M134-06: la línea de color dice de qué tipo es la etapa. */
    getGroupClasses(group, isGroupProcessing) {
        const kind = boardInfo.columns[group.value]?.kind;
        const classes = super.getGroupClasses(group, isGroupProcessing);
        return kind ? `${classes} o_cr_kind_${kind}` : classes;
    }
}

export class BoardKanbanController extends KanbanController {
    setup() {
        super.setup();
        this.boardInfo = useBoardInfo();
    }
}

export class BoardListController extends ListController {
    static template = "al_construction_planner_mrp_furniture.BoardListView";
    static components = { ...ListController.components, BoardMeasure };
    setup() {
        super.setup();
        this.boardInfo = useBoardInfo();
    }
}

registry.category("views").add("construction_request_board_kanban", {
    ...kanbanView, Controller: BoardKanbanController, Renderer: BoardRenderer,
});
registry.category("views").add("construction_request_board_list", {
    ...listView, Controller: BoardListController,
});
