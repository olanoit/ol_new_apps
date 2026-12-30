/**
 * Datos de las pruebas de pantalla del paquete 1.35: obra ficticia de las pruebas,
 * tal como la devuelve el servidor. `test_package_135.py` comprueba que sigan iguales.
 */
export const DATA = {
 "screens": {
  "analysis": {
   "id": 1876,
   "header": {
    "context": "Requerimiento de fabricación RQF/2026/00001 · pedido por Jefatura de la obra el mar 29/12",
    "title": "Obra Montecarmelo · Piso 3",
    "meta": [
     [
      "3",
      "muebles en 2 departamentos"
     ],
     [
      "sáb 02/01",
      "Se necesita el",
      ""
     ],
     [
      "Planta de corte",
      "Corte en",
      "",
      "Encargado de corte"
     ],
     [
      "Planta de armado",
      "Armado en",
      "",
      "Encargado de armado"
     ]
    ]
   },
   "step": 0,
   "delivery_id": false,
   "tree": [
    {
     "key": "root",
     "task_id": false,
     "parent": false,
     "level": 1,
     "kind": "floor",
     "name": "Piso 3",
     "sub": "",
     "count": "3 muebles",
     "space": false,
     "spaces": [
      171135,
      171136,
      171138
     ]
    },
    {
     "key": "171134",
     "task_id": 171134,
     "parent": "root",
     "level": 2,
     "kind": "apartment",
     "name": "Dpto 301",
     "sub": "",
     "space": false,
     "spaces": [
      171136,
      171135
     ],
     "count": "2"
    },
    {
     "key": "171136",
     "task_id": 171136,
     "parent": "171134",
     "level": 3,
     "kind": "closet",
     "name": "Closet",
     "space": true,
     "spaces": [
      171136
     ],
     "count": "",
     "sub": "modelo CL01B · solo corte",
     "assembly": false,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "Dpto 301",
     "manual": false
    },
    {
     "key": "171135",
     "task_id": 171135,
     "parent": "171134",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina",
     "space": true,
     "spaces": [
      171135
     ],
     "count": "",
     "sub": "modelo C07 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "Dpto 301",
     "manual": false
    },
    {
     "key": "171137",
     "task_id": 171137,
     "parent": "root",
     "level": 2,
     "kind": "apartment",
     "name": "Dpto 302",
     "sub": "",
     "space": false,
     "spaces": [
      171138
     ],
     "count": "1"
    },
    {
     "key": "171138",
     "task_id": 171138,
     "parent": "171137",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina",
     "space": true,
     "spaces": [
      171138
     ],
     "count": "",
     "sub": "modelo C08 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "Dpto 302",
     "manual": false
    }
   ],
   "tree_type": [
    {
     "key": "root",
     "task_id": false,
     "parent": false,
     "level": 1,
     "kind": "floor",
     "name": "Piso 3",
     "sub": "",
     "count": "3 muebles",
     "space": false,
     "spaces": [
      171135,
      171136,
      171138
     ]
    },
    {
     "key": "type:closet",
     "task_id": false,
     "parent": "root",
     "level": 2,
     "kind": "closet",
     "name": "Closet",
     "space": false,
     "virtual": true,
     "spaces": [
      171136
     ],
     "count": "1",
     "sub": "",
     "title": "Closets de todo el Piso 3"
    },
    {
     "key": "171136",
     "task_id": 171136,
     "parent": "type:closet",
     "level": 3,
     "kind": "closet",
     "name": "Closet · Dpto 301",
     "space": true,
     "spaces": [
      171136
     ],
     "count": "",
     "sub": "modelo CL01B · solo corte",
     "assembly": false,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "",
     "manual": false
    },
    {
     "key": "type:kitchen",
     "task_id": false,
     "parent": "root",
     "level": 2,
     "kind": "kitchen",
     "name": "Cocinas",
     "space": false,
     "virtual": true,
     "spaces": [
      171135,
      171138
     ],
     "count": "2",
     "sub": "en 2 departamentos",
     "title": "Cocinas de todo el Piso 3"
    },
    {
     "key": "171135",
     "task_id": 171135,
     "parent": "type:kitchen",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina · Dpto 301",
     "space": true,
     "spaces": [
      171135
     ],
     "count": "",
     "sub": "modelo C07 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "",
     "manual": false
    },
    {
     "key": "171138",
     "task_id": 171138,
     "parent": "type:kitchen",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina · Dpto 302",
     "space": true,
     "spaces": [
      171138
     ],
     "count": "",
     "sub": "modelo C08 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "",
     "manual": false
    }
   ],
   "can_edit": true,
   "readonly_text": "",
   "can_cancel": false,
   "stages": {
    "cut": {
     "key": "cut",
     "state": "todo",
     "requested": false,
     "has_plan": true,
     "warehouse": "Planta de corte",
     "lines": [
      {
       "product_id": 78062,
       "name": "Melamina blanca",
       "detail": "",
       "color": "#eceef1",
       "family": 1,
       "kind": "board",
       "decimals": 2,
       "id": 4720,
       "qty": 9.0,
       "plan": 7.0,
       "plan_whole": false,
       "qty_whole": false,
       "task_key": "root",
       "over": true,
       "remnant": false,
       "unit": "planchas"
      }
     ],
     "plan": [
      {
       "space": 171138,
       "product_id": 78062,
       "qty": 3.0
      },
      {
       "space": 171136,
       "product_id": 78062,
       "qty": 1.0
      },
      {
       "space": 171135,
       "product_id": 78062,
       "qty": 3.0
      }
     ],
     "products": {
      "78062": {
       "product_id": 78062,
       "name": "Melamina blanca",
       "detail": "",
       "color": "#eceef1",
       "family": 1,
       "kind": "board",
       "decimals": 2,
       "unit": "planchas"
      }
     },
     "families": [
      {
       "id": 1,
       "name": "Tableros",
       "kind": "board"
      }
     ],
     "excess": 1,
     "tolerance": 5.0,
     "foreign": false,
     "foreign_text": "",
     "head": "A cargo de Encargado de corte"
    },
    "assembly": {
     "key": "assembly",
     "state": "todo",
     "requested": false,
     "has_plan": true,
     "warehouse": "Planta de armado",
     "lines": [
      {
       "product_id": 78063,
       "name": "Tornillo 4x30",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "id": 4721,
       "qty": 8.0,
       "plan": 8.0,
       "plan_whole": false,
       "qty_whole": false,
       "task_key": "root",
       "over": false,
       "remnant": false,
       "unit": "unid."
      },
      {
       "product_id": 78064,
       "name": "Bisagra",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "id": 4722,
       "qty": 16.0,
       "plan": 16.0,
       "plan_whole": false,
       "qty_whole": false,
       "task_key": "root",
       "over": false,
       "remnant": false,
       "unit": "unid."
      }
     ],
     "plan": [
      {
       "space": 171138,
       "product_id": 78063,
       "qty": 4.0
      },
      {
       "space": 171138,
       "product_id": 78064,
       "qty": 12.0
      },
      {
       "space": 171135,
       "product_id": 78064,
       "qty": 4.0
      },
      {
       "space": 171135,
       "product_id": 78063,
       "qty": 4.0
      }
     ],
     "products": {
      "78063": {
       "product_id": 78063,
       "name": "Tornillo 4x30",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "unit": "unid."
      },
      "78064": {
       "product_id": 78064,
       "name": "Bisagra",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "unit": "unid."
      }
     },
     "families": [
      {
       "id": 3,
       "name": "Accesorios y herrajes",
       "kind": "accessory"
      }
     ],
     "excess": 0,
     "tolerance": 5.0,
     "locked": false,
     "foreign": true,
     "foreign_text": "Esta parte la trabaja el encargado de producción de Planta de armado. La ves sin poder cambiarla.",
     "head": "A cargo de Encargado de armado"
    }
   },
   "breakdown": {
    "use": false,
    "required": false,
    "loaded": "",
    "pieces": 0,
    "manual": true,
    "origin": "registrado a mano"
   },
   "progress": false,
   "can_complement": false,
   "excess_approval": false,
   "manual_warning": false,
   "analysis": {
    "state": "analysis",
    "active": true,
    "label": "En análisis",
    "notice": "1 material sobre la tolerancia del 5 % · la obra: «Aprobación adicional», lo aprueba la jefatura",
    "can_approve": true,
    "can_reopen": false,
    "can_approve_deviation": false,
    "pending_info": false,
    "approved": "",
    "can_manual": true,
    "button": "Enviar a aprobación",
    "rule": "Tolerancia de la obra 5 % · regla «Aprobación adicional»",
    "assembly_pending": false,
    "can_withdraw": false
   },
   "work": {
    "header": {
     "number": "RQF/2026/00001",
     "title": "Obra Montecarmelo · Piso 3",
     "priority": "0",
     "can_priority": true,
     "labels": [
      {
       "text": "Excede el plan",
       "tone": "red"
      },
      {
       "text": "Por aprobar",
       "tone": "amber"
      }
     ],
     "data": [
      {
       "text": "3 muebles"
      },
      {
       "text": "Se necesita el sáb 02/01/2027",
       "late": false,
       "plan": "",
       "plan_late": false
      },
      {
       "text": "Corte: ",
       "strong": "Planta de corte",
       "title": "Encargado de corte"
      },
      {
       "text": "Armado: ",
       "strong": "Planta de armado",
       "title": "Encargado de armado"
      }
     ],
     "stages": [
      {
       "name": "Por aprobar",
       "kind": "control",
       "state": "current"
      },
      {
       "name": "Corte",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Packing Planta de corte",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Traslado a Planta de armado",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Armado",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Packing Planta de armado",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Despacho a obra",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Instalación",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Acabado",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Limpieza",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Trazo y replanteo",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Ejecución",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Acabados",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Pruebas y entrega",
       "kind": "control",
       "state": "todo"
      },
      {
       "name": "Drywall",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Eléctricas",
       "kind": "production",
       "state": "todo"
      }
     ],
     "stage_text": "Por aprobar: aprobar requerimiento · sigue Corte"
    },
    "see_amounts": false,
    "currency": "$",
    "stages": {
     "cut": {
      "families": [
       {
        "id": 1,
        "name": "Tableros",
        "kind": "board",
        "rows": [
         {
          "product_id": 78062,
          "name": "Melamina blanca",
          "detail": "",
          "color": "#eceef1",
          "family": 1,
          "kind": "board",
          "decimals": 2,
          "qty": 9.0,
          "plan": 7.0,
          "diff": 2.0,
          "whole": true,
          "over": true,
          "out": false,
          "unit": "planchas",
          "cover": {
           "plant": 9.0,
           "transfer": 0.0,
           "buy": 0.0,
           "missing": 0.0,
           "mode": "auto"
          },
          "remnant": false
         }
        ]
       }
      ],
      "shares": {
       "171138": {
        "78062": [
         3.0,
         3.857142857142857
        ]
       },
       "171136": {
        "78062": [
         1.0,
         1.2857142857142858
        ]
       },
       "171135": {
        "78062": [
         3.0,
         3.857142857142857
        ]
       }
      },
      "editable": true,
      "operates": true,
      "readonly_text": "",
      "warehouse": "Planta de corte",
      "other": "Planta de armado",
      "can_transfer": true,
      "can_buy": true,
      "split": {},
      "requested": false,
      "main": {
       "label": "Enviar a aprobación",
       "action": "send",
       "disabled": false,
       "why": ""
      }
     },
     "assembly": {
      "families": [
       {
        "id": 3,
        "name": "Accesorios y herrajes",
        "kind": "accessory",
        "rows": [
         {
          "product_id": 78064,
          "name": "Bisagra",
          "detail": "",
          "color": "#eceef1",
          "family": 3,
          "kind": "accessory",
          "decimals": 0,
          "qty": 16.0,
          "plan": 16.0,
          "diff": 0.0,
          "whole": false,
          "over": false,
          "out": false,
          "unit": "unid.",
          "cover": {
           "plant": 16.0,
           "transfer": 0.0,
           "buy": 0.0,
           "missing": 0.0,
           "mode": "auto"
          },
          "remnant": false
         },
         {
          "product_id": 78063,
          "name": "Tornillo 4x30",
          "detail": "",
          "color": "#eceef1",
          "family": 3,
          "kind": "accessory",
          "decimals": 0,
          "qty": 8.0,
          "plan": 8.0,
          "diff": 0.0,
          "whole": false,
          "over": false,
          "out": false,
          "unit": "unid.",
          "cover": {
           "plant": 8.0,
           "transfer": 0.0,
           "buy": 0.0,
           "missing": 0.0,
           "mode": "auto"
          },
          "remnant": false
         }
        ]
       }
      ],
      "shares": {
       "171138": {
        "78063": [
         4.0,
         4.0
        ],
        "78064": [
         12.0,
         12.0
        ]
       },
       "171135": {
        "78064": [
         4.0,
         4.0
        ],
        "78063": [
         4.0,
         4.0
        ]
       }
      },
      "editable": false,
      "operates": false,
      "readonly_text": "Esta parte la trabaja el encargado de producción de Planta de armado. La ves sin poder cambiarla.",
      "warehouse": "Planta de armado",
      "other": "Planta de corte",
      "can_transfer": true,
      "can_buy": true,
      "split": {
       "78063": {
        "text": "Se reparte según la receta entre 2 muebles por armar: 4 en cada uno",
        "total": "8",
        "unit": "unid.",
        "rows": [
         {
          "key": 0,
          "order_id": 7598,
          "order": "TV1A/MO/00001",
          "space": "Cocina · Dpto 301 · COCINA 07",
          "qty": "4"
         },
         {
          "key": 1,
          "order_id": 7600,
          "order": "TV1A/MO/00002",
          "space": "Cocina · Dpto 302 · COCINA 08",
          "qty": "4"
         }
        ]
       },
       "78064": {
        "text": "Se reparte según la receta entre 2 muebles por armar: 12 en 1 y 4 en 1",
        "total": "16",
        "unit": "unid.",
        "rows": [
         {
          "key": 0,
          "order_id": 7598,
          "order": "TV1A/MO/00001",
          "space": "Cocina · Dpto 301 · COCINA 07",
          "qty": "4"
         },
         {
          "key": 1,
          "order_id": 7600,
          "order": "TV1A/MO/00002",
          "space": "Cocina · Dpto 302 · COCINA 08",
          "qty": "12"
         }
        ]
       }
      },
      "requested": false,
      "main": false
     }
    },
    "menu": {
     "breakdown": false,
     "attach": true,
     "withdraw": false,
     "withdraw_assembly": false,
     "reopen": false,
     "complement": false,
     "cancel": false,
     "split": true,
     "merge": true,
     "derive": false
    },
    "complements": []
   },
   "groups": {
    "apartment": [
     {
      "key": "g171134",
      "task_id": 171134,
      "name": "Dpto 301",
      "full": "Dpto 301",
      "spaces": [
       171136,
       171135
      ],
      "items": [
       {
        "key": "171136",
        "task_id": 171136,
        "spaces": [
         171136
        ],
        "name": "Closet",
        "full": "Closet · 301",
        "manual": false,
        "work": "solo corte"
       },
       {
        "key": "171135",
        "task_id": 171135,
        "spaces": [
         171135
        ],
        "name": "Cocina",
        "full": "Cocina · 301",
        "manual": false,
        "work": "corte y armado"
       }
      ]
     },
     {
      "key": "g171137",
      "task_id": 171137,
      "name": "Dpto 302",
      "full": "Dpto 302",
      "spaces": [
       171138
      ],
      "items": [
       {
        "key": "171138",
        "task_id": 171138,
        "spaces": [
         171138
        ],
        "name": "Cocina",
        "full": "Cocina · 302",
        "manual": false,
        "work": "corte y armado"
       }
      ]
     }
    ],
    "type": [
     {
      "key": "tcloset",
      "task_id": false,
      "name": "Closets",
      "spaces": [
       171136
      ],
      "items": [
       {
        "key": "171136",
        "task_id": 171136,
        "spaces": [
         171136
        ],
        "name": "Closet · 301",
        "full": "Closet · 301",
        "manual": false,
        "work": "solo corte"
       }
      ],
      "full": "Closets"
     },
     {
      "key": "tkitchen",
      "task_id": false,
      "name": "Cocinas",
      "spaces": [
       171135,
       171138
      ],
      "items": [
       {
        "key": "171135",
        "task_id": 171135,
        "spaces": [
         171135
        ],
        "name": "Cocina · 301",
        "full": "Cocina · 301",
        "manual": false,
        "work": "corte y armado"
       },
       {
        "key": "171138",
        "task_id": 171138,
        "spaces": [
         171138
        ],
        "name": "Cocina · 302",
        "full": "Cocina · 302",
        "manual": false,
        "work": "corte y armado"
       }
      ],
      "full": "Cocinas"
     }
    ]
   }
  },
  "pending": {
   "id": 1876,
   "header": {
    "context": "Requerimiento de fabricación RQF/2026/00001 · pedido por Jefatura de la obra el mar 29/12",
    "title": "Obra Montecarmelo · Piso 3",
    "meta": [
     [
      "3",
      "muebles en 2 departamentos"
     ],
     [
      "sáb 02/01",
      "Se necesita el",
      ""
     ],
     [
      "Planta de corte",
      "Corte en",
      "",
      "Encargado de corte"
     ],
     [
      "Planta de armado",
      "Armado en",
      "",
      "Encargado de armado"
     ]
    ]
   },
   "step": 0,
   "delivery_id": false,
   "tree": [
    {
     "key": "root",
     "task_id": false,
     "parent": false,
     "level": 1,
     "kind": "floor",
     "name": "Piso 3",
     "sub": "",
     "count": "3 muebles",
     "space": false,
     "spaces": [
      171135,
      171136,
      171138
     ]
    },
    {
     "key": "171134",
     "task_id": 171134,
     "parent": "root",
     "level": 2,
     "kind": "apartment",
     "name": "Dpto 301",
     "sub": "",
     "space": false,
     "spaces": [
      171136,
      171135
     ],
     "count": "2"
    },
    {
     "key": "171136",
     "task_id": 171136,
     "parent": "171134",
     "level": 3,
     "kind": "closet",
     "name": "Closet",
     "space": true,
     "spaces": [
      171136
     ],
     "count": "",
     "sub": "modelo CL01B · solo corte",
     "assembly": false,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "Dpto 301",
     "manual": false
    },
    {
     "key": "171135",
     "task_id": 171135,
     "parent": "171134",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina",
     "space": true,
     "spaces": [
      171135
     ],
     "count": "",
     "sub": "modelo C07 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "Dpto 301",
     "manual": false
    },
    {
     "key": "171137",
     "task_id": 171137,
     "parent": "root",
     "level": 2,
     "kind": "apartment",
     "name": "Dpto 302",
     "sub": "",
     "space": false,
     "spaces": [
      171138
     ],
     "count": "1"
    },
    {
     "key": "171138",
     "task_id": 171138,
     "parent": "171137",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina",
     "space": true,
     "spaces": [
      171138
     ],
     "count": "",
     "sub": "modelo C08 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "Dpto 302",
     "manual": false
    }
   ],
   "tree_type": [
    {
     "key": "root",
     "task_id": false,
     "parent": false,
     "level": 1,
     "kind": "floor",
     "name": "Piso 3",
     "sub": "",
     "count": "3 muebles",
     "space": false,
     "spaces": [
      171135,
      171136,
      171138
     ]
    },
    {
     "key": "type:closet",
     "task_id": false,
     "parent": "root",
     "level": 2,
     "kind": "closet",
     "name": "Closet",
     "space": false,
     "virtual": true,
     "spaces": [
      171136
     ],
     "count": "1",
     "sub": "",
     "title": "Closets de todo el Piso 3"
    },
    {
     "key": "171136",
     "task_id": 171136,
     "parent": "type:closet",
     "level": 3,
     "kind": "closet",
     "name": "Closet · Dpto 301",
     "space": true,
     "spaces": [
      171136
     ],
     "count": "",
     "sub": "modelo CL01B · solo corte",
     "assembly": false,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "",
     "manual": false
    },
    {
     "key": "type:kitchen",
     "task_id": false,
     "parent": "root",
     "level": 2,
     "kind": "kitchen",
     "name": "Cocinas",
     "space": false,
     "virtual": true,
     "spaces": [
      171135,
      171138
     ],
     "count": "2",
     "sub": "en 2 departamentos",
     "title": "Cocinas de todo el Piso 3"
    },
    {
     "key": "171135",
     "task_id": 171135,
     "parent": "type:kitchen",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina · Dpto 301",
     "space": true,
     "spaces": [
      171135
     ],
     "count": "",
     "sub": "modelo C07 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "",
     "manual": false
    },
    {
     "key": "171138",
     "task_id": 171138,
     "parent": "type:kitchen",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina · Dpto 302",
     "space": true,
     "spaces": [
      171138
     ],
     "count": "",
     "sub": "modelo C08 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": false,
     "group": "",
     "manual": false
    }
   ],
   "can_edit": true,
   "readonly_text": "",
   "can_cancel": false,
   "stages": {
    "cut": {
     "key": "cut",
     "state": "todo",
     "requested": false,
     "has_plan": true,
     "warehouse": "Planta de corte",
     "lines": [
      {
       "product_id": 78062,
       "name": "Melamina blanca",
       "detail": "",
       "color": "#eceef1",
       "family": 1,
       "kind": "board",
       "decimals": 2,
       "id": 4720,
       "qty": 9.0,
       "plan": 7.0,
       "plan_whole": false,
       "qty_whole": false,
       "task_key": "root",
       "over": true,
       "remnant": false,
       "unit": "planchas"
      }
     ],
     "plan": [
      {
       "space": 171138,
       "product_id": 78062,
       "qty": 3.0
      },
      {
       "space": 171136,
       "product_id": 78062,
       "qty": 1.0
      },
      {
       "space": 171135,
       "product_id": 78062,
       "qty": 3.0
      }
     ],
     "products": {
      "78062": {
       "product_id": 78062,
       "name": "Melamina blanca",
       "detail": "",
       "color": "#eceef1",
       "family": 1,
       "kind": "board",
       "decimals": 2,
       "unit": "planchas"
      }
     },
     "families": [
      {
       "id": 1,
       "name": "Tableros",
       "kind": "board"
      }
     ],
     "excess": 1,
     "tolerance": 5.0,
     "foreign": false,
     "foreign_text": "",
     "head": "A cargo de Encargado de corte"
    },
    "assembly": {
     "key": "assembly",
     "state": "todo",
     "requested": false,
     "has_plan": true,
     "warehouse": "Planta de armado",
     "lines": [
      {
       "product_id": 78063,
       "name": "Tornillo 4x30",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "id": 4721,
       "qty": 8.0,
       "plan": 8.0,
       "plan_whole": false,
       "qty_whole": false,
       "task_key": "root",
       "over": false,
       "remnant": false,
       "unit": "unid."
      },
      {
       "product_id": 78064,
       "name": "Bisagra",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "id": 4722,
       "qty": 16.0,
       "plan": 16.0,
       "plan_whole": false,
       "qty_whole": false,
       "task_key": "root",
       "over": false,
       "remnant": false,
       "unit": "unid."
      }
     ],
     "plan": [
      {
       "space": 171138,
       "product_id": 78063,
       "qty": 4.0
      },
      {
       "space": 171138,
       "product_id": 78064,
       "qty": 12.0
      },
      {
       "space": 171135,
       "product_id": 78064,
       "qty": 4.0
      },
      {
       "space": 171135,
       "product_id": 78063,
       "qty": 4.0
      }
     ],
     "products": {
      "78063": {
       "product_id": 78063,
       "name": "Tornillo 4x30",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "unit": "unid."
      },
      "78064": {
       "product_id": 78064,
       "name": "Bisagra",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "unit": "unid."
      }
     },
     "families": [
      {
       "id": 3,
       "name": "Accesorios y herrajes",
       "kind": "accessory"
      }
     ],
     "excess": 0,
     "tolerance": 5.0,
     "locked": true,
     "foreign": true,
     "foreign_text": "Esta parte la trabaja el encargado de producción de Planta de armado. La ves sin poder cambiarla.",
     "head": "A cargo de Encargado de armado"
    }
   },
   "breakdown": {
    "use": false,
    "required": false,
    "loaded": "",
    "pieces": 0,
    "manual": true,
    "origin": "registrado a mano"
   },
   "progress": false,
   "can_complement": false,
   "excess_approval": false,
   "manual_warning": false,
   "analysis": {
    "state": "pending",
    "active": true,
    "label": "Por aprobar desvío",
    "notice": "",
    "can_approve": false,
    "can_reopen": true,
    "can_approve_deviation": false,
    "pending_info": {
     "text": "En esta vista: lo aprueba Jefatura de la obra · enviado mar 29/12 15:38",
     "approval_id": false
    },
    "approved": "",
    "can_manual": false,
    "button": "Aprobar requerimiento",
    "rule": "Tolerancia de la obra 5 % · regla «Aprobación adicional»",
    "assembly_pending": false,
    "can_withdraw": false
   },
   "work": {
    "header": {
     "number": "RQF/2026/00001",
     "title": "Obra Montecarmelo · Piso 3",
     "priority": "0",
     "can_priority": true,
     "labels": [
      {
       "text": "Excede el plan",
       "tone": "red"
      },
      {
       "text": "Esperando a jefatura",
       "tone": "amber"
      }
     ],
     "data": [
      {
       "text": "3 muebles"
      },
      {
       "text": "Se necesita el sáb 02/01/2027",
       "late": false,
       "plan": "",
       "plan_late": false
      },
      {
       "text": "Corte: ",
       "strong": "Planta de corte",
       "title": "Encargado de corte"
      },
      {
       "text": "Armado: ",
       "strong": "Planta de armado",
       "title": "Encargado de armado"
      }
     ],
     "stages": [
      {
       "name": "Por aprobar",
       "kind": "control",
       "state": "current"
      },
      {
       "name": "Corte",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Packing Planta de corte",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Traslado a Planta de armado",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Armado",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Packing Planta de armado",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Despacho a obra",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Instalación",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Acabado",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Limpieza",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Trazo y replanteo",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Ejecución",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Acabados",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Pruebas y entrega",
       "kind": "control",
       "state": "todo"
      },
      {
       "name": "Drywall",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Eléctricas",
       "kind": "production",
       "state": "todo"
      }
     ],
     "stage_text": "Por aprobar: aprobar desvío · sigue Corte"
    },
    "see_amounts": false,
    "currency": "$",
    "stages": {
     "cut": {
      "families": [
       {
        "id": 1,
        "name": "Tableros",
        "kind": "board",
        "rows": [
         {
          "product_id": 78062,
          "name": "Melamina blanca",
          "detail": "",
          "color": "#eceef1",
          "family": 1,
          "kind": "board",
          "decimals": 2,
          "qty": 9.0,
          "plan": 7.0,
          "diff": 2.0,
          "whole": true,
          "over": true,
          "out": false,
          "unit": "planchas",
          "cover": {
           "plant": 9.0,
           "transfer": 0.0,
           "buy": 0.0,
           "missing": 0.0,
           "mode": "auto"
          },
          "remnant": false
         }
        ]
       }
      ],
      "shares": {
       "171138": {
        "78062": [
         3.0,
         3.857142857142857
        ]
       },
       "171136": {
        "78062": [
         1.0,
         1.2857142857142858
        ]
       },
       "171135": {
        "78062": [
         3.0,
         3.857142857142857
        ]
       }
      },
      "editable": false,
      "operates": true,
      "readonly_text": "",
      "warehouse": "Planta de corte",
      "other": "Planta de armado",
      "can_transfer": true,
      "can_buy": true,
      "split": {},
      "requested": false,
      "main": {
       "label": "Ver solicitud",
       "action": "approval",
       "disabled": false,
       "why": "En esta vista: lo aprueba Jefatura de la obra · enviado mar 29/12 15:38",
       "approval_id": false
      }
     },
     "assembly": {
      "families": [
       {
        "id": 3,
        "name": "Accesorios y herrajes",
        "kind": "accessory",
        "rows": [
         {
          "product_id": 78064,
          "name": "Bisagra",
          "detail": "",
          "color": "#eceef1",
          "family": 3,
          "kind": "accessory",
          "decimals": 0,
          "qty": 16.0,
          "plan": 16.0,
          "diff": 0.0,
          "whole": false,
          "over": false,
          "out": false,
          "unit": "unid.",
          "cover": {
           "plant": 16.0,
           "transfer": 0.0,
           "buy": 0.0,
           "missing": 0.0,
           "mode": "auto"
          },
          "remnant": false
         },
         {
          "product_id": 78063,
          "name": "Tornillo 4x30",
          "detail": "",
          "color": "#eceef1",
          "family": 3,
          "kind": "accessory",
          "decimals": 0,
          "qty": 8.0,
          "plan": 8.0,
          "diff": 0.0,
          "whole": false,
          "over": false,
          "out": false,
          "unit": "unid.",
          "cover": {
           "plant": 8.0,
           "transfer": 0.0,
           "buy": 0.0,
           "missing": 0.0,
           "mode": "auto"
          },
          "remnant": false
         }
        ]
       }
      ],
      "shares": {
       "171138": {
        "78063": [
         4.0,
         4.0
        ],
        "78064": [
         12.0,
         12.0
        ]
       },
       "171135": {
        "78064": [
         4.0,
         4.0
        ],
        "78063": [
         4.0,
         4.0
        ]
       }
      },
      "editable": false,
      "operates": false,
      "readonly_text": "Esta parte la trabaja el encargado de producción de Planta de armado. La ves sin poder cambiarla.",
      "warehouse": "Planta de armado",
      "other": "Planta de corte",
      "can_transfer": true,
      "can_buy": true,
      "split": {
       "78063": {
        "text": "Se reparte según la receta entre 2 muebles por armar: 4 en cada uno",
        "total": "8",
        "unit": "unid.",
        "rows": [
         {
          "key": 0,
          "order_id": 7598,
          "order": "TV1A/MO/00001",
          "space": "Cocina · Dpto 301 · COCINA 07",
          "qty": "4"
         },
         {
          "key": 1,
          "order_id": 7600,
          "order": "TV1A/MO/00002",
          "space": "Cocina · Dpto 302 · COCINA 08",
          "qty": "4"
         }
        ]
       },
       "78064": {
        "text": "Se reparte según la receta entre 2 muebles por armar: 12 en 1 y 4 en 1",
        "total": "16",
        "unit": "unid.",
        "rows": [
         {
          "key": 0,
          "order_id": 7598,
          "order": "TV1A/MO/00001",
          "space": "Cocina · Dpto 301 · COCINA 07",
          "qty": "4"
         },
         {
          "key": 1,
          "order_id": 7600,
          "order": "TV1A/MO/00002",
          "space": "Cocina · Dpto 302 · COCINA 08",
          "qty": "12"
         }
        ]
       }
      },
      "requested": false,
      "main": false
     }
    },
    "menu": {
     "breakdown": false,
     "attach": true,
     "withdraw": true,
     "withdraw_assembly": false,
     "reopen": false,
     "complement": false,
     "cancel": false,
     "split": true,
     "merge": true,
     "derive": false
    },
    "complements": []
   },
   "groups": {
    "apartment": [
     {
      "key": "g171134",
      "task_id": 171134,
      "name": "Dpto 301",
      "full": "Dpto 301",
      "spaces": [
       171136,
       171135
      ],
      "items": [
       {
        "key": "171136",
        "task_id": 171136,
        "spaces": [
         171136
        ],
        "name": "Closet",
        "full": "Closet · 301",
        "manual": false,
        "work": "solo corte"
       },
       {
        "key": "171135",
        "task_id": 171135,
        "spaces": [
         171135
        ],
        "name": "Cocina",
        "full": "Cocina · 301",
        "manual": false,
        "work": "corte y armado"
       }
      ]
     },
     {
      "key": "g171137",
      "task_id": 171137,
      "name": "Dpto 302",
      "full": "Dpto 302",
      "spaces": [
       171138
      ],
      "items": [
       {
        "key": "171138",
        "task_id": 171138,
        "spaces": [
         171138
        ],
        "name": "Cocina",
        "full": "Cocina · 302",
        "manual": false,
        "work": "corte y armado"
       }
      ]
     }
    ],
    "type": [
     {
      "key": "tcloset",
      "task_id": false,
      "name": "Closets",
      "spaces": [
       171136
      ],
      "items": [
       {
        "key": "171136",
        "task_id": 171136,
        "spaces": [
         171136
        ],
        "name": "Closet · 301",
        "full": "Closet · 301",
        "manual": false,
        "work": "solo corte"
       }
      ],
      "full": "Closets"
     },
     {
      "key": "tkitchen",
      "task_id": false,
      "name": "Cocinas",
      "spaces": [
       171135,
       171138
      ],
      "items": [
       {
        "key": "171135",
        "task_id": 171135,
        "spaces": [
         171135
        ],
        "name": "Cocina · 301",
        "full": "Cocina · 301",
        "manual": false,
        "work": "corte y armado"
       },
       {
        "key": "171138",
        "task_id": 171138,
        "spaces": [
         171138
        ],
        "name": "Cocina · 302",
        "full": "Cocina · 302",
        "manual": false,
        "work": "corte y armado"
       }
      ],
      "full": "Cocinas"
     }
    ]
   }
  },
  "requested": {
   "id": 1876,
   "header": {
    "context": "Requerimiento de fabricación RQF/2026/00001 · pedido por Jefatura de la obra el mar 29/12",
    "title": "Obra Montecarmelo · Piso 3",
    "meta": [
     [
      "3",
      "muebles en 2 departamentos"
     ],
     [
      "dom 08/01",
      "Se necesita el",
      ""
     ],
     [
      "Planta de corte",
      "Corte en",
      "",
      "Encargado de corte"
     ],
     [
      "Planta de armado",
      "Armado en",
      "",
      "Encargado de armado"
     ]
    ]
   },
   "step": 1,
   "delivery_id": 6322,
   "tree": [
    {
     "key": "root",
     "task_id": false,
     "parent": false,
     "level": 1,
     "kind": "floor",
     "name": "Piso 3",
     "sub": "",
     "count": "3 muebles",
     "space": false,
     "spaces": [
      171138,
      171136,
      171135
     ]
    },
    {
     "key": "171134",
     "task_id": 171134,
     "parent": "root",
     "level": 2,
     "kind": "apartment",
     "name": "Dpto 301",
     "sub": "",
     "space": false,
     "spaces": [
      171136,
      171135
     ],
     "count": "2"
    },
    {
     "key": "171136",
     "task_id": 171136,
     "parent": "171134",
     "level": 3,
     "kind": "closet",
     "name": "Closet",
     "space": true,
     "spaces": [
      171136
     ],
     "count": "",
     "sub": "modelo CL01B · solo corte",
     "assembly": false,
     "measured": "sin medir",
     "pieces": 0,
     "state": "waiting",
     "group": "Dpto 301",
     "manual": false
    },
    {
     "key": "171135",
     "task_id": 171135,
     "parent": "171134",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina",
     "space": true,
     "spaces": [
      171135
     ],
     "count": "",
     "sub": "modelo C07 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": "waiting",
     "group": "Dpto 301",
     "manual": false
    },
    {
     "key": "171137",
     "task_id": 171137,
     "parent": "root",
     "level": 2,
     "kind": "apartment",
     "name": "Dpto 302",
     "sub": "",
     "space": false,
     "spaces": [
      171138
     ],
     "count": "1"
    },
    {
     "key": "171138",
     "task_id": 171138,
     "parent": "171137",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina",
     "space": true,
     "spaces": [
      171138
     ],
     "count": "",
     "sub": "modelo C08 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": "waiting",
     "group": "Dpto 302",
     "manual": false
    }
   ],
   "tree_type": [
    {
     "key": "root",
     "task_id": false,
     "parent": false,
     "level": 1,
     "kind": "floor",
     "name": "Piso 3",
     "sub": "",
     "count": "3 muebles",
     "space": false,
     "spaces": [
      171138,
      171136,
      171135
     ]
    },
    {
     "key": "type:closet",
     "task_id": false,
     "parent": "root",
     "level": 2,
     "kind": "closet",
     "name": "Closet",
     "space": false,
     "virtual": true,
     "spaces": [
      171136
     ],
     "count": "1",
     "sub": "",
     "title": "Closets de todo el Piso 3"
    },
    {
     "key": "171136",
     "task_id": 171136,
     "parent": "type:closet",
     "level": 3,
     "kind": "closet",
     "name": "Closet · Dpto 301",
     "space": true,
     "spaces": [
      171136
     ],
     "count": "",
     "sub": "modelo CL01B · solo corte",
     "assembly": false,
     "measured": "sin medir",
     "pieces": 0,
     "state": "waiting",
     "group": "",
     "manual": false
    },
    {
     "key": "type:kitchen",
     "task_id": false,
     "parent": "root",
     "level": 2,
     "kind": "kitchen",
     "name": "Cocinas",
     "space": false,
     "virtual": true,
     "spaces": [
      171135,
      171138
     ],
     "count": "2",
     "sub": "en 2 departamentos",
     "title": "Cocinas de todo el Piso 3"
    },
    {
     "key": "171135",
     "task_id": 171135,
     "parent": "type:kitchen",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina · Dpto 301",
     "space": true,
     "spaces": [
      171135
     ],
     "count": "",
     "sub": "modelo C07 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": "waiting",
     "group": "",
     "manual": false
    },
    {
     "key": "171138",
     "task_id": 171138,
     "parent": "type:kitchen",
     "level": 3,
     "kind": "kitchen",
     "name": "Cocina · Dpto 302",
     "space": true,
     "spaces": [
      171138
     ],
     "count": "",
     "sub": "modelo C08 · corte y armado",
     "assembly": true,
     "measured": "sin medir",
     "pieces": 0,
     "state": "waiting",
     "group": "",
     "manual": false
    }
   ],
   "can_edit": true,
   "readonly_text": "",
   "can_cancel": true,
   "stages": {
    "cut": {
     "key": "cut",
     "state": "ordered",
     "requested": true,
     "has_plan": true,
     "warehouse": "Planta de corte",
     "lines": [
      {
       "product_id": 78062,
       "name": "Melamina blanca",
       "detail": "",
       "color": "#eceef1",
       "family": 1,
       "kind": "board",
       "decimals": 2,
       "id": 4720,
       "qty": 7.0,
       "plan": 7.0,
       "plan_whole": false,
       "qty_whole": false,
       "task_key": "root",
       "over": false,
       "remnant": false,
       "unit": "planchas"
      }
     ],
     "plan": [
      {
       "space": 171138,
       "product_id": 78062,
       "qty": 3.0
      },
      {
       "space": 171136,
       "product_id": 78062,
       "qty": 1.0
      },
      {
       "space": 171135,
       "product_id": 78062,
       "qty": 3.0
      }
     ],
     "products": {
      "78062": {
       "product_id": 78062,
       "name": "Melamina blanca",
       "detail": "",
       "color": "#eceef1",
       "family": 1,
       "kind": "board",
       "decimals": 2,
       "unit": "planchas"
      }
     },
     "families": [
      {
       "id": 1,
       "name": "Tableros",
       "kind": "board"
      }
     ],
     "excess": 0,
     "tolerance": 5.0,
     "foreign": false,
     "foreign_text": "",
     "head": "A cargo de Encargado de corte"
    },
    "assembly": {
     "key": "assembly",
     "state": "todo",
     "requested": false,
     "has_plan": true,
     "warehouse": "Planta de armado",
     "lines": [
      {
       "product_id": 78063,
       "name": "Tornillo 4x30",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "id": 4721,
       "qty": 8.0,
       "plan": 8.0,
       "plan_whole": false,
       "qty_whole": false,
       "task_key": "root",
       "over": false,
       "remnant": false,
       "unit": "unid."
      },
      {
       "product_id": 78064,
       "name": "Bisagra",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "id": 4722,
       "qty": 16.0,
       "plan": 16.0,
       "plan_whole": false,
       "qty_whole": false,
       "task_key": "root",
       "over": false,
       "remnant": false,
       "unit": "unid."
      }
     ],
     "plan": [
      {
       "space": 171138,
       "product_id": 78063,
       "qty": 4.0
      },
      {
       "space": 171138,
       "product_id": 78064,
       "qty": 12.0
      },
      {
       "space": 171135,
       "product_id": 78064,
       "qty": 4.0
      },
      {
       "space": 171135,
       "product_id": 78063,
       "qty": 4.0
      }
     ],
     "products": {
      "78063": {
       "product_id": 78063,
       "name": "Tornillo 4x30",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "unit": "unid."
      },
      "78064": {
       "product_id": 78064,
       "name": "Bisagra",
       "detail": "",
       "color": "#eceef1",
       "family": 3,
       "kind": "accessory",
       "decimals": 0,
       "unit": "unid."
      }
     },
     "families": [
      {
       "id": 3,
       "name": "Accesorios y herrajes",
       "kind": "accessory"
      }
     ],
     "excess": 0,
     "tolerance": 5.0,
     "locked": false,
     "foreign": true,
     "foreign_text": "Esta parte la trabaja el encargado de producción de Planta de armado. La ves sin poder cambiarla.",
     "head": "A cargo de Encargado de armado"
    }
   },
   "breakdown": {
    "use": false,
    "required": false,
    "loaded": "",
    "pieces": 0,
    "manual": true,
    "origin": "registrado a mano"
   },
   "progress": {
    "figures": [
     [
      "Material para corte",
      "Pedido"
     ],
     [
      "Material para armado",
      "Por pedir"
     ],
     [
      "Armado",
      "0 / 2"
     ],
     [
      "En almacén u obra",
      "0 / 3"
     ]
    ],
    "summary": "3 por cortar",
    "states": {
     "171138": {
      "tone": "passive",
      "label": "Por cortar"
     },
     "171136": {
      "tone": "passive",
      "label": "Por cortar"
     },
     "171135": {
      "tone": "passive",
      "label": "Por cortar"
     }
    },
    "events": [
     {
      "id": 2779,
      "name": "Aprobó el requerimiento",
      "rows": [],
      "detail": "mar 29/12 15:38 · Jefe de planta de producción"
     },
     {
      "id": 2780,
      "name": "Pidió el material para corte, para el dom 08/01.",
      "rows": [],
      "detail": "mar 29/12 15:38 · Jefe de planta de producción"
     }
    ]
   },
   "can_complement": true,
   "excess_approval": false,
   "manual_warning": false,
   "analysis": {
    "state": "approved",
    "active": false,
    "label": "Aprobado",
    "notice": "",
    "can_approve": false,
    "can_reopen": false,
    "can_approve_deviation": false,
    "pending_info": false,
    "approved": "Aprobado por Encargado de corte hoy 15:38",
    "can_manual": false,
    "button": "Aprobar requerimiento",
    "rule": "Tolerancia de la obra 5 % · regla «Aprobación adicional»",
    "assembly_pending": false,
    "can_withdraw": false
   },
   "work": {
    "header": {
     "number": "RQF/2026/00001",
     "title": "Obra Montecarmelo · Piso 3",
     "priority": "0",
     "can_priority": true,
     "labels": [
      {
       "text": "En plan",
       "tone": "teal"
      },
      {
       "text": "Aprobado",
       "tone": "green"
      }
     ],
     "data": [
      {
       "text": "3 muebles"
      },
      {
       "text": "Se necesita el dom 08/01/2090",
       "late": false,
       "plan": "",
       "plan_late": false
      },
      {
       "text": "Corte: ",
       "strong": "Planta de corte",
       "title": "Encargado de corte"
      },
      {
       "text": "Armado: ",
       "strong": "Planta de armado",
       "title": "Encargado de armado"
      }
     ],
     "stages": [
      {
       "name": "Por aprobar",
       "kind": "control",
       "state": "done"
      },
      {
       "name": "Corte",
       "kind": "production",
       "state": "current"
      },
      {
       "name": "Packing Planta de corte",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Traslado a Planta de armado",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Armado",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Packing Planta de armado",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Despacho a obra",
       "kind": "logistics",
       "state": "todo"
      },
      {
       "name": "Instalación",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Acabado",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Limpieza",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Trazo y replanteo",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Ejecución",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Acabados",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Pruebas y entrega",
       "kind": "control",
       "state": "todo"
      },
      {
       "name": "Drywall",
       "kind": "production",
       "state": "todo"
      },
      {
       "name": "Eléctricas",
       "kind": "production",
       "state": "todo"
      }
     ],
     "stage_text": "Corte: entregar material · sigue Packing Planta de corte"
    },
    "see_amounts": false,
    "currency": "$",
    "stages": {
     "cut": {
      "families": [
       {
        "id": 1,
        "name": "Tableros",
        "kind": "board",
        "rows": [
         {
          "product_id": 78062,
          "name": "Melamina blanca",
          "detail": "",
          "color": "#eceef1",
          "family": 1,
          "kind": "board",
          "decimals": 2,
          "qty": 7.0,
          "plan": 7.0,
          "diff": 0.0,
          "whole": true,
          "over": false,
          "out": false,
          "unit": "planchas",
          "cover": {
           "plant": 7.0,
           "transfer": 0.0,
           "buy": 0.0,
           "missing": 0.0,
           "mode": "auto"
          },
          "remnant": false
         }
        ]
       }
      ],
      "shares": {
       "171138": {
        "78062": [
         3.0,
         3.0
        ]
       },
       "171136": {
        "78062": [
         1.0,
         1.0
        ]
       },
       "171135": {
        "78062": [
         3.0,
         3.0
        ]
       }
      },
      "editable": false,
      "operates": true,
      "readonly_text": "",
      "warehouse": "Planta de corte",
      "other": "Planta de armado",
      "can_transfer": true,
      "can_buy": true,
      "split": {},
      "requested": true,
      "main": {
       "label": "Ver entrega",
       "action": "delivery",
       "disabled": false,
       "why": "",
       "delivery_id": 6322
      }
     },
     "assembly": {
      "families": [
       {
        "id": 3,
        "name": "Accesorios y herrajes",
        "kind": "accessory",
        "rows": [
         {
          "product_id": 78064,
          "name": "Bisagra",
          "detail": "",
          "color": "#eceef1",
          "family": 3,
          "kind": "accessory",
          "decimals": 0,
          "qty": 16.0,
          "plan": 16.0,
          "diff": 0.0,
          "whole": false,
          "over": false,
          "out": false,
          "unit": "unid.",
          "cover": {
           "plant": 16.0,
           "transfer": 0.0,
           "buy": 0.0,
           "missing": 0.0,
           "mode": "auto"
          },
          "remnant": false
         },
         {
          "product_id": 78063,
          "name": "Tornillo 4x30",
          "detail": "",
          "color": "#eceef1",
          "family": 3,
          "kind": "accessory",
          "decimals": 0,
          "qty": 8.0,
          "plan": 8.0,
          "diff": 0.0,
          "whole": false,
          "over": false,
          "out": false,
          "unit": "unid.",
          "cover": {
           "plant": 8.0,
           "transfer": 0.0,
           "buy": 0.0,
           "missing": 0.0,
           "mode": "auto"
          },
          "remnant": false
         }
        ]
       }
      ],
      "shares": {
       "171138": {
        "78063": [
         4.0,
         4.0
        ],
        "78064": [
         12.0,
         12.0
        ]
       },
       "171135": {
        "78064": [
         4.0,
         4.0
        ],
        "78063": [
         4.0,
         4.0
        ]
       }
      },
      "editable": false,
      "operates": false,
      "readonly_text": "Esta parte la trabaja el encargado de producción de Planta de armado. La ves sin poder cambiarla.",
      "warehouse": "Planta de armado",
      "other": "Planta de corte",
      "can_transfer": true,
      "can_buy": true,
      "split": {
       "78063": {
        "text": "Se reparte según la receta entre 2 muebles por armar: 4 en cada uno",
        "total": "8",
        "unit": "unid.",
        "rows": [
         {
          "key": 0,
          "order_id": 7598,
          "order": "TV1A/MO/00001",
          "space": "Cocina · Dpto 301 · COCINA 07",
          "qty": "4"
         },
         {
          "key": 1,
          "order_id": 7600,
          "order": "TV1A/MO/00002",
          "space": "Cocina · Dpto 302 · COCINA 08",
          "qty": "4"
         }
        ]
       },
       "78064": {
        "text": "Se reparte según la receta entre 2 muebles por armar: 12 en 1 y 4 en 1",
        "total": "16",
        "unit": "unid.",
        "rows": [
         {
          "key": 0,
          "order_id": 7598,
          "order": "TV1A/MO/00001",
          "space": "Cocina · Dpto 301 · COCINA 07",
          "qty": "4"
         },
         {
          "key": 1,
          "order_id": 7600,
          "order": "TV1A/MO/00002",
          "space": "Cocina · Dpto 302 · COCINA 08",
          "qty": "12"
         }
        ]
       }
      },
      "requested": false,
      "main": false
     }
    },
    "menu": {
     "breakdown": false,
     "attach": false,
     "withdraw": false,
     "withdraw_assembly": false,
     "reopen": false,
     "complement": true,
     "cancel": true,
     "split": false,
     "merge": false,
     "derive": false
    },
    "complements": []
   },
   "groups": {
    "apartment": [
     {
      "key": "g171134",
      "task_id": 171134,
      "name": "Dpto 301",
      "full": "Dpto 301",
      "spaces": [
       171136,
       171135
      ],
      "items": [
       {
        "key": "171136",
        "task_id": 171136,
        "spaces": [
         171136
        ],
        "name": "Closet",
        "full": "Closet · 301",
        "manual": false,
        "work": "solo corte"
       },
       {
        "key": "171135",
        "task_id": 171135,
        "spaces": [
         171135
        ],
        "name": "Cocina",
        "full": "Cocina · 301",
        "manual": false,
        "work": "corte y armado"
       }
      ]
     },
     {
      "key": "g171137",
      "task_id": 171137,
      "name": "Dpto 302",
      "full": "Dpto 302",
      "spaces": [
       171138
      ],
      "items": [
       {
        "key": "171138",
        "task_id": 171138,
        "spaces": [
         171138
        ],
        "name": "Cocina",
        "full": "Cocina · 302",
        "manual": false,
        "work": "corte y armado"
       }
      ]
     }
    ],
    "type": [
     {
      "key": "tcloset",
      "task_id": false,
      "name": "Closets",
      "spaces": [
       171136
      ],
      "items": [
       {
        "key": "171136",
        "task_id": 171136,
        "spaces": [
         171136
        ],
        "name": "Closet · 301",
        "full": "Closet · 301",
        "manual": false,
        "work": "solo corte"
       }
      ],
      "full": "Closets"
     },
     {
      "key": "tkitchen",
      "task_id": false,
      "name": "Cocinas",
      "spaces": [
       171135,
       171138
      ],
      "items": [
       {
        "key": "171135",
        "task_id": 171135,
        "spaces": [
         171135
        ],
        "name": "Cocina · 301",
        "full": "Cocina · 301",
        "manual": false,
        "work": "corte y armado"
       },
       {
        "key": "171138",
        "task_id": 171138,
        "spaces": [
         171138
        ],
        "name": "Cocina · 302",
        "full": "Cocina · 302",
        "manual": false,
        "work": "corte y armado"
       }
      ],
      "full": "Cocinas"
     }
    ]
   }
  },
  "merge": {
   "number": "RQF/2026/00001",
   "options": [
    {
     "id": 1877,
     "number": "RQF/2026/00002",
     "detail": "Piso 3 · 1 mueble",
     "result": "3 muebles · fecha 02/01, la más próxima"
    }
   ],
   "notifies": true
  },
  "merged": {
   "cancelled": {
    "number": "RQF/2026/00002",
    "title": "Obra Montecarmelo · Piso 3",
    "label": "Cancelado",
    "data": [
     {
      "text": "1 mueble"
     },
     {
      "text": "Corte: ",
      "strong": "Planta de corte",
      "title": "Encargado de corte"
     },
     {
      "text": "Armado: ",
      "strong": "Planta de armado",
      "title": "Encargado de armado"
     }
    ],
    "target": {
     "id": 1876,
     "number": "RQF/2026/00001"
    },
    "groups_title": "Muebles que pasaron",
    "groups": [
     {
      "key": "g171137",
      "name": "Dpto 302",
      "items": [
       {
        "key": "171138",
        "name": "Cocina"
       }
      ]
     }
    ],
    "notice": "Se fusionó con RQF/2026/00001 el mar 29/12, 15:38.",
    "rest": "Su mueble y su material siguen allí.",
    "detail": "Motivo: Todo el piso se entrega junto",
    "events": [
     {
      "id": 2782,
      "name": "Se partió: 1 mueble del Dpto 302 pasa a RQF/2026/00002, para el dom 08/01/2090. Quedan 2 para el sáb 02/01/2027.",
      "rows": [],
      "detail": "mar 29/12 15:38 · Motivo: Se entrega después · Jefe de planta de producción"
     },
     {
      "id": 2783,
      "name": "Se fusionó RQF/2026/00002: Sus 1 mueble del Piso 3 pasan a RQF/2026/00001, para el sáb 02/01/2027. RQF/2026/00002 queda cancelado.",
      "rows": [],
      "detail": "mar 29/12 15:38 · Motivo: Todo el piso se entrega junto · Jefe de planta de producción"
     }
    ]
   }
  },
  "cancelled": {
   "cancelled": {
    "number": "RQF/2026/00001",
    "title": "Obra Montecarmelo · Piso 3",
    "label": "Cancelado",
    "data": [
     {
      "text": "3 muebles"
     },
     {
      "text": "Corte: ",
      "strong": "Planta de corte",
      "title": "Encargado de corte"
     },
     {
      "text": "Armado: ",
      "strong": "Planta de armado",
      "title": "Encargado de armado"
     }
    ],
    "target": false,
    "groups_title": "Muebles",
    "groups": [
     {
      "key": "g171134",
      "name": "Dpto 301",
      "items": [
       {
        "key": "171136",
        "name": "Closet"
       },
       {
        "key": "171135",
        "name": "Cocina"
       }
      ]
     },
     {
      "key": "g171137",
      "name": "Dpto 302",
      "items": [
       {
        "key": "171138",
        "name": "Cocina"
       }
      ]
     }
    ],
    "notice": "Se canceló el mar 29/12, 15:38.",
    "rest": "",
    "detail": "Lo canceló Jefatura de la obra.",
    "events": [
     {
      "id": 2781,
      "name": "Se partió: 1 mueble del Dpto 302 pasa a RQF/2026/00002, para el dom 08/01/2090. Quedan 2 para el sáb 02/01/2027.",
      "rows": [],
      "detail": "mar 29/12 15:38 · Motivo: Se entrega después · Jefe de planta de producción"
     },
     {
      "id": 2784,
      "name": "Se fusionó RQF/2026/00002: Sus 1 mueble del Piso 3 pasan a RQF/2026/00001, para el sáb 02/01/2027. RQF/2026/00002 queda cancelado.",
      "rows": [],
      "detail": "mar 29/12 15:38 · Motivo: Todo el piso se entrega junto · Jefe de planta de producción"
     },
     {
      "id": 2785,
      "name": "Canceló el requerimiento",
      "rows": [],
      "detail": "mar 29/12 15:38 · Jefatura de proyectos"
     }
    ]
   }
  }
 },
 "archs": {
  "kanban": "<kanban js_class=\"construction_request_board_kanban\" default_group_by=\"board_stage_id\" default_order=\"priority desc, date_needed, name\" create=\"0\" group_create=\"0\" group_delete=\"0\" group_edit=\"0\" records_draggable=\"0\" quick_create=\"0\" action=\"action_open_board_work\" type=\"object\" class=\"o_cr_board\" delete=\"False\" edit=\"False\">\n                <field name=\"board_late\"/>\n                <field name=\"board_date_text\"/>\n                <field name=\"board_plan_late\"/>\n                <field name=\"board_step\"/>\n                <field name=\"state\"/>\n                <field name=\"request_type\"/>\n                <templates>\n                    <t t-name=\"menu\">\n                        <a t-if=\"record.board_step.raw_value\" role=\"menuitem\" type=\"object\" name=\"action_board_step\" class=\"dropdown-item fw-bold o_cr_menu_step\"><field name=\"board_step\"/></a>\n                        <a role=\"menuitem\" type=\"object\" name=\"action_board_form\" class=\"dropdown-item o_cr_menu_form\">Ver en Odoo</a>\n                    </t>\n                    <t t-name=\"card\">\n                        <field name=\"name\" class=\"o_cr_number\"/>\n                        <span t-if=\"record.request_type.raw_value === 'replacement'\" class=\"d-inline-block align-self-start o_cr_status o_cr_status_replacement o_cr_type\">Reposición</span>\n                        <field name=\"board_site\" class=\"o_cr_site\"/>\n                        <div class=\"o_cr_line o_cr_content\"><i class=\"fa fa-th-large\" title=\"Contenido\"/><span><field name=\"board_content\"/><t t-if=\"record.board_date_text.raw_value\"> · <span t-att-class=\"record.board_late.raw_value ? 'o_cr_late' : ''\"><field name=\"board_date_text\"/></span><t t-if=\"record.board_plan_date_text.raw_value\"> · <span t-att-class=\"record.board_plan_late.raw_value ? 'o_cr_late' : ''\"><field name=\"board_plan_date_text\"/></span></t></t></span></div>\n                        <div class=\"o_cr_line o_cr_plant\" t-if=\"record.board_plant.raw_value\"><i class=\"fa fa-industry\" title=\"Planta\"/><field name=\"board_plant\"/></div>\n                        <field name=\"board_passed\" class=\"o_cr_passed\" invisible=\"not board_passed\"/>\n                        <div class=\"o_cr_tags\">\n                            <field name=\"board_plan_status\" widget=\"construction_board_status\" invisible=\"request_type == 'replacement'\"/>\n                            <field name=\"board_approval\" widget=\"construction_board_status\"/>\n                        </div>\n                        <div class=\"o_cr_merged\" t-if=\"record.board_target_id.raw_value\">Se fusionó con <a type=\"object\" name=\"action_open_target\" class=\"o_cr_target\"><field name=\"board_target_id\"/></a></div>\n                        <footer class=\"o_cr_foot\" t-if=\"record.state.raw_value !== 'cancel'\">\n                            <div class=\"d-flex align-items-center gap-2\">\n                                <field name=\"priority\" widget=\"construction_board_priority\"/>\n                                <field name=\"activity_ids\" widget=\"kanban_activity\"/>\n                            </div>\n                            <field name=\"board_head_id\" widget=\"many2one_avatar_user\" class=\"o_cr_head\"/>\n                        </footer>\n                    </t>\n                </templates>\n            </kanban>",
  "list": "<list js_class=\"construction_request_board_list\" string=\"Requerimientos de fabricación\" default_order=\"priority desc, date_needed, name\" create=\"0\" action=\"action_open_board_work\" type=\"object\" class=\"o_cr_board_list\" delete=\"False\" edit=\"False\">\n                <field name=\"name\" string=\"Número\" class=\"fw-bold text-nowrap\" width=\"110px\"/>\n                <field name=\"priority\" widget=\"construction_board_priority\" width=\"72px\"/>\n                <field name=\"board_title\" string=\"Obra · piso\" widget=\"construction_board_text\" options=\"{'lines': 3}\"/>\n                <field name=\"board_stage_id\" width=\"78px\"/>\n                <field name=\"board_furniture\" width=\"52px\"/>\n                <field name=\"board_late\" column_invisible=\"1\"/>\n                <field name=\"board_date\" options=\"{'numeric': true}\" class=\"o_cr_list_date\" width=\"82px\" decoration-danger=\"board_late\" decoration-bf=\"board_late\"/>\n                <field name=\"board_plan\" string=\"Plan\" widget=\"construction_board_figures\" options=\"{'part': 'plan'}\" width=\"68px\"/>\n                <field name=\"board_real\" string=\"Real\" widget=\"construction_board_figures\" options=\"{'part': 'real'}\" width=\"68px\"/>\n                <field name=\"board_pct\" string=\"Desvío\" widget=\"construction_board_figures\" options=\"{'part': 'diff'}\" width=\"50px\"/>\n                <field name=\"board_plan_status\" widget=\"construction_board_status\" width=\"96px\"/>\n                <field name=\"request_type\" optional=\"hide\"/>\n                <field name=\"board_approval\" widget=\"construction_board_status\" width=\"84px\"/>\n                <field name=\"board_progress_text\" string=\"Avance\" optional=\"hide\"/>\n                <field name=\"board_next\" string=\"Siguiente paso\" widget=\"construction_board_text\" options=\"{'lines': 2}\" width=\"132px\"/>\n                <field name=\"board_pieces\" string=\"Piezas\" optional=\"hide\"/>\n                <field name=\"board_can_priority\" column_invisible=\"1\"/>\n                <field name=\"board_see_amounts\" column_invisible=\"1\"/>\n                <field name=\"board_plan_qty\" column_invisible=\"1\"/>\n                <field name=\"board_real_qty\" column_invisible=\"1\"/>\n                <field name=\"board_over_names\" column_invisible=\"1\"/>\n                <field name=\"currency_id\" column_invisible=\"1\"/>\n            </list>",
  "search": "<search create=\"False\" delete=\"False\" edit=\"False\">\n                <field name=\"name\" string=\"Obra, piso o requerimiento\" filter_domain=\"['|', '|', ('name', 'ilike', self), ('project_id', 'ilike', self), ('space_task_ids.construction_floor_task_id.name', 'ilike', self)]\"/>\n                <field name=\"project_id\"/>\n                <!-- Filtros rápidos que se suman (y), no alternativas (o). -->\n                <filter string=\"Abiertos\" name=\"open\" domain=\"[('board_stage', '!=', 'closed')]\"/>\n                <separator/>\n                <filter string=\"Excede el plan\" name=\"over\" domain=\"[('board_over', '=', True)]\"/>\n                <separator/>\n                <filter string=\"Por aprobar desvío\" name=\"pending\" domain=\"[('analysis_state', '=', 'pending')]\"/>\n                <separator/>\n                <filter string=\"Mis obras\" name=\"mine\" domain=\"[('board_mine', '=', True)]\"/>\n                <separator/>\n                <filter string=\"Tipo: Fabricación\" name=\"type_production\" domain=\"[('request_type', '=', 'production')]\"/>\n                <filter string=\"Tipo: Reposición\" name=\"type_replacement\" domain=\"[('request_type', '=', 'replacement')]\"/>\n                <group>\n                    <filter string=\"Etapa\" name=\"group_stage\" context=\"{'group_by': 'board_stage_id'}\"/>\n                    <filter string=\"Obra\" name=\"group_project\" context=\"{'group_by': 'project_id'}\"/>\n                    <filter string=\"Tipo\" name=\"group_type\" context=\"{'group_by': 'request_type'}\"/>\n                </group>\n            </search>"
 },
 "fields": {
  "activity_ids": {
   "type": "one2many",
   "string": "Actividades",
   "relation": "mail.activity"
  },
  "board_approval": {
   "type": "selection",
   "string": "Aprobación",
   "selection": [
    [
     "pending",
     "Por aprobar"
    ],
    [
     "approved",
     "Aprobado"
    ],
    [
     "cancel",
     "Cancelado"
    ]
   ]
  },
  "board_can_priority": {
   "type": "boolean",
   "string": "Board Can Priority"
  },
  "board_content": {
   "type": "char",
   "string": "Contenido"
  },
  "board_date": {
   "type": "date",
   "string": "Para el"
  },
  "board_date_text": {
   "type": "char",
   "string": "Fecha de necesidad"
  },
  "board_furniture": {
   "type": "integer",
   "string": "Muebles"
  },
  "board_head_id": {
   "type": "many2one",
   "string": "Encargado",
   "relation": "res.users"
  },
  "board_late": {
   "type": "boolean",
   "string": "Vencido"
  },
  "board_next": {
   "type": "char",
   "string": "Siguiente paso"
  },
  "board_over_names": {
   "type": "char",
   "string": "Materiales que exceden"
  },
  "board_passed": {
   "type": "char",
   "string": "Muebles que ya pasaron"
  },
  "board_pct": {
   "type": "float",
   "string": "Desvío"
  },
  "board_pieces": {
   "type": "integer",
   "string": "N.º de piezas"
  },
  "board_plan": {
   "type": "monetary",
   "string": "Plan"
  },
  "board_plan_date_text": {
   "type": "char",
   "string": "Fecha del plan"
  },
  "board_plan_late": {
   "type": "boolean",
   "string": "Vencida en el plan"
  },
  "board_plan_qty": {
   "type": "float",
   "string": "Plan (planchas)"
  },
  "board_plan_status": {
   "type": "selection",
   "string": "Plan de material",
   "selection": [
    [
     "in",
     "En plan"
    ],
    [
     "over",
     "Excede el plan"
    ],
    [
     "none",
     "Sin plan"
    ]
   ]
  },
  "board_plant": {
   "type": "char",
   "string": "Planta"
  },
  "board_progress_text": {
   "type": "char",
   "string": "Avance de la etapa"
  },
  "board_real": {
   "type": "monetary",
   "string": "Real"
  },
  "board_real_qty": {
   "type": "float",
   "string": "Real (planchas)"
  },
  "board_see_amounts": {
   "type": "boolean",
   "string": "Board See Amounts"
  },
  "board_site": {
   "type": "char",
   "string": "Obra"
  },
  "board_stage_id": {
   "type": "many2one",
   "string": "Etapa",
   "relation": "construction.request.stage"
  },
  "board_step": {
   "type": "char",
   "string": "Paso"
  },
  "board_target_id": {
   "type": "many2one",
   "string": "Se fusionó con",
   "relation": "construction.manufacturing.request"
  },
  "board_title": {
   "type": "char",
   "string": "Obra · piso"
  },
  "currency_id": {
   "type": "many2one",
   "string": "Moneda",
   "relation": "res.currency"
  },
  "name": {
   "type": "char",
   "string": "Número"
  },
  "priority": {
   "type": "selection",
   "string": "Prioridad",
   "selection": [
    [
     "0",
     "Prioridad baja"
    ],
    [
     "1",
     "Prioridad media"
    ],
    [
     "2",
     "Prioridad alta"
    ],
    [
     "3",
     "Urgente"
    ]
   ]
  },
  "project_id": {
   "type": "many2one",
   "string": "Obra",
   "relation": "project.project"
  },
  "state": {
   "type": "selection",
   "string": "Estado",
   "selection": [
    [
     "draft",
     "Borrador"
    ],
    [
     "partial",
     "Confirmado parcial"
    ],
    [
     "confirmed",
     "Confirmado"
    ],
    [
     "done",
     "Producido"
    ],
    [
     "cancel",
     "Cancelado"
    ]
   ]
  },
  "request_type": {
   "type": "selection",
   "string": "Tipo",
   "selection": [
    [
     "production",
     "Fabricación"
    ],
    [
     "replacement",
     "Reposición"
    ]
   ]
  }
 }
};
