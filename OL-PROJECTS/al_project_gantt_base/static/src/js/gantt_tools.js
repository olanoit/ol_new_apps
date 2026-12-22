/** @odoo-module **/

/**
 * Herramientas del diagrama compartidas por las dos interfaces.
 *
 * Cubren funciones que las alternativas comerciales dan por sentadas y que la
 * edición MIT de dhtmlxGantt no trae hechas: búsqueda rápida, código EDT (WBS),
 * sombreado de días no laborables, plegado del árbol, pantalla completa,
 * indentar/desindentar y menú contextual.
 *
 * Los únicos plugins disponibles en la edición MIT son `tooltip`, `marker` y
 * `fullscreen`; el resto está implementado aquí sobre la API pública.
 */
import { _t } from "@web/core/l10n/translation";
import { toUserDate } from "@al_project_gantt_base/js/gantt_adapter";

/** Marca vertical con el día de hoy. Requiere el plugin `marker`. */
export function addTodayMarker(gantt) {
    if (!gantt.addMarker) {
        return null;
    }
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return gantt.addMarker({
        start_date: today,
        css: "algantt-today-marker",
        text: _t("Hoy"),
        title: gantt.templates.date_grid ? gantt.templates.date_grid(today) : "",
    });
}

/**
 * Sombrea los días no laborables según el calendario del proyecto.
 *
 * Solo cambia el dibujo: la reprogramación en cadena sigue en tiempo natural.
 * El sombreado se aprecia en la escala **Día**; en semana, mes o trimestre cada
 * celda agrupa varios días y no hay nada que distinguir.
 */
export function applyWorkingCalendar(gantt, calendar, timeZone = null) {
    const workingDays = new Set(calendar?.working_days ?? [0, 1, 2, 3, 4]);
    // Los feriados llegan en UTC; el diagrama pinta hora de pared del usuario
    // de Odoo (`toUserDate`), así que se convierten igual que las tareas.
    const holidays = (calendar?.holidays || []).map((holiday) => ({
        start: toUserDate(holiday.start, timeZone),
        end: toUserDate(holiday.end, timeZone),
        name: holiday.name,
    }));

    const isHoliday = (date) =>
        holidays.some((holiday) => date >= holiday.start && date <= holiday.end);
    // Odoo numera los días 0 = lunes; JavaScript, 0 = domingo.
    const odooDay = (date) => (date.getDay() + 6) % 7;

    gantt.$algantt_isWorkDay = (date) => workingDays.has(odooDay(date)) && !isHoliday(date);
    gantt.templates.timeline_cell_class = (task, date) =>
        !workingDays.has(odooDay(date)) || isHoliday(date) ? "algantt-nonworking" : "";
    gantt.templates.scale_cell_class = (date) =>
        !workingDays.has(odooDay(date)) || isHoliday(date) ? "algantt-nonworking-scale" : "";
}

/** Días hábiles entre dos fechas locales, las dos incluidas. */
export function countWorkDays(gantt, start, end) {
    let total = 0;
    const day = new Date(start.getFullYear(), start.getMonth(), start.getDate(), 12);
    while (day <= end || day.toDateString() === end.toDateString()) {
        total += gantt.$algantt_isWorkDay?.(day) ? 1 : 0;
        day.setDate(day.getDate() + 1);
    }
    return total;
}

/** Capa propia detrás de las barras: el fondo del diagrama solo mide lo que se
 * ve, y sus franjas se cortarían al desplazarse. */
function backLayer(gantt) {
    const background = gantt.$task_bg;
    if (!background?.parentNode) {
        return null;
    }
    let layer = background.parentNode.querySelector(":scope > .algantt-back-layer");
    if (!layer) {
        layer = document.createElement("div");
        layer.className = "algantt-back-layer";
        background.after(layer);
    }
    return layer;
}

function rowsHeight(gantt) {
    return `${Math.max(gantt.getVisibleTaskCount() * gantt.config.row_height, gantt.$task_data?.offsetHeight || 0)}px`;
}

/**
 * Franjas de los días no laborables detrás de las barras, para las escalas en
 * que una celda junta varios días. Se rehacen con cada dibujo.
 */
export function shadeDaysOff(gantt) {
    const layer = backLayer(gantt);
    if (!layer) {
        return;
    }
    layer.querySelectorAll(":scope > .algantt-day-off").forEach((node) => node.remove());
    const { min_date: min, max_date: max } = gantt.getState();
    if (!min || !max || !gantt.$algantt_isWorkDay || (max - min) / 86400000 > 800) {
        return;
    }
    const day = new Date(min.getFullYear(), min.getMonth(), min.getDate());
    let from = null;
    const close = (until) => {
        const node = document.createElement("div");
        const left = gantt.posFromDate(from);
        node.className = "algantt-day-off";
        node.style.left = `${left}px`;
        node.style.width = `${gantt.posFromDate(until) - left}px`;
        node.style.height = rowsHeight(gantt);
        layer.appendChild(node);
        from = null;
    };
    while (day < max) {
        const work = gantt.$algantt_isWorkDay(new Date(day.getTime() + 43200000));
        if (!work && !from) {
            from = new Date(day);
        } else if (work && from) {
            close(new Date(day));
        }
        day.setDate(day.getDate() + 1);
    }
    if (from) {
        close(max);
    }
}

/** Línea vertical del día de hoy, sin el plugin `marker`. */
export function markToday(gantt) {
    const layer = backLayer(gantt);
    layer?.querySelectorAll(":scope > .algantt-today").forEach((node) => node.remove());
    const { min_date: min, max_date: max } = gantt.getState();
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    if (!layer || !min || today < min || today >= max) {
        return;
    }
    const node = document.createElement("div");
    node.className = "algantt-today";
    node.title = _t("Hoy");
    node.style.left = `${gantt.posFromDate(today)}px`;
    node.style.height = rowsHeight(gantt);
    layer.appendChild(node);
}

/**
 * Calcula el código EDT (1, 1.1, 1.2…) de cada tarea y lo cachea en la
 * instancia. `getWBSCode` es de la versión de pago, así que se numera aquí
 * recorriendo el árbol; las filas de proyecto no numeran y sus hijas empiezan
 * de nuevo, que es lo que espera quien lee una EDT por obra.
 */
export function computeWbsCodes(gantt) {
    const codes = new Map();
    const walk = (parentId, prefix) => {
        let index = 0;
        for (const childId of gantt.getChildren(parentId) || []) {
            const task = gantt.getTask(childId);
            if (task.al_is_project) {
                walk(childId, "");
                continue;
            }
            index += 1;
            const code = prefix ? `${prefix}.${index}` : String(index);
            codes.set(String(childId), code);
            walk(childId, code);
        }
    };
    walk(gantt.config.root_id ?? 0, "");
    gantt.$algantt_wbs = codes;
    return codes;
}

/** Columna de código EDT. Se alimenta de `computeWbsCodes`. */
export function wbsColumn(gantt) {
    return {
        name: "wbs",
        label: _t("EDT"),
        align: "left",
        width: 70,
        resize: true,
        template: (task) =>
            task.al_is_project ? "" : gantt.$algantt_wbs?.get(String(task.id)) || "",
    };
}

/**
 * Búsqueda rápida: deja visibles las tareas que coinciden y sus ancestros,
 * para no perder el contexto jerárquico. Con texto vacío se muestra todo.
 *
 * La edición MIT no tiene `filterTask` (es de la versión de pago): el filtrado
 * se hace con el evento `onBeforeTaskDisplay`, que se engancha una sola vez.
 *
 * @returns {Number} coincidencias reales (sin contar los ancestros añadidos).
 */
export function applySearch(gantt, term) {
    if (!gantt.$algantt_searchAttached) {
        gantt.attachEvent("onBeforeTaskDisplay", (id) =>
            !gantt.$algantt_matches || gantt.$algantt_matches.has(id)
        );
        gantt.$algantt_searchAttached = true;
    }

    const needle = (term || "").trim().toLowerCase();
    if (!needle) {
        gantt.$algantt_matches = null;
        gantt.render();
        return 0;
    }

    const matches = new Set();
    const found = [];
    let hits = 0;
    gantt.eachTask((task) => {
        const haystack = `${task.text || ""} ${task.al_users || ""} ${task.al_stage || ""}`;
        if (!haystack.toLowerCase().includes(needle)) {
            return;
        }
        hits += 1;
        found.push(task.id);
        matches.add(task.id);
        // Los ancestros se mantienen para conservar el árbol.
        let parent = gantt.getParent(task.id);
        while (parent && gantt.isTaskExists(parent)) {
            matches.add(parent);
            parent = gantt.getParent(parent);
        }
    });
    gantt.$algantt_matches = matches;
    // Las que coinciden, sin los ancestros que solo dan contexto.
    gantt.$algantt_found = found;
    gantt.render();
    return hits;
}

/** Despliega o pliega todas las ramas del árbol. */
export function toggleAllBranches(gantt, open) {
    gantt.eachTask((task) => {
        task.$open = open;
    });
    gantt.render();
}

/** Pantalla completa (plugin `fullscreen` de la edición MIT). */
export function toggleFullscreen(gantt) {
    if (!gantt.expand || !gantt.collapse) {
        return false;
    }
    if (gantt.getState().fullscreen) {
        gantt.collapse();
        return false;
    }
    gantt.expand();
    return true;
}

/**
 * Indenta la tarea seleccionada: pasa a ser hija del hermano anterior.
 * @returns {Object|null} `{id, parent_id}` a guardar, o null si no aplica.
 */
export function indentTask(gantt, taskId) {
    if (!taskId || !gantt.isTaskExists(taskId)) {
        return null;
    }
    const previous = gantt.getPrevSibling(taskId);
    if (!previous || !gantt.isTaskExists(previous)) {
        return null;
    }
    const previousTask = gantt.getTask(previous);
    if (previousTask.al_is_project || previousTask.al_is_milestone_record) {
        return null;
    }
    return { id: Number(taskId), parent_id: Number(previous) };
}

/** Desindenta: pasa a ser hermana de su padre. */
export function outdentTask(gantt, taskId) {
    if (!taskId || !gantt.isTaskExists(taskId)) {
        return null;
    }
    const parent = gantt.getParent(taskId);
    if (!parent || !gantt.isTaskExists(parent)) {
        return null;
    }
    const grandParent = gantt.getParent(parent);
    const parentTask = gantt.getTask(parent);
    if (parentTask.al_is_project) {
        return null; // ya está en la raíz de su proyecto
    }
    const newParent = grandParent && gantt.isTaskExists(grandParent) ? grandParent : 0;
    const newParentTask = newParent ? gantt.getTask(newParent) : null;
    return {
        id: Number(taskId),
        parent_id: newParentTask && !newParentTask.al_is_project ? Number(newParent) : false,
    };
}

/**
 * Menú contextual sobre una tarea. `actions` es una lista de
 * `{label, icon, disabled, run}`; devuelve una función para desmontarlo.
 */
export function attachContextMenu(gantt, containerEl, buildActions) {
    let menuEl = null;

    const close = () => {
        menuEl?.remove();
        menuEl = null;
    };

    const onContextMenu = (event) => {
        const row = event.target.closest("[task_id], [data-task-id]");
        if (!row) {
            return;
        }
        const taskId = row.getAttribute("task_id") || row.getAttribute("data-task-id");
        if (!taskId || !gantt.isTaskExists(taskId)) {
            return;
        }
        event.preventDefault();
        close();

        const actions = buildActions(taskId, gantt.getTask(taskId));
        if (!actions.length) {
            return;
        }
        menuEl = document.createElement("div");
        menuEl.className = "algantt-context-menu";
        menuEl.style.left = `${event.clientX}px`;
        menuEl.style.top = `${event.clientY}px`;
        for (const action of actions) {
            const item = document.createElement("button");
            item.type = "button";
            item.className = "algantt-context-item";
            item.disabled = Boolean(action.disabled);
            item.textContent = action.label;
            if (action.icon) {
                const icon = document.createElement("i");
                icon.className = `fa ${action.icon} me-2`;
                item.prepend(icon);
            }
            item.addEventListener("click", () => {
                close();
                action.run();
            });
            menuEl.appendChild(item);
        }
        document.body.appendChild(menuEl);
    };

    containerEl.addEventListener("contextmenu", onContextMenu);
    document.addEventListener("click", close);
    document.addEventListener("scroll", close, true);

    return () => {
        containerEl.removeEventListener("contextmenu", onContextMenu);
        document.removeEventListener("click", close);
        document.removeEventListener("scroll", close, true);
        close();
    };
}
