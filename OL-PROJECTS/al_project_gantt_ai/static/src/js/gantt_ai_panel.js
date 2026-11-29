/** @odoo-module **/

/**
 * Panel de chat del asistente de IA.
 *
 * No sabe nada del diagrama: recibe por props una función que le dice qué
 * tareas se están viendo y otra para aplicar un changeset. Toda la lógica de
 * datos, prompt y validación está en el servidor (`al.gantt.ai`); aquí solo hay
 * conversación y revisión de propuestas.
 */
import { Component, onPatched, onWillUnmount, proxy, signal, t, usePlugin, useProps } from "@odoo/owl";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { createDictation, isDictationSupported, joinDictation } from "./speech_dictation";

export class GanttAiPanel extends Component {
    static template = "al_project_gantt_ai.GanttAiPanel";
    props = useProps({
        // () => ({ task_ids, project_ids }) — lo que se está viendo ahora mismo.
        getContext: t.function(),
        // (changeset) => Promise — reutiliza la escritura del módulo base.
        applyProposals: t.function(),
        close: t.function(),
        status: t.object().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = usePlugin(NotificationPlugin);
        this.scrollRef = signal.ref();
        this.inputRef = signal.ref();

        this.state = proxy({
            messages: [],
            input: "",
            loading: false,
            // Dictado por voz: el navegador transcribe y aquí llega texto.
            listening: false,
        });
        this.dictation = null;
        this.dictationBase = "";
        onWillUnmount(() => this.dictation?.stop());

        // Al llegar una respuesta el panel debe quedar abajo del todo.
        onPatched(() => {
            if (this.pendingScroll && this.scrollRef()) {
                this.scrollRef().scrollTop = this.scrollRef().scrollHeight;
                this.pendingScroll = false;
            }
        });
    }

    get modelLabel() {
        const status = this.props.status || {};
        return status.model ? `${status.provider} · ${status.model}` : "";
    }

    get suggestions() {
        return [
            _t("¿Qué tareas van con retraso?"),
            _t("¿Hay solapamientos en la ruta crítica?"),
            _t("Reparte mejor la carga del próximo mes"),
        ];
    }

    onInput(event) {
        this.state.input = event.target.value;
    }

    // ------------------------------------------------------------------
    // Dictado por voz
    // ------------------------------------------------------------------
    /** Lo activa el administrador (Ajustes) y lo ofrece el navegador. */
    get canDictate() {
        return Boolean(this.props.status?.voice_input) && isDictationSupported();
    }

    get micTitle() {
        return this.state.listening
            ? _t("Detener el dictado")
            : _t("Dictar la pregunta por voz");
    }

    toggleDictation() {
        if (!this.dictation) {
            this.dictation = createDictation({
                lang: user.lang,
                onText: (text) => {
                    // Lo dictado se añade a lo que ya estaba escrito.
                    this.state.input = joinDictation(this.dictationBase, text);
                },
                onState: (listening) => {
                    this.state.listening = listening;
                    if (!listening) {
                        this.inputRef.el?.focus();
                    }
                },
                onError: (code) => this.onDictationError(code),
            });
        }
        if (this.state.listening) {
            this.dictation.stop();
            return;
        }
        this.dictationBase = this.state.input;
        this.dictation.start();
    }

    onDictationError(code) {
        const messages = {
            "not-allowed": _t("El navegador no tiene permiso para usar el micrófono. Permítalo en la barra de direcciones y vuelva a intentarlo."),
            "service-not-allowed": _t("El navegador no tiene permiso para usar el micrófono. Permítalo en la barra de direcciones y vuelva a intentarlo."),
            "audio-capture": _t("No se encontró ningún micrófono."),
            "no-speech": _t("No se escuchó nada. Pulse el micrófono y hable."),
            network: _t("El servicio de voz del navegador no responde. Revise la conexión."),
        };
        this.notification.add(messages[code] || _t("No se pudo usar el dictado por voz."), {
            type: code === "no-speech" ? "info" : "warning",
        });
    }

    onKeydown(event) {
        // Enter envía; Mayús+Enter salta de línea, como en cualquier chat.
        if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            this.send();
        }
    }

    useSuggestion(text) {
        this.state.input = text;
        this.inputRef()?.focus();
    }

    /**
     * Historial que se reenvía al servidor: solo texto, sin propuestas.
     *
     * Las propuestas ya aplicadas no se repiten: la siguiente pregunta llevará
     * el estado real de las tareas en el contexto, que es más fiable que el
     * recuerdo de lo que se propuso.
     */
    buildHistory() {
        return this.state.messages
            .filter((message) => !message.error && message.text)
            .map((message) => ({ role: message.role, content: message.text }));
    }

    async send() {
        const question = this.state.input.trim();
        if (!question || this.state.loading) {
            return;
        }
        // Al enviar se deja de escuchar: lo que llegue después no es de esta pregunta.
        this.dictation?.stop();
        const history = this.buildHistory();
        this.state.messages.push({ role: "user", text: question });
        this.state.input = "";
        this.state.loading = true;
        this.pendingScroll = true;

        try {
            const context = this.props.getContext();
            const result = await this.orm.call("al.gantt.ai", "ask", [
                {
                    question,
                    history,
                    task_ids: context.task_ids,
                    project_ids: context.project_ids,
                },
            ]);
            this.state.messages.push({
                role: "assistant",
                text: result.answer || "",
                summary: result.summary || "",
                proposals: (result.proposals || []).map((proposal) => ({
                    ...proposal,
                    selected: true,
                })),
                warnings: result.warnings || [],
                applied: false,
            });
        } catch (error) {
            // El error se muestra dentro de la conversación en lugar de abrir el
            // diálogo de Odoo: no es un fallo de la vista, es una respuesta.
            this.state.messages.push({
                role: "assistant",
                error: true,
                text: error?.data?.message || error?.message || _t("No se pudo consultar al asistente."),
                proposals: [],
                warnings: [],
            });
        } finally {
            this.state.loading = false;
            this.pendingScroll = true;
        }
    }

    toggleProposal(proposal) {
        proposal.selected = !proposal.selected;
    }

    selectedCount(message) {
        return (message.proposals || []).filter((proposal) => proposal.selected).length;
    }

    /**
     * Aplica lo marcado a través del contrato de escritura del módulo base:
     * el servidor vuelve a comprobar los permisos de cada tarea, así que una
     * propuesta sobre algo que el usuario no puede tocar se rechaza aquí igual
     * que si hubiera arrastrado la barra.
     */
    async applySelected(message) {
        const selected = (message.proposals || []).filter((proposal) => proposal.selected);
        if (!selected.length) {
            this.notification.add(_t("Marque al menos una propuesta."), { type: "warning" });
            return;
        }
        this.state.loading = true;
        try {
            await this.props.applyProposals({
                tasks: { update: selected.map((proposal) => proposal.values) },
            });
            message.applied = true;
            this.notification.add(
                selected.length === 1
                    ? _t("Se aplicó 1 cambio.")
                    : _t("Se aplicaron %s cambios.", selected.length),
                { type: "success" }
            );
        } finally {
            this.state.loading = false;
        }
    }

    clear() {
        this.state.messages = [];
    }
}
