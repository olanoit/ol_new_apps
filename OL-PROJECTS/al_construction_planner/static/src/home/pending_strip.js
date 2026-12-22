/**
 * «Pendientes de hoy» en una franja (paquete 23 de CREVAL, CR-176): un botón
 * por tipo con casos, en el orden de las áreas, y al final los tipos sin
 * casos. Ocupa como mucho dos líneas; lo que no entra queda en «Ver ‹n› más».
 * Mientras los pendientes llegan, reserva el alto que tuvo la última vez.
 */
import { Component, onMounted, onWillUnmount, useEffect, useRef, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";

const MAX_LINES = 2;

/** Líneas que ocupan los anchos dados, en un contenedor de ancho `width`. */
export function countLines(widths, width, gap) {
    let lines = 1;
    let used = 0;
    for (const item of widths) {
        const needed = used ? used + gap + item : item;
        // Medio píxel de tolerancia por el redondeo del navegador.
        if (used && needed > width + 0.5) {
            lines++;
            used = item;
        } else {
            used = needed;
        }
    }
    return lines;
}

export class ConstructionPendingStrip extends Component {
    static template = "al_construction_planner.PendingStrip";
    static components = { Dropdown };
    static props = {
        items: Array,
        areas: Array,
        dateLabel: { type: String, optional: true },
        loading: { type: Boolean, optional: true },
        onOpen: Function,
    };

    setup() {
        this.root = useRef("root");
        this.heightKey = `al_construction_planner.home_pending_height.${user.userId}`;
        this.state = useState({ width: 0, visible: Infinity, expanded: false });
        this.reserved = this.readHeight();
        const observer = new ResizeObserver(() => {
            const width = this.root.el?.clientWidth || 0;
            if (width !== this.state.width) {
                this.state.width = width;
            }
        });
        onMounted(() => observer.observe(this.root.el));
        onWillUnmount(() => observer.disconnect());
        useEffect(
            () => this.fit(),
            () => [this.state.width, this.state.expanded, this.waiting,
                   this.withCases.map((item) => `${item.key}:${item.count}`).join()]
        );
    }

    get waiting() {
        return Boolean(this.props.loading) && !this.props.items.length;
    }

    /** Tipos en el orden de las áreas. */
    get ordered() {
        const order = this.props.areas.map(([key]) => key);
        const rank = (item) => {
            const index = order.indexOf(item.area || "other");
            return index < 0 ? order.length : index;
        };
        return [...this.props.items].sort((a, b) => rank(a) - rank(b));
    }

    get withCases() {
        return this.ordered.filter((item) => item.count);
    }

    get withoutCases() {
        return this.ordered.filter((item) => !item.count);
    }

    get total() {
        return this.withCases.reduce((total, item) => total + item.count, 0);
    }

    get hidden() {
        return this.state.expanded ? 0 : Math.max(this.withCases.length - this.state.visible, 0);
    }

    isHidden(index) {
        return !this.state.expanded && index >= this.state.visible;
    }

    get moreLabel() {
        return this.state.expanded ? _t("Ver menos") : _t("Ver %s más", this.hidden);
    }

    get canCollapse() {
        return this.state.expanded && this.state.visible < this.withCases.length;
    }

    get zeroLabel() {
        const count = this.withoutCases.length;
        return count === 1 ? _t("1 tipo sin casos") : _t("%s tipos sin casos", count);
    }

    /** Tipos sin casos por área: [{key, label, items}]. */
    get zeroAreas() {
        return this.props.areas
            .map(([key, label]) => ({
                key,
                label,
                items: this.withoutCases.filter((item) => (item.area || "other") === key),
            }))
            .filter((area) => area.items.length);
    }

    help(item) {
        return item.role ? _t("%(where)s. Lo atiende: %(role)s", item) : item.where;
    }

    toggle() {
        this.state.expanded = !this.state.expanded;
    }

    /**
     * Cuántos botones entran en dos líneas junto con «Ver ‹n› más» y los tipos
     * sin casos. Los ocultos se miden mostrándolos un instante, antes de que el
     * navegador pinte.
     */
    fit() {
        const root = this.root.el;
        if (!root || this.waiting) {
            return;
        }
        const width = root.clientWidth - parseFloat(getComputedStyle(root).paddingLeft)
            - parseFloat(getComputedStyle(root).paddingRight);
        const gap = parseFloat(getComputedStyle(root).columnGap) || 0;
        const measure = (selector) => [...root.querySelectorAll(selector)].map((el) => {
            const wasHidden = el.classList.contains("d-none");
            el.classList.remove("d-none");
            const size = el.getBoundingClientRect().width;
            el.classList.toggle("d-none", wasHidden);
            return size;
        });
        const head = measure(".o_cp_pending_head");
        const buttons = measure(".o_cp_home_item");
        const zero = measure(".o_cp_home_zero");
        // Margen para un número de dos cifras en «Ver ‹n› más».
        const more = (measure(".o_cp_pending_more")[0] || 0) + 8;
        let visible = buttons.length;
        const fits = (count) => countLines(
            [...head, ...buttons.slice(0, count), ...(count < buttons.length ? [more] : []), ...zero],
            width, gap) <= MAX_LINES;
        while (visible > 1 && !fits(visible)) {
            visible--;
        }
        if (visible !== this.state.visible) {
            this.state.visible = visible;
        }
        if (!this.state.expanded) {
            this.saveHeight(root);
        }
    }

    readHeight() {
        try {
            return Number(browser.localStorage.getItem(this.heightKey)) || 0;
        } catch {
            return 0; // Sin almacenamiento: se reserva una línea.
        }
    }

    saveHeight(root) {
        browser.requestAnimationFrame(() => {
            try {
                if (root.isConnected) {
                    browser.localStorage.setItem(this.heightKey, Math.round(root.offsetHeight));
                }
            } catch {
                // Sin almacenamiento: la próxima vez se reserva una línea.
            }
        });
    }
}
