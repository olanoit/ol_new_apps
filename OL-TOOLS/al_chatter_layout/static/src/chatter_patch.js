import "@mail/chatter/web/chatter_patch";

import { useState } from "@odoo/owl";

import { Chatter } from "@mail/chatter/web_portal/chatter";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { SIZES } from "@web/core/ui/ui_service";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

Chatter.components = { ...Chatter.components, DropdownItem };
Chatter.props.push("alLayoutControls?");

patch(Chatter.prototype, {
    setup() {
        super.setup(...arguments);
        this.alLayout = useService("al_chatter_layout");
        this.alLayoutState = useState(this.alLayout.state);
        this.alUi = useService("ui");
        // Quien llega desde el enlace a un mensaje debe verlo aunque tenga el panel oculto.
        this.alForced = useState({ visible: Boolean(this.props.highlightMessageId) });
    },
    get alIsHidden() {
        return Boolean(
            this.props.alLayoutControls && this.alLayoutState.hidden && !this.alForced.visible
        );
    },
    get alPositions() {
        return [
            { id: "auto", label: "Automático", icon: "fa-magic" },
            { id: "side", label: "Al costado", icon: "fa-columns" },
            { id: "bottom", label: "Debajo", icon: "fa-window-maximize fa-rotate-180" },
        ];
    },
    /** En una ventana angosta el panel siempre va debajo: se avisa en el menú. */
    get alIsNarrow() {
        return this.alUi.size < SIZES.LG;
    },
    alHide() {
        this.alForced.visible = false;
        this.alLayout.set("hidden", true);
    },
    alShow() {
        this.alLayout.set("hidden", false);
    },
});
