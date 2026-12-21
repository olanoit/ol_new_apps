import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { MEDIAS_BREAKPOINTS, SIZES, utils } from "@web/core/ui/ui_service";
import { patch } from "@web/core/utils/patch";

/**
 * Los rangos de Odoo van de entero a entero (…767 | 768…). Con la escala de Windows
 * al 125 % o 150 %, media pantalla puede medir 767.2 px: no cae en ninguno y la
 * interfaz conservaba el tamaño anterior (o -1 al cargar). Ahí vale el rango siguiente.
 */
patch(utils, {
    getSize() {
        const size = super.getSize();
        if (size >= 0) {
            return size;
        }
        const width = browser.innerWidth + 1;
        return MEDIAS_BREAKPOINTS.findLastIndex(({ minWidth }) => !minWidth || minWidth <= width);
    },
});

export const uiSizeSyncService = {
    dependencies: ["ui"],
    start(env, { ui }) {
        browser.addEventListener("resize", () => {
            const size = utils.getSize();
            if (ui.size !== size) {
                ui.size = size;
                ui.isSmall = size <= SIZES.SM;
                ui.bus.trigger("resize");
            }
        });
    },
};

registry.category("services").add("al_ui_size_sync", uiSizeSyncService);
