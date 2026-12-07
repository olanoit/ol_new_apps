/**
 * Paquete 1.23, M123-14: en las hojas de venta y de planificación de
 * mobiliario, quien no tiene «Planificación de obra: administración» no ve en
 * Archivo el historial de versiones nativo, «Guardar como plantilla» ni «Mover
 * a la papelera»: las versiones y la restauración están en el menú de la hoja.
 * Las demás hojas de cálculo no cambian.
 */
import { registries } from "@odoo/o-spreadsheet";

const { topbarMenuRegistry } = registries;
const HIDDEN = ["version_history", "save_as_template", "move_to_trash"];
const wrapped = new Set();

export function hiddenForPlanner(env) {
    const kind = env.constructionSheetKind ? env.constructionSheetKind() : false;
    return (
        (kind === "furniture" || kind === "sale") &&
        !env.constructionMetadata?.("construction_planner_admin")
    );
}

/** Envuelve la visibilidad de los ítems nativos (una sola vez cada uno). */
export function restrictFileMenu() {
    const file = topbarMenuRegistry.get("file");
    for (const item of file?.children || []) {
        if (typeof item === "function" || !HIDDEN.includes(item.id) || wrapped.has(item.id)) {
            continue;
        }
        const isVisible = item.isVisible;
        item.isVisible = (env) =>
            !hiddenForPlanner(env) && (isVisible ? isVisible(env) : true);
        wrapped.add(item.id);
    }
}

restrictFileMenu();
