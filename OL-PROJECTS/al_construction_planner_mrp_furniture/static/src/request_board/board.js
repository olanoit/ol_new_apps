/** @odoo-module **/
/* Paquete 1.27, M127-06: tablero de requerimientos de fabricación en bloque. */

import { Component, onWillStart, reactive, useEffect, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { getCurrency } from "@web/core/currency";
import { Domain } from "@web/core/domain";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { KeepLast } from "@web/core/utils/concurrency";
import { useBus, useService } from "@web/core/utils/hooks";
import { formatFloat } from "@web/views/fields/formatters";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { KanbanHeader } from "@web/views/kanban/kanban_header";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { ActionHelper } from "@web/views/action_helper";
import { ListController } from "@web/views/list/list_controller";
import { ListRenderer } from "@web/views/list/list_renderer";
import { listView } from "@web/views/list/list_view";

const REQUEST = "construction.manufacturing.request";
// La misma elección que el versus de la vista de trabajo (M127-02).
const MEASURE_KEY = "al_construction_request_measure";

export const boardInfo = reactive({
    columns: {}, seeAmounts: false, unfoldClosed: false,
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
        return this.amounts ? `${this.currencySymbol} ${shortAmount(this.data.board_plan)}`
            : this.qty(this.data.board_plan_qty);
    }
    get isCancelled() {
        return this.data.board_approval === "cancel";
    }
    get hasPlan() {
        return !this.isCancelled && !["none", "replacement"].includes(this.data.board_plan_status);
    }
    /** Paquete 1.35, M135-04: real menos plan; en planchas o, en soles, en %. */
    get diff() {
        return this.amounts ? this.data.board_pct
            : this.data.board_real_qty - this.data.board_plan_qty;
    }
    get isOver() {
        return this.diff > (this.amounts ? 0.05 : 0.005);
    }
    get diffText() {
        if (this.amounts) {
            return pctText(this.diff);
        }
        const text = this.qty(Math.abs(this.diff));
        return Math.abs(this.diff) < 0.005 ? "0" : `${this.isOver ? "+" : "−"}${text}`;
    }
    /** Planchas enteras; la unidad va en el encabezado. */
    qty(value) {
        const whole = Math.abs(value - Math.round(value)) < 0.005;
        return formatFloat(value, { digits: [false, whole ? 0 : 2] });
    }
}

export const boardFigures = {
    component: BoardFigures,
    extractProps: ({ options }) => ({ part: options.part }),
    fieldDependencies: [
        { name: "board_see_amounts", type: "boolean" },
        { name: "board_approval", type: "selection" }, { name: "board_plan_status", type: "selection" },
        { name: "board_plan", type: "monetary" }, { name: "board_real", type: "monetary" },
        { name: "board_pct", type: "float" }, { name: "board_plan_qty", type: "float" },
        { name: "board_real_qty", type: "float" },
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
    /** M135-04: qué materiales exceden. */
    get tooltip() {
        return (this.value === "over" && this.props.record.data.board_over_names) || undefined;
    }
}
registry.category("fields").add("construction_board_status", {
    component: BoardStatus,
    fieldDependencies: [{ name: "board_over_names", type: "char" }],
});

/** Texto de la lista en varias líneas, con un máximo (M135-04). */
export class BoardText extends Component {
    static template = "al_construction_planner_mrp_furniture.BoardText";
    static props = { ...standardFieldProps, lines: { type: Number, optional: true } };
    get value() {
        return this.props.record.data[this.props.name] || "";
    }
}
registry.category("fields").add("construction_board_text", {
    component: BoardText,
    supportedTypes: ["char"],
    extractProps: ({ options }) => ({ lines: options.lines || 2 }),
});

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
    get isCancelled() {
        return this.props.record.data.board_approval === "cancel";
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
    fieldDependencies: [
        { name: "board_can_priority", type: "boolean" }, { name: "board_approval", type: "selection" },
    ],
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
// Sin resultados
// ----------------------------------------------------------------------
/** Paquete 1.35, M135-03: qué se buscó y cuántos cerrados tapa «Abiertos». */
export class BoardNoContent extends Component {
    static template = "al_construction_planner_mrp_furniture.BoardNoContent";
    static components = { ActionHelper };
    static props = ActionHelper.props;
    setup() {
        this.orm = useService("orm");
        this.keepLast = new KeepLast();
        this.state = useState({ exists: false, count: 0, text: "", terms: "", isOpen: false });
        onWillStart(() => this.load());
        useBus(this.env.searchModel, "update", () => this.load());
    }
    get openFilter() {
        return this.env.searchModel.getSearchItems(
            (item) => item.type === "filter" && item.name === "open" && item.isActive)[0];
    }
    /** La búsqueda puesta, sin «Abiertos». */
    domain(openFilter) {
        const model = this.env.searchModel;
        const domains = [model.globalDomain];
        for (const { activeItems } of model._getGroups()) {
            const own = activeItems.filter((item) => item.searchItemId !== openFilter?.id)
                .map((item) => model._getSearchItemDomain(item)).filter(Boolean);
            if (own.length) {
                domains.push(Domain.or(own));
            }
        }
        return Domain.and(domains).toList(model.domainEvalContext);
    }
    async load() {
        const openFilter = this.openFilter;
        const terms = this.env.searchModel.query.filter((item) => item.autocompleteValue)
            .map((item) => item.autocompleteValue.label).join(", ");
        const result = await this.keepLast.add(
            this.orm.call(REQUEST, "get_board_closed", [this.domain(openFilter)]));
        Object.assign(this.state, result, { terms, isOpen: Boolean(openFilter) });
    }
    get title() {
        const { terms, isOpen } = this.state;
        if (terms) {
            return isOpen ? _t("Ningún requerimiento abierto con «%s»", terms)
                : _t("Ningún requerimiento con «%s»", terms);
        }
        return isOpen ? _t("Ningún requerimiento abierto con estos filtros")
            : _t("Ningún requerimiento con estos filtros");
    }
    get closedText() {
        const { count, text } = this.state;
        return count === 1 ? _t("Hay 1 cerrado: %s", text) : _t("Hay %s cerrados", count);
    }
    showClosed() {
        boardInfo.unfoldClosed = true;
        this.env.searchModel.toggleSearchItem(this.openFilter.id);
    }
}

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
    static components = {
        ...KanbanRenderer.components, ActionHelper: BoardNoContent, KanbanHeader: BoardHeader,
    };
    /** Agrupado por obra y sin resultados no hay columnas: también se dice. */
    get showNoContentHelper() {
        const { groups, isGrouped } = this.props.list;
        return (isGrouped && !groups.length) || super.showNoContentHelper;
    }
    setup() {
        super.setup();
        // «Ver también cerrados» abre la columna «Cerrado», que nace plegada.
        useEffect(() => {
            const { groups, isGrouped } = this.props.list;
            if (!boardInfo.unfoldClosed || !isGrouped) {
                return;
            }
            const closed = groups.find((group) => boardInfo.columns[group.value]?.closed);
            if (closed) {
                boardInfo.unfoldClosed = false;
                if (closed.isFolded) {
                    closed.toggle();
                }
            }
        });
    }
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

export class BoardListRenderer extends ListRenderer {
    static components = { ...ListRenderer.components, ActionHelper: BoardNoContent };
    setup() {
        super.setup();
        this.info = useState(boardInfo);
    }
    get showNoContentHelper() {
        const { model } = this.props.list;
        return model.useSampleModel || !model.hasData();
    }
    /** La unidad va en el encabezado (M135-04). */
    getActiveColumns() {
        const columns = super.getActiveColumns();
        if (this.info.seeAmounts && this.info.measure === "amount") {
            return columns;
        }
        return columns.map((column) => ["board_plan", "board_real"].includes(column.name)
            ? { ...column, label: _t("%s (planchas)", column.label) } : column);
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
    ...listView, Controller: BoardListController, Renderer: BoardListRenderer,
});
