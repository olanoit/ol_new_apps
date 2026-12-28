/** @odoo-module **/

/**
 * «Cargar desde Project» (paquete 30 de CREVAL, CR-225). La ventana solo pinta
 * lo que compara el servidor y le devuelve cada respuesta: qué filas se aplican,
 * dónde va una sin ubicar, qué versión queda si cambió en los dos lados.
 */
import { Component, onWillStart, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { getDataURLFromFile } from "@web/core/utils/urls";
import { StartChangeDialog } from "./single_schedule";

const LOAD = "construction.project.load";
/** El módulo de Ventas pone aquí la ventana «Homologar partidas». */
export const homologators = registry.category("construction_project_homologation");

export class ProjectLoadDialog extends Component {
    static template = "al_construction_planner.ProjectLoadDialog";
    static components = { Dialog };
    static props = {
        siteId: Number,
        // Una carga para leerla o seguirla; sin ella, se elige el archivo.
        loadId: { type: Number, optional: true },
        // Lo que se hace al cambiar la obra.
        onDone: { type: Function, optional: true },
        close: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.dialogs = useService("dialog");
        this.notification = useService("notification");
        this.fileInput = useRef("file");
        this.state = useState({
            busy: false, start: null, load: null, filter: "changes", closed: {}, moved: "", dragging: false,
        });
        onWillStart(async () => {
            if (this.props.loadId) {
                this.state.load = await this.call("compare", [[this.props.loadId]]);
            } else {
                await this.refreshStart();
            }
        });
    }

    call(method, args) {
        return this.orm.call(LOAD, method, args);
    }

    async refreshStart() {
        this.state.start = await this.call("open_site", [this.props.siteId]);
    }

    get title() {
        return this.state.load?.title || _t("Cargar desde Project · %s", this.state.start?.name || "");
    }

    /** Una llamada a la vez; si falla, el aviso es el de siempre. */
    async busy(work) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            return await work();
        } finally {
            this.state.busy = false;
        }
    }

    // ------------------------------------------------------------------
    // El archivo
    // ------------------------------------------------------------------
    async readFile(file) {
        if (!file) {
            return;
        }
        await this.busy(async () => {
            const content = (await getDataURLFromFile(file)).split(",")[1] || "";
            this.show(await this.call("read_file", [this.props.siteId, file.name, content]));
        });
    }

    async onFile(ev) {
        const input = ev.target;
        try {
            await this.readFile(input.files[0]);
        } finally {
            // El mismo archivo, corregido, se puede elegir otra vez.
            input.value = "";
        }
    }

    onDrop(ev) {
        this.state.dragging = false;
        return this.readFile(ev.dataTransfer.files[0]);
    }

    resume() {
        return this.busy(async () => this.show(await this.call("compare", [[this.state.start.saved.id]])));
    }

    undo() {
        return this.busy(async () => {
            const text = await this.call("undo_load", [[this.state.start.undo]]);
            this.notification.add(text, { type: "success" });
            this.props.onDone?.();
            await this.refreshStart();
        });
    }

    // ------------------------------------------------------------------
    // Las filas
    // ------------------------------------------------------------------
    show(load) {
        this.state.load = load;
        this.state.moved = load.moved || "";
        if (!this.filters.some((filter) => filter.key === this.state.filter)) {
            this.state.filter = "changes";
        }
    }

    get filters() {
        return [
            { key: "changes", text: _t("Todo lo que cambia") },
            { key: "ask", text: _t("Lo que falta responder") },
            ...this.state.load.counts.filter((count) => count.key !== "same"),
            { key: "all", text: _t("Todas las filas") },
        ];
    }

    isShown(row) {
        const { filter } = this.state;
        if (filter === "changes") {
            return row.kind !== "same";
        }
        if (filter === "ask") {
            return this.isPending(row);
        }
        return filter === "all" || row.kind === filter;
    }

    isPending(row) {
        return ["place", "homologate", "confirm"].includes(row.input) || (row.input === "choose" && !row.choice);
    }

    get groups() {
        return this.state.load.groups
            .map((group) => ({ ...group, rows: group.rows.filter((row) => this.isShown(row)) }))
            .filter((group) => group.rows.length);
    }

    toggleGroup(name) {
        this.state.closed[name] = !this.state.closed[name];
    }

    /** Guarda la misma respuesta en todas las filas del archivo de ``row``. */
    answer(row, values) {
        const answers = Object.fromEntries(row.ids.map((id) => [id, values]));
        return this.busy(async () => this.show(await this.call("answer", [[this.state.load.id], answers])));
    }

    async place(row, value) {
        if (value) {
            await this.answer(row, { place: Number(value) });
        }
    }

    /** «Dejar fuera»: la fila no se ubica ni se homologa. */
    leaveOut(row) {
        return this.answer(row, { apply: false });
    }

    async changeStart(row) {
        const question = await this.busy(() => this.call("start_question", [[this.state.load.id], row.key]));
        if (question) {
            this.dialogs.add(StartChangeDialog, {
                question, answer: (reason) => this.answer(row, { start: reason }),
            });
        }
    }

    get canHomologate() {
        return homologators.contains("open");
    }

    homologate() {
        return this.busy(() => homologators.get("open")(this.env, this.state.load.id, (load) => this.show(load)));
    }

    // ------------------------------------------------------------------
    // Terminar
    // ------------------------------------------------------------------
    apply() {
        return this.busy(async () => {
            const { id, stamp } = this.state.load;
            const result = await this.call("apply_load", [[id], stamp]);
            if (!result.done) {
                return this.show(result);
            }
            this.notification.add(result.text, { type: "success", sticky: true });
            this.props.onDone?.(result);
            this.props.close();
        });
    }

    save() {
        return this.busy(async () => {
            await this.call("save_for_later", [[this.state.load.id]]);
            this.notification.add(_t("Guardada. Ábrala otra vez en «Cargar desde Project»."), { type: "success" });
            this.props.close();
        });
    }
}

/** «Ver el detalle de la comparación», desde el plan. */
registry.category("actions").add("construction_project_load", (env, action) => {
    env.services.dialog.add(ProjectLoadDialog, {
        siteId: action.params.project_id, loadId: action.params.load_id,
    });
});
