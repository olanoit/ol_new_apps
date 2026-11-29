# -*- coding: utf-8 -*-
"""Dictado por voz en un navegador real, con el reconocimiento de voz
simulado (el navegador de pruebas no tiene micrófono): el micrófono aparece,
lo dictado llega al cuadro de la pregunta y, apagado en Ajustes, no se ofrece."""
from odoo.tests.common import HttpCase, tagged

LOGIN = 'gantt.ai.browser'
URL = '/odoo/action-al_project_gantt_backend.action_gantt_backend'

#: Reconocimiento de voz de mentira: al empezar «oye» dos frases.
FAKE_SPEECH = """
    window.__speechLang = null;
    window.SpeechRecognition = class {
        start() {
            window.__speechLang = this.lang;
            setTimeout(() => this.onresult({ results: [[{ transcript: "qué tareas " }]] }), 50);
            setTimeout(() => this.onresult({ results: [[{ transcript: "qué tareas " }], [{ transcript: "van con retraso" }]] }), 120);
        }
        stop() { setTimeout(() => this.onend(), 20); }
    };
"""

HELPERS = """
    const wait = async (check, what) => {
        for (let i = 0; i < 100; i++) {
            if (check()) { return; }
            await new Promise((resolve) => setTimeout(resolve, 100));
        }
        throw new Error("No se cumplió: " + what);
    };
"""

VOICE_CODE = "(async () => {" + HELPERS + FAKE_SPEECH + """
    document.querySelector(".algantt-ai-toggle").click();
    await wait(() => document.querySelector(".algantt-ai-mic"), "micrófono en el panel");
    const mic = document.querySelector(".algantt-ai-mic");
    const input = document.querySelector(".algantt-ai-footer textarea");

    // Lo dictado se añade a lo que ya estaba escrito.
    input.value = "Dime";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    mic.click();
    await wait(() => mic.classList.contains("btn-danger"), "escuchando");
    await wait(() => input.value === "Dime qué tareas van con retraso", "texto dictado: " + input.value);
    if (!window.__speechLang || window.__speechLang.includes("_")) {
        throw new Error("Idioma del dictado: " + window.__speechLang);
    }
    mic.click();
    await wait(() => !mic.classList.contains("btn-danger"), "dictado detenido");
    if (input.value !== "Dime qué tareas van con retraso") {
        throw new Error("El texto cambió al detener: " + input.value);
    }
    console.log("test successful");
})();
"""

NO_VOICE_CODE = "(async () => {" + HELPERS + FAKE_SPEECH + """
    document.querySelector(".algantt-ai-toggle").click();
    await wait(() => document.querySelector(".algantt-ai-footer textarea"), "panel abierto");
    if (document.querySelector(".algantt-ai-mic")) {
        throw new Error("El micrófono se ofrece con el dictado apagado");
    }
    console.log("test successful");
})();
"""


@tagged('post_install', '-at_install')
class TestGanttAiVoice(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # browser_js inicia sesión con la contraseña igual al usuario.
        cls.user = cls.env['res.users'].create({
            'name': 'Usuario del asistente (navegador)',
            'login': LOGIN,
            'password': LOGIN,
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('project.group_project_user').id,
                cls.env.ref('al_project_gantt_base.group_gantt_user').id,
            ])],
        })
        project = cls.env['project.project'].create({
            'name': 'Proyecto del dictado', 'privacy_visibility': 'employees',
        })
        field_map = cls.env['al.gantt.field.map'].get_map()
        cls.env['project.task'].create({
            'name': 'Tarea del dictado', 'project_id': project.id,
            field_map['date_end']: '2026-10-15 12:00:00',
        })
        cls.user.al_gantt_project_ids = project
        params = cls.env['ir.config_parameter'].sudo()
        params.set_param('al_gantt_ai.provider', 'anthropic')
        params.set_param('al_gantt_ai.model', 'claude-opus-5-5')
        params.set_param('al_gantt_ai.api_key', 'sk-test-key')

    def _open(self, code):
        self.browser_js(URL, code, ready="Boolean(document.querySelector('.algantt-ai-toggle'))",
                        login=LOGIN, timeout=90)

    def test_dictation_fills_the_question(self):
        self.env['ir.config_parameter'].sudo().set_param('al_gantt_ai.voice_input', 'True')
        self._open(VOICE_CODE)

    def test_dictation_can_be_switched_off(self):
        self.env['ir.config_parameter'].sudo().set_param('al_gantt_ai.voice_input', 'False')
        self._open(NO_VOICE_CODE)
