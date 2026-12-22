/** @odoo-module **/
/** Paquete 24 de CREVAL, CR-187: las subpartidas reparten el metrado y el costo. */
import { expect, test } from "@odoo/hoot";
import { registries } from "@odoo/o-spreadsheet";
import { defineSpreadsheetModels } from "@spreadsheet/../tests/helpers/data";
import { openSheet, pick } from "./sheet_helpers";

defineSpreadsheetModels();

const same = (value, wanted, message) => expect(value).toEqual(wanted, { message });

test("split a partida", async () => {
    const sheet = await openSheet("Hoja ZZ-SEDE tramos");
    if (!sheet) {
        expect(sheet).toBe(null);
        return;
    }
    const { env, get, set, select, getters, at } = sheet;
    const planned = (...items) => items.map((item) => get(item, "planned", "CONTROL"));
    const split = async (item, ...quantities) => {
        for (const [index, qty] of quantities.entries()) {
            select(index ? `${item}.0${index}` : item);
            await pick(env, `construction_schedule_${index ? "below" : "inside"}`);
            set(`${item}.0${index + 1}`, { name: `Tramo ${index + 1}`, site_qty: String(qty) });
        }
    };
    // Criterio 1.
    await split("01.01.01", 300, 300);
    same(planned("01.01.01.01", "01.01.01.02", "01.01.01"), [15984, 15984, 31968], "Costo del drywall");
    same(get("01.01.01", "diff", "CONTROL"), 0, "Diferencia");
    same([get("01.01.01", "state"), get("01.01.01", "state", "CONTROL")], ["OK", "Igual"], "Estado");
    same(get("01.01.01.01", "sold", "CONTROL"), "", "La subpartida no tiene costo vendido");
    // Criterio 2.
    await split("01.02.01", 300, 200);
    same(planned("01.02.01.01", "01.02.01.02", "01.02.01"), [16980, 11320, 28300], "Costo del piso");
    // Criterio 3.
    set("01.02.01.02", { site_qty: "160" });
    same(get("01.02.01", "state"), "Suman 460.00 de 500.00", "Faltan 40");
    same(planned("01.02.01"), [26036], "CONTROL suma lo repartido");
    same(get("01.02.01", "state", "CONTROL"), `Las subpartidas suman 460.00 de 500.00 ${get("01.02.01", "uom")}`,
        "Estado en CONTROL");
    set("01.02.01.02", { site_qty: "200" });
    // Criterio 4.
    set("01.01.01.01", { site_qty: "600" });
    set("01.01.01.02", { site_qty: "600" });
    same(get("01.01.01", "state"), "Suman 1,200.00 de 600.00", "Doble metrado");
    // Criterio 5: cada nivel suma el suyo.
    set("01.01.01.01", { site_qty: "360" });
    set("01.01.01.02", { site_qty: "240" });
    await split("01.01.01.01", 210, 150);
    same([get("01.01.01", "state"), get("01.01.01.01", "state")], ["OK", "OK"], "Los dos niveles suman");
    same(planned("01.01.01.01", "01.01.01"), [19180.8, 31968], "La de 360 suma las suyas");
    set("01.01.01.01.02", { site_qty: "140" });
    same([get("01.01.01", "state"), get("01.01.01.01", "state")], ["OK", "Suman 350.00 de 360.00"],
        "Señala la de 360");
    set("01.01.01.01.02", { site_qty: "150" });
    // Redondeo: 200 en tres partes; la última toma la diferencia.
    await split("01.03.01", 66.67, 66.67, 66.66);
    const parts = planned("01.03.01.01", "01.03.01.02", "01.03.01.03");
    same(Math.round(parts.reduce((sum, cost) => sum + cost, 0) * 100) / 100, 13553, "Suman el de la partida");
    same(parts.slice(0, 2), [4517.89, 4517.89], "Las primeras, por su metrado");
    // La ayuda del encabezado.
    select("01.01.01");
    const header = { ...at("CRONOGRAMA", "Ítem", "site_qty") };
    const popover = registries.cellPopoverRegistry.get("ConstructionHeaderHelp");
    same(popover.onHover(header, getters).props?.text,
        "Divida por tramos o zonas; los metrados deben sumar el de la partida.", "Ayuda");
    same(popover.onHover({ ...header, row: header.row + 1 }, getters).isOpen, false, "Solo en el encabezado");
});
