/**
 * Paquete 7 de CREVAL (CR-59 y CR-60): bloques «presupuestado contra
 * ejecutado» de la cartera de obras y de la ficha de la obra.
 *
 * Los datos los calcula el puente de ventas
 * (`project.project._construction_indicators`); aquí solo se dibujan, con el
 * mismo formato en las dos pantallas: montos en miles con un decimal,
 * porcentajes con un decimal. Sin el grupo «Ve montos» los montos llegan en
 * `false` y se muestra «—».
 *
 * Paquete 23, CR-175 y CR-177: el nombre del bloque en la tabla (`title`), su
 * periodo y la regla de color de cada indicador (`rule`): `ratio` (ejecutado ÷
 * presupuestado contra los umbrales de índices), `cost` (al revés) o `margin`
 * (umbrales de margen). Sin regla no hay color.
 */
import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { formatFloat } from "@web/core/utils/numbers";

/** Bloques e indicadores; `pct` = porcentaje, el resto montos. */
export const INDICATOR_BLOCKS = [
    {
        key: "today",
        label: _t("A hoy"),
        title: _t("A hoy · venta, costo y margen"),
        items: [
            { key: "sale", label: _t("Venta"), help: _t("Presup.: valorización prevista acumulada a hoy. Ejec.: ingreso contable de la obra.") },
            { key: "cost", label: _t("Costo"), help: _t("Presup.: costo programado a hoy. Ejec.: costo contable (apuntes analíticos en cuentas de gasto).") },
            { key: "margin", label: _t("Margen"), help: _t("Venta − costo, a hoy.") },
            { key: "margin_pct", label: _t("Margen %"), pct: true, help: _t("Margen ÷ venta.") },
        ],
    },
    {
        key: "progress",
        label: _t("Avance y valorización"),
        items: [
            { key: "physical", label: _t("Avance físico"), pct: true, rule: "ratio", help: _t("Presup.: avance programado a hoy. Ejec.: Σ avance de cada partida × su precio ÷ Σ precio, con la regla de «Avance de la partida» de la obra.") },
            { key: "valued", label: _t("Valorizado"), pct: true, rule: "ratio", help: _t("Valorizaciones (previstas o confirmadas) ÷ venta vigente.") },
            { key: "to_value", label: _t("Por valorizar"), advance: true, help: _t("(Avance físico − valorizado) × venta: obra hecha que aún no se cobra.") },
        ],
    },
    {
        key: "month",
        label: _t("Mes"),
        items: [
            { key: "month_valuation", label: _t("Valorización"), rule: "ratio", help: _t("Presup.: meta aprobada del mes (o calculada, sin aprobar). Ejec.: valorizado con corte en el mes.") },
            { key: "month_cost", label: _t("Costo"), rule: "cost", help: _t("Presup.: costo programado del mes. Ejec.: costo contable del mes.") },
            { key: "month_margin", label: _t("Valoriz. − costo"), help: _t("Valorización − costo del mes.") },
        ],
    },
    {
        key: "close",
        label: _t("Al cierre"),
        items: [
            { key: "close_sale", label: _t("Venta"), single: true, help: _t("Venta vigente: orden de venta del contrato con los cambios cobrables.") },
            { key: "close_margin_pct", label: _t("Margen %"), pct: true, rule: "margin", help: _t("Presup.: (venta − costo meta) ÷ venta. Ejec.: (venta − costo final estimado) ÷ venta.") },
        ],
    },
];

/** Miles con un decimal, sin «-0.0». */
function toThousands(value) {
    return Math.round(value / 100) / 10 || 0;
}

export function formatThousands(value) {
    if (value === false || value === null || value === undefined) {
        return "—";
    }
    return formatFloat(toThousands(value), { digits: [16, 1] });
}

export function formatPct(value) {
    if (value === false || value === null || value === undefined) {
        return "—";
    }
    return `${formatFloat(value * 100, { digits: [16, 1] })} %`;
}

export function formatIndex(value) {
    if (value === false || value === null || value === undefined) {
        return "—";
    }
    return formatFloat(value, { digits: [16, 2] });
}

/** «Por valorizar» negativo: se valorizó más que el avance físico (CR-177). */
export function isAdvanced(item, value) {
    return Boolean(item.advance) && typeof value === "number" && toThousands(value) < 0;
}

export function formatAdvanced(value, format = formatThousands) {
    return _t("adelantado %s", format(Math.abs(value)));
}

/** Ayuda de una cifra, además de la de su columna. */
export function indicatorHelp(item, value) {
    return isAdvanced(item, value) ? _t("Se valorizó más que el avance físico.") : undefined;
}

export function formatIndicator(item, value) {
    if (isAdvanced(item, value)) {
        return formatAdvanced(value);
    }
    return item.pct ? formatPct(value) : formatThousands(value);
}

/** Clase del color de un semáforo; lo que está bien va en el color del texto. */
export function toneClass(light) {
    return ["red", "amber", "muted"].includes(light) ? `o_cp_light_${light}` : "";
}

/** «red», «amber», «green» o `false` de un valor contra dos umbrales. */
export function lightOf(value, green, amber) {
    if (value >= green) {
        return "green";
    }
    return value >= amber ? "amber" : "red";
}

/** Color del ejecutado (CR-177), solo donde la comparación sirve: contra los
 *  umbrales de Ajustes (`thresholds`), que vienen con cada obra. Sin
 *  presupuesto en el periodo, o con costo ejecutado en 0, no hay color. */
export function indicatorClass(item, budget, executed, thresholds) {
    if (isAdvanced(item, executed)) {
        return toneClass("amber");
    }
    if (!item.rule || !thresholds || typeof executed !== "number") {
        return "";
    }
    if (item.rule === "margin") {
        return toneClass(lightOf(executed * 100, thresholds.margin_green, thresholds.margin_amber));
    }
    if (typeof budget !== "number" || budget <= 0 || (item.rule === "cost" && executed <= 0)) {
        return "";
    }
    const ratio = item.rule === "cost" ? budget / executed : executed / budget;
    return toneClass(lightOf(ratio, thresholds.index_green, thresholds.index_amber));
}

/** «diciembre de 2026» de una fecha aaaa-mm-dd. */
export function monthName(month) {
    return new Date(`${month}T00:00:00`).toLocaleDateString(user.lang?.replace("_", "-") || undefined, {
        month: "long",
        year: "numeric",
    });
}

export class ConstructionIndicatorBlocks extends Component {
    static template = "al_construction_planner.IndicatorBlocks";
    static props = {
        budget: Object,
        executed: Object,
        thresholds: { type: Object, optional: true },
        monthTitle: { type: String, optional: true },
        extraClose: { type: Array, optional: true },
    };

    get blocks() {
        return INDICATOR_BLOCKS;
    }

    blockLabel(block) {
        if (block.key === "month" && this.props.monthTitle) {
            return `${block.label} · ${this.props.monthTitle}`;
        }
        return block.label;
    }

    format(item, value) {
        return formatIndicator(item, value);
    }

    help(item) {
        const extra = indicatorHelp(item, this.props.executed[item.key]);
        return extra ? `${item.help}\n${extra}` : item.help;
    }

    cssClass(item) {
        return indicatorClass(
            item,
            this.props.budget[item.key],
            this.props.executed[item.key],
            this.props.thresholds
        );
    }
}
