/** @odoo-module **/

import { registry } from "@web/core/registry";

/** Paquete 1.27, M127-06: tablero por etapa, lista y «Soles · Cantidad». */
registry.category("web_tour.tours").add("al_construction_package127_board", {
    steps: () => [
        { trigger: ".o_cr_board .o_kanban_group:nth-child(1) .o_column_title:contains(Análisis)" },
        { trigger: ".o_cr_board .o_kanban_group:nth-child(1) .o_cr_subtitle:contains(material real y aprobación)" },
        { trigger: ".o_cr_board .o_kanban_group:nth-child(6) .o_column_title:contains(Instalación)" },
        { trigger: ".o_kanban_record:contains(Piso 3) .o_cr_number:contains(RQF)" },
        { trigger: ".o_kanban_record:contains(Piso 3) .o_cr_content:contains(3 muebles)" },
        { trigger: ".o_kanban_record:contains(Piso 3) .o_cr_tags:contains(Por aprobar)" },
        { content: "Sin desplazamiento horizontal a 1280 px", trigger: ".o_cr_board",
          run: () => {
              const board = document.querySelector(".o_kanban_renderer");
              if (board.scrollWidth > board.clientWidth + 2) {
                  throw new Error(`El tablero se desplaza: ${board.scrollWidth} > ${board.clientWidth}`);
              }
          } },
        { trigger: ".o_kanban_record:contains(Piso 3) .o_dropdown_kanban .dropdown-toggle", run: "hover && click" },
        { trigger: ".o_cr_menu_step" },
        { trigger: ".o_kanban_record:contains(Piso 3) .o_dropdown_kanban .dropdown-toggle", run: "click" },
        { trigger: ".o_switch_view.o_list", run: "click" },
        { trigger: ".o_cr_board_list th:contains(Obra · piso)" },
        { trigger: ".o_cr_board_list th:contains(Siguiente paso)" },
        { trigger: ".o_cr_board_list .o_data_row:contains(Piso 3) td:contains(Análisis)" },
        { trigger: ".o_cr_board_list .o_data_row:contains(Piso 3) .o_cr_status:contains(Por aprobar)" },
        { trigger: ".o_cr_measure button[data-measure=qty]" },
        { trigger: ".o_cr_board_list .o_data_row:contains(Piso 3) .o_data_cell[name=name]", run: "click" },
        { content: "Abre la vista de trabajo", trigger: ".o_rw_work .o_rw_site:contains(Piso 3)" },
        { trigger: ".o_rw_mainbtn[data-action=approve]" },
    ],
});
