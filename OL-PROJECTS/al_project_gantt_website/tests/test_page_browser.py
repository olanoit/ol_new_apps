# -*- coding: utf-8 -*-
"""La página en un navegador real: abre con la selección del usuario, pinta
los proyectos como etiquetas y agregar otro lo guarda como preferencia."""
from odoo.tests.common import HttpCase, tagged

LOGIN = 'gantt.web.browser'

PAGE_CODE = """
(async () => {
    const wait = async (check, what) => {
        for (let i = 0; i < 100; i++) {
            if (check()) { return; }
            await new Promise((resolve) => setTimeout(resolve, 100));
        }
        throw new Error("No se cumplió: " + what);
    };
    const page = document.querySelector(".algantt-page");
    const tags = () => [...page.querySelectorAll(".algantt-project-tag")].map((t) => t.innerText.trim());

    // Abre con la selección guardada (un proyecto), no con todos.
    if (tags().length !== 1 || !tags()[0].includes("Proyecto web A")) {
        throw new Error("Etiquetas al abrir: " + JSON.stringify(tags()));
    }
    await wait(() => page.querySelector(".gantt_task_line"), "barras del diagrama");

    // El buscador ofrece los demás proyectos visibles; elegir uno lo agrega.
    const input = page.querySelector(".algantt-project-input");
    input.focus();
    input.value = "web B";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await wait(() => page.querySelector(".algantt-project-menu.show .algantt-project-option"), "opciones");
    const options = [...page.querySelectorAll(".algantt-project-option")].map((o) => o.innerText);
    if (options.length !== 1 || !options[0].includes("Proyecto web B")) {
        throw new Error("Opciones: " + JSON.stringify(options));
    }
    page.querySelector(".algantt-project-option").dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true }));
    await wait(() => tags().length === 2, "dos etiquetas");

    // Búsqueda con contador y botón de limpiar.
    const search = page.querySelector(".algantt-search");
    search.value = "Tarea de B";
    search.dispatchEvent(new Event("input", { bubbles: true }));
    const count = page.querySelector(".algantt-search-count");
    if (count.classList.contains("d-none") || !count.innerText.includes("1 coincidencia")) {
        throw new Error("Contador de búsqueda: " + count.innerText);
    }
    page.querySelector(".algantt-search-clear").click();
    if (search.value || !count.classList.contains("d-none")) {
        throw new Error("La búsqueda no se limpió");
    }

    // No se puede quitar el último proyecto; sí uno de dos.
    page.querySelector(".algantt-project-tag .algantt-project-remove").click();
    await wait(() => tags().length === 1 && tags()[0].includes("Proyecto web B"), "queda B");
    page.querySelector(".algantt-project-tag .algantt-project-remove").click();
    await new Promise((resolve) => setTimeout(resolve, 300));
    if (tags().length !== 1) {
        throw new Error("Se quitó el último proyecto");
    }
    console.log("test successful");
})();
"""


@tagged('post_install', '-at_install')
class TestGanttWebsitePage(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # browser_js inicia sesión con la contraseña igual al usuario.
        cls.user = cls.env['res.users'].create({
            'name': 'Interno del Gantt (navegador)',
            'login': LOGIN,
            'password': LOGIN,
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('project.group_project_user').id,
                cls.env.ref('al_project_gantt_base.group_gantt_user').id,
            ])],
        })
        Project = cls.env['project.project']
        cls.project_a = Project.create({'name': 'Proyecto web A', 'privacy_visibility': 'employees'})
        cls.project_b = Project.create({'name': 'Proyecto web B', 'privacy_visibility': 'employees'})
        field_map = cls.env['al.gantt.field.map'].get_map()
        for project, name in ((cls.project_a, 'Tarea de A'), (cls.project_b, 'Tarea de B')):
            values = {'name': name, 'project_id': project.id,
                      field_map['date_end']: '2026-10-15 12:00:00'}
            if field_map['date_start']:
                values[field_map['date_start']] = '2026-10-12 08:00:00'
            cls.env['project.task'].create(values)
        cls.user.al_gantt_project_ids = cls.project_a

    def test_page_opens_with_tags_and_saves_the_selection(self):
        self.browser_js('/gantt', PAGE_CODE,
                        ready="Boolean(document.querySelector('.algantt-project-tag'))",
                        login=LOGIN, timeout=90)
        self.user.invalidate_recordset()
        self.assertEqual(self.user.al_gantt_project_ids, self.project_b,
                         'la selección final queda como preferencia del usuario')
