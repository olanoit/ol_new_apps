# Diseño del paquete 1.27 · Análisis y aprobación del requerimiento

Requerimiento: `docs/md/ALTA_Planificacion_Paquete_1.27_Analisis_Aprobacion_Requerimiento.pdf`.
Solo vertical de mobiliario; construcción por partidas (CREVAL) no cambia.

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M127-08 (módulo e interruptor) y M127-07 (jerarquía por tipo de ambiente) | Programada (76aa87cf) |
| 2 | M127-01, M127-02 y M127-05 | Programada (d5c22d8f) |
| 3 | M127-03 y M127-04 | Programada (2bf04101) |
| 4 | M127-06 | Programada |

## 1. M127-08 · Módulo `al_construction_planner_mrp_furniture`

Depende de `al_construction_planner_mrp` y `al_construction_planner_furniture`,
`auto_install` en falso, LGPL-3 (como el puente, por `base_tier_validation`).

### Qué pasa al módulo nuevo

| Qué | Archivo |
|---|---|
| Interruptor «Fabricación en bloque» y sus opciones | `models/global_order_config.py` |
| Orden de corte global, material por etapa, pedidos | `models/request_global*.py`, `models/request_material.py` |
| Mueble del requerimiento, flujo, costo, despiece | `models/request_unit.py`, `request_flow*.py`, `request_cost.py`, `request_breakdown.py` |
| Lotes de los módulos al cerrar el armado (venía de la vertical) | `models/manufacturing_request_modules.py` |
| Aviso de metrado cambiado al requerimiento (venía de la vertical) | `models/project_task.py` |
| Tipos de ambiente pedidos (M127-07, punto 4) | `models/request_space_types.py` |
| Grupo «Jefe de planta», accesos, reglas, menús, vistas, datos | `security/`, `views/`, `data/` |
| Pantallas y tours | `static/src/request_work/`, `static/tests/tours/` |

Se queda en el puente lo común a las dos verticales: el requerimiento de
fabricación del 1.25 (`manufacturing_request.py`), el asistente de órdenes, el
control de exceso y el reparto analítico.

**Planchas enteras y retazos** (`al_construction_planner_mrp_request`) se
quedan donde están: son una opción por compañía que no depende del pedido en
bloque y que construcción también puede usar (tableros, planchas de drywall).
Moverlos obligaría a CREVAL a instalar la vertical de mobiliario para usarlos.

### Ganchos nuevos en el puente

- `mrp.production._construction_cut_starts_with_excess()`: falso en el puente;
  el módulo nuevo responde verdadero para la orden de corte global y la
  complementaria. Lo usa `al_construction_planner_approvals_mrp`, que antes
  leía los campos del 1.26 directamente.
- `construction.manufacturing.request._construction_title_suffix()`: vacío en el
  puente; el módulo nuevo agrega los tipos pedidos («Cocinas»).

### Interruptor

El campo es el mismo (`construction_global_order`), con el rótulo
«Fabricación en bloque» y la ayuda del requerimiento. Al prenderlo aparecen
las opciones que ya tenía (operación urgente, despiece) y dos nuevas, prendidas
por defecto: `construction_block_analysis` («Analizar y aprobar antes del
corte», la usa la entrega 2) y `construction_block_board` («Tablero por etapa
en Planificación de obra», la usa la entrega 4).

Con el interruptor apagado en la compañía activa, `ir.ui.menu.load_web_menus`
quita los diez menús de la fabricación en bloque y «Requerimientos de
fabricación» abre la lista del 1.25. Prendido, abre el inicio de las pantallas
(también desde la raíz de Manufactura para el jefe de planta). Se filtra en
`load_web_menus` y no con grupos porque el interruptor es por compañía y esa
función no se guarda en caché.

El perfil «Mobiliario» prende el interruptor con un parámetro del perfil
(`data/profile_data.xml`), el mismo mecanismo de sus demás funciones.

### Migración (bases con el 1.26: newallcenter_dev_1 y _2)

`al_construction_planner_mrp/migrations/20261207.30/pre-migrate.py`, al
actualizar el puente y solo si la vertical de mobiliario está instalada:

1. marca el módulo nuevo «por instalar» (Odoo lo carga en la misma pasada);
2. pasa al módulo nuevo, en `ir_model_data`, los identificadores de los
   registros XML y CSV movidos, de los diez modelos (`model_*`) y de los 54
   campos de extensión (`field_*`, `selection__*`, `constraint_*`);
3. pasa al módulo nuevo las filas de `ir_model_constraint` e
   `ir_model_relation` de esos modelos.

Así `_process_end` del puente no borra modelos ni columnas: los datos no se
mueven, solo cambia de dueño su identificador. Se probó en `test_pe_creval`
con datos del 1.26 y una fila testigo en `construction_breakdown_equivalence`:
el módulo nuevo quedó instalado, la fila testigo siguió, el interruptor siguió
prendido y el puente quedó sin identificadores del 1.26. Las pruebas del 1.25
y del 1.26 pasan después de migrar.

## 2. M127-07 · Jerarquía por tipo de ambiente

- **Vista de trabajo** (`_tree_data` en `request_global_screens.py`): dentro de
  cada departamento, un nivel virtual por tipo (`type:<dpto>:<clave>`), en
  singular con un ambiente y en plural con varios, con «N modelos». Los ductos
  y los ambientes que no cuelgan de un departamento no llevan nivel de tipo.
  La hoja dice «modelo CÓDIGO · corte y armado». El nivel virtual reúne los
  ambientes de su tipo para el panel derecho, con las mismas reglas que un
  departamento; no se edita en el modo de carga.
- **«Ver por»**: el servidor manda los dos árboles (`tree` y `tree_type`); el
  cliente elige y recuerda la elección en `sessionStorage` (por pestaña y
  usuario, mientras dura la sesión). Por tipo: Piso › «Cocinas · en N
  departamentos» › «Cocina · Dpto 201». El botón aparece solo si hay tipos.
- **Árbol de recursos (núcleo)**: bloque «Tipo de <nombre>» en Filtros, con las
  opciones de `_construction_space_types()` de los ambientes de la obra; el
  título sale de `_construction_space_type_noun()`. Sin tipos, no aparece. Con
  el filtro, el árbol y el resumen se limitan a esos ambientes y `runAction`
  pide al servidor `get_selection_spaces(keys, filters)`: las acciones reciben
  solo los ambientes de esos tipos dentro de lo marcado, más
  `construction_selection_space_types` en el contexto. Sin filtro de tipo, la
  selección no cambia. El resumen dice «Piso 2 · Cocinas · N ambientes».
- **Requerimiento**: campos `space_type_keys` y `space_type_label` en el módulo
  nuevo, llenados desde el contexto al crear; el título largo y `_title()`
  terminan en «· Cocinas». Pedido sin filtro: nada.
- `plural_label()` en `al_construction_planner/models/common.py`: plural de los
  nombres de familia en español (Cocinas, Closets, Áreas comunes…).

## 2b. Entrega 2 · M127-01, M127-02 y M127-05

Todo en `al_construction_planner_mrp_furniture/models/request_analysis.py`,
más un puente que se instala solo con las aprobaciones en fabricación
(`al_construction_planner_mrp_furniture_approvals`).

### M127-01 · Estado del análisis

- `analysis_state` («En análisis», «Por aprobar desvío», «Aprobado»), aparte
  del estado del documento, con quién y cuándo aprobó y el comentario. Nace «En
  análisis» si la compañía tiene «Analizar y aprobar antes del corte»; si no,
  «Aprobado» (el pedido funciona como en el 1.26).
- La barra tiene siete pasos (`RwSteps` con `analysis`): el servidor conserva
  sus pasos 0 a 5 y el cliente corre uno.
- «Pedir material para corte» no aparece y el servidor lo rechaza hasta
  aprobar. «Volver a analizar» (menú «⋯») anula la aprobación antes del
  pedido y cancela la solicitud abierta en Aprobaciones.
- Subir el material para corte después de aprobar lo devuelve a «En
  análisis»: la aprobación era por ese material (`qty_approved`).
- Migración `20261207.2`: lo ya pedido para corte queda «Aprobado» con su
  cantidad aprobada; lo demás de orden global, «En análisis».

### M127-02 · Versus

`get_versus(space_ids)` devuelve una fila por material (tableros, luego
cantos, de mayor a menor plan) con plan, real, diferencia y desvío.

- **Real**: lo que se va a pedir (el bloque de corte). Con despiece cargado,
  el origen dice «Real: despiece cargado …»; sin despiece, «Sin real: se
  compara el plan consigo mismo» (el bloque es el plan, salvo lo corregido con
  − / +).
- **Por nivel**: con despiece, lo real del bloque se reparte por el área
  (tableros) o el canto (cantos) de las piezas de cada mueble; si un mueble del
  nivel no tiene piezas, el nivel no tiene real propio. Sin despiece, cada
  nivel se compara con su plan.
- **Costo en soles**: el importe de la línea del plan entre su cantidad (el
  mismo valor de la comparación de la orden con lo presupuestado de
  `approvals_mrp`); sin línea, el costo del producto.
- Sin «Ve montos», el servidor quita los importes y el total. «Soles ·
  Cantidad» se recuerda por usuario en el navegador.

### M127-05 · Desvío según la política

Al aprobar se calcula el desvío con el control de la orden
(`_excess_rows('cut')`: saldo del plan y tolerancia por `_supply_check`) y la
política «Exceso en producción» del plan:

| Política | Al aprobar con desvío |
|---|---|
| Solo alerta | Aprobado; actividad «Revisar desvío de producción» al jefe de proyectos de la obra, mensaje en la obra y marca `analysis_alert` para el tablero; nunca pide aprobación, tampoco con el motor Aprobaciones |
| Aprobación adicional | «Por aprobar desvío». Con el motor Aprobaciones, solicitud con la ruta de «Orden de fabricación» (puente); sin ruta o sin el motor, actividad y «Aprobar desvío» de la jefatura en la vista |
| Bloquear | No se aprueba; el mensaje lista los materiales |

Todo desvío aprobado o informado va a «Excesos autorizados». Al pedir para
corte, si nada subió desde la aprobación, la orden de corte nace con el
exceso aprobado (`_cut_excess_preapproved`) y no se vuelve a pedir. Se
corrige también que con «Solo alerta» el corte global quedara esperando
aprobación con el motor Aprobaciones (`_construction_global_excess_pending`).

## 2c. Entrega 3 · M127-03 y M127-04

### M127-03 · Registro manual desde la orden impresa

- «Registrar a mano» (menú ▾ junto a «Cargar despiece» o botón propio si la
  compañía no usa despiece), solo jefe de planta y solo «En análisis».
- `action_manual_start` guarda la versión anterior del bloque de corte
  (`real_previous`); el jefe corrige con − / + y «Agregar material» (el
  material fuera del plan se compara contra cero); `action_manual_finish`
  marca `real_source = 'manual'`, adjunta la orden impresa (opcional) y deja
  en el historial la versión anterior.
- El último registro manda: un despiece posterior reemplaza lo manual y lo
  dice en el historial; registrar a mano después de un despiece, igual.
- Lo manual cuenta como real para «Despiece obligatorio» y en el versus el
  origen dice «Real: registrado a mano …». Es del total: un nivel no tiene
  real propio.

### M127-04 · Despiece que no calza mueble a mueble

- Los muebles del archivo que no calzan con el árbol ya no detienen la carga:
  asignarlos es opcional. Sus piezas se guardan sin mueble
  (`construction.breakdown.piece.task_id` deja de ser obligatorio) y la
  asignación vacía no se recuerda en la obra.
- El real del requerimiento es el archivo completo; el versus dice «N de M
  muebles calzan con el plan» y el nivel sin piezas propias no tiene real.
- Costo «Por área»: la parte de un material que corresponde a piezas sin
  mueble se reparte entre los muebles en proporción a lo que el plan les
  asignaba de ese material (`_plan_share`); si el plan no lo trae, partes
  iguales. La ficha del mueble lo indica («En proporción al plan»).
- Con «Costeo por medida», las piezas sin mueble no generan producto-pieza.

## 2d. Entrega 4 · M127-06 · Tablero de requerimientos

`al_construction_planner_mrp_furniture/models/request_board.py`,
`views/request_board_views.xml` y `static/src/request_board/`.

- **Acción propia** `action_construction_request_board` (kanban, lista,
  formulario y actividades; solo requerimientos en bloque, «Abiertos» por
  defecto). Con «Tablero por etapa en Planificación de obra» encendido en la
  compañía, Abastecimiento › «Requerimientos de fabricación» abre esta acción
  (`load_web_menus`, como el resto de menús de la fabricación en bloque). El
  menú, la acción y la lista del 1.25 no cambian.
- **Etapa** `board_stage`, calculada y guardada desde los documentos: análisis
  sin aprobar → Análisis; orden de corte sin terminar (o sin pedir) → Corte;
  algún mueble todavía en piezas (por recibir, recibido, en camino, incompleto
  o dañado) → Despacho de piezas; algún mueble de armado listo o armándose →
  Armado; algo sin despachar a obra → En almacén; todo en obra con muebles sin
  instalar (estado de avance del mueble del planificador) → Instalación. Si
  ningún mueble lleva estado de avance, la obra no registra instalación y el
  requerimiento se cierra al despachar. El de solo corte salta Armado. Las
  columnas salen de `group_expand`; «Cerrado» aparece solo sin «Abiertos».
- **Tarjeta y lista**: campos calculados al leer (`board_*`) con el versus del
  M127-02 (`_versus`): plan, real y desvío en soles o en planchas, punto verde
  (cero o menos), ámbar (dentro de la tolerancia) o rojo, «Sin real», avance
  de la etapa con barra y «→ siguiente paso · quién». Sin «Ve montos», el
  servidor no envía importes y el selector «Soles · Cantidad» no aparece. El
  selector comparte la elección con el versus de la vista de trabajo.
- **Subtítulos**: el nombre de la planta sale del almacén del tipo de
  operación de la cadena de producción (primera etapa: corte; segunda:
  armado).
- **Clic**: la vista de trabajo en solo lectura, en el segmento «Versus».
- **Inicio**: gancho nuevo del núcleo `construction.planner.home._work_bands`
  (franjas de la obra que aportan los puentes; el núcleo no aporta ninguna).
  El puente agrega «Producción»: chips por etapa, «Sin desvíos» (verde),
  «N requerimiento(s) +X % sobre el plan (se informó)» (ámbar), «… sobre el
  plan» (ámbar, desvío sin aviso: aprobado antes del paso de análisis) o «… por
  aprobar desvío» (rojo), y «Ver» con el tablero filtrado por la obra. Sin «Ve
  montos», «N material(es) sobre la tolerancia».

## 3. Alternativas descartadas

| Alternativa | Por qué no |
|---|---|
| Dejar el 1.26 en el puente y ocultarlo con grupos | El código de mobiliario seguiría en el puente común (el requerimiento lo pide fuera) y los grupos no siguen a la compañía activa |
| Un interruptor nuevo junto a «Orden de corte global» | El requerimiento pide reutilizar el campo para no tener dos interruptores |
| Crear el módulo nuevo vacío y copiar los datos con un script | Duplica tablas y pierde los identificadores; trasladar `ir_model_data` conserva todo sin mover filas |
| Filtrar la selección del árbol de recursos en el cliente | El cliente no tiene los descendientes cargados (árbol perezoso); el servidor ya expande con `child_of` |
| Una aprobación propia para el desvío del requerimiento | Se reutiliza la ruta de «Orden de fabricación» de la tabla de rutas: el mismo material, los mismos aprobadores |
| Medir el desvío de nuevo al pedir para corte | El requerimiento pide medirlo al aprobar; al pedir solo se controla lo que subió después |
| Cambiar la acción del 1.25 a kanban | Cambiaría la lista para toda vertical; el tablero es una acción del puente de mobiliario |
| Guardar plan, real y desvío en el requerimiento | Dependen del plan y del material, que cambian sin pasar por el requerimiento; se calculan al leer |
| Guardar «Ver por» en el usuario (`res.users`) | El requerimiento pide recordarlo mientras dura la sesión; `sessionStorage` basta y no escribe en la base |
| Un catálogo de tipos de ambiente | El requerimiento pide reutilizar el gancho del 1.24 |
| Mover planchas enteras y retazos al módulo nuevo | Ver sección 1: sirven también a construcción |

## 4. Diferencias frente al requerimiento

| Punto | Diferencia |
|---|---|
| M127-06, punto 2 | La instalación se lee del estado de avance de cada mueble del planificador; la obra «registra instalación» cuando algún mueble del requerimiento tiene estado |
| M127-06, punto 3 | El desvío de la tarjeta es el total del requerimiento (soles) o de los tableros (planchas); «Excede el plan» mira cada material contra la tolerancia |
| M127-06, punto 4 | «Mis obras» son las que el usuario supervisa, como en el Inicio |
| M127-06, punto 7 | La franja va debajo de la fila de la obra en la tabla del Inicio |
| M127-03 | El registro a mano edita el bloque de corte (el mismo stepper del material); no hay una tabla aparte |
| M127-04 | El reparto en proporción al plan se aplica solo a la parte de las piezas sin mueble; lo que sí calza sigue por área |
| M127-01, punto 2 | La barra sigue mostrando «Analizar y aprobar» (hecho) cuando la compañía no usa el paso de análisis |
| M127-02, punto 2 | No se dice «Ductos va por material»: el ducto no tiene piezas y no cuenta entre los muebles que calzan |
| M127-02, punto 6 | El real de un mueble con despiece es su parte del real del bloque, por área o canto de sus piezas (la optimización no da planchas por mueble) |
| M127-05 | Con el paso de análisis apagado, el pedido para corte controla el exceso como en el 1.26 (sin el aviso de «Solo alerta») |
| M127-07, punto 1, pantallas | La jerarquía vale en las pantallas 2, 3 y 14, que son la misma vista de trabajo. La 18 (piezas del despiece) es una lista por mueble, sin árbol; la 20 (analizar) llega en la entrega 2 y usará el mismo `_tree_data` |
| M127-07, punto 5 | No se reutiliza el widget del selector del 1.24 en el árbol de recursos: el requerimiento pide para ese menú el formato de «Tipo de recurso», que son casillas |
| M127-08, punto 2 | Las dos opciones nuevas se guardan desde esta entrega, pero su efecto llega con las entregas 2 y 4 |
| M127-08, criterio 6 | La suite corre con el módulo instalado. Sin él, corren las pruebas de los demás módulos; las del 1.26 viven en la suite, que ahora depende del módulo nuevo |

## 5. Pruebas

`al_construction_planner_suite/tests/test_package_127_e1.py`, con usuarios sin
administrador (jefatura de proyectos, jefe de planta, Manufactura):

- `TestPackage127Tree`: árbol por departamento y por tipo, filtro del árbol de
  recursos, título del requerimiento, obra sin tipos;
- `TestPackage127Switch`: el perfil prende el interruptor, los menús siguen al
  interruptor, requerimiento sin bloque con el interruptor apagado, orden nativa
  estándar en una compañía ZZ (confirma, consume, cierra; sin obra ni
  analítica);
- `TestScreens127Tree`: tours «Ver por» (jefe de planta) y filtro del árbol de
  recursos (jefatura).

`al_construction_planner_suite/tests/test_package_127_e2.py`
(`TestPackage127Analysis`, `TestScreens127Analysis`): estado nuevo y pedido
bloqueado, aprobar, volver a analizar, permisos, versus en soles y sin «Ve
montos», las tres políticas, el motor Aprobaciones con y sin ruta, y el tour
de las pantallas 20 y 21. Las pruebas del 1.26 apagan el paso de análisis.

`test_package_127_e3.py` (`TestPackage127Manual`, `TestPackage127Unmatched`,
`TestScreens127Manual`): registro manual con adjunto e historial, material
fuera del plan, despiece que reemplaza lo manual y al revés, permisos,
despiece obligatorio, archivo con un mueble que no calza (carga, versus y
costo en proporción al plan) y el tour del registro manual.

`test_package_127_e4.py` (`TestPackage127Board`, `TestScreens127Board`):
etapa por documentos (análisis, corte, piezas, llegada al armado sin acción
manual, almacén), solo corte, instalación, tarjeta con y sin «Ve montos»,
filtros, columnas y apertura, menú según el interruptor, franja del Inicio
de verde a ámbar con «Solo alerta», y el tour del tablero y la lista a 1280 px.
