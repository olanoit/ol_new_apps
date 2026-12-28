/**
 * Paquete 30 de CREVAL, correcciones, punto 9: la hoja que deja de guardar lo dice y
 * se recupera sola.
 *
 * Un cambio sale cuando el servidor confirma el anterior. Si la confirmación no llega
 * (red cortada, un error del servidor, un aviso perdido) la cola se queda esperando y
 * lo escrito después nunca se envía. ``SheetSync`` vigila la cola: pide lo que se
 * guardó desde la última revisión que conoce la sesión y vuelve a enviar lo que falta.
 */
import { ClientDisconnectedError } from "@odoo/o-spreadsheet";
import { SpreadsheetAction } from "@documents_spreadsheet/bundle/actions/spreadsheet_action";
import { onMounted, onWillUnmount, useSubEnv } from "@odoo/owl";
import { SpreadsheetNavbar } from "@spreadsheet_edition/bundle/components/spreadsheet_navbar/spreadsheet_navbar";
import { SpreadsheetCollaborativeChannel } from "@spreadsheet_edition/bundle/o_spreadsheet/collaborative/spreadsheet_collaborative_channel";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { ConnectionLostError } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";

const WRITES = ["REMOTE_REVISION", "REVISION_UNDONE", "REVISION_REDONE"];
/** Sin confirmar durante este tiempo, se avisa. */
export const WARN_AFTER = 15000;
/** Cuánto se espera antes de cada intento. */
const RETRY_AFTER = [3000, 5000, 10000, 20000];
/** Un envío o una consulta sin respuesta en este tiempo se da por perdido. */
const LOST_AFTER = 15000;
/** Lo que se espera al salir de la hoja para terminar de guardar. */
const LEAVE_AFTER = 10000;
/** Tras una descarga, el navegador anuncia que se va y se queda. */
const REJOIN_AFTER = 1000;

const pause = (delay) => new Promise((resolve) => browser.setTimeout(resolve, delay));

patch(SpreadsheetCollaborativeChannel.prototype, {
    async sendMessage(message) {
        if (!WRITES.includes(message.type)) {
            return super.sendMessage(...arguments);
        }
        const flight = (this.constructionFlight = { since: Date.now(), again: this.constructionAgain });
        try {
            return await super.sendMessage(...arguments);
        } catch (error) {
            if (flight.again) {
                // El primer intento ya mostró el error: se sigue intentando.
                throw new ClientDisconnectedError("", { cause: error });
            }
            throw error;
        } finally {
            if (this.constructionFlight === flight) {
                this.constructionFlight = null;
            }
        }
    },
});

export class SheetSync {
    /**
     * @param {Object} session la de la hoja (``model.session``)
     * @param {Object} options
     * @param {Function} options.missing ``(revisión) => mensajes | false``
     * @param {Function} options.changed recibe desde cuándo hay cambios sin guardar, o null
     */
    constructor(session, { missing, changed }) {
        this.session = session;
        this.missing = missing;
        this.changed = changed;
        this.seen = new Map();
        this.head = undefined;
        this.unsaved = null;
    }

    get pending() {
        return this.session.pendingMessages.length > 0;
    }

    start() {
        this.timer = browser.setInterval(() => this.check(), 1000);
    }

    stop() {
        browser.clearInterval(this.timer);
    }

    check() {
        const now = Date.now();
        const ids = this.session.pendingMessages.map((message) => message.nextRevisionId);
        this.seen = new Map(ids.map((id) => [id, this.seen.get(id) ?? now]));
        if (ids[0] !== this.head) {
            // Se confirmó uno: la cola avanza.
            this.head = ids[0];
            this.since = now;
            this.tries = 0;
            this.next = now + RETRY_AFTER[0];
        }
        const unsaved = ids.length && now - this.since >= WARN_AFTER ? Math.min(...this.seen.values()) : null;
        if (unsaved !== this.unsaved) {
            this.unsaved = unsaved;
            this.changed(unsaved && new Date(unsaved));
        }
        if (ids.length && now >= this.next) {
            this.retry();
        }
    }

    /** Recibe lo que falte y vuelve a enviar lo que está sin confirmar. */
    async retry() {
        if (this.busy) {
            return;
        }
        this.busy = true;
        try {
            await this.recover();
        } finally {
            this.busy = false;
            this.next = Date.now() + RETRY_AFTER[Math.min(++this.tries, RETRY_AFTER.length - 1)];
        }
        this.check();
    }

    async recover() {
        const { session, head } = this;
        let messages = [];
        try {
            messages = await Promise.race([
                this.missing(session.getRevisionId()),
                pause(LOST_AFTER).then(() => Promise.reject(new ConnectionLostError())),
            ]);
        } catch (error) {
            if (error instanceof ConnectionLostError) {
                return;
            }
        }
        if (messages === false) {
            // Otra persona rehízo la hoja: se carga de nuevo, como con su aviso.
            session.trigger("unexpected-revision-id");
            return;
        }
        for (const message of messages) {
            const mine = session.pendingMessages.some((own) => own.nextRevisionId === message.nextRevisionId);
            session.onMessageReceived(mine ? { ...message, clientId: session.clientId } : message);
        }
        const channel = session.transportService;
        const flying = channel.constructionFlight;
        if (session.pendingMessages[0]?.nextRevisionId !== head || (flying && Date.now() - flying.since < LOST_AFTER)) {
            return;
        }
        session.waitingAck = false;
        channel.constructionAgain = true;
        try {
            session.sendPendingMessage();
        } finally {
            channel.constructionAgain = false;
        }
    }

    /** Espera a que se guarde todo. Devuelve si lo logró. */
    async settled(delay) {
        const until = Date.now() + delay;
        while (this.pending && Date.now() < until) {
            await pause(200);
        }
        return !this.pending;
    }
}

patch(SpreadsheetAction.prototype, {
    setup() {
        super.setup(...arguments);
        this.state.constructionUnsaved = "";
        useSubEnv({ constructionUnsaved: () => this.state.constructionUnsaved });
        onMounted(() => {
            if (!this.model || this.isReadonly || !this.data?.construction_sheet_kind) {
                return;
            }
            this.constructionSync = new SheetSync(this.model.session, {
                missing: (revision) => this.orm.silent.call(
                    "documents.document", "construction_sheet_revisions",
                    [[this.resId], revision, this.accessToken]),
                changed: (since) => {
                    this.state.constructionUnsaved = since
                        ? since.toLocaleTimeString("es-PE", { hour: "2-digit", minute: "2-digit", hour12: false })
                        : "";
                },
            });
            this.constructionSync.start();
        });
        onWillUnmount(() => this.constructionSync?.stop());
    },

    async _leaveSpreadsheet(leaving) {
        const sync = this.constructionSync;
        if (!sync || this.constructionReplaced) {
            return super._leaveSpreadsheet(...arguments);
        }
        if (leaving?.type === "beforeunload") {
            if (sync.pending) {
                // El navegador pregunta; la sesión sigue por si se queda.
                leaving.preventDefault();
                leaving.returnValue = true;
                return;
            }
            // Una descarga también anuncia que se va, y la página se queda: sin
            // volver a entrar, nada de lo que se escriba después se guardaría.
            browser.setTimeout(() => {
                if (this.constructionSync === sync && !this.constructionLeft) {
                    this.model.joinSession();
                }
            }, REJOIN_AFTER);
            return super._leaveSpreadsheet(...arguments);
        }
        if (sync.pending && !leaving?.forceLeave && !(await this.constructionSettle(sync))) {
            return false;
        }
        this.constructionLeft = true;
        sync.stop();
        return super._leaveSpreadsheet(...arguments);
    },

    /** Al ir a otra pantalla, termina de guardar; si no se puede, pregunta. */
    async constructionSettle(sync) {
        const { ui } = this.env.services;
        ui.block({ message: _t("Guardando los últimos cambios de la hoja…") });
        try {
            if (await sync.settled(LEAVE_AFTER)) {
                return true;
            }
        } finally {
            ui.unblock();
        }
        return new Promise((resolve) => {
            this.env.services.dialog.add(ConfirmationDialog, {
                title: _t("Hay cambios sin guardar"),
                body: _t("Los últimos cambios de la hoja no se han guardado. Si sale, se pierden."),
                confirmLabel: _t("Seguir en la hoja"),
                cancelLabel: _t("Salir sin guardar"),
                confirm: () => resolve(false),
                cancel: () => resolve(true),
                dismiss: () => resolve(false),
            });
        });
    },

    constructionRetrySave() {
        return this.constructionSync.retry();
    },
});

patch(SpreadsheetNavbar.prototype, {
    /** Pasó el tiempo sin confirmar: ya no se dice «Guardando». */
    get constructionUnsaved() {
        return this.env.constructionUnsaved?.() || "";
    },
});
