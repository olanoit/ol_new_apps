/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.27, M127-06: tablero por etapa, lista y «Soles · Cantidad». */
registry.category("web_tour.tours").add("al_construction_package127_board", {
    steps: () => [
        { trigger: ".o_cr_board .o_kanban_group:nth-child(1) .o_column_title:contains(Análisis)" },
        { trigger: ".o_cr_board .o_kanban_group:nth-child(1) .o_cr_subtitle:contains(material real y aprobación)" },
        { trigger: ".o_cr_board .o_kanban_group:nth-child(6) .o_column_title:contains(Instalación)" },
        { trigger: ".o_cr_board .o_kanban_group:nth-child(1) .o_kanban_record:contains(Piso 3) .o_cr_status:contains(En análisis)" },
        { trigger: ".o_kanban_record:contains(Piso 3) .o_cr_real:contains(Sin real)" },
        { trigger: ".o_kanban_record:contains(Piso 3) .o_cr_next:contains(Aprobar requerimiento · planta)" },
        { content: "Sin desplazamiento horizontal a 1280 px", trigger: ".o_cr_board",
          run: () => {
              const board = document.querySelector(".o_kanban_renderer");
              if (board.scrollWidth > board.clientWidth + 2) {
                  throw new Error(`El tablero se desplaza: ${board.scrollWidth} > ${board.clientWidth}`);
              }
          } },
        { trigger: ".o_cr_measure button[data-measure=qty]", run: "click" },
        { trigger: ".o_kanban_record:contains(Piso 3) .o_cr_figures:contains(planchas)" },
        { trigger: ".o_cr_measure button[data-measure=amount]", run: "click" },
        { trigger: ".o_switch_view.o_list", run: "click" },
        { trigger: ".o_cr_board_list th:contains(Obra · piso)" },
        { trigger: ".o_cr_board_list th:contains(Siguiente paso)" },
        { trigger: ".o_cr_board_list .o_data_row:contains(Piso 3) td:contains(Análisis)" },
        { trigger: ".o_cr_board_list .o_data_row:contains(Piso 3) .o_cr_status:contains(En análisis)" },
        { trigger: ".o_cr_measure button[data-measure=qty]" },
        { trigger: ".o_cr_board_list .o_data_row:contains(Piso 3) .o_data_cell:first", run: "click" },
        { content: "Solo lectura en el versus", trigger: ".o_rw_panel_seg button[data-tab=versus].o_rw_on" },
        { trigger: ".o_rw:not(:has(.o_rw_analysis_btn))" },
    ],
});
