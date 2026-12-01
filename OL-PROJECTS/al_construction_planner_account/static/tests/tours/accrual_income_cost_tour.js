/** @odoo-module **/
/**
 * Prueba de pantalla del paquete 10, CR-91: la Cuenta del contrato muestra
 * el costo devengado acumulado con el costo del mes (S/ 1,000 del cierre de
 * costos), no el guardado antes del cierre.
 */
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("al_construction_planner_account_income_cost", {
    steps: () => [
        {
            trigger: ".o_list_view .o_data_row:contains('ZZ-COSTO') button:contains('Cuenta del contrato')",
            content: "Cuenta del contrato de la obra",
            run: "click",
        },
        {
            trigger: ".o_form_view div[name='cost_total']:contains('1,000.00')",
            content: "Costo devengado acumulado con el costo del mes",
        },
    ],
});

// Paquete 10, CR-95, i: «Parámetros del cierre» abre los Ajustes en el bloque
// «Cierre del devengado» (el ancla es su primer ajuste).
registry.category("web_tour.tours").add("al_construction_planner_account_settings_block", {
    steps: () => [
        {
            trigger: ".o_setting_box#construction_accrual_cutoff_day",
            content: "El bloque «Cierre del devengado» está a la vista",
        },
        {
            trigger: ".o_setting_box#construction_accrual_cost_accounts label:contains('Gasto de personal posterior al corte')",
            content: "La cuenta del diferimiento de la asistencia está en los parámetros",
        },
    ],
});
