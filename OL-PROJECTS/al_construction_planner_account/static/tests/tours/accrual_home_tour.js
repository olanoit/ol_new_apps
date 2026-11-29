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
        { trigger: '.o_notebook a.nav-link:contains("Estado por obra")', content: "Estado por obra", run: "click" },
        { trigger: '.o_notebook a.nav-link:contains("Pasos del cierre")', content: "Pasos del cierre", run: "click" },
        { trigger: ".o_notebook .o_data_row", content: "Ocho pasos" },
        { trigger: '.o_notebook a.nav-link:contains("Estado por obra")', content: "Estado por obra", run: "click" },
        { trigger: ".o_notebook .o_data_row:contains('ZZ-TOUR') button:contains('Abrir')", content: "Abrir el avance de la obra", run: "click" },
        { trigger: ".o_form_view .o_field_one2many .o_data_row td:contains('Tabique')", content: "Avance al corte por partida" },
    ],
});
