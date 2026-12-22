/** @odoo-module **/

import { registry } from "@web/core/registry";

const row = (name) => `.gantt_row:has(.gantt_tree_content:contains("${name}"))`;
const CONTRACT = "al_construction_planner_subcontract.action_plan_contract_wizard";
const PURCHASE = "al_construction_planner_purchase.action_plan_purchase_wizard";

/**
 * Cronograma con recursos (P-15), criterio 11: con el filtro «2.1 Instalación»
 * (filtro de etapas en árbol, v1.8),
 * marcar el piso 05 marca sus filas hijas y «Asignar contrata» abre W-05 con
 * las 8 actividades de instalación del piso por S/ 941.17 (se busca «941»: el
 * separador decimal depende del idioma del usuario).
 *
 * Paquete 23 (CR-178): herramientas en menús, acciones solo con filas marcadas
 * y recursos y carga semanal debajo del diagrama.
 */
registry.category("web_tour.tours").add("al_construction_planner_schedule", {
    steps: () => [
        { trigger: ".o_cp_schedule_plan" },
        { trigger: `${row("Piso 05")}` },
        { trigger: `${row("1.1 Producción de piezas")}` },
        // Paquete 23, CR-178: sin filas marcadas no hay barra de acciones.
        { trigger: "body:not(:has(.algantt-actionbar))" },
        { trigger: ".gantt_grid_head_cp_partner:contains(Quién)" },
        { trigger: ".algantt-menu-filters > .dropdown-toggle", run: "click" },
        { trigger: '.o_cp_stage_node[data-code="installation"]', run: "click" },
        { trigger: '.o_cp_stage_node[data-code="installation"][aria-checked=true]' },
        { trigger: ".algantt-menu-filters > .dropdown-toggle:contains((1))", run: "click" },
        { trigger: `body:not(:has(${row("Producción de piezas")}))` },
        { trigger: `${row("2.1 Instalación")}:not(:has(.algantt-check-on))` },
        // La carga semanal se abre desde la barra inferior.
        { trigger: ".o_cp_bottom_summary:contains(Plan a hoy)" },
        { trigger: ".o_cp_toggle_load", run: "click" },
        { trigger: `.o_cp_load_table td:contains(Instalación)` },
        { trigger: ".o_cp_load_table th:contains(Por semana · soles)" },
        { trigger: ".o_cp_load_table .o_cp_load_week:contains(Sem 1)" },
        // M115-06: plan vs ejecutado por defecto; los tres modos.
        { trigger: '.o_cp_load_modes [data-mode="compare"].active' },
        { trigger: '.o_cp_load_modes [data-mode="planned"]', run: "click" },
        { trigger: '.o_cp_load_modes [data-mode="planned"].active' },
        { trigger: '.o_cp_load_modes [data-mode="compare"]', run: "click" },
        { trigger: ".o_cp_load_table .o_cp_load_total" },
        // M115-04: la etapa actual de cada ambiente se enciende en «Mostrar».
        { trigger: "body:not(:has(.o_cp_current_badge))" },
        { trigger: ".algantt-menu-show > .dropdown-toggle", run: "click" },
        { trigger: '.algantt-menu-show [data-key="stages.current"]', run: "click" },
        { trigger: `${row("Dpto 501")} .o_cp_count_bar` },
        { trigger: ".gantt_row .o_cp_current_badge" },
        { trigger: ".algantt-menu-show > .dropdown-toggle", run: "click" },
        { trigger: `${row("Piso 05")} .algantt-check`, run: "click" },
        { trigger: `${row("Piso 05")} .algantt-check-on` },
        { trigger: `${row("Dpto 501")} .algantt-check-on` },
        { trigger: `${row("2.1 Instalación")} .algantt-check-on` },
        { trigger: ".algantt-selection-clear:contains(1 fila marcada ×)" },
        // Con la primera fila se abren sus recursos.
        { trigger: ".o_cp_summary_modules:contains(66)" },
        { trigger: ".o_cp_schedule_summary:contains(941)" },
        { trigger: `.algantt-actionbar-row[data-group="program"] .algantt-extra-button[data-key="${PURCHASE}"][title="Programar compra masiva"]:contains(Compra masiva)` },
        { trigger: `.algantt-actionbar-row[data-group="execute"] .algantt-extra-button[data-key="${CONTRACT}"]` },
        { trigger: ".o_cp_bottombar .o_cp_open_io:enabled" },
        // M115-03: ampliar muestra contrata, cantidad, ejecutado y saldo.
        { trigger: ".o_cp_schedule_panel:not(:has(th.o_cp_col_partner))" },
        { trigger: ".o_cp_panel_fullscreen", run: "click" },
        { trigger: ".o_cp_schedule_panel.o_cp_panel_full" },
        { trigger: ".o_cp_schedule_panel th.o_cp_col_partner" },
        { trigger: ".o_cp_schedule_panel th.o_cp_col_executed" },
        { trigger: ".o_cp_schedule_panel th.o_cp_col_balance" },
        { trigger: ".o_cp_panel_fullscreen", run: "click" },
        { trigger: ".o_cp_schedule_panel:not(:has(th.o_cp_col_partner))" },
        { trigger: `.algantt-extra-button[data-key="${CONTRACT}"]:enabled`, run: "click" },
        { trigger: ".modal .o_field_widget[name=amount_total]:contains(941)" },
        { trigger: ".modal .o_field_widget[name=line_ids]:has(.o_data_row:eq(7)):not(:has(.o_data_row:eq(8)))" },
        { trigger: ".modal .o_form_button_cancel, .modal .btn-close", run: "click" },
        { trigger: "body:not(:has(.modal))" },
    ],
});
