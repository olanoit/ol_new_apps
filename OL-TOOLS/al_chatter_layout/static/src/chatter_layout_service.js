import { reactive } from "@odoo/owl";

import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { SIZES } from "@web/core/ui/ui_service";

const MIN_CHATTER_WIDTH = 320;
const MIN_FORM_WIDTH = 600;

/** Preferencias del chatter del usuario, compartidas por todos los formularios. */
export const chatterLayoutService = {
    start() {
        const settings = user.settings || {};
        const state = reactive({
            position: settings.al_chatter_position || "auto",
            hidden: Boolean(settings.al_chatter_hidden),
            width: settings.al_chatter_width || 0,
        });

        return {
            state,
            /** Cambia una preferencia y la guarda en el usuario. */
            async set(key, value) {
                if (state[key] === value) {
                    return;
                }
                state[key] = value;
                if (user.settings) {
                    await user.setUserSettings(`al_chatter_${key}`, value);
                }
            },
            clampWidth(width) {
                const max = Math.max(browser.innerWidth - MIN_FORM_WIDTH, MIN_CHATTER_WIDTH);
                return Math.round(Math.min(Math.max(width, MIN_CHATTER_WIDTH), max));
            },
            /**
             * Tamaño de pantalla con el que se arma el formulario: «Al costado» usa el diseño
             * ancho de Odoo desde 992 px; en ventanas más angostas el panel sigue debajo.
             * ``position`` lo lee cada componente de su estado, para redibujarse al cambiar.
             */
            formSize(size, archInfo, position) {
                const forceSide =
                    position === "side" &&
                    size >= SIZES.LG &&
                    archInfo.xmlDoc.querySelector("chatter") &&
                    // La vista previa de adjuntos necesita la pantalla completa.
                    !archInfo.xmlDoc.querySelector(".o_attachment_preview");
                return forceSide ? SIZES.XXL : size;
            },
        };
    },
};

registry.category("services").add("al_chatter_layout", chatterLayoutService);
