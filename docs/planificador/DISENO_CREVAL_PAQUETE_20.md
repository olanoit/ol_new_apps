# Paquete 20 de CREVAL: cronograma de Project, predecesoras y plazo contractual

Requerimiento: «Planificación paquete 20» (22-dic-2026), CR-159 a CR-163. Orden
de entrega: 159, 162, 160, 163, 161.

## Entregas

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-159 | `al.gantt.link` guarda el tipo (FC, CC, FF, CF) y el desfase de cada dependencia; `depend_on_ids` sigue siendo la relación nativa. Motor de fechas en días hábiles, inclusivo como Project, sin ORM (`WorkDays`, `Node`, `Network`). La tarea lleva «N°» y «Días (hábiles)» | `al_project_gantt_base/tools/schedule_engine.py`, `models/gantt_link.py` |
| CR-162 | Plazo contractual en días calendario, semana laboral y días no laborables propios de la obra, en la obra, la cotización y la pestaña OBRA. Vacío = calendario de la compañía | mixin `construction.site.calendar.mixin` en el núcleo; puentes de Ventas y hoja |
| CR-160 | «Cargar cronograma de Project»: lee el Excel (tres tablas, español o inglés), muestra resumen, diferencias y errores, y crea o actualiza las tareas por su N° | `construction.schedule.file`, `construction.schedule.load`, asistente `construction.project.schedule.wizard` |
| CR-163 | El cronograma se guarda en la cotización y se ve en la pestaña «CRONOGRAMA DE PROJECT» de la hoja; la obra nace con él al confirmar | `al_construction_planner_sale/models/sale_project_schedule.py`, `al_construction_planner_spreadsheet/models/project_schedule_sheet.py` |
| CR-161 | «Encadenar» con tipo, desfase y días hábiles, calculado completo en memoria y guardado una vez; mensaje con «Deshacer»; ruta crítica por cronograma; selector «Ver», columnas de Project, flechas por tipo, plazo en el encabezado y leyenda | `al_project_gantt_base/models/gantt_reschedule.py`, `gantt_critical_path.py`; `al_construction_planner/models/gantt_data.py` y `static/src/schedule/` |

## Decisiones de diseño

- El Gantt de la suite pide el calendario con `project._gantt_work_calendar()`.
  Sin extensión devuelve vacío y el proyecto trabaja en tiempo natural.
- Son tareas de Project las que tienen `gantt_number > 0`. Una obra duplicada
  conserva el N°; una tarea duplicada suelta, no.
- «Encadenar» arma la red de los proyectos implicados con sudo solo para
  calcular. La escritura va con los permisos de quien mueve: si falta uno, no se
  guarda nada y el aviso nombra las tareas.
- «Deshacer» no guarda estado en el servidor: el mensaje lleva las fechas
  anteriores y las que dejó; si alguna ya no coincide, no deshace y la nombra.
- La ruta crítica se mide por grupo (proyecto, con o sin N°), cada uno contra su
  propio fin.
- El fallo al cargar el cronograma no detiene la venta: va en un savepoint y se
  avisa en la orden.
- Solo una persona escribe la pestaña de la hoja (reserva de un minuto). La
  pestaña se crea con un nombre temporal y se renombra: así las fórmulas de INICIO
  la encuentran.

## Diferencias frente al requerimiento

- **Anexo Excel.** El archivo no venía en la carpeta. El de prueba se reconstruyó
  desde los datos del prototipo (98 tareas, 79 vínculos) con las tres pestañas y
  el formato de Project (`al_construction_planner/tests/project_file.py`). Falta
  probar con el archivo original.
- CR-159: un vínculo ya dibujado que se dibuja otra vez se ignora. Editar «Días
  (hábiles)» recalcula el fin.
- CR-160: «Ver todas» despliega la lista en el mismo asistente. Bloquean el
  reemplazo las tareas con horas, adjuntos, requerimientos o cerradas. Los
  mensajes son notas internas, sin correo.
- CR-161: una tarea sin permiso detiene todo el cambio (antes era un aviso). Un título movido se guarda aunque «Encadenar» esté
  apagado.
- CR-161: el fin contractual ya no va en un aviso aparte: es una etiqueta del
  encabezado. El aviso queda solo para el inicio distinto entre cronograma y obra.
- CR-161: sin cronograma cargado, el modo «Tareas» sigue mostrando todas las filas,
  como hoy.
- CR-162: pagos, liquidación semanal y horas siguen con el calendario de la
  compañía. «Traer la venta» no trae el bloque de fechas. La obra conserva los
  datos que ya tenía.
- CR-163: el calendario de la revisión es el guardado en la cotización; lo escrito
  en OBRA y no enviado no se ve desde el servidor. Una hoja anterior recibe la
  pestaña al abrirse; el paso de INICIO, con «Actualizar a la plantilla vigente».
  El archivo queda en el historial de la cotización, no en el de la obra.
- El Gantt de Enterprise lee `depend_on_ids` y muestra todo como fin a comienzo.
- El asistente de IA del Gantt todavía no propone tipo ni desfase.

## Pruebas

- `al_project_gantt_base`: motor, vínculos, escritura y ruta crítica.
- `al_construction_planner_suite/tests/test_creval_package_20*.py`: calendario,
  carga, cadena (con 600 tareas y con residente sin derechos de administrador) y
  venta.
- `al_construction_planner_spreadsheet/tests/test_creval_package20_schedule.py`.
- Recorrido `al_planner_creval20_schedule`: escrito, **sin ejecutar en local**. La
  base de pruebas tiene vencido el periodo de Enterprise y Odoo bloquea la
  interfaz. Las pantallas se validan en la base de desarrollo.
