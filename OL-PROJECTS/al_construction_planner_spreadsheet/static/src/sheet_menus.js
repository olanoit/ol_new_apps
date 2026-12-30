/**
 * Paquete 32 de CREVAL, CR-235: «Partidas» y «APU», al lado de «Planificación de
 * obra», solo en las hojas de construcción. La barra dibuja todo menú que tenga
 * opciones, aunque ninguna se vea en la hoja abierta: aquí se filtran.
 */
import { Spreadsheet } from "@odoo/o-spreadsheet";
import { patch } from "@web/core/utils/patch";

const OWN = ["construction_partidas", "construction_apu"];

/** Los menús raíz sin los que no son de la hoja abierta. */
export const sheetMenus = (menus, env) => menus.filter((menu) =>
    !OWN.includes(menu.id) || (
        env.constructionSheetKind?.() === "budget" && menu.children(env).some((item) => item.isVisible(env))
    ));

const { TopBar, SmallBottomBar } = Spreadsheet.components;

patch(TopBar.prototype, {
    updateCellState() {
        super.updateCellState(...arguments);
        this.menus = sheetMenus(this.menus, this.env);
    },
});

// El mismo menú en una pantalla pequeña.
patch(SmallBottomBar.components.RibbonMenu.prototype, {
    setup() {
        super.setup(...arguments);
        this.rootItems = sheetMenus(this.rootItems, this.env);
        this.state.menuItems = this.rootItems;
    },
});
