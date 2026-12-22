/**
 * CREVAL, paquete 5, CR-45, punto 2: «Traer la venta» en la hoja de
 * planificación de obra, con la vista previa y la huella de mobiliario
 * (M117-22). PLAN trae por ítem solo lo vendido (ítem y partida); los APU de
 * obra (INSUMOS, APU y APU_DETALLE) no pisan lo que el planificador cambió
 * desde la última vez sin que lo marque; OBRA y PRESUPUESTO son la copia de lo
 * vendido: lo que cambió en la venta viene marcado y se escribe en la columna de
 * su dato, sin tocar las que agregó el usuario (paquete 14, CR-110).
 */
import { registries } from "@odoo/o-spreadsheet";
import { _t } from "@web/core/l10n/translation";
import {
    BringDialog,
    compareBring,
    ensureRows,
    writeTrace,
} from "@al_construction_planner_spreadsheet/bring_preview";
import {
    clearCells,
    collectSheets,
    dispatchBatch,
    ensureSheet,
    validate,
    writeProducts,
} from "@al_construction_planner_spreadsheet/send_to_planner";

import { bringSheet } from "@al_construction_planner_spreadsheet/sheet_bring";

const { topbarMenuRegistry } = registries;

const isBudgetPlan = (env) =>
    env.constructionSheetKind &&
    env.constructionSheetKind() === "budget" &&
    env.constructionMetadata &&
    env.constructionMetadata("construction_budget_role") === "plan";

export function applyPlanBring(model, tabs, data) {
    const commands = [];
    const traced = {};
    const counts = { new: 0, change: 0, extra: 0 };
    for (const tab of tabs) {
        const sheetId = tab.sheetId || ensureSheet(model, tab.name);
        let next = tab.last + 1;
        ensureRows(model, sheetId, next + tab.items.length + 1);
        for (const item of tab.items) {
            if (item.record) {
                traced[`${tab.name}|${item.id}`] = item.record;
            }
            if (!item.marked) {
                continue;
            }
            counts[item.kind] = (counts[item.kind] || 0) + 1;
            if (item.kind === "extra") {
                for (const col of Object.values(tab.columns)) {
                    commands.push(["UPDATE_CELL", { sheetId, col, row: item.row, content: "" }]);
                }
                continue;
            }
            const row = item.kind === "new" ? next++ : item.row;
            for (const [key, col] of Object.entries(tab.columns)) {
                // La copia de lo vendido solo escribe lo que la venta trae.
                if (tab.spec.always && item.kind === "change" && !item.differs.includes(key)) {
                    continue;
                }
                commands.push([
                    "UPDATE_CELL",
                    { sheetId, col, row, content: String(item.record[key] ?? "") },
                ]);
            }
        }
    }
    dispatchBatch(model, commands);
    writeTrace(model, traced);
    // CR-43: la lista de productos del maestro, al día.
    writeProducts(model, data.products);
    return counts;
}

export async function bringPlanSale(env) {
    if (env.constructionMetadata("construction_sheet_layout") >= 6) {
        // CR-113: la hoja con CRONOGRAMA.
        return bringSheet(env, {
            title: _t("Traer la venta"),
            reason: _t("Antes de traer la venta"),
            names: env.constructionSendSheets(),
        });
    }
    const data = await env.constructionCall("construction_plan_bring");
    const tabs = compareBring(env.model, data);
    env.constructionDialog(BringDialog, {
        tabs,
        warnings: data.warnings,
        apply: async (selected) => {
            await env.constructionCall("construction_version_before", _t("Antes de traer la venta"));
            const counts = applyPlanBring(env.model, selected, data);
            await validate(env, { quiet: true });
            env.constructionNotify(
                _t("Venta traída (versión anterior guardada): %(new)s nuevas, %(change)s cambiadas, %(extra)s quitadas.", {
                    new: counts.new,
                    change: counts.change,
                    extra: counts.extra,
                })
            );
        },
    });
}

/**
 * CREVAL, paquete 5, CR-46, punto 3: CONTROL compara también con el plan de
 * Odoo (después del envío), partida por partida, en «Costo en el plan de
 * Odoo» y «Hoja menos plan de Odoo». Devuelve {found, missing} o null si la
 * hoja no tiene esas columnas.
 */
export const CONTROL_PLAN_HEADER = "Costo en el plan de Odoo";

export function writePlanControl(model, data) {
    const sheetId = model.getters.getSheetIdByName("CONTROL");
    if (!sheetId) {
        return null;
    }
    const rows = collectSheets(model, ["CONTROL"]).CONTROL || [];
    const col = (rows[1] || []).indexOf(CONTROL_PLAN_HEADER);
    if (col < 0) {
        return null;
    }
    const zone = model.getters.getSheetZone(sheetId);
    clearCells(model, sheetId, [{ top: 2, bottom: zone.bottom, left: col, right: col }]);
    const commands = [
        [
            "UPDATE_CELL",
            {
                sheetId,
                col,
                row: 0,
                content: data.plan ? _t("Plan de Odoo: %s", data.plan) : _t("Sin plan en Odoo"),
            },
        ],
    ];
    const counts = { found: 0, missing: 0 };
    for (let row = 2; row < rows.length; row++) {
        const item = String(rows[row][0] ?? "");
        if (!item) {
            continue;
        }
        const cost = data.items[item];
        if (cost === undefined) {
            counts.missing++;
            continue;
        }
        counts.found++;
        commands.push(["UPDATE_CELL", { sheetId, col, row, content: String(cost) }]);
    }
    dispatchBatch(model, commands);
    return counts;
}

export async function updatePlanControl(env) {
    const data = await env.constructionCall("construction_plan_control");
    const counts = writePlanControl(env.model, data);
    if (!counts) {
        env.constructionNotify(
            _t("Esta hoja no tiene las columnas del plan de Odoo en CONTROL (es anterior)."),
            "warning"
        );
        return;
    }
    env.constructionNotify(
        _t("CONTROL comparado con %(plan)s: %(found)s partidas; %(missing)s sin línea en el plan.", {
            plan: data.plan || _t("ningún plan"),
            found: counts.found,
            missing: counts.missing,
        })
    );
}

topbarMenuRegistry.addChild("construction_budget_plan_control", ["construction_planner"], {
    name: _t("Actualizar CONTROL con el plan"),
    sequence: 20,
    isVisible: isBudgetPlan,
    execute: (env) => updatePlanControl(env),
});

topbarMenuRegistry.addChild("construction_budget_plan_bring", ["construction_planner"], {
    name: _t("Traer la venta…"),
    sequence: 10,
    // La raya del grupo va después de «Descargar para trabajar en Excel» (CR-190).
    isVisible: isBudgetPlan,
    execute: (env) => bringPlanSale(env),
});
