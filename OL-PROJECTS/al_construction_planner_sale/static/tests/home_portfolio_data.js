/**
 * Cartera ficticia ZZ del paquete 23, tal como la envía el servidor el
 * 14/12/2026 con `tests/data/cartera_zz.json`. La prueba
 * `test_screen_data_is_what_the_server_sends` comprueba que siga igual.
 */
export const HOME_DATA = {
  "areas": [
    [
      "site",
      "Obra"
    ],
    [
      "planning",
      "Planificación"
    ],
    [
      "purchase",
      "Compras"
    ],
    [
      "contracts",
      "Contratas"
    ],
    [
      "revenue",
      "Ingresos"
    ],
    [
      "other",
      "Otros"
    ]
  ],
  "can_plan": true,
  "deferred": true,
  "has_pending": true,
  "has_schedule": true,
  "has_schedule_report": true,
  "month": "2026-12-01",
  "pending": false,
  "show_amounts": true,
  "thresholds": {
    "index_amber": 0.9,
    "index_green": 0.95,
    "margin_amber": 5.0,
    "margin_green": 10.0
  },
  "today": "2026-12-14",
  "today_label": "lunes 14/12/2026",
  "unplanned": [],
  "works": [
    {
      "amount_remaining": false,
      "amount_total": 0.0,
      "bands": [],
      "date_end": "2026-07-06",
      "date_start": "2026-06-15",
      "dates": "15/06/26 → 06/07/26",
      "indicators": {
        "bac": 235440,
        "budget": {
          "close_margin_pct": 0.2,
          "close_sale": 294300,
          "cost": 0,
          "margin": 287900,
          "margin_pct": 1.0,
          "month_cost": 0,
          "month_margin": 0,
          "month_valuation": 0,
          "physical": 0,
          "sale": 287900,
          "to_value": -287900.0,
          "valued": 0.978253
        },
        "cpi": false,
        "date_estimated_end": false,
        "days_late": 0,
        "eac": 235440,
        "executed": {
          "close_margin_pct": 0.2,
          "close_sale": 294300,
          "cost": 0,
          "margin": 0,
          "margin_pct": false,
          "month_cost": 0,
          "month_margin": 0,
          "month_valuation": 0,
          "physical": 0,
          "sale": 0,
          "to_value": 0,
          "valued": 0
        },
        "invoiced": 0,
        "light": "amber",
        "lights": {
          "cpi": false,
          "margin": "green",
          "spi": false
        },
        "month": "2026-12-01",
        "overdue_days": 161,
        "signals": [
          {
            "help": "El fin de contrato fue el 06/07/2026 y la obra no está terminada.",
            "key": "overdue",
            "label": "Vencida hace 161 d",
            "tone": "red"
          },
          {
            "help": "El contrato ya terminó y el plan no tiene costo programado a hoy.",
            "key": "no_cost",
            "label": "Sin costo programado",
            "tone": "amber"
          }
        ],
        "spi": false,
        "thresholds": {
          "index_amber": 0.9,
          "index_green": 0.95,
          "margin_amber": 5.0,
          "margin_green": 10.0
        }
      },
      "is_favorite": false,
      "mine": false,
      "partner": "CLIENTE ZZA",
      "plan_id": 1,
      "progress": false,
      "project_id": 1,
      "project_name": "SO41-26-ZZA Oficina 306",
      "responsibles": "Residente de obra: por asignar\nCoordinador de obra: por asignar\nGerente de operaciones: por asignar",
      "stage": "execution",
      "state": "in_progress",
      "state_label": "En ejecución"
    },
    {
      "amount_remaining": false,
      "amount_total": 0.0,
      "bands": [],
      "date_end": "2027-03-10",
      "date_start": "2026-12-10",
      "dates": "10/12/26 → 10/03/27",
      "indicators": {
        "bac": 21967.2,
        "budget": {
          "close_margin_pct": 0.352,
          "close_sale": 33900,
          "cost": 740,
          "margin": -740,
          "margin_pct": false,
          "month_cost": 8520,
          "month_margin": 4640,
          "month_valuation": 13160,
          "physical": 0.033,
          "sale": 0,
          "to_value": 1118.7,
          "valued": 0
        },
        "cpi": false,
        "date_estimated_end": false,
        "days_late": 0,
        "eac": 21967.2,
        "executed": {
          "close_margin_pct": 0.352,
          "close_sale": 33900,
          "cost": 0,
          "margin": 0,
          "margin_pct": false,
          "month_cost": 0,
          "month_margin": 0,
          "month_valuation": 0,
          "physical": 0,
          "sale": 0,
          "to_value": 0,
          "valued": 0
        },
        "invoiced": 0,
        "light": "red",
        "lights": {
          "cpi": false,
          "margin": "green",
          "spi": "red"
        },
        "month": "2026-12-01",
        "overdue_days": 0,
        "signals": [],
        "spi": 0.0,
        "thresholds": {
          "index_amber": 0.9,
          "index_green": 0.95,
          "margin_amber": 5.0,
          "margin_green": 10.0
        }
      },
      "is_favorite": false,
      "mine": false,
      "partner": "CLIENTE ZZB",
      "plan_id": 2,
      "progress": false,
      "project_id": 2,
      "project_name": "SO54-26-ZZB Oficina de prueba",
      "responsibles": "Residente de obra: por asignar\nCoordinador de obra: por asignar\nGerente de operaciones: por asignar",
      "stage": "execution",
      "state": "in_progress",
      "state_label": "En ejecución"
    },
    {
      "amount_remaining": false,
      "amount_total": 0.0,
      "bands": [],
      "date_end": "2026-12-18",
      "date_start": "2026-12-07",
      "dates": "07/12/26 → 18/12/26",
      "indicators": {
        "bac": 4000,
        "budget": {
          "close_margin_pct": 0.2,
          "close_sale": 5000,
          "cost": 3920,
          "margin": -3920,
          "margin_pct": false,
          "month_cost": 4000,
          "month_margin": 1000,
          "month_valuation": 5000,
          "physical": 0.976,
          "sale": 0,
          "to_value": 4880.0,
          "valued": 0
        },
        "cpi": false,
        "date_estimated_end": "2027-02-25",
        "days_late": 69,
        "eac": 4000,
        "executed": {
          "close_margin_pct": 0.2,
          "close_sale": 5000,
          "cost": 0,
          "margin": 0,
          "margin_pct": false,
          "month_cost": 0,
          "month_margin": 670,
          "month_valuation": 670,
          "physical": 0.134,
          "sale": 0,
          "to_value": 0.0,
          "valued": 0.134
        },
        "invoiced": 0,
        "light": "red",
        "lights": {
          "cpi": false,
          "margin": "green",
          "spi": "red"
        },
        "month": "2026-12-01",
        "overdue_days": 0,
        "signals": [
          {
            "help": "Proyección: inicio + duración ÷ SPI. Fin de contrato 18/12/2026, fin estimado 25/02/2027.",
            "key": "late",
            "label": "Fin estimado +69 d",
            "tone": "red"
          }
        ],
        "spi": 0.14,
        "thresholds": {
          "index_amber": 0.9,
          "index_green": 0.95,
          "margin_amber": 5.0,
          "margin_green": 10.0
        }
      },
      "is_favorite": false,
      "mine": false,
      "partner": "CLIENTE ZZC",
      "plan_id": 3,
      "progress": false,
      "project_id": 3,
      "project_name": "SO57-26-ZZC Cambio de luminarias",
      "responsibles": "Residente de obra: por asignar\nCoordinador de obra: por asignar\nGerente de operaciones: por asignar",
      "stage": "execution",
      "state": "in_progress",
      "state_label": "En ejecución"
    },
    {
      "amount_remaining": false,
      "amount_total": 0.0,
      "bands": [],
      "date_end": "2027-03-10",
      "date_start": "2026-12-10",
      "dates": "10/12/26 → 10/03/27",
      "indicators": {
        "bac": 1098.64,
        "budget": {
          "close_margin_pct": 0.114,
          "close_sale": 1240,
          "cost": 0,
          "margin": 0,
          "margin_pct": false,
          "month_cost": 0,
          "month_margin": 0,
          "month_valuation": 0,
          "physical": 0,
          "sale": 0,
          "to_value": 0,
          "valued": 0
        },
        "cpi": false,
        "date_estimated_end": false,
        "days_late": 0,
        "eac": 1098.64,
        "executed": {
          "close_margin_pct": 0.114,
          "close_sale": 1240,
          "cost": 0,
          "margin": 0,
          "margin_pct": false,
          "month_cost": 0,
          "month_margin": 451,
          "month_valuation": 451,
          "physical": 0,
          "sale": 0,
          "to_value": -451.36,
          "valued": 0.364
        },
        "invoiced": 0,
        "light": false,
        "lights": {
          "cpi": false,
          "margin": "green",
          "spi": false
        },
        "month": "2026-12-01",
        "overdue_days": 0,
        "signals": [
          {
            "help": "El plan está aprobado y todavía no se registra avance.",
            "key": "no_progress",
            "label": "Plan aprobado, sin avance",
            "tone": "muted"
          }
        ],
        "spi": false,
        "thresholds": {
          "index_amber": 0.9,
          "index_green": 0.95,
          "margin_amber": 5.0,
          "margin_green": 10.0
        }
      },
      "is_favorite": false,
      "mine": false,
      "partner": "CLIENTE ZZC",
      "plan_id": 4,
      "progress": false,
      "project_id": 4,
      "project_name": "SO58-26-ZZC Sala de reuniones",
      "responsibles": "Residente de obra: por asignar\nCoordinador de obra: por asignar\nGerente de operaciones: por asignar",
      "stage": "execution",
      "state": "approved",
      "state_label": "Aprobado"
    }
  ]
};
