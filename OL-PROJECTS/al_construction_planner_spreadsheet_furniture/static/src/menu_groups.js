/**
 * Paquete 1.23, M123-12, punto 9: en la hoja de planificación de mobiliario el
 * menú «Planificación de obra» se agrupa por paso de la ruta, con submenús.
 *
 * Cada ítem agrupado se copia (mismo id, mismas funciones) bajo su grupo y el
 * original se oculta solo en esa hoja: la hoja de venta y las de construcción
 * siguen con su menú. Los ítems que no están en un grupo quedan arriba.
 */
import { registries } from "@odoo/o-spreadsheet";
import { _t } from "@web/core/l10n/translation";

const { topbarMenuRegistry } = registries;

export const MENU_GROUPS = [
    ["construction_group_bring", 101, _t("1 · Traer y cargar"), [
        "construction_furniture_bring_sale", "construction_furniture_odoo",
        "construction_furniture_productivity", "construction_furniture_import",
        "construction_furniture_template",
    ]],
    ["construction_group_typology", 102, _t("2 · Tipologías y programa"), [
        "construction_planning_copy_typology", "construction_furniture_view_card",
        "construction_card_previous", "construction_card_next", "construction_card_price",
        "construction_program_dates",
    ]],
    ["construction_group_check", 103, _t("3 · Revisar"), [
        "construction_furniture_validate", "construction_furniture_control",
    ]],
    ["construction_group_send", 104, _t("4 · Enviar"), [
        "construction_furniture_send", "construction_furniture_version",
    ]],
    ["construction_group_sheet", 190, _t("Versiones y filas"), [
        "construction_furniture_restore", "construction_furniture_rows",
        "construction_furniture_upgrade",
    ]],
];

export const isFurniturePlanning = (env) =>
    Boolean(env.constructionSheetKind) && env.constructionSheetKind() === "furniture";

const visible = (item, env) => (item.isVisible ? item.isVisible(env) : true);
let grouped = false;

/** Arma los submenús (una sola vez, con los ítems ya registrados). */
export function groupPlannerMenu() {
    if (grouped) {
        return;
    }
    const root = topbarMenuRegistry.get("construction_planner");
    if (!root || typeof root.children === "function") {
        return;
    }
    grouped = true;
    const byId = new Map(
        root.children.filter((item) => typeof item !== "function").map((item) => [item.id, item])
    );
    for (const [groupId, sequence, name, ids] of MENU_GROUPS) {
        const children = [];
        for (const id of ids) {
            const item = byId.get(id);
            if (!item) {
                continue;
            }
            const original = { ...item };
            children.push({ ...original, children: undefined });
            item.isVisible = (env) => !isFurniturePlanning(env) && visible(original, env);
        }
        if (!children.length) {
            continue;
        }
        root.children.push({
            id: groupId,
            name,
            sequence,
            children,
            isVisible: (env) =>
                isFurniturePlanning(env) && children.some((child) => visible(child, env)),
        });
    }
}
