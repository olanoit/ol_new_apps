/** @odoo-module **/

// Datos de las obras de prueba del paquete 23, como los entrega el servidor
// (`al_construction_planner_suite/tests/schedule_sites.py`): ZZ-CARGA, con un
// plan de dos etapas, y ZZ-TALLER, con 98 tareas de Project.

const STAGE_TREE = [
    {
        "code": "furniture_production",
        "label": "1 Producción",
        "number": "1",
        "name": "Producción",
        "parent": false,
        "depth": 0,
        "leaf": false,
        "leaves": [
            "production",
            "assembly"
        ]
    },
    {
        "code": "production",
        "label": "1.1 Producción de piezas",
        "number": "1.1",
        "name": "Producción de piezas",
        "parent": "furniture_production",
        "depth": 1,
        "leaf": true,
        "leaves": [
            "production"
        ]
    },
    {
        "code": "assembly",
        "label": "1.2 Armado",
        "number": "1.2",
        "name": "Armado",
        "parent": "furniture_production",
        "depth": 1,
        "leaf": true,
        "leaves": [
            "assembly"
        ]
    },
    {
        "code": "furniture_installation",
        "label": "2 Instalación",
        "number": "2",
        "name": "Instalación",
        "parent": false,
        "depth": 0,
        "leaf": false,
        "leaves": [
            "installation",
            "finishing",
            "cleaning"
        ]
    },
    {
        "code": "installation",
        "label": "2.1 Instalación",
        "number": "2.1",
        "name": "Instalación",
        "parent": "furniture_installation",
        "depth": 1,
        "leaf": true,
        "leaves": [
            "installation"
        ]
    },
    {
        "code": "finishing",
        "label": "2.2 Acabado",
        "number": "2.2",
        "name": "Acabado",
        "parent": "furniture_installation",
        "depth": 1,
        "leaf": true,
        "leaves": [
            "finishing"
        ]
    },
    {
        "code": "cleaning",
        "label": "2.3 Limpieza",
        "number": "2.3",
        "name": "Limpieza",
        "parent": "furniture_installation",
        "depth": 1,
        "leaf": true,
        "leaves": [
            "cleaning"
        ]
    }
];
const STAGE_COLORS = {"furniture_production":"#8e7cc3","production":"#8e7cc3","assembly":"#e69138","furniture_installation":"#3d85c6","installation":"#3d85c6","finishing":"#6aa84f","cleaning":"#76a5af","works_layout":"#93c47d","works_execution":"#3d85c6","works_finishing":"#e69138","works_test":"#6aa84f"};
const SPACE_STATES = [
    {
        "code": "pending",
        "label": "Pendiente",
        "color": "#9e9e9e",
        "is_state": true
    },
    {
        "code": "measured",
        "label": "Medido",
        "color": "#3d85c6",
        "is_state": true
    },
    {
        "code": "production",
        "label": "1.1 Producción de piezas",
        "color": "#8e7cc3",
        "is_state": false
    },
    {
        "code": "assembly",
        "label": "1.2 Armado",
        "color": "#e69138",
        "is_state": false
    },
    {
        "code": "installation",
        "label": "2.1 Instalación",
        "color": "#3d85c6",
        "is_state": false
    }
];
/** [N°, título, inicio, fin, días, editable] */
const TASKS = [
    [1,0,"2026-07-13T13:00","2026-08-14T22:00",21,0],
    [2,1,"2026-07-13T13:00","2026-08-14T22:00",21,0],
    [3,2,"2026-07-13T13:00","2026-08-14T22:00",21,0],
    [4,3,"2026-07-13T13:00","2026-08-13T22:00",20,0],
    [5,4,"2026-07-13T13:00","2026-07-13T22:00",1,1],
    [6,4,"2026-07-13T13:00","2026-07-13T22:00",1,1],
    [7,4,"2026-07-13T13:00","2026-07-13T13:00",0,1],
    [8,4,"2026-07-13T13:00","2026-07-17T22:00",5,1],
    [9,4,"2026-07-17T13:00","2026-07-17T13:00",0,1],
    [10,4,"2026-07-13T13:00","2026-08-13T22:00",20,1],
    [11,4,"2026-07-13T13:00","2026-08-13T22:00",20,1],
    [12,4,"2026-07-13T13:00","2026-08-13T22:00",20,1],
    [13,4,"2026-08-11T13:00","2026-08-13T22:00",3,1],
    [14,3,"2026-07-14T13:00","2026-08-14T22:00",20,0],
    [15,14,"2026-07-14T13:00","2026-07-16T22:00",3,1],
    [16,14,"2026-07-17T13:00","2026-07-17T22:00",1,1],
    [17,14,"2026-07-16T13:00","2026-07-17T22:00",2,1],
    [18,14,"2026-07-16T13:00","2026-07-17T22:00",2,1],
    [19,14,"2026-07-20T13:00","2026-08-14T22:00",16,0],
    [20,19,"2026-07-20T13:00","2026-07-21T22:00",2,1],
    [21,19,"2026-07-21T13:00","2026-07-21T22:00",1,1],
    [22,19,"2026-07-21T13:00","2026-07-21T13:00",0,1],
    [23,19,"2026-07-21T13:00","2026-07-21T22:00",1,1],
    [24,19,"2026-08-13T13:00","2026-08-14T22:00",2,1],
    [25,3,"2026-07-22T13:00","2026-07-27T22:00",3,0],
    [26,25,"2026-07-22T13:00","2026-07-22T13:00",0,1],
    [27,25,"2026-07-22T13:00","2026-07-22T22:00",1,1],
    [28,25,"2026-07-22T13:00","2026-07-22T22:00",1,1],
    [29,25,"2026-07-24T13:00","2026-07-27T22:00",2,1],
    [30,25,"2026-07-24T13:00","2026-07-27T22:00",2,1],
    [31,25,"2026-07-27T13:00","2026-07-27T13:00",0,1],
    [32,3,"2026-07-27T13:00","2026-08-14T22:00",12,0],
    [33,32,"2026-07-27T13:00","2026-07-27T13:00",0,1],
    [34,32,"2026-07-27T13:00","2026-08-14T22:00",12,1],
    [35,32,"2026-07-27T13:00","2026-08-14T22:00",12,1],
    [36,32,"2026-08-14T13:00","2026-08-14T13:00",0,1],
    [37,3,"2026-08-10T13:00","2026-08-12T22:00",3,0],
    [38,37,"2026-08-10T13:00","2026-08-12T22:00",3,1],
    [39,37,"2026-08-12T13:00","2026-08-12T22:00",1,1],
    [40,37,"2026-08-10T13:00","2026-08-12T22:00",3,1],
    [41,37,"2026-08-12T13:00","2026-08-12T13:00",0,1],
    [42,37,"2026-08-12T13:00","2026-08-12T13:00",0,1],
    [43,2,"2026-07-15T13:00","2026-07-27T22:00",8,0],
    [44,43,"2026-07-15T13:00","2026-07-22T22:00",6,0],
    [45,44,"2026-07-15T13:00","2026-07-21T22:00",5,1],
    [46,44,"2026-07-22T13:00","2026-07-22T22:00",1,1],
    [47,44,"2026-07-22T13:00","2026-07-22T22:00",1,1],
    [48,43,"2026-07-15T13:00","2026-07-24T22:00",7,0],
    [49,48,"2026-07-15T13:00","2026-07-21T22:00",5,1],
    [50,48,"2026-07-15T13:00","2026-07-17T22:00",3,1],
    [51,48,"2026-07-24T13:00","2026-07-24T22:00",1,1],
    [52,48,"2026-07-24T13:00","2026-07-24T22:00",1,1],
    [53,43,"2026-07-15T13:00","2026-07-21T22:00",5,0],
    [54,53,"2026-07-15T13:00","2026-07-20T22:00",4,1],
    [55,53,"2026-07-16T13:00","2026-07-21T22:00",4,1],
    [56,43,"2026-07-22T13:00","2026-07-27T22:00",3,0],
    [57,56,"2026-07-22T13:00","2026-07-22T22:00",1,1],
    [58,56,"2026-07-22T13:00","2026-07-22T13:00",0,1],
    [59,56,"2026-07-24T13:00","2026-07-27T22:00",2,1],
    [60,56,"2026-07-27T13:00","2026-07-27T13:00",0,1],
    [61,2,"2026-07-15T13:00","2026-08-13T22:00",18,0],
    [62,61,"2026-08-03T13:00","2026-08-10T22:00",5,0],
    [63,62,"2026-08-03T13:00","2026-08-10T22:00",5,1],
    [64,62,"2026-08-10T13:00","2026-08-10T13:00",0,1],
    [65,62,"2026-08-10T13:00","2026-08-10T13:00",0,1],
    [66,62,"2026-08-10T13:00","2026-08-10T13:00",0,1],
    [67,62,"2026-08-10T13:00","2026-08-10T13:00",0,1],
    [68,61,"2026-07-17T13:00","2026-08-05T22:00",11,0],
    [69,68,"2026-07-17T13:00","2026-07-17T13:00",0,1],
    [70,68,"2026-07-17T13:00","2026-07-27T22:00",6,1],
    [71,68,"2026-08-04T13:00","2026-08-05T22:00",2,1],
    [72,68,"2026-07-27T13:00","2026-07-27T13:00",0,1],
    [73,68,"2026-07-30T13:00","2026-08-03T22:00",3,1],
    [74,68,"2026-08-03T13:00","2026-08-03T13:00",0,1],
    [75,61,"2026-07-15T13:00","2026-07-27T22:00",8,0],
    [76,75,"2026-07-22T13:00","2026-07-27T22:00",3,1],
    [77,75,"2026-07-15T13:00","2026-07-17T22:00",3,1],
    [78,75,"2026-07-15T13:00","2026-07-17T22:00",3,1],
    [79,61,"2026-08-10T13:00","2026-08-13T22:00",4,0],
    [80,79,"2026-08-12T13:00","2026-08-13T22:00",2,1],
    [81,79,"2026-08-12T13:00","2026-08-13T22:00",2,1],
    [82,79,"2026-08-10T13:00","2026-08-11T22:00",2,1],
    [83,79,"2026-08-10T13:00","2026-08-11T22:00",2,1],
    [84,79,"2026-08-11T13:00","2026-08-11T13:00",0,1],
    [85,61,"2026-07-17T13:00","2026-08-10T22:00",13,0],
    [86,85,"2026-07-17T13:00","2026-07-17T13:00",0,1],
    [87,85,"2026-07-17T13:00","2026-07-24T22:00",5,1],
    [88,85,"2026-07-17T13:00","2026-07-24T22:00",5,1],
    [89,85,"2026-07-17T13:00","2026-07-24T22:00",5,1],
    [90,85,"2026-07-17T13:00","2026-07-24T22:00",5,1],
    [91,85,"2026-07-17T13:00","2026-07-24T22:00",5,1],
    [92,85,"2026-07-24T13:00","2026-07-24T13:00",0,1],
    [93,85,"2026-08-03T13:00","2026-08-10T22:00",5,1],
    [94,85,"2026-08-10T13:00","2026-08-10T13:00",0,1],
    [95,85,"2026-08-10T13:00","2026-08-10T13:00",0,1],
    [96,61,"2026-08-10T13:00","2026-08-10T22:00",1,0],
    [97,96,"2026-08-10T13:00","2026-08-10T22:00",1,1],
    [98,2,"2026-08-14T13:00","2026-08-14T13:00",0,1],
];
/** [predecesora, sucesora, tipo, desfase] */
const LINKS = [[5,6,"SS",0],[8,7,"SS",0],[5,8,"SS",0],[8,10,"SS",0],[10,11,"SS",0],[11,12,"SS",0],[6,15,"FS",0],[15,45,"SS",1],[15,49,"SS",1],[6,50,"FS",1],[49,54,"SS",0],[6,77,"FS",1],[6,78,"FS",1],[8,17,"FS",-2],[17,18,"SS",0],[54,55,"FS",-3],[8,9,"FS",0],[15,16,"FS",0],[70,69,"SS",0],[17,70,"FS",-1],[87,86,"SS",0],[70,87,"SS",0],[70,88,"SS",0],[70,89,"SS",0],[70,90,"SS",0],[70,91,"SS",0],[50,20,"FS",0],[20,21,"FS",-1],[21,22,"SS",0],[20,23,"FS",-1],[28,26,"SS",0],[28,27,"SS",0],[20,28,"FS",0],[45,46,"FS",0],[45,47,"FS",0],[46,57,"SS",0],[57,58,"SS",0],[70,76,"FS",-3],[28,29,"FS",0],[28,30,"FS",0],[50,51,"FS",3],[50,52,"FS",3],[52,59,"FS",-1],[87,92,"FS",-1],[30,31,"FS",-1],[34,33,"SS",0],[30,34,"FS",-1],[30,35,"FS",-1],[59,60,"FS",-1],[70,72,"FS",-1],[70,73,"FS",0],[70,63,"FS",2],[73,74,"FS",-1],[91,93,"FS",3],[63,71,"SS",1],[34,38,"FS",-5],[34,40,"FS",-5],[63,64,"FS",-1],[63,65,"FS",-1],[63,66,"FS",-1],[63,67,"FS",-1],[63,82,"FS",-1],[63,83,"FS",-1],[93,94,"FS",-1],[93,95,"FS",-1],[63,97,"FS",-1],[12,13,"FS",-3],[83,84,"FS",-1],[35,39,"FS",-3],[40,41,"FS",-1],[40,42,"FS",-1],[63,80,"FS",1],[63,81,"FS",1],[20,24,"FS",12],[34,36,"FS",-1],[24,98,"FS",0],[87,98,"FS",0],[89,98,"FS",0],[97,98,"FS",0]];

const TASK = {
    project_name: "", orphaned: false, start_is_inferred: false, undated: false, progress: 0,
    progress_is_derived: false, state: "01_in_progress", stage_id: null, stage_name: null,
    milestone_id: null, milestone_name: null, color: "#714b67", text_color: "#ffffff", user_ids: [],
    allocated_hours: 0, priority: "0", tag_ids: [], partner_id: null, partner_name: null,
    activity_state: false, activity_summary: "", activity_icon: "", number: 0,
};
const holiday = (day) => ({ name: "Día no laborable", start: `${day}T05:00:00Z`, end: `${day}T23:59:59Z` });
const stageLabels = Object.fromEntries(STAGE_TREE.map((node) => [node.code, node.label]));

function payload(site, values) {
    return {
        contract_version: 7,
        field_map: { date_start: "planned_date_begin", date_end: "date_deadline", progress: "progress", source: "auto", mode: "planned" },
        projects: [{ ...site, company_id: null, company_name: null, task_count: values.tasks.length }],
        available_projects: [],
        links: [], milestones: [],
        colors: { states: {}, fallback: { color: "#9e9e9e", text_color: "#ffffff" } },
        filters: {
            states: [{ value: "01_in_progress", label: "En progreso" }, { value: "1_done", label: "Hecho" }, { value: "1_canceled", label: "Cancelado" }],
            users: [], assignable_users: [], priorities: [], stages: [], tags: [],
        },
        applied_filters: {}, baselines: [],
        ...values,
        meta: {
            count: values.tasks.length, total: values.tasks.length, limit: 2000, truncated: false, undated_count: 0,
            tz: "America/Lima", editable: true, can_create: true, can_reschedule_chain: true, can_edit_progress: false,
        },
    };
}

export function cargaPayload(options = {}) {
    const chosen = options.construction_stages || [];
    const stages = [
        { id: 1, stage: "assembly", name: "1.2 Armado", start: "2026-12-17", end: "2026-12-21", amount: 7800, group_key: "g3_15" },
        { id: 2, stage: "installation", name: "2.1 Instalación", start: "2027-01-21", end: "2027-01-25", amount: 6392, group_key: "g3_16" },
    ].filter((stage) => !chosen.length || chosen.includes(stage.stage)).map((stage) => ({
        space_task_id: 3, days: 4, partner_name: "", role_name: "", progress: 0, unassigned: true, blocked: false,
        alerts: [], editable: true, ...stage,
    }));
    const amount = stages.reduce((sum, stage) => sum + stage.amount, 0);
    const info = (level) => ({ level, amount, progress: 0, partners: "", unit_state: "", alerts: [] });
    const task = (id, parent, name, level) => ({
        ...TASK, id, name, parent_id: parent, project_id: 1, start: "2026-12-17T13:00:00Z", end: "2027-01-25T22:00:00Z",
        days: 32, editable: true, construction: info(level),
    });
    const space = task(3, 2, "Sala", "space");
    space.construction.current = {
        code: "pending", label: "Pendiente", color: "#9e9e9e", is_state: true, pct: 0, schedule: "risk",
        schedule_name: "En riesgo", schedule_label: "en riesgo",
    };
    return payload({ id: 1, name: "ZZ-CARGA", date_start: "2026-12-17", date_end: "2027-01-25" }, {
        tasks: [task(1, null, "Piso 01", "floor"), task(2, 1, "Oficina 101", "apartment"), space],
        calendar: { working_days: [0, 1, 2, 3, 4, 5], holidays: ["2026-12-25", "2027-01-01"].map(holiday) },
        construction: {
            plan_id: 1, plan_name: "PLR/2026/00001 · v1 · ZZ-CARGA", rows: "stages", stages: chosen,
            stage_labels: stageLabels, stage_tree: STAGE_TREE, stage_colors: STAGE_COLORS, space_states: SPACE_STATES,
            show_amounts: true, has_project_schedule: false, contract_notice: "",
            term: { start: "17/12/2026", finish: "25/01/2027", contract_end: "", contract_days: 0, excess: 0 },
            weeks: { first: "2026-12-14", current: "2026-12-14" },
        },
        construction_stages: stages,
        construction_stage_groups: [
            { key: "g3_15", stage: "furniture_production", name: "1 Producción", space_task_id: 3, parent_key: false, stages: ["assembly"] },
            { key: "g3_16", stage: "furniture_installation", name: "2 Instalación", space_task_id: 3, parent_key: false, stages: ["installation"] },
        ].filter((group) => stages.some((stage) => stage.group_key === group.key))
            .map((group) => ({ ...group, amount: stages.find((s) => s.group_key === group.key).amount, progress: 0 })),
        construction_stage_links: stages.length > 1 ? [{ id: "sl2", source: 1, target: 2, type: "FS" }] : [],
    });
}

const SHORT = { FS: "FC", SS: "CC", FF: "FF", SF: "CF" };
const titles = new Set(TASKS.map(([, parent]) => parent));

/** Como `_cell_preds_texts`: «12FC-3;5CC». */
function predsOf(number, changes) {
    return changes?.[number] ?? LINKS.filter((link) => link[1] === number).map(([source, , type, lag]) =>
        `${source}${type === "FS" && !lag ? "" : SHORT[type]}${lag > 0 ? `+${lag}` : lag || ""}`).join(";");
}

/** @param {Object} [changes] `{preds: {número: texto}, tasks: {número: valores}}` ya guardados */
export function tallerPayload(changes = {}) {
    return payload({ id: 2, name: "ZZ-TALLER", date_start: "2026-07-13", date_end: "2026-08-14" }, {
        tasks: TASKS.map(([number, parent, start, end, days, editable]) => ({
            ...TASK, id: 1000 + number, number, name: number === 1 ? "Taller de prueba" : `Tarea ${String(number).padStart(2, "0")}`,
            parent_id: parent ? 1000 + parent : null, project_id: 2, start: `${start}:00Z`, end: `${end}:00Z`,
            days, is_milestone: start === end, editable: Boolean(editable), project_schedule: true,
            preds: predsOf(number, changes.preds), required_start: "",
            cell_lock: titles.has(number) ? "Las fechas de un título salen de sus tareas." : "",
            ...changes.tasks?.[number],
        })),
        links: LINKS.map(([source, target, type, lag]) => ({
            id: `${1000 + source}-${1000 + target}`, source: 1000 + source, target: 1000 + target, type, lag,
        })),
        calendar: { working_days: [0, 1, 2, 3, 4], holidays: ["2026-07-23", "2026-07-28", "2026-07-29", "2026-08-06"].map(holiday) },
        construction: {
            plan_id: false, plan_name: "", rows: "tasks", stages: [], stage_labels: stageLabels, stage_tree: STAGE_TREE,
            stage_colors: STAGE_COLORS, space_states: SPACE_STATES, show_amounts: true, has_project_schedule: true, contract_notice: "",
            term: { start: "13/07/2026", finish: "14/08/2026", contract_end: "16/08/2026", contract_days: 35, excess: 0 },
            weeks: { first: "2026-07-13", current: "2026-12-14" },
        },
    });
}

/** `get_schedule_load` de ZZ-CARGA; `today`: "2026-12-14" (nada aún) o "2026-12-18". */
export function cargaLoad(today) {
    const past = today === "2026-12-14" ? 0 : 3900;
    const measure = (values, plan) => ({
        values, executed: values.map(() => 0), total: values.reduce((sum, value) => sum + value, 0),
        plan_to_date: plan, plan_this_week: plan, executed_total: 0, pct: plan ? 0 : false,
    });
    const group = (stage, values, plan) => ({
        stage, stage_label: stageLabels[stage], color: STAGE_COLORS[stage], ...measure(values, plan),
        rows: [{ label: "Por asignar", stage, stage_label: stageLabels[stage], unassigned: true, ...measure(values, plan) }],
    });
    const totals = [5850, 1950, 0, 0, 0, 4794, 1598];
    const groups = [group("assembly", [5850, 1950, 0, 0, 0, 0, 0], past), group("installation", [0, 0, 0, 0, 0, 4794, 1598], 0)];
    const { total, plan_to_date, plan_this_week, executed_total, pct } = measure(totals, past);
    return {
        weeks: ["2026-12-14", "2026-12-21", "2026-12-28", "2027-01-04", "2027-01-11", "2027-01-18", "2027-01-25"],
        week_numbers: [1, 2, 3, 4, 5, 6, 7], current_week: 0, rows: groups.flatMap((item) => item.rows), groups, totals,
        executed_totals: totals.map(() => 0), diff: [-past, false, false, false, false, false, false],
        total, plan_to_date, plan_this_week, executed_total, pct, thresholds: { green: 95, amber: 70 },
    };
}

/** Líneas base (CR-180): la automática de la carga y otra guardada a mano. */
const CARGA = { id: 7, name: "Carga del 22/12/2026", day: "22/12/2026", task_count: 98, is_reference: true, automatic: true, can_propose: true };
const MANUAL = { id: 8, name: "Planificación del 20/12/2026", day: "20/12/2026", task_count: 98, is_reference: false, automatic: false, can_propose: true };

/** ZZ-TALLER con la tarea 20 en 4 días, como responde el servidor. */
export function tallerBaseline(baselines = [CARGA, MANUAL]) {
    return {
        tasks: {
            20: { days: 4, end: "2026-07-24T22:00:00Z" },
            24: { start: "2026-08-17T13:00:00Z", end: "2026-08-18T22:00:00Z" },
            98: { start: "2026-08-18T13:00:00Z", end: "2026-08-18T13:00:00Z" },
        },
        edit(data, options) {
            const info = data.construction.baseline;
            const saved = this.view?.baselines?.["2:tasks"];
            const chosen = options.construction_baseline_id || (saved === undefined ? CARGA.id : saved);
            data.baselines = baselines;
            info.reference_id = CARGA.id;
            const found = baselines.find((item) => item.id === chosen);
            if (!found) {
                return;
            }
            Object.assign(info, { id: found.id, name: found.name, finish: "14/08/2026", deviation: 2, deviation_text: "+2 días hábiles" });
            const base = { 20: ["2026-07-20", "2026-07-21", 2], 24: ["2026-08-13", "2026-08-14", 2], 1: ["2026-07-13", "2026-08-14", 2], 4: ["2026-07-13", "2026-08-13", 0], 15: ["2026-07-14", "2026-07-16", 0], 5: ["2026-07-13", "2026-07-14", -1] };
            for (const task of data.tasks) {
                const [start, end, days] = base[task.number] || [task.start.slice(0, 10), task.end.slice(0, 10), 0];
                Object.assign(task, { base_start: start, base_end: end, baseline_variance_days: days, baseline_start: `${start}T13:00:00Z`, baseline_end: `${end}T22:00:00Z` });
                if (task.number === 10) {
                    Object.assign(task, { base_start: "", base_end: "", baseline_variance_days: null, baseline_new: true, baseline_start: null, baseline_end: null });
                }
            }
        },
    };
}

export function cargaBaseline() {
    return {
        edit(data) {
            const plan = { id: 9, name: "PL-v1 · aprobado 10/12/2026", day: "10/12/2026", task_count: 2, is_reference: true, automatic: true, can_propose: true };
            data.baselines = [plan];
            Object.assign(data.construction.baseline, { id: 9, reference_id: 9, name: plan.name, finish: "25/01/2027", deviation: 5, deviation_text: "+5 días hábiles" });
            const late = { base_start: "2026-12-17", base_end: "2027-01-25", baseline_variance_days: 5 };
            data.tasks.forEach((task) => Object.assign(task, late));
            for (const item of [...data.construction_stages, ...data.construction_stage_groups]) {
                const first = item.stage === "assembly" || item.stage === "furniture_production";
                Object.assign(item, first
                    ? { base_start: "2026-12-17", base_end: "2026-12-21", baseline_variance_days: 0 }
                    : { base_start: "2027-01-21", base_end: "2027-01-25", baseline_variance_days: 5 });
                if (item.stage === "installation") {
                    Object.assign(item, { start: "2027-01-27", end: "2027-01-30" });
                }
            }
        },
    };
}
