/** @odoo-module **/
/**
 * Paquete 32 de CREVAL, CR-234: el libro de APU y presupuesto se carga a la hoja de
 * trabajo. La ventana es la misma desde la cotización y desde la hoja; si la
 * cotización ya tiene hoja, el archivo elegido espera aquí a que la hoja abra.
 */
import { Component, onMounted, useRef, useState, xml } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

export const MAX_BYTES = 60 * 1024 * 1024;

/** El archivo elegido en la cotización, mientras se abre su hoja. */
export const waitingBook = {
    file: null,
    take() {
        const { file } = this;
        this.file = null;
        return file;
    },
};

/** ``{name, data}`` del archivo, ``data`` en base64. */
export function readFile(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve({ name: file.name, data: reader.result.split(",")[1] || "" });
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(file);
    });
}

/**
 * La vista previa. ``preview(archivo)`` la pide (nada, si sigue en otra ventana) y ``apply(archivo)`` la carga;
 * ``data`` y ``file`` si ya se leyó el archivo antes de abrir la ventana.
 */
export class BookLoadDialog extends Component {
    static components = { Dialog };
    static props = {
        close: Function, preview: Function, apply: Function, sheet: { type: String, optional: true },
        data: { type: Object, optional: true }, file: { type: Object, optional: true },
    };
    static template = xml`
        <Dialog title="title" size="'xl'">
            <div t-ref="body" class="o_construction_book_load">
                <div class="row mb-3 align-items-center">
                    <div class="col-1 fw-bold">Archivo</div>
                    <div class="col-5 text-break">
                        <span t-if="state.file" class="me-2 o_construction_book_file" t-esc="state.file.name"/>
                        <label t-att-class="'btn btn-sm mb-0 ' + (state.file ? 'btn-link p-0' : 'btn-primary')">
                            <t t-esc="state.file ? 'Elegir otro' : 'Elegir archivo…'"/>
                            <input type="file" accept=".xlsx" class="d-none" t-att-disabled="state.busy"
                                   t-on-change="choose"/>
                        </label>
                    </div>
                    <div class="col-1 fw-bold">Hoja</div>
                    <div class="col-5 text-break" t-esc="sheet"/>
                </div>
                <div t-if="state.busy" class="text-muted"><i class="fa fa-spin fa-spinner me-2"/><t t-esc="state.busy"/></div>
                <div t-elif="state.error" class="alert alert-danger py-2" t-esc="state.error"/>
                <t t-elif="data">
                    <t t-if="data.errors.length">
                        <p class="text-danger mb-2 o_construction_book_errors" t-esc="errorTitle"/>
                        <div class="overflow-auto" style="max-height: 45vh">
                            <table class="table table-sm mb-0">
                                <thead class="sticky-top bg-view"><tr><th>Hoja</th><th class="text-end">Fila</th><th>Motivo</th></tr></thead>
                                <tbody>
                                    <tr t-foreach="data.errors" t-as="error" t-key="error_index">
                                        <td class="text-nowrap" t-esc="error[0]"/><td class="text-end" t-esc="error[1]"/>
                                        <td t-esc="error[2]"/>
                                    </tr>
                                </tbody>
                            </table>
                        </div>
                    </t>
                    <t t-else="">
                        <table class="table table-sm mb-3 o_construction_book_tabs">
                            <thead>
                                <tr><th>Pestaña de la hoja</th><th class="text-end">Nuevas</th><th class="text-end">Cambian</th>
                                    <th class="text-end">Sin cambios</th><th class="text-end">No se aplican</th></tr>
                            </thead>
                            <tbody>
                                <tr t-foreach="data.tabs" t-as="tab" t-key="tab.name" t-att-data-tab="tab.name">
                                    <td t-esc="tab.name"/>
                                    <td t-foreach="kinds" t-as="kind" t-key="kind[0]" class="text-end"
                                        t-att-class="tab[kind[0]] ? kind[1] : ''" t-att-data-kind="kind[0]" t-esc="tab[kind[0]]"/>
                                </tr>
                            </tbody>
                        </table>
                        <p t-foreach="data.notes" t-as="note" t-key="note_index" class="mb-1 o_construction_book_note" t-esc="note"/>
                        <div class="alert alert-info py-2 mt-3 mb-0">Se guarda antes una versión de la hoja. La cotización no cambia hasta que use «Pasar a la cotización».</div>
                    </t>
                </t>
            </div>
            <t t-set-slot="footer">
                <button class="btn btn-primary o_construction_book_apply" t-att-disabled="!ready" t-on-click="load">Cargar a la hoja</button>
                <button class="btn btn-secondary" t-att-disabled="state.loading" t-on-click="() => this.props.close()">Cancelar</button>
            </t>
        </Dialog>
    `;

    setup() {
        this.title = _t("Cargar Excel a la hoja");
        this.kinds = [
            ["new", "fw-bold text-success"], ["change", "fw-bold text-warning-emphasis"],
            ["same", ""], ["rejected", "fw-bold text-danger"],
        ];
        this.state = useState({
            file: this.props.file || null, data: this.props.data || null, busy: "", error: "", loading: false,
        });
        const body = useRef("body");
        onMounted(() => {
            const dialog = body.el.closest(".modal-dialog");
            if (dialog) {
                dialog.style.maxWidth = "1080px";
            }
        });
    }

    get data() {
        return this.state.data;
    }

    get sheet() {
        return this.data?.info.sheet || this.props.sheet || "";
    }

    get errorTitle() {
        const { error_count: count, errors } = this.data;
        return count === 1 ? _t("El libro tiene 1 error: corríjalo y vuelva a cargarlo.")
            : count > errors.length
                ? _t("El libro tiene %(count)s errores; se ven los primeros %(shown)s. Corríjalos y vuelva a cargarlo.",
                    { count, shown: errors.length })
                : _t("El libro tiene %s errores: corríjalos y vuelva a cargarlo.", count);
    }

    get ready() {
        return Boolean(this.data && !this.data.errors.length && !this.state.busy && !this.state.error);
    }

    async choose(ev) {
        const [file] = ev.target.files;
        if (!file) {
            return;
        }
        Object.assign(this.state, { data: null, error: "", file: { name: file.name } });
        if (file.size > MAX_BYTES) {
            this.state.error = _t("El archivo pesa más de 60 MB.");
            return;
        }
        await this.run(_t("Leyendo el libro…"), async () => {
            const read = await readFile(file);
            this.state.file = read;
            this.state.data = await this.props.preview(read);
            if (!this.state.data) {
                // La vista previa sigue en otra ventana.
                this.props.close();
            }
        });
    }

    async load() {
        this.state.loading = true;
        const done = await this.run(_t("Cargando el libro a la hoja…"), () => this.props.apply(this.state.file));
        this.state.loading = false;
        if (done) {
            this.props.close();
        }
    }

    /** El motivo de un rechazo se lee en la misma ventana. */
    async run(message, action) {
        this.state.busy = message;
        try {
            await action();
            return true;
        } catch (error) {
            if (!error?.data?.message) {
                throw error;
            }
            this.state.error = error.data.message;
            return false;
        } finally {
            this.state.busy = "";
        }
    }
}

/** El botón de la cotización. */
registry.category("actions").add("construction_book_load", (env, action) => {
    const { orm, action: actions, dialog } = env.services;
    const { order_id: orderId, has_sheet: hasSheet, sheet } = action.params;
    const open = async (method, ...args) => actions.doAction(await orm.call("sale.order", method, [[orderId], ...args]));
    dialog.add(BookLoadDialog, {
        sheet,
        preview: async (file) => {
            if (!hasSheet) {
                return orm.call("sale.order", "construction_book_preview", [[orderId], file.name, file.data]);
            }
            // Lo que dice la hoja solo se sabe abierta: la vista previa sigue ahí.
            waitingBook.file = file;
            await open("action_construction_open_budget_sheet");
            return null;
        },
        apply: (file) => open("construction_book_load", file.name, file.data),
    });
});
