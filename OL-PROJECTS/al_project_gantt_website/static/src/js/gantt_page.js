/** @odoo-module **/

/**
 * Página de Gantt del sitio web (solo usuarios internos).
 *
 * Usa el framework de «interactions» del frontend de Odoo 19. Igual que la
 * interfaz de backend, no consulta el ORM: pide los datos al endpoint
 * `/gantt/data`, que delega en `project.project.al_gantt_get_data()`.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { loadCSS, loadJS } from "@web/core/assets";
import { _t } from "@web/core/l10n/translation";
import { GANTT_LIB, toDhtmlxData } from "@al_project_gantt_base/js/gantt_adapter";
import {
    enableBaselineBars,
    applyZoom,
    configureGantt,
    parseGanttData,
    ZOOM_LEVELS,
} from "@al_project_gantt_base/js/gantt_setup";
import { enableEditing } from "@al_project_gantt_base/js/gantt_editing";
import { configureLightbox } from "@al_project_gantt_base/js/gantt_lightbox";
import {
    addTodayMarker,
    applySearch,
    applyWorkingCalendar,
    attachContextMenu,
    indentTask,
    outdentTask,
    toggleAllBranches,
    toggleFullscreen,
} from "@al_project_gantt_base/js/gantt_tools";
import {
    countActiveFilters,
    emptyFilters,
    filtersToOptions,
    isInvalidRange,
    selectedValues,
} from "@al_project_gantt_base/js/gantt_filters";

export class GanttPage extends Interaction {
    static selector = ".algantt-page";

    setup() {
        this.gantt = null;
        this.resizeObserver = null;
        this.selectedIds = [];
        this.zoom = "week";
        this.payload = null;
        this.ganttData = null;
        // `filters` es lo aplicado; el panel se lee al pulsar Aplicar.
        this.filters = emptyFilters();
        this.editor = null;
        this.criticalPath = false;
        this.baselineId = null;
        this.rescheduleChain = true;
        this.showWbs = false;
        this.hideDone = false;
        this.expanded = true;
        this.detachContextMenu = null;
        this.containerEl = this.el.querySelector(".algantt-container");
        this.projectTagsEl = this.el.querySelector(".algantt-project-tags");
        this.projectInputEl = this.el.querySelector(".algantt-project-input");
        this.projectMenuEl = this.el.querySelector(".algantt-project-menu");
        this.searchClearEl = this.el.querySelector(".algantt-search-clear");
        this.searchCountEl = this.el.querySelector(".algantt-search-count");
        this.emptyEl = this.el.querySelector(".algantt-empty");
        this.noticesEl = this.el.querySelector(".algantt-notices");
        this.zoomEl = this.el.querySelector(".algantt-zoom");
        this.loadingEl = this.el.querySelector(".algantt-loading");
        this.filtersEl = this.el.querySelector(".algantt-filters");
        this.filtersToggleEl = this.el.querySelector(".algantt-filters-toggle");
        this.filtersCountEl = this.el.querySelector(".algantt-filters-count");
        this.filtersErrorEl = this.el.querySelector(".algantt-filters-error");
        this.usersEl = this.el.querySelector(".algantt-filter-users");
        this.statesEl = this.el.querySelector(".algantt-filter-states");
        this.dateFromEl = this.el.querySelector(".algantt-filter-from");
        this.dateToEl = this.el.querySelector(".algantt-filter-to");
        this.undatedEl = this.el.querySelector(".algantt-filter-undated");
        this.addTaskEl = this.el.querySelector(".algantt-add-task");
        this.criticalEl = this.el.querySelector(".algantt-critical-toggle");
        this.criticalCountEl = this.el.querySelector(".algantt-critical-count");
        this.chainWrapperEl = this.el.querySelector(".algantt-chain-wrapper");
        this.chainEl = this.el.querySelector(".algantt-chain");
        this.baselineEl = this.el.querySelector(".algantt-baseline");
        this.baselineCaptureEl = this.el.querySelector(".algantt-baseline-capture");
        this.saveStateEl = this.el.querySelector(".algantt-save-state");
        this.exportXlsxEl = this.el.querySelector(".algantt-export-xlsx");
        this.exportPdfEl = this.el.querySelector(".algantt-export-pdf");
        this.searchEl = this.el.querySelector(".algantt-search");
        this.wbsEl = this.el.querySelector(".algantt-wbs");
        this.expandEl = this.el.querySelector(".algantt-expand");
        this.hideDoneEl = this.el.querySelector(".algantt-hide-done");
        this.fullscreenEl = this.el.querySelector(".algantt-fullscreen");
    }

    async willStart() {
        // Carga perezosa: la librería solo se descarga en esta página.
        await Promise.all([loadJS(GANTT_LIB.js), loadCSS(GANTT_LIB.css)]);
        await this.fetchData();
    }

    start() {
        this.renderZoomOptions();
        this.bindProjectEvents();
        this.renderProjectTags();
        this.renderFilterOptions();
        this.bindFilterEvents();
        this.renderProTools();
        this.bindProEvents();
        this.bindViewToolEvents();
        this.bindExportEvents();
        this.renderNotices();
        this.mountGantt();
        this.setLoading(false);
    }

    destroy() {
        this.destroyGantt();
    }

    destroyGantt() {
        if (this.detachContextMenu) {
            this.detachContextMenu();
            this.detachContextMenu = null;
        }
        if (this.editor) {
            this.editor.detach();
            this.editor = null;
        }
        if (this.resizeObserver) {
            this.resizeObserver.disconnect();
            this.resizeObserver = null;
        }
        if (this.gantt) {
            this.gantt.clearAll();
            if (typeof this.gantt.destructor === "function") {
                this.gantt.destructor();
            }
            this.gantt = null;
        }
    }

    // ------------------------------------------------------------------
    // Datos
    // ------------------------------------------------------------------
    getOptions() {
        const options = filtersToOptions(this.filters);
        if (this.criticalPath) {
            options.critical_path = true;
        }
        if (this.baselineId) {
            options.baseline_id = this.baselineId;
        }
        return options;
    }

    async fetchData() {
        this.payload = await rpc("/gantt/data", {
            project_ids: this.selectedIds.length ? this.selectedIds : null,
            options: this.getOptions(),
        });
        if (!this.selectedIds.length) {
            // Sin selección, el servidor abre con la última del usuario o,
            // la primera vez, con el proyecto de actividad más reciente.
            this.selectedIds = (this.payload.projects || []).map((project) => project.id);
        }
        this.ganttData = toDhtmlxData(this.payload);
    }

    // ------------------------------------------------------------------
    // Librería
    // ------------------------------------------------------------------
    mountGantt() {
        if (!this.containerEl || !window.Gantt) {
            return;
        }
        // Instancia propia: no comparte estado con la interfaz de backend.
        const meta = this.payload.meta || {};
        this.gantt = window.Gantt.getGanttInstance();
        configureGantt(this.gantt, {
            lang: document.documentElement.lang,
            zoom: this.zoom,
            readonly: !meta.editable,
            showCritical: this.criticalPath,
            showBaseline: Boolean(this.baselineId),
            showWbs: this.showWbs,
        });
        applyWorkingCalendar(this.gantt, this.payload.calendar, meta.tz);
        configureLightbox(this.gantt, {
            filters: this.payload.filters || {},
            canEditProgress: Boolean(meta.can_edit_progress),
            // En otra pestaña: aquí no hay webclient al que volver, y así la
            // página del diagrama no se pierde.
            openRecord: (taskId) => window.open(`/odoo/project.task/${taskId}`, "_blank"),
        });
        if (this.baselineId) {
            enableBaselineBars(this.gantt);
        }
        if (meta.editable) {
            // Mismas reglas que en el backend: el permiso real por tarea lo
            // decide el servidor; aquí solo se enchufa la edición.
            this.editor = enableEditing(this.gantt, {
                timeZone: meta.tz,
                save: (changeset) => this.saveChanges(changeset),
                onSaved: () => this.setSaveState(_t("Guardado")),
                onError: (error) => this.onSaveError(error),
                defaultProjectId: () => this.selectedIds[0] || null,
                rescheduleChain: () => this.rescheduleChain,
                canEditProgress: Boolean(meta.can_edit_progress),
            });
        }
        this.mountedSignature = this.configSignature();
        this.gantt.init(this.containerEl);
        parseGanttData(this.gantt, this.ganttData);
        addTodayMarker(this.gantt);
        this.detachContextMenu = attachContextMenu(
            this.gantt, this.containerEl, (taskId, task) => this.buildContextActions(taskId, task)
        );
        this.runSearch();

        this.resizeObserver = new ResizeObserver(() => this.gantt?.setSizes());
        this.resizeObserver.observe(this.containerEl);
    }

    // ------------------------------------------------------------------
    // Barra de herramientas (DOM directo: en el frontend no hay OWL)
    // ------------------------------------------------------------------
    renderZoomOptions() {
        if (!this.zoomEl) {
            return;
        }
        this.zoomEl.replaceChildren();
        for (const [key, level] of Object.entries(ZOOM_LEVELS)) {
            const option = document.createElement("option");
            option.value = key;
            option.textContent = level.label;
            option.selected = key === this.zoom;
            this.zoomEl.appendChild(option);
        }
        this.addListener(this.zoomEl, "change", () => {
            this.zoom = this.zoomEl.value;
            if (this.gantt) {
                applyZoom(this.gantt, this.zoom);
            }
        });
    }

    /**
     * Proyectos como etiquetas (como el selector del backend): los elegidos
     * con su × y un buscador para agregar otro de los visibles.
     */
    get availableProjects() {
        return this.payload.available_projects || this.payload.projects || [];
    }

    renderProjectTags() {
        if (!this.projectTagsEl) {
            return;
        }
        this.projectTagsEl.replaceChildren();
        const byId = new Map(this.availableProjects.map((project) => [project.id, project]));
        if (!byId.size) {
            const empty = document.createElement("span");
            empty.className = "text-muted small";
            empty.textContent = _t("Ninguno visible");
            this.projectTagsEl.appendChild(empty);
        }
        for (const projectId of this.selectedIds) {
            const project = byId.get(projectId);
            if (!project) {
                continue;
            }
            const tag = document.createElement("span");
            tag.className = "algantt-project-tag badge rounded-pill text-bg-primary d-inline-flex align-items-center gap-1";
            tag.dataset.projectId = project.id;
            const name = document.createElement("span");
            // textContent, no innerHTML: el nombre es dato de usuario.
            name.textContent = project.name;
            name.title = _t("%(count)s tarea(s)", { count: project.task_count });
            tag.appendChild(name);
            const remove = document.createElement("button");
            remove.type = "button";
            // Una × de texto que hereda el color de la etiqueta: el ícono
            // de Bootstrap no se ve con todos los temas del sitio.
            remove.className = "algantt-project-remove";
            remove.textContent = "×";
            remove.setAttribute("aria-label", _t("Quitar %s", project.name));
            remove.title = _t("Quitar");
            remove.addEventListener("click", () => this.onProjectRemove(project.id));
            tag.appendChild(remove);
            this.projectTagsEl.appendChild(tag);
        }
        this.closeProjectMenu();
    }

    bindProjectEvents() {
        if (!this.projectInputEl || !this.projectMenuEl) {
            return;
        }
        this.addListener(this.projectInputEl, "focus", () => this.renderProjectMenu());
        this.addListener(this.projectInputEl, "input", () => this.renderProjectMenu());
        this.addListener(this.projectInputEl, "keydown", (ev) => this.onProjectKeydown(ev));
        // El clic en una opción llega antes que el blur gracias a mousedown.
        this.addListener(this.projectInputEl, "blur", () => {
            setTimeout(() => this.closeProjectMenu(), 150);
        });
    }

    /** Proyectos visibles aún no elegidos que coinciden con lo escrito. */
    projectCandidates() {
        const needle = (this.projectInputEl?.value || "").trim().toLowerCase();
        return this.availableProjects
            .filter((project) => !this.selectedIds.includes(project.id))
            .filter((project) => !needle || (project.name || "").toLowerCase().includes(needle))
            .slice(0, 12);
    }

    renderProjectMenu() {
        const menu = this.projectMenuEl;
        menu.replaceChildren();
        const candidates = this.projectCandidates();
        if (!candidates.length) {
            const empty = document.createElement("span");
            empty.className = "dropdown-item-text text-muted small";
            empty.textContent = _t("Sin más proyectos");
            menu.appendChild(empty);
        }
        candidates.forEach((project, index) => {
            const item = document.createElement("button");
            item.type = "button";
            item.className = `algantt-project-option dropdown-item d-flex justify-content-between gap-3${
                index === 0 ? " active" : ""
            }`;
            item.dataset.projectId = project.id;
            const name = document.createElement("span");
            name.textContent = project.name;
            item.appendChild(name);
            const count = document.createElement("span");
            count.className = "text-muted small";
            count.textContent = project.task_count;
            item.appendChild(count);
            item.addEventListener("mousedown", (ev) => {
                ev.preventDefault();
                this.onProjectAdd(project.id);
            });
            menu.appendChild(item);
        });
        menu.classList.add("show");
    }

    closeProjectMenu() {
        this.projectMenuEl?.classList.remove("show");
    }

    onProjectKeydown(ev) {
        const options = [...this.projectMenuEl.querySelectorAll(".algantt-project-option")];
        const current = options.findIndex((option) => option.classList.contains("active"));
        if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
            ev.preventDefault();
            if (!options.length) {
                return;
            }
            const step = ev.key === "ArrowDown" ? 1 : -1;
            const next = (current + step + options.length) % options.length;
            options.forEach((option, index) => option.classList.toggle("active", index === next));
            options[next].scrollIntoView({ block: "nearest" });
        } else if (ev.key === "Enter") {
            ev.preventDefault();
            if (current >= 0) {
                this.onProjectAdd(Number(options[current].dataset.projectId));
            }
        } else if (ev.key === "Escape") {
            this.closeProjectMenu();
        } else if (ev.key === "Backspace" && !this.projectInputEl.value && this.selectedIds.length > 1) {
            // Como en un campo de etiquetas: borrar con el buscador vacío
            // quita la última.
            this.onProjectRemove(this.selectedIds[this.selectedIds.length - 1]);
        }
    }

    // ------------------------------------------------------------------
    // Filtros
    // ------------------------------------------------------------------
    renderFilterOptions() {
        const options = this.payload.filters || { states: [], users: [] };

        if (this.usersEl) {
            this.usersEl.replaceChildren();
            for (const user of options.users) {
                const option = document.createElement("option");
                option.value = user.id;
                option.textContent = `${user.name} (${user.task_count})`;
                option.selected = this.filters.userIds.includes(String(user.id));
                this.usersEl.appendChild(option);
            }
        }
        if (this.statesEl) {
            this.statesEl.replaceChildren();
            for (const state of options.states) {
                const option = document.createElement("option");
                option.value = state.value;
                option.textContent = state.label;
                option.selected = this.filters.states.includes(state.value);
                this.statesEl.appendChild(option);
            }
        }
        if (this.dateFromEl) {
            this.dateFromEl.value = this.filters.dateFrom;
        }
        if (this.dateToEl) {
            this.dateToEl.value = this.filters.dateTo;
        }
        if (this.undatedEl) {
            this.undatedEl.checked = this.filters.includeUndated;
        }
        this.renderFilterCount();
    }

    renderFilterCount() {
        if (!this.filtersCountEl) {
            return;
        }
        const count = countActiveFilters(this.filters);
        this.filtersCountEl.textContent = count || "";
        this.filtersCountEl.classList.toggle("d-none", !count);
    }

    bindFilterEvents() {
        if (this.filtersToggleEl && this.filtersEl) {
            this.addListener(this.filtersToggleEl, "click", () => {
                this.filtersEl.classList.toggle("d-none");
            });
        }
        const applyEl = this.el.querySelector(".algantt-filters-apply");
        if (applyEl) {
            this.addListener(applyEl, "click", () => this.onApplyFilters());
        }
        const clearEl = this.el.querySelector(".algantt-filters-clear");
        if (clearEl) {
            this.addListener(clearEl, "click", () => this.onClearFilters());
        }
    }

    readFilterPanel() {
        return {
            userIds: selectedValues(this.usersEl),
            states: selectedValues(this.statesEl),
            dateFrom: this.dateFromEl?.value || "",
            dateTo: this.dateToEl?.value || "",
            includeUndated: Boolean(this.undatedEl?.checked),
        };
    }

    async onApplyFilters() {
        const draft = this.readFilterPanel();
        const invalid = isInvalidRange(draft);
        this.filtersErrorEl?.classList.toggle("d-none", !invalid);
        if (invalid) {
            return;
        }
        this.filters = draft;
        await this.reload();
    }

    async onClearFilters() {
        this.filters = emptyFilters();
        this.filtersErrorEl?.classList.add("d-none");
        await this.reload();
    }

    // ------------------------------------------------------------------
    // Funciones «pro» y escritura
    // ------------------------------------------------------------------
    renderProTools() {
        const meta = this.payload.meta || {};

        this.addTaskEl?.classList.toggle("d-none", !meta.can_create);
        this.chainWrapperEl?.classList.toggle(
            "d-none", !(meta.editable && meta.can_reschedule_chain)
        );
        if (this.chainEl) {
            this.chainEl.checked = this.rescheduleChain;
        }

        const summary = meta.critical_path || { computed: false };
        this.criticalEl?.classList.toggle("btn-danger", this.criticalPath);
        this.criticalEl?.classList.toggle("btn-outline-secondary", !this.criticalPath);
        if (this.criticalCountEl) {
            const show = summary.computed;
            this.criticalCountEl.textContent = show ? summary.critical_count : "";
            this.criticalCountEl.classList.toggle("d-none", !show);
        }

        if (this.baselineEl) {
            const current = this.baselineId;
            this.baselineEl.replaceChildren();
            const none = document.createElement("option");
            none.value = "";
            none.textContent = _t("Sin línea base");
            this.baselineEl.appendChild(none);
            for (const baseline of this.payload.baselines || []) {
                const option = document.createElement("option");
                option.value = baseline.id;
                option.textContent = baseline.name;
                option.selected = String(baseline.id) === String(current);
                this.baselineEl.appendChild(option);
            }
        }
    }

    bindViewToolEvents() {
        if (this.searchEl) {
            this.addListener(this.searchEl, "input", () => this.runSearch());
        }
        if (this.searchClearEl) {
            this.addListener(this.searchClearEl, "click", () => {
                this.searchEl.value = "";
                this.runSearch();
                this.searchEl.focus();
            });
        }
        const emptyClearEl = this.el.querySelector(".algantt-empty-clear");
        if (emptyClearEl) {
            this.addListener(emptyClearEl, "click", () => this.onClearFilters());
        }
        if (this.wbsEl) {
            this.addListener(this.wbsEl, "click", async () => {
                this.showWbs = !this.showWbs;
                this.wbsEl.classList.toggle("active", this.showWbs);
                await this.remount();
            });
        }
        if (this.expandEl) {
            this.addListener(this.expandEl, "click", () => {
                this.expanded = !this.expanded;
                toggleAllBranches(this.gantt, this.expanded);
                this.expandEl.querySelector("i").dataset.icon = this.expanded
                    ? "close_fullscreen"
                    : "open_in_full";
            });
        }
        if (this.hideDoneEl) {
            this.addListener(this.hideDoneEl, "click", async () => {
                this.hideDone = !this.hideDone;
                this.hideDoneEl.classList.toggle("active", this.hideDone);
                const closed = ["1_done", "1_canceled"];
                const available = (this.payload.filters?.states || []).map((s) => s.value);
                this.filters = {
                    ...this.filters,
                    states: this.hideDone ? available.filter((v) => !closed.includes(v)) : [],
                };
                await this.reload();
            });
        }
        if (this.fullscreenEl) {
            this.addListener(this.fullscreenEl, "click", () => toggleFullscreen(this.gantt));
        }
    }

    /** Aplica la búsqueda y muestra cuántas tareas coinciden. */
    runSearch() {
        const term = this.searchEl?.value || "";
        const hits = this.gantt ? applySearch(this.gantt, term) : 0;
        this.searchClearEl?.classList.toggle("d-none", !term);
        if (this.searchCountEl) {
            this.searchCountEl.classList.toggle("d-none", !term);
            this.searchCountEl.textContent = !term
                ? ""
                : hits === 1
                  ? _t("1 coincidencia")
                  : _t("%s coincidencias", hits);
        }
    }

    buildContextActions(taskId, task) {
        const isRealTask = !task.al_is_project && !task.al_is_milestone_record;
        const editable = !task.readonly;
        const actions = [];
        if (isRealTask) {
            actions.push({
                label: _t("Abrir en Odoo"),
                icon: "open_in_new",
                run: () => window.open(`/odoo/project.task/${taskId}`, "_blank"),
            });
        }
        if (isRealTask) {
            actions.push({
                label: _t("Planificar actividad"),
                icon: "schedule",
                // En el sitio no hay webclient: se abre el asistente en Odoo.
                run: () => window.open(`/odoo/project.task/${taskId}`, "_blank"),
            });
        }
        if (isRealTask && editable && this.payload.meta?.can_create) {
            actions.push({
                label: _t("Añadir subtarea"),
                icon: "subdirectory_arrow_right",
                run: () =>
                    this.gantt.createTask(
                        {
                            text: _t("Tarea nueva"),
                            start_date: task.start_date || new Date(),
                            duration: 3,
                            al_project_id: task.al_project_id,
                        },
                        taskId
                    ),
            });
        }
        if (isRealTask && editable) {
            actions.push({
                label: _t("Indentar"),
                icon: "format_indent_increase",
                disabled: !indentTask(this.gantt, taskId),
                run: () => this.applyStructureChange(indentTask(this.gantt, taskId)),
            });
            actions.push({
                label: _t("Desindentar"),
                icon: "format_indent_decrease",
                disabled: !outdentTask(this.gantt, taskId),
                run: () => this.applyStructureChange(outdentTask(this.gantt, taskId)),
            });
            actions.push({
                label: _t("Eliminar"),
                icon: "delete",
                run: () => this.gantt.deleteTask(taskId),
            });
        }
        return actions;
    }

    async applyStructureChange(change) {
        if (!change) {
            return;
        }
        await this.saveChanges({ tasks: { update: [change] } });
        await this.reload();
    }

    bindProEvents() {
        if (this.criticalEl) {
            this.addListener(this.criticalEl, "click", async () => {
                this.criticalPath = !this.criticalPath;
                await this.remount();
            });
        }
        if (this.chainEl) {
            this.addListener(this.chainEl, "change", () => {
                this.rescheduleChain = this.chainEl.checked;
            });
        }
        if (this.baselineEl) {
            this.addListener(this.baselineEl, "change", async () => {
                this.baselineId = this.baselineEl.value ? Number(this.baselineEl.value) : null;
                await this.remount();
            });
        }
        if (this.baselineCaptureEl) {
            this.addListener(this.baselineCaptureEl, "click", async () => {
                if (!this.selectedIds.length) {
                    return;
                }
                const result = await this.waitFor(
                    rpc("/gantt/baseline", { project_ids: this.selectedIds })
                );
                const created = result.baselines?.[0];
                this.baselineId = created?.id || null;
                await this.remount();
                this.setSaveState(
                    _t("Línea base capturada con %s tarea(s).", created?.task_count ?? 0)
                );
            });
        }
        if (this.addTaskEl) {
            this.addListener(this.addTaskEl, "click", () => {
                const projectId = this.selectedIds[0];
                if (!projectId || !this.gantt) {
                    return;
                }
                this.gantt.createTask({
                    text: _t("Tarea nueva"),
                    start_date: this.gantt.getState().min_date || new Date(),
                    duration: 3,
                    al_project_id: projectId,
                });
            });
        }
    }

    /** Proyectos y opciones que definen «lo que se está viendo». */
    exportParams() {
        const options = { ...this.getOptions(), scale: this.zoom };
        return {
            projectIds: this.selectedIds.join(","),
            options: encodeURIComponent(JSON.stringify(options)),
            // La ruta estándar de informes fusiona este JSON en la raíz de
            // `data`; el informe lee `data.options` y `data.project_ids`.
            reportData: encodeURIComponent(
                JSON.stringify({ options, project_ids: this.selectedIds })
            ),
        };
    }

    bindExportEvents() {
        if (this.exportXlsxEl) {
            this.addListener(this.exportXlsxEl, "click", () => {
                const { projectIds, options } = this.exportParams();
                window.location = `/al_project_gantt/export/xlsx?project_ids=${projectIds}&options=${options}`;
            });
        }
        if (this.exportPdfEl) {
            this.addListener(this.exportPdfEl, "click", () => {
                const { projectIds, reportData } = this.exportParams();
                // Ruta estándar de informes de Odoo: el PDF se compone en el
                // servidor con la misma matriz que el Excel.
                window.open(
                    `/report/pdf/al_project_gantt_base.report_gantt/${projectIds}?options=${reportData}`,
                    "_blank"
                );
            });
        }
    }

    async saveChanges(changeset) {
        this.setSaveState(_t("Guardando…"));
        return rpc("/gantt/apply", { changeset });
    }

    async onSaveError(error) {
        const message = error?.data?.message || error?.message || _t("No se pudo guardar el cambio.");
        this.setSaveState(message, true);
        await this.reload();
    }

    setSaveState(text, isError = false) {
        if (!this.saveStateEl) {
            return;
        }
        this.saveStateEl.textContent = text;
        this.saveStateEl.classList.toggle("text-danger", isError);
        this.saveStateEl.classList.toggle("text-muted", !isError);
    }

    /** Ruta crítica y línea base cambian columnas y capas: se rehace la instancia. */
    async remount() {
        this.setLoading(true);
        await this.waitFor(this.fetchData());
        this.destroyGantt();
        this.renderProjectTags();
        this.renderFilterOptions();
        this.renderProTools();
        this.renderNotices();
        this.mountGantt();
        this.setLoading(false);
    }

    renderNotices() {
        if (!this.noticesEl) {
            return;
        }
        this.noticesEl.replaceChildren();
        const meta = this.payload.meta || {};
        const addNotice = (text, level) => {
            const alert = document.createElement("div");
            alert.className = `alert alert-${level} py-1 px-2 mb-0 mt-1 small`;
            alert.textContent = text;
            this.noticesEl.appendChild(alert);
        };
        if (meta.truncated) {
            addNotice(
                _t(
                    "Se muestran %(count)s de %(total)s tareas (límite de %(limit)s). Filtre por proyecto para ver el resto.",
                    { count: meta.count, total: meta.total, limit: meta.limit }
                ),
                "warning"
            );
        }
        if (meta.undated_count) {
            addNotice(
                this.filters.includeUndated
                    ? _t(
                          "%(count)s tarea(s) sin fecha límite se listan en la rejilla, sin barra en el diagrama.",
                          { count: meta.undated_count }
                      )
                    : _t(
                          "%(count)s tarea(s) sin fecha límite no se pueden dibujar; actívelas en Filtros ▸ «Incluir sin fecha».",
                          { count: meta.undated_count }
                      ),
                "info"
            );
        }
        // Sin tareas: el mismo mensaje centrado que en el backend.
        const filtered = countActiveFilters(this.filters) > 0;
        this.emptyEl?.classList.toggle("d-none", Boolean(meta.count));
        this.el.querySelector(".algantt-empty-hint")?.classList.toggle("d-none", filtered);
        this.el.querySelector(".algantt-empty-filtered")?.classList.toggle("d-none", !filtered);
    }

    setLoading(loading) {
        if (this.loadingEl) {
            this.loadingEl.classList.toggle("d-none", !loading);
        }
    }

    // ------------------------------------------------------------------
    // Interacción
    // ------------------------------------------------------------------
    async onProjectAdd(projectId) {
        if (this.selectedIds.includes(projectId)) {
            return;
        }
        if (this.projectInputEl) {
            this.projectInputEl.value = "";
        }
        await this.setProjects([...this.selectedIds, projectId]);
    }

    async onProjectRemove(projectId) {
        const remaining = this.selectedIds.filter((id) => id !== projectId);
        if (!remaining.length) {
            // Nunca se deja la selección vacía.
            this.setSaveState(_t("Seleccione al menos un proyecto."), true);
            return;
        }
        await this.setProjects(remaining);
    }

    /** Cambia la selección, la guarda como preferencia del usuario y recarga. */
    async setProjects(projectIds) {
        this.selectedIds = projectIds;
        this.setSaveState("");
        // La preferencia es la misma que usa el backend.
        await this.waitFor(rpc("/gantt/projects", { project_ids: projectIds }));
        await this.reload();
    }

    /** Lo que se fija al montar (edición, formulario): si cambia, se remonta. */
    configSignature() {
        const meta = this.payload?.meta || {};
        const filters = this.payload?.filters || {};
        const ids = (items) => (items || []).map((item) => item.id ?? item.value);
        return JSON.stringify([
            Boolean(meta.editable),
            Boolean(meta.can_edit_progress),
            meta.tz,
            ids(filters.stages),
            ids(filters.assignable_users),
            ids(filters.tags),
        ]);
    }

    async reload() {
        this.setLoading(true);
        await this.waitFor(this.fetchData());
        if (this.gantt && this.mountedSignature !== this.configSignature()) {
            // Otros proyectos u otros permisos: el formulario y la edición se
            // configuraron con los anteriores.
            this.destroyGantt();
            this.renderProjectTags();
            this.renderFilterOptions();
            this.renderProTools();
            this.renderNotices();
            this.mountGantt();
            this.setLoading(false);
            return;
        }
        this.renderProjectTags();
        this.renderFilterOptions();
        this.renderProTools();
        this.renderNotices();
        if (this.gantt) {
            parseGanttData(this.gantt, this.ganttData);
        }
        this.setLoading(false);
    }
}

registry
    .category("public.interactions")
    .add("al_project_gantt_website.gantt_page", GanttPage);
