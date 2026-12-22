/**
 * Entero con su signo (+2, −1): el desfase de una dependencia se lee como
 * espera o como traslape sin mirar otra columna.
 */
import { registry } from "@web/core/registry";
import { IntegerField, integerField } from "@web/views/fields/integer/integer_field";

export class SignedIntegerField extends IntegerField {
    get formattedValue() {
        const text = super.formattedValue;
        return this.value > 0 && !String(text).startsWith("+") ? `+${text}` : text;
    }
}

registry.category("fields").add("signed_integer", {
    ...integerField,
    component: SignedIntegerField,
});
