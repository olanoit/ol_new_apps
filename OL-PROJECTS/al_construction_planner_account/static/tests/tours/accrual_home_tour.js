/** @odoo-module **/
/**
 * Prueba de pantalla del paquete 9, entrega 1: el Inicio de «Costos de
 * obra» y el periodo de cierre con sus dos pestañas.
 */
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("al_construction_planner_account_home", {
    steps: () => [
        { trigger: ".o_accrual_home .o_accrual_period", content: "Periodo en curso" },
        { trigger: ".o_accrual_home .o_accrual_steps .o_accrual_step", content: "Barra de pasos" },
        { trigger: ".o_accrual_home .o_accrual_todo", content: "Por hacer (míos)" },
        { trigger: ".o_accrual_home .o_accrual_works .o_accrual_work:contains('ZZ-TOUR')", content: "Estado de las obras con su obra" },
        { trigger: ".o_accrual_work:contains('ZZ-TOUR') td:contains('40.00 %')", content: "Avance al corte en porcentaje" },
        { trigger: ".o_accrual_open_period", content: "Abrir el cierre", run: "click" },
        { trigger: ".o_form_view .o_statusbar_status", content: "Ficha del periodo" },
        { trigger: '.o_notebook button.nav-link:contains("Estado por obra")', content: "Estado por obra", run: "click" },
        // Odoo 20: dos cambios de pestaña antes de un render dejan el panel
        // sin «show» (invisible); se espera a ver la primera.
        { trigger: ".o_notebook .tab-pane.show .o_accrual_site_status", content: "Estado por obra visible" },
        { trigger: '.o_notebook button.nav-link:contains("Pasos del cierre")', content: "Pasos del cierre", run: "click" },
        { trigger: ".o_notebook .o_data_row", content: "Ocho pasos" },
        // Paquete 10, CR-95, c: cada paso dice lo que hace su botón.
        { trigger: ".o_notebook .o_data_row button:contains('Calcular')", content: "El paso 1 dice «Calcular»" },
        { trigger: ".o_notebook .o_data_row button:contains('Cerrar')", content: "El paso 8 dice «Cerrar»" },
        { trigger: '.o_notebook button.nav-link:contains("Estado por obra")', content: "Estado por obra", run: "click" },
        // CR-95, d: cada celda abre su paso de esa obra.
        { trigger: ".o_notebook .o_data_row:contains('ZZ-TOUR') .badge", content: "Celdas con color y texto corto" },
        { trigger: ".o_notebook .o_data_row:contains('ZZ-TOUR') button[name='action_open_progress']", content: "Abrir el avance de la obra", run: "click" },
        { trigger: ".o_form_view .o_field_one2many .o_data_row td:contains('Tabique')", content: "Avance al corte por partida" },
    ],
});
