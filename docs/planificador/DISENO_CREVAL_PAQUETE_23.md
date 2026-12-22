# Paquete 23 de CREVAL: responsables, Aprobaciones, Obras y Cronograma

Requerimiento: «Planificación paquete 23», versión 2 (22-dic-2026), CR-175 a CR-183. La
versión 2 cambia CR-182 y CR-183. La rama
`19.0-paquete-23` nace de la del paquete 21, que contiene el 20.

## Entregas

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-182 | La obra tiene residente (`construction_resident_id`), coordinador (`user_id`) y gerente de operaciones (`construction_operations_manager_id`). Los documentos los guardan en solo lectura, la venta no los pide y la obra nace con el gerente por defecto. Cambiar un responsable traslada lo pendiente | `al_construction_planner/models/construction_responsibles.py`; `construction.responsibles.mixin` en los documentos |
| CR-183 | La ruta admite «Responsable del documento», «Aplica a» y respaldo. Todos los documentos de la obra tienen ruta. Asistente «Pasar a Aprobaciones», con regreso | `al_approval_route`; `al_construction_planner_approvals` y sus puentes |
| CR-182, versión 2 | Forma de trabajo de la obra (`construction_work_form`). De ella salen `construction_executor_id` (quien ejecuta) y `construction_coordination_id` (quien coordina), que usan documentos, avisos y aprobaciones. Función en obra y «A cargo de» en el usuario; las listas y el servidor las respetan | `models/construction_site_function.py` y `construction_responsibles.py`; `al_construction_planner_hr` propone desde el puesto |
| CR-183, versión 2 | El tramo del coordinador no corre en la obra sin coordinador y se cumple con el envío si él ejecuta. «Si cumple, los demás no corren» para un equipo con ruta propia | `al_approval_route`; `al_construction_planner_approvals/models/construction_approval_roles.py` |
| CR-175 | Cartera en una tabla: «Total cartera» fija, una fila por obra, periodo por bloque y menú «⋯» | `al_construction_planner/static/src/home` |
| CR-176 | Pendientes en una franja, con los tipos sin casos agrupados | `home/pending_strip.js` |
| CR-177 | Señales y colores calculados en el servidor, iguales en la cartera y en la ficha | `al_construction_planner_sale/models/construction_portfolio.py` |
| CR-178 | Dos líneas de herramientas con menús, acciones solo con filas marcadas, paneles debajo y «Plan a hoy» en días hábiles. Los menús son un punto de extensión del Gantt de la suite | `al_project_gantt_backend/static/src/gantt_menus.xml`; `al_construction_planner/static/src/schedule` y `models/gantt_data.py` |
| CR-179 | Días, inicio, fin y predecesoras se editan en la celda, con la notación de Project. El servidor calcula y «Deshacer» devuelve también las dependencias | `al_project_gantt_base/models/gantt_cells.py` y `tools/pred_notation.py`; `schedule/schedule_cells.js` |
| CR-180 | Línea base automática al aprobar el plan y al cargar de Project, una referencia por cronograma, desvío en días hábiles y documento «Cambio de línea base» con dos tramos | `al_construction_planner/models/construction_baseline.py`, `construction_baseline_data.py` y `construction_baseline_change.py` |
| CR-181 | Aviso al coordinador y al gerente cuando el fin programado pasa el de la referencia | `al_construction_planner/models/construction_deviation.py` |

## Módulos nuevos

Se instalan de forma explícita: `auto_install` no actúa si las dependencias ya estaban
instaladas.

| Módulo | Documentos |
|---|---|
| `al_approval_route_purchase` (ya existía, sin instalar) | Orden de compra |
| `al_construction_planner_approvals_purchase` | Orden de contrata, requerimiento de compra masiva |
| `al_construction_planner_approvals_cash_fund` | Caja chica y entrega a rendir de una obra |
| `al_construction_planner_approvals_expense` | Gasto de una obra |
| `al_construction_planner_hr` | Función en obra según el puesto (versión 2) |
| `al_approval_route_stock` | Baja o merma y ajuste de inventario (versión 2) |
| `al_l10n_pe_treasury_approval_route` | Programación de pagos de Tesorería (versión 2) |
| `al_construction_planner_approvals_account_hr` | Tareo |
| `al_construction_planner_approvals_account_stock` | Reporte de consumo |

## Decisiones de diseño

- `project_manager_id` y `user_id` conservan su nombre técnico: las reglas y los filtros
  guardados siguen funcionando. Solo cambia la etiqueta.
- El aprobador se resuelve al enviar y se guarda por tramo en la solicitud. Quien
  aprueba ve todos los tramos (`rule_approval_approver_same_request`); Odoo muestra a
  cada uno solo el suyo.
- El monto de la solicitud es el exceso sobre el plan y, sin exceso, el valor estimado.
  Los tramos se eligen con el exceso, como antes.
- «Aplica a» se prueba en memoria, así que admite campos calculados sin guardar. Desde la
  pantalla, un campo sin búsqueda sale como «Dominio no válido»; el asistente no los
  escribe.
- El asistente quita de «Aplica a» lo que la ruta ya resuelve: la compañía, «sin otra
  regla» y que exista el responsable. Si falta el responsable, el envío se detiene y lo
  nombra.
- Una regla «sin otra regla» no necesita ruta si las demás cubren todos los casos, por
  ejemplo repartidas por solicitante. Si cubren una parte, su ruta excluye esos casos.
- La ficha de la obra se lee con permisos del sistema y oculta los montos aparte: la
  gerencia no necesita permiso sobre las valorizaciones para abrirla.
- La edición de la grilla usa el mismo cálculo del arrastre (`_reschedule`). El editor es
  una capa sobre la celda, porque la grilla se redibuja con cada cambio.
- El desvío se anota al escribir la fecha de la tarea o de la etapa y se compara una sola
  vez, al terminar la operación. Así vale para todos los caminos de cambio.
- La captura automática guarda todas las filas con permisos del sistema; la lectura cruza
  la línea base solo con las filas que ve cada usuario.
- Entre dos cargas de Project, las tareas se emparejan por nombre y títulos y, si hay
  repetidas, por N°.

## Diferencias frente al requerimiento

- **CR-182, listas por función:** rigen desde que alguien de la compañía tiene la función.
  Antes, la lista queda como estaba; así una base sin el dato no se detiene.
- **CR-182, gerente por puesto:** la función «Gerente de operaciones» da un permiso. La ficha
  del empleado no la asigna sola; la da «Proponer función y dependencia».
- **CR-182, «A cargo de» en dos niveles:** en una obra sin coordinador, la lista de residentes
  incluye a los de los coordinadores del gerente.

- **CR-182, gerente obligatorio:** la falta de gerente detiene las aprobaciones solo si la
  compañía tiene «Gerente de operaciones por defecto». Sin ese dato, una base que no usa
  la función quedaría detenida al actualizar.
- **CR-178, barra de acciones:** para quien tiene todos los permisos ocupa dos líneas a
  1280 px de ancho; solo aparece con filas marcadas.
- **CR-182, «Exigir residente»:** nace apagado, como pide el documento.
- **CR-183, rutas iniciales:** las crea el asistente, no la instalación. Instalarlas solas
  pediría aprobación donde hoy no se pide.
- **CR-183, orden de materiales:** tomar la aprobación del requerimiento es una opción de
  la compañía. La enciende el asistente.
- **CR-183, regla de grupo:** pasa a «Gerente de operaciones» solo si el gerente por
  defecto pertenece a ese grupo; si no, conserva el grupo.
- **CR-183, coordinador ausente en la regla:** una regla que hoy se salta cuando la obra no
  tiene coordinador pasa a exigirlo.
- **CR-183, compra de postventa:** su ruta va solo a «Orden de compra».
- **CR-183, inventario y pagos:** la ruta rige con el motor «Aplicación Aprobaciones». El ajuste
  suma sobrantes y faltantes sin compensarlos; un conteo sin diferencias no pide aprobación.
  La «planilla de pagos» es la «Programación de pagos» de Tesorería, y su ruta reemplaza las
  firmas por importe.
- **CR-183, bajas del sistema:** las que hace un proceso interno no se detienen.
- **CR-175, ancho:** la columna «Obra» mide 280 px y crece con la pantalla.
- **CR-175, sin «Ve montos»:** los márgenes en porcentaje salen «—» cuando no se pueden
  calcular sin mostrar el monto.
- **CR-176:** la franja reserva el alto de la última visita.
- **CR-177, criterio 6:** un costo presupuestado de 0.0 en el mes no lleva color.
- **CR-177, «Plan aprobado, sin avance»:** sale solo con el plan en estado «Aprobado», no
  en «En ejecución».
- **CR-179, fechas:** se escriben como día/mes/año, con el calendario de Odoo al lado. El
  del navegador impedía guardar con Enter.
- **CR-179, mensaje adicional:** «La tarea N° n está dos veces.».
- **CR-180, ancho:** «Fin base» mide 84 px y no 76, porque la fecha se cortaba.
- **CR-180, primera línea base manual:** si el cronograma no tiene referencia, la que se
  guarda a mano queda como referencia. La ventana lo dice antes de guardar.
- **CR-180, segunda carga:** la pregunta «Conservarla» o «Reemplazarla» sale también en la
  primera carga si la obra ya tiene una referencia guardada a mano.
- **CR-180, menú:** se agregó «Cambios de línea base» para ver los documentos.
- **CR-181, texto:** la actividad dice «Cambios del dd/mm/aaaa»; «Cambios de hoy» sería
  falso al día siguiente.
- **CR-181, correo:** sale una vez al día, a las 18:00 de Lima.
- **CR-181, autor:** quien hace el cambio no recibe un aviso nuevo; si ya tenía uno
  abierto, se actualiza.

## Fallas anteriores al paquete

Estas pruebas ya fallaban en la rama del paquete 21 y no se tocaron:

- `TestIncome.test_invoice_guarantee_line` y `test_valuation_flow_and_invoice`:
  desactualizadas desde el paquete 16.
- `TestCrevalPackage19.test_cr149_first_installment_after_the_issue_date` y
  `test_cr150_terms_are_rebuilt_from_the_data`: la cuota del fondo de garantía toma la
  fecha de hoy y no la fecha de factura escrita a mano. Puede ser un error real; está por
  decidir.

## Pruebas

| Archivo | Cubre |
|---|---|
| `al_construction_planner_suite/tests/test_creval_package_23.py` y `al_construction_portal/tests/test_package_23_resident.py` | CR-182 |
| `al_construction_planner_suite/tests/test_creval_package_23_forms.py` y `al_construction_planner_hr/tests` | Versión 2 de CR-182 y CR-183 |
| `al_construction_planner_suite/tests/test_creval_package_23_approvals.py` | CR-183 y apertura de la obra por la gerencia |
| `al_construction_planner_approvals_account_hr/tests/test_route.py` y `_account_stock/tests/test_route.py` | Tareo y consumo |
| `al_construction_planner_sale/tests/test_package_23_portfolio.py` y `static/tests/home_portfolio.test.js` | CR-175 a CR-177 |
| `al_construction_planner_suite/tests/test_package_23_schedule.py`, `_cells.py`, `_baseline.py` y `_deviation.py` | CR-178 a CR-181 |
| `al_construction_planner/static/tests/schedule` (`TestScheduleScreen`) | Pantalla del Cronograma |

## Paso a otra base

Con el servicio web detenido. Si el servidor arranca con el código nuevo sobre la base sin
actualizar, sus reintentos chocan con la actualización y la cortan. Después se corre
«Pasar a Aprobaciones», se revisan los tramos y se completan los responsables antes de
encender «Exigir quien ejecute para operar».

Para la versión 2: «Proponer función y dependencia», revisar «Personal de obra», y en Obras
el filtro «Forma de trabajo por revisar» con «Aplicar la forma de trabajo propuesta».
