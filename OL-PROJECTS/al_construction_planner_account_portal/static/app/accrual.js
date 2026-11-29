/* Portal de obra · cierre del devengado (paquete 9, CR-86 y CR-76).
 *
 * Se suma a la aplicación del portal por «window.ObraPortal» (carga después
 * de app.js): mosaicos «Tareo de obra», «Consumo del mes» y «Conteo físico»
 * y el contador «Tareos por aprobar» de «Mi día». Los gobierna la función
 * «Cierre del devengado» del perfil de la obra («accrual»). Trabaja sin señal
 * con lo que trae la sincronización en «data.accrual»: cada envío entra a la
 * cola con su identificador. */
(function () {
    "use strict";

    const P = window.ObraPortal;
    if (!P) {
        return;
    }
    const { state, screens, actions, h } = P;
    const { esc, qtyText, header, role, feature, go, render, enqueue, uuid } = h;

    const acc = () => (state.data && state.data.accrual) || {};
    const counters = () => (state.data && state.data.counters) || {};
    const dayLabel = (iso) => {
        const d = new Date(iso + "T12:00:00");
        return d.toLocaleDateString("es-PE", { weekday: "short", day: "2-digit" });
    };
    const num = (v) => (v === null || v === undefined || v === "" ? "" : qtyText(v));
    const errorBox = () => (state.params.error ? `<p class="error">${esc(state.params.error)}</p>` : "");

    Object.assign(P.SAVED_TEXT, {
        accrual_timesheet: ["Tareo de obra", "pasa al siguiente aprobador"],
        accrual_consumption: ["Consumo del mes", "queda en Odoo para la aprobación del coordinador"],
    });
    Object.assign(P.routeFeature, { acctareo: "accrual", accconsumo: "accrual", accconteo: "accrual" });
    P.afterFlush.push((item) => ["accrual_timesheet", "accrual_consumption"].includes(item.kind));
    P.tiles.push(
        { route: "acctareo", icon: "crew", label: "Tareo de obra", show: () => feature("accrual") && (role("foreman") || role("resident")) },
        { route: "accconsumo", icon: "cart", label: "Consumo del mes", show: () => feature("accrual") && role("resident") && !!acc().consumption && !!acc().consumption.id },
        { route: "accconteo", icon: "doc", label: "Conteo físico", show: () => feature("accrual") && role("resident") && !!(acc().consumption || {}).count_requested },
    );

    // «Mi día» del residente: suma «Tareos por aprobar» y «Consumo por
    // enviar» a los contadores de siempre.
    const homeScreen = screens.home;
    screens.home = () => {
        const html = homeScreen();
        if (!feature("accrual") || !role("resident")) return html;
        const c = counters();
        const stat = (n, label, route) =>
            `<button class="card stat acc-stat" data-go="${route}"><b class="${n ? "accent" : ""}">${n || 0}</b><small>${label}</small></button>`;
        const extra = stat(c.accrual_timesheets, "tareos por aprobar", "acctareo") + stat(c.accrual_consumption, "consumo por enviar", "accconsumo");
        return html.replace('<div class="stats">', `<div class="stats">${extra}`);
    };

    // ------------------------------------------------------------------
    // Tareo de obra
    // ------------------------------------------------------------------
    function tareoDraft(t) {
        if (!state.draft.acctareo || state.draft.acctareo.id !== t.id) {
            state.draft.acctareo = { id: t.id, changes: {}, reason: "", open: null };
        }
        return state.draft.acctareo;
    }
    const value = (d, day, key) => (d.changes[day.id] && key in d.changes[day.id] ? d.changes[day.id][key] : day[key]);

    screens.acctareo = () => {
        const t = acc().timesheet;
        const head = header("Tareo de obra", t ? `${t.date_from} – ${t.date_to}` : "", "home");
        if (!t) return `${head}<main class="page"><p class="muted">Sin tareo para esta obra.</p></main>`;
        const d = tareoDraft(t);
        const foreman = role("foreman") && t.state === "draft";
        const resident = role("resident") && t.state === "sent";
        const editable = foreman || resident;
        const days = t.people.length ? t.people[0].days : [];
        const cell = (day, key, kind) =>
            editable
                ? kind === "bool"
                    ? `<input type="checkbox" data-acc-day="${day.id}" data-acc-key="${key}" ${value(d, day, key) ? "checked" : ""}>`
                    : `<input type="number" min="0" step="0.5" inputmode="decimal" data-acc-day="${day.id}" data-acc-key="${key}" value="${value(d, day, key)}">`
                : kind === "bool" ? (day[key] ? "F" : "") : num(day[key]);
        const table = `<div class="acc-table-wrap acc-tablet"><table class="acc-table">
            <thead><tr><th class="sticky">Persona</th>${days.map((day) => `<th>${esc(dayLabel(day.date))}</th>`).join("")}
                <th>Normales</th><th>HE 25 %</th><th>HE 35 %</th><th>Faltas</th><th>Partidas</th></tr></thead>
            <tbody>${t.people.map((p) => `<tr><th class="sticky">${esc(p.name)}</th>${p.days.map((day) => `<td class="${day.alert ? "acc-alert" : ""}" title="${esc(day.alert)}">${cell(day, "hours")}${day.he25 || day.he35 ? `<small>+${num(day.he25 + day.he35)}</small>` : ""}</td>`).join("")}
                <td>${num(p.hours)}</td><td>${num(p.he25)}</td><td>${num(p.he35)}</td><td>${p.absences}</td>
                <td><small>${p.partidas.map((x) => esc(x[0])).join(", ") || "—"}</small></td></tr>`).join("")}</tbody></table></div>`;
        const cards = `<div class="acc-phone">${t.people.map((p) => `<div class="card acc-person">
            <button class="plain grow" data-acc-open="${p.id}"><b>${esc(p.name)}</b>
            <small>${num(p.hours)} h normales · HE ${num(p.he25 + p.he35)} · ${p.absences} faltas</small></button>
            ${d.open === p.id ? p.days.map((day) => `<div class="row acc-day ${day.alert ? "acc-alert" : ""}"><span>${esc(dayLabel(day.date))}</span>
                ${cell(day, "hours")}<label>HE 25 ${cell(day, "he25")}</label><label>HE 35 ${cell(day, "he35")}</label><label>Falta ${cell(day, "absence", "bool")}</label></div>
                ${day.alert ? `<small class="warn-line warn">${esc(day.alert)}</small>` : ""}`).join("") : ""}</div>`).join("")}</div>`;
        const changed = Object.keys(d.changes).length;
        const footer = editable
            ? `<div class="sticky-foot">
                ${changed ? `<label class="grow">Motivo de la corrección<input type="text" data-bind="acctareo.reason" value="${esc(d.reason)}"></label>` : ""}
                ${resident ? `<label class="grow">Motivo si devuelve<input type="text" data-bind="acctareo.back" value="${esc(d.back || "")}"></label>` : ""}
                <div class="row">${resident ? '<button class="ghost" data-action="acc-tareo-return">Devolver</button>' : ""}
                <button class="primary" data-action="acc-tareo-go">${foreman ? "Enviar" : "Aprobar"}</button></div></div>`
            : `<p class="muted">${esc(t.state_label)}${t.state === "draft" ? " · lo envía el maestro de obra" : ""}</p>`;
        return `${head}<main class="page acc-page">${errorBox()}
            ${t.return_reason ? `<p class="notice box">Devuelto: ${esc(t.return_reason)}</p>` : ""}
            ${t.deadline ? `<p class="muted">Fecha límite: ${esc(t.deadline)}</p>` : ""}
            ${table}${cards}${footer}</main>`;
    };

    P.clicks.push((ds) => {
        if (ds.accOpen) {
            const d = state.draft.acctareo;
            if (d) d.open = d.open === Number(ds.accOpen) ? null : Number(ds.accOpen);
            render();
            return true;
        }
        return false;
    });
    document.addEventListener("change", (event) => {
        const el = event.target;
        if (el.dataset && el.dataset.accDay) {
            const d = state.draft.acctareo;
            if (!d) return;
            const change = (d.changes[el.dataset.accDay] = d.changes[el.dataset.accDay] || {});
            change[el.dataset.accKey] = el.type === "checkbox" ? el.checked : Number(el.value || 0);
            render();
        }
        if (el.dataset && el.dataset.accLine) {
            const c = consumoDraft();
            const row = (c.lines[el.dataset.accLine] = c.lines[el.dataset.accLine] || {});
            row[el.dataset.accKey] = el.type === "number" ? el.value : el.value;
            render();
        }
    });

    async function sendTareo(action, reason) {
        const t = acc().timesheet;
        const d = tareoDraft(t);
        const changes = Object.entries(d.changes).map(([id, v]) => Object.assign({ id: Number(id) }, v));
        if (changes.length) {
            if (!(d.reason || "").trim()) {
                state.params.error = "Cada corrección del tareo lleva su motivo.";
                return render();
            }
            await enqueue("accrual_timesheet", "/accrual/timesheet",
                { uuid: uuid(), project_id: state.projectId, timesheet_id: t.id, action: "correct", changes, reason: d.reason },
                `Correcciones del tareo (${changes.length})`);
        }
        await enqueue("accrual_timesheet", "/accrual/timesheet",
            { uuid: uuid(), project_id: state.projectId, timesheet_id: t.id, action, reason },
            action === "send" ? "Enviar el tareo" : action === "approve" ? "Aprobar el tareo" : "Devolver el tareo");
        state.draft.acctareo = null;
        go("home");
    }
    actions["acc-tareo-go"] = () => sendTareo(role("foreman") && acc().timesheet.state === "draft" ? "send" : "approve");
    actions["acc-tareo-return"] = () => {
        const d = state.draft.acctareo || {};
        if (!(d.back || "").trim()) {
            state.params.error = "Escriba el motivo de la devolución.";
            return render();
        }
        return sendTareo("return", d.back);
    };

    // ------------------------------------------------------------------
    // Consumo del mes y conteo físico
    // ------------------------------------------------------------------
    function consumoDraft() {
        const r = acc().consumption || {};
        if (!state.draft.accconsumo || state.draft.accconsumo.id !== r.id) {
            state.draft.accconsumo = { id: r.id, lines: {} };
        }
        return state.draft.accconsumo;
    }
    const lineVal = (c, line, key, base) => (c.lines[line.id] && key in c.lines[line.id] ? c.lines[line.id][key] : base);
    const diffClass = (line, reported, tolerance) => {
        if (!line.calculated) return "";
        const pct = Math.abs((reported - line.calculated) / line.calculated) * 100;
        return pct > 2 * tolerance ? "bad" : pct > tolerance ? "warn" : "";
    };

    screens.accconsumo = () => {
        const r = acc().consumption || {};
        const head = header("Consumo del mes", r.period ? `${r.period} · corte ${r.cutoff}` : "", "home");
        if (!r.id) return `${head}<main class="page"><p class="muted">El cierre del mes todavía no arma el reporte.</p></main>`;
        const c = consumoDraft();
        const editable = r.state === "draft";
        const groups = new Map();
        r.lines.filter((l) => !l.unplanned).forEach((l) => {
            if (!groups.has(l.task)) groups.set(l.task, []);
            groups.get(l.task).push(l);
        });
        const input = (line, key, base, type) =>
            editable ? `<input type="${type || "number"}" ${type ? "" : 'min="0" step="any" inputmode="decimal"'} data-acc-line="${line.id}" data-acc-key="${key}" value="${esc(lineVal(c, line, key, base))}">` : esc(num(base) || base);
        const partida = (task, lines) => `<div class="card acc-partida"><b>${esc(task || "Sin partida")}</b>
            ${lines.map((l) => {
                const reported = Number(lineVal(c, l, "qty_reported", l.reported));
                return `<div class="acc-material ${diffClass(l, reported, r.tolerance)}">
                <div class="grow"><b>${esc(l.product)}</b><small>Planificado ${num(l.planned)} ${esc(l.uom)} · avance ${Math.round(l.progress * 100)} % · anterior ${num(l.previous)}</small></div>
                <label>Calculado<span>${num(l.calculated)}</span></label>
                <label>Reportado ${input(l, "qty_reported", l.reported)}</label>
                <label class="grow">Motivo ${input(l, "reason", l.reason, "text")}</label></div>`;
            }).join("")}</div>`;
        const treatments = [["", "Elegir…"], ["replace", "Reemplaza a"], ["complement", "Complementa"], ["foreign", "No es de esta obra"]];
        const select = (line, key, options, base) => editable
            ? `<select data-acc-line="${line.id}" data-acc-key="${key}">${options.map(([v, label]) => `<option value="${v}" ${String(lineVal(c, line, key, base)) === String(v) ? "selected" : ""}>${esc(label)}</option>`).join("")}</select>`
            : esc((options.find(([v]) => String(v) === String(base)) || ["", ""])[1]);
        const unplanned = r.lines.filter((l) => l.unplanned);
        const extra = unplanned.length ? `<h2>Material sin partida</h2>${unplanned.map((l) => `<div class="card acc-material">
            <div class="grow"><b>${esc(l.product)}</b><small>En la obra: ${num(l.stock)} ${esc(l.uom)}</small></div>
            <label>Tratamiento ${select(l, "treatment", treatments, l.treatment)}</label>
            <label>Partida ${select(l, "task_id", [["", "—"], ...r.partidas], l.task_id)}</label>
            ${lineVal(c, l, "treatment", l.treatment) === "replace" ? `<label>Reemplaza a ${select(l, "replaced_plan_line_id", [["", "—"], ...r.materials], l.replaced_id)}</label>` : ""}
            <label>Cantidad ${input(l, "qty_reported", l.reported)}</label>
            <label class="grow">Motivo ${input(l, "reason", l.reason, "text")}</label></div>`).join("")}` : "";
        const footer = editable ? `<div class="sticky-foot"><small class="muted">Tolerancia ${num(r.tolerance)} %${r.amount !== false && r.amount !== undefined ? ` · valor ${qtyText(r.amount)}` : ""}</small>
            <div class="row"><button class="ghost" data-action="acc-consumo-save">Guardar borrador</button>
            <button class="primary" data-action="acc-consumo-send">Dar conformidad y enviar</button></div></div>` : `<p class="muted">Enviado: lo aprueban el coordinador y la gerencia.</p>`;
        return `${head}<main class="page acc-page">${errorBox()}
            ${r.return_reason ? `<p class="notice box">Devuelto: ${esc(r.return_reason)}</p>` : ""}
            ${[...groups.entries()].map(([task, lines]) => partida(task, lines)).join("")}${extra}${footer}</main>`;
    };

    screens.accconteo = () => {
        const r = acc().consumption || {};
        const head = header("Conteo físico", r.period ? `corte ${r.cutoff}` : "", "home");
        if (!r.count_requested) return `${head}<main class="page"><p class="muted">No hay un conteo pedido.</p></main>`;
        const c = consumoDraft();
        const seen = new Set();
        const rows = r.lines.filter((l) => !seen.has(l.product) && seen.add(l.product));
        return `${head}<main class="page acc-page">${errorBox()}
            <p class="muted">Cuente lo que queda en la obra al corte (sin el material dañado).</p>
            ${rows.map((l) => `<div class="card acc-material"><div class="grow"><b>${esc(l.product)}</b><small>${esc(l.uom)}${l.by_count ? ` · consumo por conteo ${num(l.by_count)}` : ""}</small></div>
                <label>Contado <input type="number" min="0" step="any" inputmode="decimal" data-acc-line="${l.id}" data-acc-key="qty_counted" value="${esc(lineVal(c, l, "qty_counted", l.counted || ""))}"></label></div>`).join("")}
            <div class="sticky-foot"><button class="primary" data-action="acc-consumo-save">Guardar el conteo</button></div></main>`;
    };

    async function sendConsumo(send) {
        const r = acc().consumption;
        const c = consumoDraft();
        const lines = Object.entries(c.lines).map(([id, v]) => Object.assign({ id: Number(id) }, v));
        await enqueue("accrual_consumption", "/accrual/consumption",
            { uuid: uuid(), project_id: state.projectId, report_id: r.id, lines, send },
            send ? "Consumo del mes: conformidad y envío" : "Consumo del mes: borrador");
        state.draft.accconsumo = null;
        go("home");
    }
    actions["acc-consumo-save"] = () => sendConsumo(false);
    actions["acc-consumo-send"] = () => sendConsumo(true);
})();
