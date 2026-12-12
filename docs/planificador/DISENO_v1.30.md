# Diseño del paquete 1.30 · Estado de la planificación de la obra

Requerimiento: paquete 1.30, «Estado de la planificación de la obra»
(12-dic-2026). El PDF no se sube al repositorio porque trae datos del cliente.

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M130-02 y M130-01 | Programada y validada (498e0d27 y correcciones hasta 10654029) |
| 2 | M130-04 | Programada y validada en newallcenter-dev1 (60724c8d y siguientes) |
| 3 | M130-03 | Programada y validada en newallcenter-dev1 (1b0c875f, 077600a5, 8f9ce7b6) con la obra ZZ-130C sin plan |

## 1. Entrega 1 · partes de la obra y partes exigidas

Todo va en el núcleo (`al_construction_planner`), salvo dos ganchos de puente
y vertical y el segundo motor de aprobación.

### Modelo

- Cinco partes fijas, en este orden en todas las pantallas: Alcance
  (`fa-sitemap`), Tiempo (`fa-calendar`), Costo (`fa-money`), Materiales
  (`fa-cubes`) y Mano de obra (`fa-users`). Cada elemento tiene un estado por
  parte: sin cargar, cargado o aprobado.
- Elemento: la tarea con función «ambiente» de la plantilla de niveles (el
  mueble o mueble instalado en mobiliario, la partida en construcción por
  partidas). Agrupador: la primera tarea de su `construction_path` (el piso,
  la especialidad). El código no conoce los nombres: la matriz usa los rótulos
  de la plantilla.
- Una línea del plan cubre los elementos que tiene debajo y el elemento del que
  cuelga (índice por los ids de `construction_path`).
- Resumen de un conjunto: aprobado si todos los elementos lo están; cargado si
  alguno tiene la parte; la cuenta es la de elementos con la parte.

### Qué aporta cada módulo (`_construction_planning_element_states`)

| Parte | Núcleo | Puente o vertical |
|---|---|---|
| Alcance | Cargado si el elemento existe; aprobado con plan vigente o con autorización aprobada | Ventas: la venta confirmada de la obra lo aprueba |
| Tiempo | Etapas del cronograma con fechas: aprobado con plan vigente, cargado sin él | — |
| Costo | Plan en borrador: líneas con importe o precio. Plan vigente: toda la obra | — |
| Materiales | Líneas de material; con plan vigente, todo elemento que el plan cubre | Mobiliario: la lista de materiales de la tipología (aprobado con plan vigente, cargado sin él) |
| Mano de obra | Líneas de contrata o de personal propio | — |

### Partes exigidas y autorización (M130-02)

- `res.company.construction_required_parts` (texto con los códigos), con valor
  por defecto `scope,cost,materials`: lo que el código ya exigía (plan vigente
  con costo y producto con lista). El Alcance siempre se exige. En Ajustes ›
  Planificación de obra › bloque «Obra», cinco etiquetas con un widget propio
  y «Quién autoriza operar con menos» con «Cambiar la ruta de aprobación».
- Modelo nuevo `construction.operation.request` («Solicitud para operar la
  obra con lo cargado», secuencia `OPR/`), con validación por niveles OCA como
  el plan. Al aprobarse escribe en la obra la excepción (`Opera sin`, motivo,
  quién y cuándo) y deja la nota en su historial; al rechazarse la obra no
  cambia y el motivo queda en el historial.
- Puente de Aprobaciones: documento «Operación de la obra» en la tabla de
  rutas, con el mixin común. Con ese motor, «Quién autoriza» lee la tabla de
  rutas.
- Diálogo «Operar con lo cargado»: un interruptor por parte que la empresa
  exige y la obra no tiene aprobada; motivo obligatorio; «Aprueba»; «Enviar a
  aprobación» desactivado con todo apagado. Solo la jefatura de proyectos
  (`group_planner_plan_planner`) solicita y vuelve atrás.
- Función de control `project.project._construction_operation_check(operation,
  elements)`: por cada parte responde «con lo planificado», «se detiene» o «sin
  esa parte». El árbol de recursos la llama antes de abrir una acción de la
  barra (`check_tree_action`) y, si se detiene, abre el diálogo «Aún no se
  puede fabricar el Piso 3». El asistente de requerimiento de fabricación la
  repite en el servidor al crear el requerimiento. Las operaciones que controla
  están en `TREE_ACTION_OPERATIONS`: en esta entrega, solo fabricar.

### Pantallas (M130-01)

- Matriz en la pestaña «Planificación» de la obra (widget
  `construction_planning_matrix`), debajo de los botones y encima de la hoja de
  trabajo: veredicto con su causa y la acción, fila «Toda la obra», una fila
  por agrupador (cinco a la vista y «Ver los N pisos»), columna «Opera» y
  leyenda. Cada celda abre su documento, de toda la obra o del agrupador.
- Tira de cinco íconos de 24 px en «Por planificar» del Inicio, con la columna
  «Opera», en una llamada diferida (`get_home_planning`) como las franjas; y en
  la columna «Planificación» del árbol de recursos.
- Filtro «Falta una parte exigida» en la búsqueda de obras.

## 2. Entrega 2 · fabricación por tipo de mueble (M130-04)

Va en la vertical de mobiliario (`al_construction_planner_furniture`), con dos
ganchos en el puente de fabricación y el cambio del pedido para corte en
`al_construction_planner_mrp_furniture`.

- **Tabla por compañía** (`construction.family.stage.off`): se guardan solo
  las etapas apagadas de cada tipo de mueble. Sin cambios, todo tipo recorre
  la cadena de plantas entera, y una etapa nueva entra prendida. Un tipo no
  puede quedar sin etapas. La edita la gerencia del planificador; la lee
  cualquiera. Ajustes › Manufactura › «Órdenes del plan de obra»
  (`widget construction_family_stages`), junto a «Fabricación en bloque».
- **Estructura al emitir**: el asistente acepta la tipología sin producto o sin
  lista («Se crea al emitir» en los avisos). Al crear el requerimiento,
  `_construction_before_emit` (gancho nuevo del puente) llama a
  `_construction_ensure_structure`: producto del mueble y receta vacía con la
  regla de la importación, intermedios y una lista por etapa marcada, sin
  líneas, con `_construction_write_bom`. La tipología queda con
  `construction_structure_empty`.
- **Sin duplicar**: la importación posterior encuentra la receta, los
  intermedios por código y la lista de fabricación, y los completa; la marca
  se borra.
- **Etapa de la lista**: `mrp.bom.construction_stage` (puente de fabricación);
  `_construction_order_stages` la suma a las de las líneas. La importación la
  escribe en cada lista por etapa.
- **Pedido para corte**: con «Pedirlos a mano» no se detiene aunque ningún
  mueble traiga lista; con «Detener el pedido» tampoco se detiene en una obra
  que no exige Materiales (autorización de M130-02 o partes de la compañía).
- **Parte Materiales**: la estructura creada sin receta no cuenta como
  Materiales cargados en la matriz.

## 3. Entrega 3 · requerimiento de fabricación sin plan de recursos (M130-03)

La obra que no exige Costo (autorización de M130-02 o partes de la empresa)
fabrica desde el alcance. `project._construction_operates_without_plan()` dice
si puede; `_construction_without_plan()` añade que no tiene plan vigente y
controla el botón «Árbol de recursos» del formulario de la obra.

### Árbol sin plan (núcleo)

- `action_construction_open_tree` abre el árbol con el contexto
  `construction_tree_project_id` cuando no hay plan vigente.
- Los métodos públicos del árbol (`get_tree_nodes`, `get_selection_summary`,
  `check_tree_action`, `get_selection_spaces`, `get_tree_terms`,
  `get_tree_partners`) llamados sin registro trabajan sobre un plan sin
  guardar de la obra del contexto (`_tree_without_plan`): sin líneas, los
  importes quedan en «—».
- `get_tree_site` da el veredicto «Opera con autorización» con la
  autorización en el título y las acciones permitidas: solo las del control
  (fabricar). `get_tree_site_option` ofrece «Sin plan de recursos» también en
  una obra con plan, para lo que el plan no tiene.
- El JS (`treeCall`) llama con `[]` y el contexto de la obra cuando el selector
  está en «Sin plan de recursos»; la barra dice «N muebles elegidos» y la
  línea «Compra, contratas y avance se activan con un plan de recursos».

### Asistente y requerimiento (puente de fabricación)

- `construction.plan.production.wizard.plan_id` deja de ser obligatorio;
  `project_id` se guarda y sale del plan o del contexto. `default_get` toma el
  camino sin plan cuando la obra no tiene plan vigente y no exige Costo; si no,
  pide el plan vigente como siempre.
- `construction.manufacturing.request.plan_id` deja de ser obligatorio; el
  requerimiento guarda `operation_request_id` y `waived_parts` con que se
  emitió. No se crea un plan de relleno.
- Un requerimiento no mezcla elementos con plan y sin plan
  (`_construction_mixed_spaces`): el asistente lo avisa en la nota y no crea.
- `_construction_get_excess` de una orden sin plan devuelve vacío: no queda
  exceso pendiente, no se detiene al empezar ni al recibir.
- La revisión de fecha sin etapa en el cronograma y sin plan dice «Fecha del
  requerimiento: …» en lugar del aviso del cronograma.

### Mobiliario

- Líneas del asistente: «Producto» dice «Se crea al emitir» y la columna
  «Fabricación» dice «Corte y armado» o «Solo corte» (de la tabla de M130-04 o
  de la lista). Etiquetas de resumen: total, corte y armado, solo corte.
- Análisis sin plan: `_analysis_policy` = solo alerta, sin tolerancia; el
  diálogo dice «Sin presupuesto: solo alerta» y el botón es «Aprobar
  requerimiento». El versus muestra el plan en «—».
- Pedir para corte: «Sin despiece: las cantidades son las registradas a mano.»
- Lo que se leía del plan (ubicación de la obra, lote del módulo) sale de
  `_construction_plan_or_site()`: el plan o uno sin guardar de la obra.

### Correcciones de la validación en dev1

- Las líneas «Solo corte» proponen la planta de la última etapa de su tipo de
  mueble (corte); antes proponían la de armado.
- El asistente se abre ancho; «Producto» y «Fabricación» se leen completos.
- La barra dice «23 muebles instalados elegidos» (plural de cada palabra del
  nivel) y el panel lateral no muestra soles sin plan.
- Sin plan, `_excess_rows` devuelve vacío: «Pedir material para corte» ya no
  dice «Desvío aprobado · N materiales sobre la tolerancia».
- Al cambiar de plan en el árbol la selección se limpia antes de esperar al
  servidor (un clic en ese intervalo se perdía; lo detectó el recorrido 1.25).

### Diferencias frente al requerimiento (entrega 3)

- Criterio 3: la obra A de dev1 ya tenía plan en curso por la entrega 2; se
  validó con la copia «ZZ-130C OBRA SIN PLAN (PRUEBA)», mismo alcance, sin
  plan y con autorización sin Costo ni Materiales (OPR/2026/00007).
- Criterios 5-6 (hasta «Producido»): la prueba automática y dev1 llegan hasta
  el pedido de corte global sin exceso; el resto del recorrido (entrega,
  corte, despacho, armado) es el de siempre y queda para la validación del
  consultor.
- Fuera del requerimiento: el formulario del requerimiento muestra la
  autorización cuando no hay plan.

## Alternativas descartadas

- Calcular el estado con campos guardados en la tarea: cada línea del plan,
  etapa o tipología tendría que recalcularlos. El cálculo se hace al pedirlo,
  con una consulta por tipo de dato, y el Inicio lo pide en diferido.
- Un campo `Many2many` de partes en la compañía: cinco valores fijos sin
  catálogo; un texto con los códigos basta y el widget lo muestra como
  etiquetas.
- Usar el estado del plan como estado de cada parte: el plan no dice qué
  elementos tienen materiales o mano de obra.

## Diferencias frente al requerimiento

- Con plan vigente, el Costo cuenta como aprobado en toda la obra y los
  Materiales en todo elemento que el plan cubre (o con la lista de la
  tipología en mobiliario). Es la regla que el código aplicaba antes para
  fabricar, y así la obra B opera como antes: en newallcenter-dev1, 9 de los
  23 muebles de cada piso de la obra B no tienen líneas de material propias y
  todos tienen la lista en su tipología.
- El enlace que despliega la matriz dice «Ver 15 especialidades» (sin
  artículo): el nombre del agrupador sale de la plantilla y su género no se
  conoce; el requerimiento pide «Ver los N pisos».
- En construcción por partidas, una partida sin ninguna línea en el plan
  vigente cuenta sin Materiales: la matriz de una obra de creval-dev dice
  «Opera en 14 de 15 especialidades · Falta Materiales». El control solo
  detiene fabricar en esta entrega, así que esas obras operan como antes.
- La fila de agrupador muestra «aprobado» solo si todos sus elementos tienen
  la parte aprobada; la cuenta es la de elementos con la parte en cualquier
  estado.

- M130-04: la tabla está en el bloque «Órdenes del plan de obra», que es el
  que contiene «Fabricación en bloque» y «Muebles sin lista de fabricación por
  etapa»; el requerimiento lo llama «Fabricación en bloque».
- M130-04: «Solo corte» y «Corte y armado» se eligen por posición en la cadena
  (solo la primera etapa; las dos de una cadena de dos); con otras
  combinaciones, los nombres de las etapas.
- M130-04, criterio 3: en newallcenter-dev1 el material registrado a mano pasa
  por «Analizar y aprobar» como desvío (el plan no tiene material del piso);
  M130-03 lo vuelve un aviso.
- M130-04, criterio 4: sin material, el botón «Pedir material para corte» ya
  está desactivado; el servidor responde «No hay material para pedir.» si se
  llama igual.

## Tabla final

| Criterio | Dónde | Prueba |
|---|---|---|
| M130-01, 1-2 | Matriz de la obra A | `TestPackage130Matrix.test_site_a_just_loaded` |
| M130-01, 3 | Obra B con plan aprobado | `test_site_b_operates` |
| M130-01, 4 | Plan en borrador en dos pisos | `test_draft_plan_loads_two_floors` |
| M130-01, 5 | Obra autorizada | `TestPackage130Operate.test_request_without_route_approves` |
| M130-01, 6 | Inicio | `test_strip_and_home` |
| M130-01, 7 | Árbol | `test_tree_column` |
| M130-01, 9 | Celdas con usuario sin administrador | `test_cells_open_for_a_user` |
| M130-02, 1 | Control de fabricar | `test_control_stops_manufacturing` |
| M130-02, 2-4 | Solicitud con validación por niveles | `test_tier_validation_engine` |
| M130-02, 2-4 | Solicitud con Aprobaciones | `TestPackage130Approvals.test_approvals_engine` |
| M130-02, 5 | Rechazo | `test_tier_validation_refused`, `test_approvals_refused` |
| M130-02, 6 | Volver a lo que exige la empresa | `test_request_without_route_approves` |
| M130-02, 7 | Permisos | `test_only_head_requests` |
| M130-02, 8 | Función de control | `test_control_result_per_part` |
| M130-02, 9 | Alcance siempre exigido | `test_scope_always_required`, `test_wizard_toggles_and_reason` |
| Pantalla | Matriz y diálogo | `TestScreens130Delivery1.test_matrix_tour` |
| M130-04, 1-2 | Estructura por tipo y rótulos | `TestPackage130Structure.test_emit_creates_structure_by_family` |
| M130-04, 3 | Corte con «Pedirlos a mano» u obra sin Materiales | `TestPackage129Delivery3.test_all_without_list_orders_by_hand`, `TestPackage130CutOrder` |
| M130-04, 5 | Segundo requerimiento | `test_second_request_does_not_duplicate` |
| M130-04, 6 | Importación posterior | `test_import_after_completes_the_same_lists` |
| M130-04, 7 | Tabla sin tocar | `test_untouched_table_gives_both_lists` |
| M130-04, 4 de la lista | Etapa leída de la lista | `TestPackage130Table.test_list_stage_is_read_from_the_list` |
| M130-04, 9 | Tabla en Ajustes | `TestPackage130Table.test_table_defaults_and_toggle`, `TestScreens130Delivery2.test_family_stages_tour` |
| M130-03, 1-2 | Árbol sin plan y selección | `TestPackage130WithoutPlan.test_site_operates_without_plan`, `TestScreens130Delivery3.test_without_plan_tour` |
| M130-03, 3 | Sin plan creado | `test_request_without_plan` |
| M130-03, 4-6 | Material a mano, análisis y corte global | `TestPackage130WithoutPlanFlow.test_flow_with_tier_validation` |
| M130-03, 7 | Sin aviso del cronograma | `test_request_without_plan` |
| M130-03, 8 | Con Aprobaciones | `test_flow_with_approvals` |
| M130-03, 9 | Sin excepción | `test_site_without_exception_needs_a_plan` |
| M130-03, 10 | Obra B y selección mezclada | `TestPackage130Structure` (obra con plan), `test_mixed_selection_is_refused` |
| M130-03 | Plan en borrador no detiene | `test_draft_plan_does_not_stop_the_site` |
