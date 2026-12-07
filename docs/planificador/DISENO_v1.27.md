# Diseño del paquete 1.27 · Análisis y aprobación del requerimiento

Requerimiento: `docs/md/ALTA_Planificacion_Paquete_1.27_Analisis_Aprobacion_Requerimiento.pdf`.
Solo vertical de mobiliario; construcción por partidas (CREVAL) no cambia.

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M127-08 (módulo e interruptor) y M127-07 (jerarquía por tipo de ambiente) | Programada |
| 2 | M127-01, M127-02 y M127-05 | Pendiente |
| 3 | M127-03 y M127-04 | Pendiente |
| 4 | M127-06 | Pendiente |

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

## 3. Alternativas descartadas

| Alternativa | Por qué no |
|---|---|
| Dejar el 1.26 en el puente y ocultarlo con grupos | El código de mobiliario seguiría en el puente común (el requerimiento lo pide fuera) y los grupos no siguen a la compañía activa |
| Un interruptor nuevo junto a «Orden de corte global» | El requerimiento pide reutilizar el campo para no tener dos interruptores |
| Crear el módulo nuevo vacío y copiar los datos con un script | Duplica tablas y pierde los identificadores; trasladar `ir_model_data` conserva todo sin mover filas |
| Filtrar la selección del árbol de recursos en el cliente | El cliente no tiene los descendientes cargados (árbol perezoso); el servidor ya expande con `child_of` |
| Guardar «Ver por» en el usuario (`res.users`) | El requerimiento pide recordarlo mientras dura la sesión; `sessionStorage` basta y no escribe en la base |
| Un catálogo de tipos de ambiente | El requerimiento pide reutilizar el gancho del 1.24 |
| Mover planchas enteras y retazos al módulo nuevo | Ver sección 1: sirven también a construcción |

## 4. Diferencias frente al requerimiento

| Punto | Diferencia |
|---|---|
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
