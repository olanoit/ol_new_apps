# Paquete 24 de CREVAL: hojas, tarjetas y carga de Excel

Requerimiento: «Planificación paquete 24» (22-dic-2026), CR-184 a CR-190. La rama
`19.0-paquete-24` nace de la del paquete 23, versión 2.

## Entregas

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-184 | Cinco tarjetas con lo que falta en cada parte, la lista de la elegida, filtro por especialidad, «Ir a la celda» y «Confirmar las fechas». La matriz anterior queda en «Ver por especialidad» | `al_construction_planner/static/src/planning_parts` |
| CR-185 | Una regla de «completo» (`_construction_content_evaluate`) para tarjetas, «Validar», envío y solicitud de aprobación. Ajuste «Partes que detienen el envío del plan». Ventanas del envío. El plan muestra lo de fuera de la venta y los tramos | `models/construction_planning_content.py`; `al_construction_planner_sale/wizards/budget_book_content.py`; `al_construction_planner_spreadsheet/models/content_sheet.py` y `static/src/plan_send.js` |

## Decisiones de diseño

- La regla recibe filas ya leídas y no consulta la base. Hay dos lectores: el plan
  (`_construction_content_rows`) y el libro de la hoja (`_content_rows`). Así las dos
  cuentas no pueden separarse.
- Rige donde la plantilla de niveles tiene «Mide la planificación por su contenido»
  (`planning_by_content`), no por vertical. La migración la enciende en las plantillas
  que no reparten la obra en unidades: hay bases con plantillas creadas a mano, sin
  identificador.
- La unidad de cuenta es la partida. Con subpartidas, vale lo que la peor de ellas.
- `construction_date_source` y `construction_dates_confirmed` van en la tarea. Las
  etapas del cronograma los escriben: al generar el plan, «puestas por el sistema»; al
  escribir o mover una fecha, «de quien planifica». La hoja escribe los suyos con el
  contexto `construction_keep_date_source`.
- «Completo» no cambia lo que decide si la obra opera (`construction_planning_parts`).
- Un plan aprobado o por aprobar no se vuelve a medir para detenerlo: la regla se aplica
  al enviar.
