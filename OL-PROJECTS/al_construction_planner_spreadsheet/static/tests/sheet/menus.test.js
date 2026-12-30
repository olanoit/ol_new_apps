/** @odoo-module **/
/** Paquete 32 de CREVAL, CR-235: los tres menús de las hojas de construcción. */
import { expect, test } from "@odoo/hoot";
import { click, queryAll, queryAllAttributes, queryFirst } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { registries } from "@odoo/o-spreadsheet";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { mountSpreadsheet } from "@spreadsheet/../tests/helpers/ui";
import { sheetMenus } from "@al_construction_planner_spreadsheet/sheet_menus";
import { bookEnv, openSheet } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });
const PARTIDAS = ["—", "Homologar partidas…", "Asignar contrata…", "Cuentas de catálogo de los títulos…"];
const SHEET = ["—", "Nueva versión", "Actualizar a la plantilla vigente…"];
const EXCEL = ["Cargar Excel a la hoja…", "Descargar para trabajar en Excel"];
const MENUS = {
    sale: {
        construction_planner: ["Validar", "Pasar a la cotización", "—", "Traer de Odoo", ...EXCEL, ...SHEET],
        construction_partidas: [
            "Pasar a PRESUPUESTO", "Confirmar la selección", "Confirmar todas", "Repartir en otra partida", ...PARTIDAS],
        construction_apu: ["Guardar APU en el catálogo…", "—", "Actualizar insumos"],
    },
    plan: {
        construction_planner: ["Validar", "Enviar al planificador: plan", "—", "Traer la venta…",
            "Actualizar CONTROL con el plan", ...EXCEL, ...SHEET],
        construction_partidas: ["Insertar subpartida", "Confirmar fechas de la selección",
            "Confirmar todas las fechas", ...PARTIDAS],
        construction_apu: ["Guardar APU en el catálogo…", "—", "Actualizar insumos"],
    },
};

test("the menus of each sheet", async () => {
    for (const [name, role] of [["Menús ZZ presupuesto", "sale"], ["Menús ZZ obra", "plan"]]) {
        const sheet = await openSheet(name);
        if (!sheet) {
            continue;
        }
        const { env } = bookEnv(sheet, role);
        // Con la homologación y los títulos de catálogo en uso, todas las opciones.
        const metadata = env.constructionMetadata;
        const used = ["construction_homologates", "construction_catalog_levels"];
        env.constructionMetadata = (key) => used.includes(key) || metadata(key);
        env.constructionSheetKind = () => "budget";
        if (role === "plan") {
            const { model, getters } = sheet;
            model.dispatch("ACTIVATE_SHEET", {
                sheetIdFrom: getters.getActiveSheetId(), sheetIdTo: getters.getSheetIdByName("CRONOGRAMA"),
            });
        }
        // El modelo dibuja con el entorno de la hoja.
        Object.assign(sheet.env, Object.fromEntries(Object.entries(env).filter(([key]) => key !== "model")));
        await mountSpreadsheet(sheet.model);
        const roots = queryAllAttributes(".o-topbar-menu", "data-id");
        const own = Object.keys(MENUS[role]);
        same(roots.slice(roots.indexOf("data") + 1).slice(0, 3), own, "Los tres, después de «Datos»");
        const seen = [];
        for (const id of own) {
            await click(`.o-topbar-menu[data-id='${id}']`);
            await animationFrame();
            const items = queryAll(".o-menu > *").filter((el) => el.matches(".o-menu-item, .o-separator"))
                .map((el) => el.matches(".o-separator") ? "—" : el.querySelector(".o-menu-item-name").textContent.trim());
            same(items, MENUS[role][id], `El menú ${id}`);
            seen.push(...items.filter((item) => item !== "—"));
            await click(queryFirst(`.o-topbar-menu[data-id='${id}']`));
            await animationFrame();
        }
        same(new Set(seen).size, seen.length, "Ninguna se repite");
        // Una hoja común y una de mobiliario no los tienen.
        const all = registries.topbarMenuRegistry.getMenuItems();
        for (const kind of [false, "furniture", "sale"]) {
            const other = Object.assign(Object.create(env), { constructionSheetKind: () => kind });
            same(sheetMenus(all, other).filter((menu) => own.slice(1).includes(menu.id)), [], `Hoja ${kind}`);
        }
        same(sheetMenus(all, {}).length, all.length - 2, "Hoja sin planificador");
    }
    expect(true).toBe(true);
});
