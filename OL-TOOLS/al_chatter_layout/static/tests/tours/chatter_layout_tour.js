import { registry } from "@web/core/registry";

const SIDE = ".o-mail-Form-chatter.o-aside";
const BELOW = ".o-mail-Form-chatter:not(.o-aside)";

function choose(position) {
    return [
        { trigger: ".o_al_chatter_position", run: "click" },
        { trigger: `.o-dropdown-item[data-position=${position}]`, run: "click" },
    ];
}

/** Pantalla ancha: ocultar, mostrar y mover el panel. */
registry.category("web_tour.tours").add("al_chatter_layout_wide", {
    steps: () => [
        { trigger: `${SIDE} .o_al_chatter_hide`, run: "click" },
        { trigger: `${SIDE}:has(.o_al_chatter_tab):not(:has(.o-mail-Chatter-top:visible))` },
        { trigger: ".o_al_chatter_tab", run: "click" },
        { trigger: `${SIDE} .o-mail-Chatter-sendMessage:visible` },
        ...choose("bottom"),
        { trigger: `.o_form_sheet_bg ${BELOW}.o_al_chatter_bottom .o-mail-Chatter-sendMessage` },
        {
            trigger: "body",
            run() {
                if (document.querySelectorAll(".o-mail-Form-chatter").length !== 1) {
                    throw new Error("Debe haber un solo chatter");
                }
            },
        },
        ...choose("auto"),
        { trigger: `${SIDE} .o-mail-Chatter-sendMessage` },
        ...choose("bottom"),
        { trigger: `${BELOW} .o_al_chatter_hide`, run: "click" },
        { trigger: `${BELOW} .o_al_chatter_tab` },
    ],
});

/** Ventana mediana: Odoo lo pone debajo y el usuario puede pasarlo al costado. */
registry.category("web_tour.tours").add("al_chatter_layout_medium", {
    steps: () => [
        { trigger: `${BELOW} .o-mail-Chatter-sendMessage` },
        ...choose("side"),
        { trigger: `.o_xxl_form_view ${SIDE} .o-mail-Chatter-sendMessage` },
        ...choose("auto"),
        { trigger: `${BELOW} .o-mail-Chatter-sendMessage` },
    ],
});
