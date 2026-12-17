import { patch } from "@web/core/utils/patch";
import { FormCompiler } from "@web/views/form/form_compiler";

/**
 * Página sin nada que mostrar: no se muestra la pestaña.
 *
 * Las páginas contenedoras de la localización («Facturación PE»,
 * «Contabilidad PE», «Planilla PE», «Logística PE») solo llevan un notebook
 * interno al que cada módulo cuelga su pestaña. Si en un documento ninguna de
 * esas pestañas internas es visible (p. ej. una factura de proveedor sin
 * detracción, retención ni comprobante electrónico), la página quedaba en
 * blanco. Antes de compilar el notebook, a una página cuyo contenido es solo
 * notebooks se le añade a su `invisible` la condición «todas las pestañas
 * internas invisibles», de forma recursiva. Una página cuyo contenido es solo
 * grupos o separadores vacíos (sin campos) se trata como invisible.
 *
 * Solo se toca el arch en el cliente: los `groups=` ya los resolvió el
 * servidor, así que las pestañas sin permiso ni siquiera llegan aquí.
 */

const EMPTY_CONTAINERS = new Set(["group", "separator", "notebook", "page"]);
const TRUE_VALUES = new Set(["True", "1", "true"]);
const FALSE_VALUES = new Set(["", "False", "0", "false"]);

function hasOwnText(el) {
    return [...el.childNodes].some(
        (node) => node.nodeType === Node.TEXT_NODE && node.textContent.trim()
    );
}

/** Sin campos ni texto: solo contenedores vacíos. */
function isEmptyContent(el) {
    return [...el.children].every(
        (child) =>
            EMPTY_CONTAINERS.has(child.tagName.toLowerCase()) &&
            !hasOwnText(child) &&
            isEmptyContent(child)
    );
}

/**
 * Expresión `invisible` de la página, ampliada con la de su contenido.
 * Devuelve "True", "" (siempre visible) o una expresión.
 */
export function pageInvisibleExpr(page) {
    const own = (page.getAttribute("invisible") || "").trim();
    if (TRUE_VALUES.has(own)) {
        return "True";
    }
    const children = [...page.children];
    let content = "";
    if (!hasOwnText(page) && isEmptyContent(page)) {
        content = "True";
    } else if (
        children.length &&
        !hasOwnText(page) &&
        children.every((child) => child.tagName.toLowerCase() === "notebook")
    ) {
        const inner = [];
        let anyAlwaysVisible = false;
        for (const notebook of children) {
            for (const innerPage of notebook.children) {
                if (innerPage.tagName.toLowerCase() !== "page") {
                    continue;
                }
                const expr = pageInvisibleExpr(innerPage);
                if (FALSE_VALUES.has(expr)) {
                    anyAlwaysVisible = true;
                } else if (!TRUE_VALUES.has(expr)) {
                    inner.push(`(${expr})`);
                }
            }
        }
        if (!anyAlwaysVisible) {
            content = inner.length ? inner.join(" and ") : "True";
        }
    }
    if (TRUE_VALUES.has(content)) {
        return "True";
    }
    if (FALSE_VALUES.has(own)) {
        return content;
    }
    return content ? `(${own}) or (${content})` : own;
}

patch(FormCompiler.prototype, {
    compileNotebook(el, params) {
        for (const page of el.children) {
            if (page.tagName.toLowerCase() !== "page") {
                continue;
            }
            const expr = pageInvisibleExpr(page);
            const own = (page.getAttribute("invisible") || "").trim();
            if (expr !== own && !(FALSE_VALUES.has(expr) && FALSE_VALUES.has(own))) {
                page.setAttribute("invisible", expr);
            }
        }
        return super.compileNotebook(el, params);
    },
});
