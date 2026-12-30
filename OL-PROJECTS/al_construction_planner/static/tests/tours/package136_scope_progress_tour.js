/** @odoo-module **/

/** Paquete 1.36, M136-06: «Registrar avance» de una obra que opera con su alcance. */
import { registry } from "@web/core/registry";
import { inputFiles } from "@web/../tests/utils";

const choose = (field, text, label) => [
    { trigger: `.modal div[name='${field}'] input`, run: `edit ${text}` },
    { trigger: `.o-autocomplete--dropdown-item:contains("${label || text}")`, run: "click" },
];

registry.category("web_tour.tours").add("package136_scope_progress", {
    steps: () => [
        ...choose("project_id", "p136f", "Obra solo alcance"),
        { trigger: ".modal div[name='base']:contains(Alcance)" },
        { trigger: ".modal:not(:has(div[name='activity_id']))" },
        { trigger: ".modal div[name='stage_id'] input" },
        ...choose("task_ids", "BAÑO 08"),
        { trigger: ".modal div[name='scope_count_text']:contains(1 ambiente)" },
        {
            trigger: ".modal .o_field_many2many_binary",
            async run() {
                const file = new File([Uint8Array.from([137, 80, 78, 71])], "foto.png", { type: "image/png" });
                await inputFiles(".modal .o_field_many2many_binary input[type=file]", [file]);
            },
        },
        { trigger: ".modal .o_field_many2many_binary .o_attachment:contains(foto)" },
        {
            trigger: ".modal .o_cp_scope_note",
            run() {
                const { bottom } = document.querySelector(".modal footer").getBoundingClientRect();
                if (bottom > window.innerHeight) {
                    throw new Error("El pie del diálogo no entra en 1280 × 720");
                }
            },
        },
        { trigger: ".modal button[name='action_register']", run: "click" },
        { trigger: ".o_list_view td[name='state_shown']:contains(Reportado)" },
        { trigger: ".o_list_view td[name='report_pct']:contains(100)" },
    ],
});
