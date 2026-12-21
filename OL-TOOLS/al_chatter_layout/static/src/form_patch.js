import "@mail/chatter/web/form_compiler";
import "@mail/chatter/web/form_renderer";

import { useState } from "@odoo/owl";

import { browser } from "@web/core/browser/browser";
import { SIZES } from "@web/core/ui/ui_service";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { append, setAttributes } from "@web/core/utils/xml";
import { FormCompiler } from "@web/views/form/form_compiler";
import { FormController } from "@web/views/form/form_controller";
import { FormRenderer } from "@web/views/form/form_renderer";

const CHATTER = "t[t-component='__comp__.mailComponents.Chatter']";
// Chatter debajo del formulario en una pantalla ancha (en las angostas ya va debajo).
const BOTTOM_WIDE = "AL_BOTTOM_WIDE";

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        this.alLayout = useService("al_chatter_layout");
        this.alLayoutState = useState(this.alLayout.state);
    },
    get className() {
        const result = super.className;
        if (
            !this.env.inDialog &&
            this.alLayout.formSize(
                this.ui.size,
                this.props.archInfo,
                this.alLayoutState.position
            ) === SIZES.XXL
        ) {
            result["o_xxl_form_view h-100"] = true;
        }
        return result;
    },
});

patch(FormRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.alLayout = useService("al_chatter_layout");
        this.alLayoutState = useState(this.alLayout.state);
        if (!this.env.inDialog) {
            // La plantilla y mailLayout deciden con uiService.size.
            const { alLayout, alLayoutState, props } = this;
            this.uiService = new Proxy(this.uiService, {
                get: (ui, key) =>
                    key === "size"
                        ? alLayout.formSize(ui.size, props.archInfo, alLayoutState.position)
                        : ui[key],
            });
        }
    },
    mailLayout() {
        const layout = super.mailLayout(...arguments);
        return layout === "SIDE_CHATTER" && this.alLayoutState.position === "bottom"
            ? BOTTOM_WIDE
            : layout;
    },
    get alChatterStyle() {
        const { width, hidden } = this.alLayoutState;
        if (hidden) {
            return "";
        }
        if (!width) {
            // El ancho de Odoo (530 px) está pensado para pantallas desde 1400 px.
            return browser.innerWidth < 1400 ? "width: 36%; flex: 0 0 auto;" : "";
        }
        return `width: ${this.alLayout.clampWidth(width)}px; flex: 0 0 auto;`;
    },
    /** Arrastrar el borde izquierdo del panel cambia su ancho. */
    onAlResizeStart(ev) {
        const container = ev.currentTarget.parentElement;
        const right = container.getBoundingClientRect().right;
        const onMove = (moveEv) => {
            const width = this.alLayout.clampWidth(right - moveEv.clientX);
            container.style.width = `${width}px`;
            container.style.flex = "0 0 auto";
        };
        const onStop = () => {
            browser.removeEventListener("pointermove", onMove);
            browser.removeEventListener("pointerup", onStop);
            browser.removeEventListener("pointercancel", onStop);
            document.body.classList.remove("o_al_chatter_resizing");
            if (container.style.width) {
                this.alLayout.set("width", Math.round(container.getBoundingClientRect().width));
            }
        };
        ev.preventDefault();
        document.body.classList.add("o_al_chatter_resizing");
        browser.addEventListener("pointermove", onMove);
        browser.addEventListener("pointerup", onStop);
        browser.addEventListener("pointercancel", onStop);
    },
    onAlResizeReset(ev) {
        ev.currentTarget.parentElement.removeAttribute("style");
        this.alLayout.set("width", 0);
    },
});

patch(FormCompiler.prototype, {
    compile(node, params) {
        const res = super.compile(node, params);
        for (const chatter of res.querySelectorAll(`.o-mail-Form-chatter ${CHATTER}`)) {
            setAttributes(chatter, { alLayoutControls: "true" });
        }
        const outside = res.querySelector(".o-mail-Form-chatter:not(.o-isInFormSheetBg)");
        const sheetBg = res.querySelector(".o_form_sheet_bg");
        if (!outside || !sheetBg || outside.parentNode !== sheetBg.parentNode) {
            return res; // sin chatter, o dentro de la hoja: se queda donde está
        }
        const hasPreview = Boolean(res.querySelector(".o_attachment_preview"));
        const layout = `__comp__.mailLayout(${hasPreview})`;
        const isBottomWide = `${layout} === "${BOTTOM_WIDE}"`;

        let inside = res.querySelector(".o-mail-Form-chatter.o-isInFormSheetBg");
        if (inside) {
            setAttributes(inside, { "t-if": `(${inside.getAttribute("t-if")}) or ${isBottomWide}` });
        } else {
            inside = outside.cloneNode(true);
            inside.classList.add("o-isInFormSheetBg", "w-auto");
            inside.removeAttribute("t-attf-class");
            const condition = outside.getAttribute("t-if");
            setAttributes(inside, { "t-if": `(${condition}) and ${isBottomWide}` });
            setAttributes(inside.querySelector(CHATTER), {
                isInFormSheetBg: "true",
                isChatterAside: "false",
            });
            append(sheetBg, inside);
        }
        setAttributes(inside, { "t-att-class": `{ o_al_chatter_bottom: ${isBottomWide} }` });

        const isAside = `["SIDE_CHATTER", "EXTERNAL_COMBO_XXL"].includes(${layout})`;
        setAttributes(outside, {
            "t-if": `(${outside.getAttribute("t-if")}) and !(${isBottomWide})`,
            "t-att-style": `${isAside} ? __comp__.alChatterStyle : ""`,
        });
        const handle = outside.ownerDocument.createElement("div");
        handle.classList.add("o_al_chatter_resize", "d-print-none");
        setAttributes(handle, {
            "t-if": `${isAside} and !__comp__.alLayoutState.hidden`,
            "t-on-pointerdown": "(ev) => __comp__.onAlResizeStart(ev)",
            "t-on-dblclick": "(ev) => __comp__.onAlResizeReset(ev)",
            title: "Arrastre para cambiar el ancho; doble clic para el ancho original",
        });
        outside.prepend(handle);
        return res;
    },
});
