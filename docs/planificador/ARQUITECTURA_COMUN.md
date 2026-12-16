# Planificación de obra — arquitectura común entre verticales

Versión 0.2 · 31-oct-2026. Borrador 0.1 del 26-oct-2026, actualizado al 31-oct
y subido al repositorio con el paquete 1.16 (anexo E).

Este documento fija qué es común al planificador de obra y qué pertenece a cada
vertical, para que el trabajo de una vertical no contradiga a la otra ni al
resto de la suite. Lo leen antes de proponer o programar un cambio en el
planificador: los chats de diseño de cada vertical, el Claude Code de
desarrollo y la revisión de coherencia.

Fuentes: el código de la rama 19.0 (commit `20fe665`, 26-oct-2026) y los
documentos de `docs/planificador/` y `docs/md/`. Lo verificado en el código
lleva su ruta. Cuando solo lo dice un documento, se cita el documento.

## 1. Qué documento manda

Si dos fuentes no coinciden, manda la primera de esta lista:

1. Este documento, en lo común y en las reglas de trabajo.
2. El código de la rama 19.0, en cómo funciona hoy el planificador.
3. El diseño de cada paquete (`DISENO_v1.7` a `DISENO_v1.25`,
   `DISENO_CREVAL_v1.0`, `DISENO_CREVAL_PAQUETE_4` a `DISENO_CREVAL_PAQUETE_9`), en lo que decidió ese paquete.
4. La especificación v1.4 (`ESPECIFICACION_v1.4.md`) y el diseño técnico
   (`DISENO_TECNICO.md`). Son la historia del núcleo. Desde el paquete 1.7 no
   describen:
   - las dependencias del núcleo (v1.4, línea 137; diseño técnico, §3);
   - los grupos de usuario: describen la escalera anterior de cinco grupos; hoy
     rigen los dos ejes, plan y ejecución (v1.4, «Seguridad y menús»; diseño
     técnico, §4);
   - dónde vive cada modelo: varios pasaron a los puentes.

## 2. Principios

**P1. Catálogos configurables sobre comportamientos fijos.** El código sabe qué
hacer con una etapa, un tipo de recurso o un nivel; no sabe cómo se llaman ni
cuántos hay (`DISENO_v1.7` §1). Cada catálogo tiene un campo de comportamiento
fijo:

- etapa: tipo `production`, `field` o `control`, más la casilla de consumo
  (`construction_stage.py`);
- tipo de recurso: comportamiento (`common.py`);
- nivel: función (`construction_level_template.py`).

El código pregunta por el comportamiento, nunca por el código de un registro
del catálogo.

**P2. La vertical es un perfil, no una condición en el código.** El perfil de
vertical (`construction.vertical.profile`) es un registro de datos: plantilla de
niveles, etapas, tipos de recurso, puentes, funciones y parámetros de la
compañía. No existe un campo «vertical» que el código consulte con un `if`, y
no debe crearse. Un perfil nuevo, por ejemplo instalaciones eléctricas, tiene
que funcionar sin desarrollo (requerimiento 1.7, M17-05).

**P3. Núcleo neutral, puentes por operación.** El núcleo
(`al_construction_planner`) depende solo del Gantt de la suite, de la validación
por niveles de OCA, de analítica y de producto (`__manifest__.py`). Cada
función que opera en otra aplicación vive en el puente de esa operación:
compras, fabricación, contratas, cuadrillas, presupuesto, ventas u hoja de
cálculo. Lo que solo sirve a una vertical vive en el puente de esa vertical
(`DISENO_v1.7` §2 y §4; `DISENO_v1.8` §1).

**P4. Sin configurar, todo se comporta como hoy.** Una opción nueva no cambia
montos ni flujos en una base existente mientras nadie la active (`DISENO_v1.8`
§1; `DISENO_CREVAL_v1.0`, Principios).

**P5. Se conservan los identificadores externos** de grupos, menús y acciones
(`DISENO_CREVAL_v1.0`, Principios).

**P6. Cada sobrescritura de un método nativo o de terceros respeta a los demás
módulos.** Ver sección 7.

**P7. Configuración antes que desarrollo.** Ver sección 3.

## 3. Regla: configuración antes que desarrollo

Antes de pedir o programar un desarrollo, se revisa en este orden si ya se
cumple:

1. **Odoo nativo instalado en la base real.** Se comprueba con lo instalado en
   esa base, no con Odoo 19 genérico: ajustes, rutas y reglas de stock, tipos de
   operación, reabastecimiento, Aprobaciones, automatizaciones, propiedades,
   facturación por objetivos, Planificación, Asistencias.
2. **Módulos OCA o de terceros** presentes en `OL-THIRD-PARTY/`:
   `base_tier_validation`, `purchase_request`, `purchase_tier_validation` y los
   demás.
3. **Lo ya desarrollado en los módulos AL:** catálogos, perfiles, parámetros de
   la compañía, interruptores de Ajustes y puentes.
4. **Una combinación** de las anteriores como estrategia o ruta.

Solo si ninguna sirve, se pide desarrollo. Todo requerimiento de desarrollo
trae una sección «Alternativas descartadas» con:

- qué se revisó;
- dónde se comprobó: base y fecha, módulo y archivo, o pantalla;
- por qué no cumple. Si cumple a medias, la brecha exacta.

**Al programar:** si quien desarrolla encuentra una ruta nativa o configurable
que cumple el requerimiento, lo devuelve antes de escribir código y dice cuál
es.

**Hacia atrás:** si un desarrollo existente tiene una ruta nativa o
configurable equivalente, se propone retirarlo con su plan de migración de
datos. El retiro lo decide Vicente, uno por uno.

## 4. Reparto entre núcleo, puentes y verticales

| Capa | Módulos | Qué contiene |
|---|---|---|
| Núcleo | `al_construction_planner` | Plan de recursos y sus líneas, asignaciones, avance, metrado, etapas del cronograma, catálogos (etapas, tipos de recurso, plantillas de niveles, recetas, actividades y tarifas, reglas analíticas), perfiles de vertical, interruptores de función, grupos de plan y ejecución |
| Puentes de operación | `_purchase`, `_mrp`, `_subcontract`, `_crew`, `_budget`, `_sale`, `_spreadsheet`, `_approvals`, `_account` | Lo que el plan hace en Compras, Fabricación, Contratas, Planificación, Presupuesto, Ventas, Documentos, Aprobaciones y Contabilidad (cierre del devengado, paquete 9) |
| Puentes de combinación (se instalan solos) | `_subcontract_purchase`, `_subcontract_sale`, `_mrp_request`, `_approvals_mrp`, `_approvals_subcontract`, `_approvals_sale`, `_production`, `_spreadsheet_furniture`, `_sale_furniture`, `_account_hr`, `_account_stock`, `_account_subcontract`, `_account_portal` | Lo que solo tiene sentido con dos puentes instalados |
| Vertical mobiliario | `_furniture`, `_sale_furniture`, `_spreadsheet_furniture`, `_mrp_furniture` (no se instala solo) y su puente `_mrp_furniture_approvals`, `al_industry_furniture` | Tipologías, muebles, módulos, piezas, método de unión, receta real, despacho a obra por unidad, importación del maestro y del ETO; fabricación en bloque en Manufactura (paquetes 1.26 y 1.27) |
| Vertical construcción | `al_industry_construction` y los perfiles «Construcción PROF 3» a «Construcción PROF 6» | Se resuelve con datos: plantillas Especialidad › Sub-especialidad › Partida › Subpartidas, «APU en cualquier nivel», etapas de obra, planes analíticos y parámetros. Tiene opciones propias en el puente de contratas (`DISENO_CREVAL_v1.0`) |
| Fuera del prefijo | `al_construction_material_request`, `al_construction_attendance`, `al_construction_portal` y sus puentes `al_construction_portal_sale` (con el puente de Ventas), `al_construction_portal_cash_fund` (con las entregas a rendir) y `al_construction_portal_furniture` (con el puente de mobiliario y la reposición a planta; funciones de campo de mobiliario), que se instalan solos | Requerimiento de obra, asistencia de obra y portal de campo, comunes a las dos verticales |

Una función nueva se ubica con estas preguntas, en orden:

1. ¿Opera en otra aplicación? Va al puente de esa aplicación.
2. ¿Solo sirve a una vertical? Va al módulo de esa vertical.
3. ¿Sirve a cualquier rubro y no toca otra aplicación? Va al núcleo.

## 5. Vocabulario equivalente

El código guarda la función. La plantilla de niveles de la obra pone el nombre
que se ve en pantalla (`construction_level_labels.py`).

| Función en el código | Mobiliario | Construcción (PROF 3 a PROF 6) |
|---|---|---|
| Agrupador superior (`group`) | Torre | Especialidad (N1), Sub-especialidad (N2) |
| Último agrupador (`floor`) | Piso | — |
| Unidad de entrega (`unit`) | Departamento | No existe |
| Nivel con etapas (`space`) | Ambiente | Partida (N3) |
| Subnivel (`furniture`) | Mueble | No se usa |
| Nivel de detalle (`module`) | Módulo | No se usa (desde el 1.16) |
| Subnivel de obra (`work_sublevel`) | No se usa | Subpartida 1 a 3 (N4 a N6) |
| Etapas | 1 Producción (1.1 Producción de piezas, 1.2 Armado) · 2 Instalación (2.1 Instalación, 2.2 Acabado, 2.3 Limpieza) | Trazo y replanteo · Ejecución · Acabados · Pruebas y entrega |
| Receta | Tipología con módulos, piezas y lista de materiales | Plantilla de ejecución (APU) en el nodo que «Lleva APU» |
| Valorización al cliente | Hitos por unidad de entrega | Porcentaje de avance del nodo con APU |
| Valorización de contratas | Liquidación semanal | Valorizado por orden con condiciones de contrata |

Con «APU en cualquier nivel» (opción de la plantilla, paquete 1.16, M116-11),
el nodo con APU puede estar en cualquier profundidad; los niveles de arriba
solo agrupan.

**Palabras con más de un sentido.** En un requerimiento se escriben con su
calificativo:

- «Partida»: en mobiliario es la línea del contrato por familia o el segmento
  analítico; en construcción es un nivel del árbol. En la regla analítica, el
  campo se rotula «Tipo de costo» desde el 1.16.
- «Actividad»: es una actividad del catálogo de contratas en las dos verticales.
- «Producción»: es la etapa padre, la sub etapa 1.1, un tipo de etapa y un tipo
  de recurso.
- «Acabado» y «Acabados»: son etapas distintas, cada una de su vertical
  (`finishing` y `works_finishing`).
- «Metrado»: en construcción es la medición con aprobación; el estado del
  ambiente medido de mobiliario se llama «Medido» (1.16, M116-02).

## 6. Qué se configura y dónde

| Palanca | Alcance | Dónde |
|---|---|---|
| Perfil de vertical | Compañía (y obra, que lo hereda) | `res.company.construction_profile_id`, `project.project.construction_profile_id` |
| Etapas que se ofrecen | Obra, por su perfil | `construction.vertical.profile.stage_ids` (1.16, M116-01) |
| Parámetros: semana, liquidación, pago, unidad de cuadrilla, sede automática | Compañía | Campos de `res.company`, escritos por el perfil |
| Motor de aprobación (`construction_approval_engine`: validación por niveles o Aprobaciones) | Compañía | `al_approval_route`, `res_company.py` |
| Funciones: control, avance, metrado, entradas a la ejecución | Toda la base | Grupos implicados en «Usuario interno» (`res_config_settings.py`) |
| Funciones de la vertical (1.20, M120-07): valorización por entregas e hitos, valorización por avance, deductivos con intervenciones y fondo de garantía, parte diario y tareo del residente, recetas por partida, control semanal de instalación | Toda la base | Grupos implicados en «Usuario interno»; cada puente dice qué menús oculta cada una (`ir.ui.menu._construction_feature_menus`). Se ocultan del menú, no se bloquean: un registro se sigue abriendo desde sus enlaces |
| Catálogo de etapas | Toda la base, sin compañía | `construction.stage` (`construction_stage.py`) |
| Puentes | Toda la base | Módulos instalados |

**Consecuencia.** El caso que hay que soportar es una base con varias compañías
de verticales distintas: por ejemplo, la compañía 1 ejecuta proyectos de
construcción y la compañía 2 es contrata de mobiliario (decisión del
26-oct-2026). Desde el 1.16 (M116-01) las etapas se ofrecen por el perfil de la
obra; los interruptores de función siguen siendo de toda la base (C-01).

Lo que no se usa: `ir.config_parameter`. Toda la configuración del planificador
está en la compañía, la obra, los grupos y los perfiles. Una opción nueva sigue
esa misma regla.

## 7. Reglas para convivir con el resto de la suite

1. **Una sobrescritura de un método nativo o de terceros llama a `super()`.**
   Interceptar con un asistente es válido si el asistente vuelve a llamar al
   método con un contexto que evita repetir el control. Así lo hacen hoy la
   confirmación de la orden de fabricación y la de la OC con exceso sobre el
   plan: `construction_exceed_checked` en
   `al_construction_planner_mrp/models/plan_exceed_wizard.py` y
   `al_construction_planner_budget/models/plan_exceed_wizard.py`.
2. **Un reemplazo sin `super()` se documenta en este archivo, con su alcance.**
   Hoy hay cuatro:
   - El cálculo de la cantidad comprada del requerimiento de compra
     (`al_construction_material_request/models/purchase_request.py`). Corrige el
     reparto de OCA cuando una línea de OC consolida varias solicitudes, y afecta a
     todos los requerimientos de compra de la base, no solo a los de obra. Con una
     sola solicitud por línea de OC da el mismo resultado que OCA. También se
     reemplazan los mensajes de OCA en `purchase_request_messages.py`.
   - La cantidad de la línea de OC que sale del requerimiento de compra
     (`_calc_new_qty`, en el mismo archivo; paquete 14 de CREVAL, CR-114). OCA
     compra el total pedido aunque el asistente diga otra cantidad; el reemplazo
     deja la que se escribió y, en una línea existente, suma lo que se agrega.
     Afecta a todos los requerimientos de compra de la base. Sin línea de OC
     llama a `super()`.
   - `invalidatePositionsDependingOnSpread` del evaluador de la hoja de Odoo
     (`al_construction_planner_spreadsheet/static/src/send_to_planner.js`): las
     celdas que dependen de lo que derrama una fórmula de matriz. El original copia
     en cada derrame todas las celdas pendientes y las vuelve a agregar; el
     reemplazo agrega solo las nuevas. Afecta a todas las hojas de cálculo y
     tableros de la base. Programa las mismas celdas; si un rango dependiente ya
     estaba pendiente en parte, recorre también sus dependientes, así que puede
     calcular de más, nunca de menos.
   - `project.task._compute_sale_line` (sale_project) en
     `al_construction_planner_sale/models/project_task.py` (paquete 12 de
     CREVAL, CR-101): para los nodos de nivel de una obra (con nivel de
     plantilla, sin APU y sin padre con APU) no se llama a `super()` y quedan
     sin línea de venta; el resto de tareas, incluidas partidas y subpartidas,
     usa el cálculo de Odoo.
3. **El código que corre en cada movimiento de stock, cada transferencia o cada
   apunte analítico filtra primero lo que es de obra y sale enseguida si no lo
   es.** La suite atiende también ventas, farmacia y punto de venta.
4. **Si dos módulos tocan el mismo cálculo, se coordinan de forma explícita.**
   Ejemplo: el costo del retazo en `_cal_price`
   (`al_construction_planner_mrp/models/remnant.py`) se aparta cuando el costeo
   por pieza (`al_mrp_piece_costing`) está activo.
5. **Aprobaciones.** Conviven dos motores y cada compañía elige el suyo en
   `construction_approval_engine`. Todo cambio en aprobaciones se prueba con los
   dos.

### 7.1. «Ve solo sus obras»: qué cubre

El grupo `al_construction_planner.group_planner_own_sites` limita al usuario a
sus obras: es jefe de proyecto, sigue la obra o está en su equipo (personal del
portal con usuario). Sin el grupo no cambia nada. Siempre quedan a la vista los
registros sin obra, los de proyectos que no son obras y lo que el usuario debe
revisar ahora. Las reglas son globales: se suman a las de multicompañía y a las
de cada rol, no las amplían.

| Módulo | Modelos |
|---|---|
| Núcleo | obras, tareas, planes y sus líneas, avances, metrados y sus medidas, autorizaciones para operar |
| Compras | requerimientos de obra y de compra, con sus líneas (quien lo registró siempre lo ve) |
| Contratas | órdenes de compra y sus líneas, valorizaciones y sus líneas, deductivos, intervenciones, fondos de garantía, resumen de valorizaciones |
| Ventas | contratos, cambios y sus líneas, entregas semanales, hitos por unidad, valorizaciones, metas |
| Contabilidad | líneas del cierre de costos, tareos y sus días, reportes de consumo y sus líneas |

**Un modelo nuevo con obra suma su regla** en `security/own_sites_rules.xml` de
su módulo y su nombre en esta tabla. Quien debe revisar algo de una obra ajena
ve, mientras le toca, lo que ese documento muestra: la obra, sus tareas, su plan,
sus órdenes, sus deductivos y sus cambios. Los demás documentos que se aprueban
(requerimientos, metrados, valorizaciones, tareos, consumos y metas) solo se abren
si son los que revisa: su regla lleva el camino a sus revisiones,
`construction_sites_domain('project_id', 'review_ids')`.

## 8. Registro de decisiones

| Fecha | Decisión | Vertical de origen | Alcance |
|---|---|---|---|
| 15-oct-2026 | Catálogos configurables sobre comportamientos fijos; núcleo y puentes | Mobiliario (paquete 1.7) | Común |
| 16-oct-2026 | Cada función vive en el puente de su operación | Mobiliario (paquete 1.8) | Común |
| 23-oct-2026 | Todo se activa por configuración; se conservan los identificadores externos; grupos en dos ejes | Construcción (`DISENO_CREVAL_v1.0`) | Común |
| 26-oct-2026 | Regla de configuración antes que desarrollo (sección 3) | Las dos | Común |
| 26-oct-2026 | Una misma base puede tener compañías de verticales distintas. Mientras no se resuelvan C-01 y C-02, una base de una sola vertical archiva las etapas de la otra | Las dos | Común |
| 26-oct-2026 | Las casillas de comportamiento del nivel quedan como deuda conocida (D-01) | Las dos | Común |
| 26-oct-2026 | Se retira el campo «Rótulo» del alcance de 6.3: el nombre de la línea de la plantilla es el rótulo | Construcción | Común |
| 31-oct-2026 | La analítica es la nativa de Odoo: el planificador crea planes y cuentas y llena la distribución; sin analítica paralela. Cada nivel de la plantilla indica plan y modo de cuenta (compartida o por obra); mobiliario agrega el plan «Rubro» compartido por familia de tipología (paquete 1.16, M116-05) | Las dos | Común |
| 31-oct-2026 | Construcción: la plantilla puede marcar «APU en cualquier nivel»; etapas, receta, avance y valorización van en el nodo que lleva APU. Perfiles por profundidad (PROF 3 a PROF 6). Especialidad por catálogo compartido. Mobiliario mantiene el nivel fijo (paquete 1.16, M116-11) | Construcción | Común (opción de plantilla) |
| 31-oct-2026 | Las etapas se eligen entre las activas del perfil de la obra; el dato guardado sigue siendo el código. Las ayudas de etapa reciben la obra (paquete 1.16, M116-01; cierra C-02 y C-03) | Las dos | Común |
| 31-oct-2026 | «Requerimiento de obra sin regla» tiene un tercer valor, «Material fuera del plan si la obra no tiene plan». La regla 7.4 (jefe de la obra) da el mismo resultado con la aplicación Aprobaciones que con la validación por niveles (paquete 1.16, M116-03) | Las dos | Común (ajuste por compañía) |
| 31-oct-2026 | La ruta del nivel del requerimiento empieza en el «Primer nivel de la ruta» de la plantilla (por defecto, la unidad de entrega o el primer nivel). El aviso de modalidad de «Asignar contrata» sale solo con «Personal propio» guardado en la partida (paquete 1.16, M116-04 y M116-06) | Las dos | Común |
| 01-nov-2026 | Analítica por nivel: el núcleo crea y enlaza la cuenta de cada tarea según el plan y el modo de su nivel y suma las cuentas de la ruta en `_apply_analytic_rules`; las verticales agregan cuentas con el gancho `_construction_extra_analytic_accounts` (mobiliario: Rubro). El control de compras puede limitarse a «Planes que controla el presupuesto» (paquete 1.16, M116-05, D1 a D3) | Las dos | Común (configuración por plantilla y compañía) |
| 01-nov-2026 | El avance guarda la contrata que lo ejecutó (`construction.task.progress.partner_id` deja de ser un relacionado de la línea del plan: la toma al crearse y no cambia si la línea pierde o cambia de contrata). «Intervenir contrata» baja las líneas intervenidas de la orden a lo ejecutado, deja la línea del plan sin contrata y retiene el fondo; la liquidación final cobra contra el fondo, con nota de crédito del proveedor, los deductivos que superan lo pendiente (CREVAL, CR-20; paquete 1.16, I-13) | Las dos | Común (puente de contratas) |
| 01-nov-2026 | Barra de selección del Cronograma y del Árbol de recursos: el botón toma el nombre de su acción (se cambia con la traducción de la acción) y va en la fila de su grupo (Consultar, Programar, Ejecutar). El Gantt base acepta `group` y `groupLabel` en `extraToolbarButtons`; sin grupos, la barra queda como siempre. Nombres largos: ancho máximo por compañía en Ajustes y clase común `o_cp_wrap_names` en las vistas del planificador. Las ayudas del núcleo hablan de producción en taller; las que nombran la orden de fabricación van en el puente de Fabricación (paquetes 1.15 y 1.16, M115-01 a 03, M116-08; CREVAL, CR-25 y CR-26) | Las dos | Común |
| 01-nov-2026 | Etapa actual de cada ambiente: el núcleo la guarda en la tarea (estado de los ambientes que miden, etapas del catálogo en orden) y la recalcula con un método explícito desde el control de las líneas, las etapas del ambiente y los campos que declara cada puente (`_construction_current_stage_trigger_fields`). Una etapa sin contratas ni personal propio se da por terminada con los módulos producidos (fabricación) o con avance en una etapa siguiente. La carga semanal usa la semana de la obra (la de la liquidación) y los días hábiles de la compañía, y compara lo planificado con los avances validados (paquetes 1.15 y 1.16, M115-04 a 06, M116-02, M116-07) | Las dos | Común; Pendiente, Medido y Entregado solo con el perfil que mide ambientes |
| 01-nov-2026 | Hojas de trabajo (paquete 1.16, etapa 4): el perfil dice qué hoja abre la obra (`construction_spreadsheet_kind`; sin perfil, el puente de mobiliario sigue con su maestro), sin condiciones por código de perfil. Las dos hojas leen las columnas por su clave: pestaña oculta `_CLAVES` con `=COLUMN(<pestaña>!<encabezado>)` (la hoja de Odoo 19 no tiene notas ni rangos con nombre); al enviar, el encabezado se reemplaza por la clave y los dos importadores la aceptan. Pestaña ERRORES común (hoja, fila, columna, mensaje, tipo, «Ir»); cada vertical entrega sus filas (`_construction_validate_budget`, `_construction_validate_furniture`). Convención común: amarillo el dato, gris la fórmula; producto «nombre · unidad · código». La barra de la hoja muestra todos los menús raíz: un solo menú «Planificación de obra» con opciones visibles según el tipo de hoja. |
| 01-nov-2026 | Grupo ML «Mueble completo» (`full`) en el núcleo y `ML_COUNTED` (bajo, alto y completo) para todo lo que suma ML de la obra: closets, baños, lavanderías y ductos cuentan para la instalación y limpieza por ML y para el control de alcance (M116-10). En la hoja de trabajo, toda escritura masiva va agrupada en un comando que un complemento de la hoja despacha en una sola revisión (cada dispatch suelto es una revisión al servidor), y la plantilla del maestro se arma por partes (fija y por filas) para ampliar una hoja abierta con las mismas fórmulas y listas. |
| 01-nov-2026 | Estado de la hoja de trabajo en `documents.document` (borrador, importada, validada, enviada vN, con fecha, versión, mensaje del envío y semáforo de CONTROL), común a las dos hojas; lo escriben «Importar Excel a la hoja», «Validar» y el envío, y lo muestra la ficha de la obra. Las fórmulas de las hojas no usan `REPT` (no existe en la hoja de Odoo 19): los tramos de un texto salen con `TEXTBEFORE` y `TEXTAFTER` (`sheet_migration.first_part`, `second_part`, `last_part`) | Mobiliario (paquete 1.13, M113-11/12) | Común |
| 01-nov-2026 | Las acciones que escriben en una hoja de trabajo guardan antes una copia numerada (`construction_version_before`, común). En la hoja de presupuesto, desde `construction_sheet_layout` 2 el nombre va primero y el código al final (INSUMOS, APU), la receta se elige por nombre en APU_DETALLE y las fórmulas buscan con `XLOOKUP` por la letra de cada columna; las hojas anteriores (0) conservan su orden y «Traer de Odoo» les escribe las fórmulas de ese orden | Construcción (CR-22 g) y mobiliario (M113-08) | Común |
| 04-nov-2026 | La regularización de pedidos sin plan incluye los requerimientos «En aprobación», y un requerimiento «Sin plan» que se aprueba con plan vigente entra a ese plan con la misma regla, con los dos motores (paquete 1.17, M117-10). Las hojas de trabajo no usan `DELETE_CONTENT` para vaciar datos: quita de las listas de valores cada celda ya vacía; se vacía con `clearCells`. Toda importación ignora las pestañas que arma la plantilla o el sistema, y «Restaurar versión» reescribe por clave las columnas de dato (M117-03 y M117-04) | Mobiliario (pruebas del 03-nov) | Común |
| 04-nov-2026 | Inicio lista las obras sin plan con el gancho `project.project._construction_home_extra`, que completa cada puente (paquete 1.17, M117-09). La hoja de planificación guarda su diseño en `sheet_design.py`; el orden en pantalla es independiente del libro de carga y la hoja sigue leyendo por `_CLAVES` (M117-01, M117-02 y M117-23). La categoría de producto puede llevar «Etapa de consumo por defecto», que usa una línea de BOM sin etapa | Mobiliario (pruebas del 03-nov) | Común (gancho y categoría); mobiliario (diseño) |
| 04-nov-2026 | Mobiliario cotiza en una hoja de venta propia, que nace con la cotización sin obra y no entra en el libro de carga. Sus datos pasan a la cotización con un resumen guardado en `sale.order`, que leen el PDF y «Traer la venta»: el servidor no evalúa fórmulas de hojas. Los valores de cálculo son parámetros por compañía, leídos por clave. El tarifario de venta es un catálogo propio, no productos (paquete 1.17, M117-15 a M117-22) | Mobiliario | Mobiliario; el factor de descuento a 6 decimales y la partida de la línea de venta son comunes |
| 04-nov-2026 | La hoja común escribe los lotes grandes con un solo recálculo y `removeRangesFromRules` evita copiar las reglas cuando no hay solape; es un parche sobre la hoja de Odoo para toda la base, con `super()` si hay solape (paquete 1.17, M117-08). Los tipos de mueble y de módulo son un catálogo de mobiliario que conserva el código como dato, igual que las etapas (M117-24). La factura de valorización guarda lo facturado por partida en `construction.valuation.invoiced`, porque una factura de una línea ya no permite leerlo de sus líneas (M117-25). |
| 07-nov-2026 | Rol «Residente de obra» en el portal (paquete 6, entrega 1): valida avances y aprueba requerimientos sin usuario interno. El portal llama a los mismos métodos del escritorio; el control de grupo de `construction.task.progress._check_validator` acepta al residente del portal solo con el contexto `construction_portal_resident_projects` que pone el servicio tras comprobar que es residente de esa obra. El revisor «Residente de la obra» es un campo del requerimiento (`construction_site_resident_id`) que usan las reglas por campo de OCA; la regla «sin regla» toma su revisor del gancho `res.company._construction_site_fallback_field` y Aprobaciones del mismo revisor (`_construction_site_fallback_reviewer`). Validar y aprobar sin señal guardan lo que vio el residente y Odoo lo vuelve a comprobar al recibirlo | Construcción (CREVAL) | Común (portal, requerimiento y Aprobaciones) |
| 07-nov-2026 | Paquete 6, entrega 2: el parte diario es uno por persona, obra y día (`kind = 'member'`), y el residente arma el parte diario de obra (`kind = 'site'`) al «Cerrar el día», que sale en PDF al «Contacto del cliente en obra» de la obra (`construction_client_contact_id`). La solicitud de contrata o cuadrilla es una actividad en la partida (sin modelo nuevo); su estado se lee de la actividad y de la asignación. El cambio pedido por el cliente desde el portal vive en el puente `al_construction_portal_sale`, porque el cambio de obra es del puente de Ventas. Los PDF que se envían desde el portal se crean con el mensaje (`attachments=`): un usuario de portal no puede adjuntar archivos que no vengan del redactor | Construcción (CREVAL) | Común (portal) |
| 07-nov-2026 | Paquete 6, entrega 3: la pestaña Obra del portal toma el avance real y los montos del tablero de obra del escritorio (`construction_board_*`), las fechas de cada partida de las etapas de su ambiente (`construction.space.stage`, como el Cronograma) y los hitos del lector del Gantt de proyectos (`al.gantt.data._read_milestones`). No usa `get_data` del Gantt, que solo admite usuarios internos. El programado a una fecha reparte el monto de cada línea entre los días hábiles de la obra de su etapa. Los montos en el portal se activan por compañía (`construction_portal_show_amounts`); desactivados por defecto | Construcción (CREVAL) | Común (portal) |
| 07-nov-2026 | Paquete 6, entrega 4: los avisos al celular del portal son mensajes de Odoo con el envío web nativo (`mail.push.device`, que también alcanza a usuarios de portal); el celular se registra con el servicio del portal y la configuración por papel vive en `construction.portal.notice.rule`. La entrega en camino la revisa una acción programada que solo mira las ubicaciones de las obras con portal. La caja chica del residente usa `al_l10n_pe_cash_fund` (fondo a nombre de un contacto) con el puente `al_construction_portal_cash_fund`: el comprobante es una factura de proveedor en borrador y la rendición queda en borrador para Contabilidad; no pasa por Gastos ni exige ficha de empleado | Construcción (CREVAL) | Común (portal) |
| 09-nov-2026 | Horario de obra (paquete 1.19, M119-03): un parámetro de la compañía (`construction_site_calendar_id`) apunta a un horario de trabajo nativo que el planificador solo lee; no se asigna a contratos ni a la compañía y no toca la nómina. De él salen la jornada completa (el día más largo), las horas y los jornales por semana, los días equivalentes (horas del día ÷ jornada completa; feriados del horario en 0), los días hábiles de la obra (Cronograma y «Generar plan»), los turnos por día de «Asignar cuadrilla», los jornales ejecutados (un día corto no se redondea) y los parámetros de días y horas de la hoja. «Horas de la jornada» y «Horas por jornal» se calculan desde él y quedan de solo lectura. Vacío, todo funciona como antes | Mobiliario | Común |
| 09-nov-2026 | Hoja de planificación (paquete 1.19, M119-04): las actividades por tipología se escriben en una matriz por etapa padre del perfil («ACT …», nombre del catálogo de etapas); ACTIVIDADES queda oculta y el servidor la arma desde la matriz al validar y enviar, con las celdas escritas y las de ML. El armado por módulo se muestra pero no se envía (lo genera «Generar plan» desde MODULOS). El importador no cambia | Mobiliario | Mobiliario |
| 09-nov-2026 | Presupuesto de mano de obra (paquete 1.19, M119-01): el rendimiento es por persona-día y cada obra tiene su tabla (`construction.project.productivity`, origen inicial, ajustado o medido, con motivo). El núcleo calcula el presupuesto por sub etapa y modalidad (`construction.labor.budget`, `compute_budget`): personas dentro de la banda del rendimiento, persona-días, soles (propio: jornal; contrata: tarifa) y metas por semana. Qué sub etapas lo llevan lo dice el catálogo de etapas (`labor_budget`). La hoja lo reproduce en fórmulas y el envío lo escribe en la obra; «Generar plan» valoriza el personal propio con jornal ÷ rendimiento exigido | Mobiliario | Común (núcleo); hoja de mobiliario |
| 09-nov-2026 | Control semanal de mano de obra (paquete 1.19, M119-02): `construction.labor.weekly.control` en el puente de asistencia compara cada semana el presupuesto de M119-01 con el avance validado, los jornales ejecutados del personal propio y la marcación de las contratas (horas ÷ jornada completa, repartidas por el avance entre sub etapas). Los avisos usan la banda del presupuesto y el presupuesto del avance, no el calendario. Las filas se rehacen; no se escriben a mano | Mobiliario | Común (asistencia de obra) |
| 09-nov-2026 | Tablero de control semanal de instalación (paquete 1.19, M119-05): acción de cliente del puente de asistencia, por obra y centrada en los pisos. La semana programada de cada piso y sub etapa sale del Cronograma (`construction.space.stage`) y el avance de las líneas del plan vigente; la mano de obra, del control semanal. Instalación = sub etapas con presupuesto de mano de obra (catálogo) | Mobiliario | Común (asistencia de obra) |
| 09-nov-2026 | Correcciones del 1.19: el aviso «Exceso de personal» tiene su propia banda (`excess_band`, parámetro `banda_exceso_personal`), separada de la banda del rendimiento que fija las personas y «Sobre el presupuesto». En el tablero de instalación, el avance de las sub etapas de producción sale de las órdenes de fabricación (lo producido repartido entre sus ambientes en su orden); un piso sin orden no cuenta como atrasado | Mobiliario | Común (asistencia de obra) |
| 10-nov-2026 | Paquete 4 de CREVAL: la línea del plan solo cuenta como «con contrata» si tiene una orden de contrata vigente; anular la orden le quita la contrata (o le deja la de otra orden vigente). La intervención recalcula la preliquidación al confirmar, sin confiar en lo que manda el navegador, y del día de la intervención solo vale el avance reportado antes de confirmarla. El envío del libro redondea el costo real por partida como la línea de la cotización (costo a «Product Price», importe a la moneda) y la hoja usa la misma fórmula. Los nodos del árbol se ubican por su código dentro de la obra. Los nombres de nivel no muestran la marca «(Nn)» y los agrupadores por función se ocultan si la plantilla no la tiene o repite un nivel | Construcción | Común (núcleo, contratas, venta, hoja) |
| 10-nov-2026 | Paquete 1.18, entrega 1: la línea del plan guarda un costo de referencia (`price_reference`, costo del maestro al generar) que no reemplaza al costo planificado, que sigue siendo una decisión. «Aplicar costo» admite varios productos en un asistente propio del puente de compras; el de un producto no cambia. El ingreso contratado de la obra cuenta solo contratos con hitos; mientras ninguno los tenga, la orden de venta. El envío de la hoja de planificación admite ganchos antes de enviar (`beforeSendHooks`) | Mobiliario | Común (núcleo, compras, venta, hoja) |
| 10-nov-2026 | Paquete 1.18, entrega 2: los trabajos largos del planificador corren con una acción programada que se dispara al momento (`ir.cron._trigger`) y guardan su avance en el registro (en «Generar plan» de mobiliario: `construction_generate_*` del plan), sin `queue_job`. El pegado del portapapeles en las pestañas de datos de las hojas del planificador lo escribe un complemento común (`paste_blocks.js`): cruza las columnas fijas, nunca pisa una columna calculada y conserva el formato de destino | Mobiliario | Común (hoja); mobiliario |
| 10-nov-2026 | Paquete 5 de CREVAL, entrega 1: la hoja de presupuesto de construcción tiene un uso (`construction_budget_role`: venta con la cotización, planificación con la obra; vacío, la de antes) que decide su menú y qué envío acepta. Al confirmar la cotización de una obra sin contrato nace su contrato de obra en borrador («Venta <cotización>»). El grupo «Presupuestador» abre la hoja de venta y pasa el presupuesto a la cotización sin ser planificador | Construcción | Común (hoja, venta) |
| 10-nov-2026 | Paquete 7 de CREVAL: los indicadores de la obra (venta, costo y margen a hoy, avance físico y valorizado, mes, cierre, CPI y SPI) se calculan en un solo método del puente de ventas (`project.project._construction_indicators`), que usan la ficha de la obra y la cartera del Inicio; el costo ejecutado y el ingreso salen de la analítica de la obra por el tipo de la cuenta, sin los prefijos excluidos de la compañía. La cartera vive en el Inicio del núcleo y pide los indicadores a un gancho (`_work_indicators`); sin el puente de ventas queda la tabla de planes. Los indicadores del mes en curso se guardan en la obra y se marcan para recalcular al confirmar una valorización, publicar un asiento con la analítica de la obra o aprobar una meta. Cada pendiente del Inicio tiene un área (`_pending_areas`, por clave); el que no la declara cae en «Otros». La estrella es el favorito nativo del proyecto | Construcción (CREVAL) | Común (núcleo, venta) |
| 10-nov-2026 | Paquete 5 de CREVAL, pendientes: la vista previa con huella de «Traer la venta» (comparar, diálogo y `_HUELLA`) pasa de mobiliario a la hoja base (`bring_preview.js`) y la usa también la hoja de planificación de obra por partidas; mobiliario la importa de ahí. La hoja de presupuesto registra sus formatos en `formats` del libro (antes se ignoraban). PRESUPUESTO tiene la plantilla 3 (orden del presupuestador, APU por nombre, especialidad calculada); las claves de columna no cambian | Construcción | Común (hoja); mobiliario |
| 10-nov-2026 | Paquete 5 de CREVAL, últimos pendientes. Plantilla 4 de la hoja de presupuesto: INSUMOS elige el producto del maestro por nombre (lista en LISTAS, que renuevan «Traer de Odoo» y «Traer la venta») y un complemento de la hoja (`product_pick.js`) llena la fila al elegir; los datos siguen siendo datos, sin fórmulas en sus columnas. «Traer de Odoo» decide qué columnas no escribe por la plantilla de la hoja (`calculated`), no por la fórmula de la fila 2. El envío desde la hoja de planificación (`site_plan`) guarda los APU como recetas de la obra y no toca la cotización: la partida pasa antes a una copia del APU vendido (`construction_sold_copy`, receta de la cotización que la creación de niveles no reapunta). CONTROL de la hoja de planificación compara también con el plan de Odoo («Actualizar CONTROL con el plan de Odoo») | Construcción | Común (hoja); puente de ventas |
| 11-nov-2026 | La ampliación de la hoja de mobiliario (M113-05) evalúa el libro una sola vez, al final: entre `deferEvaluation` y `resumeEvaluation` el plugin de evaluación de la hoja no evalúa al cerrar cada comando o lote, y al cerrar evalúa una vez todo lo pendiente. Es un parche sobre la hoja de Odoo para toda la base; fuera de esa ventana llama a `super()` y la hoja se evalúa como siempre. Las tablas y las tablas dinámicas que crecen van en el lote que cierra la ampliación, porque `UPDATE_TABLE` también recalcula el libro entero; una tabla que ya creció al escribir debajo de ella no se toca. Con 1,650 filas, de unos 105 s a unos 48 s | Mobiliario | Común (hoja); mobiliario |
| 11-nov-2026 | Importar a la hoja de mobiliario usa la misma ventana: ampliar, escribir, parámetros, OBRA y grupos por piso se evalúan juntos una vez (las ventanas se anidan). Al reemplazar, los grupos se quitan dentro de la ventana; al agregar, antes, porque la última fila con datos se lee evaluada. Los grupos leen los pisos como se escribieron (`groupTreeByFloor` con `written`). El evaluador de la hoja reemplaza `invalidatePositionsDependingOnSpread` (sección 7). «Nombre del módulo (calc.)» de PIEZAS y BOM toma el nombre de la lista de su tipología en _LISTAS en vez de un `FILTER` de MODULOS: la hoja de Odoo evalúa las dos ramas de `IF`, y las filas vacías también pagaban el `FILTER`. Recálculo completo con 1,650 filas: de unos 15 s a unos 6 s; importar 1,500 filas en la hoja ya ampliada: de unos 30 s a unos 18 s | Mobiliario | Común (hoja); mobiliario |
| 11-nov-2026 | Las filas de resumen por piso de ARBOL (M113-08, punto 4) son filas de la plantilla: agrupar reacomoda las celdas escritas (sin fórmulas, sin filas vacías) y deja libre la fila de encima de cada piso; quitar los grupos borra solo el texto del resumen. Sin insertar ni borrar filas, la hoja no se recalcula entera. Si la plantilla no alcanza, inserta como antes; los resúmenes insertados de hojas anteriores se borran al quitar los grupos. Importar 1,500 filas en la hoja ya ampliada: de unos 18 s a unos 7 s | Mobiliario | Mobiliario |
| 11-nov-2026 | Paquete 1.20, M120-07: seis funciones más del perfil de vertical, con el mismo mecanismo que Control, Avance y Metrado (campo del perfil, grupo implicado en «Usuario interno», interruptor en Ajustes y fila en «Aplicar a la compañía»). Ocultan menús en `_visible_menu_ids` y no por el campo «Grupos» del menú, porque los grupos de un menú se suman y la función no debe abrirle una opción a quien no tiene su rol. Sin configurar, todo se ve (P4): la migración deja los grupos activos. Ajustes manda a un bloque plegado «Funciones de otras verticales» lo que el perfil de la compañía no usa y otro perfil sí | Las dos | Común |
| 12-nov-2026 | Paquete 1.20, M120-01 a M120-06 y M120-08. El menú se ordena por momento: el núcleo declara las carpetas (`MOMENT_FOLDERS`) y cada puente reubica y renombra sus menús en `load_menus` (`_construction_moment_moves`, `_construction_moment_names`), sin cambiar xmlid; una carpeta sin opciones visibles no aparece. Las columnas que nombran un nivel salen de la plantilla de la obra, pasada por contexto a las subvistas (`construction_level_functions`); las etapas del Cronograma, del perfil de la obra más las registradas; los tipos de recurso, del perfil (texto con espacios para las expresiones de vista). Lo de mueble de la actividad y de Ajustes vive en vistas del puente de mobiliario (D-02). La cabecera del plan agrupa sus acciones en «Programar» y «Ejecutar»: cada módulo las declara en `_construction_header_actions` y un widget las muestra | Las dos | Común |
| 12-nov-2026 | Paquete 1.21: el despacho a obra en dos pasos es configuración nativa (tránsito, tipo Salida con guía, recepción y regla de empuje que respeta `location_final_id`). «Procesar» solo manda la salida al tránsito cuando el destino por defecto del tipo de despacho es un tránsito, con la obra como ubicación final; la recepción encadenada copia el encabezado (`_construction_chain_header_fields`, que amplía cada puente). «Recibido en obra» cuenta solo lo que entra a la obra; lo que va al tránsito cuenta como despachado | Las dos | Común (requerimiento de obra, portal) |
| 16-nov-2026 | Endurecimiento del portal de obra tras su auditoría de seguridad: asignar el PIN y desbloquear el ingreso por QR piden permiso de escritura sobre el personal del portal (son métodos públicos); el ingreso con usuario y clave no emite token a un usuario con verificación en dos pasos (entra con el QR y su PIN); la recepción confirma hasta lo enviado; quien solo es contrata recibe en su parte diario solo su empresa y sus avances; el tipo de las fotos se lee del contenido (JPG, PNG o WebP, hasta 10 por registro); un dato mal formado del celular responde 422, no 500. Lo reportado por partida se consulta de una vez (`_reported_qty_map`) | Las dos | Común (portal) |
| 16-nov-2026 | Requerimiento de obra, controles en el servidor: fuera del borrador las líneas (`LOCKED_FIELDS`, alta y baja) solo las cambian Logística o el sistema (`sudo`), y el estado solo da los pasos de `_construction_user_transitions` para quien no es Logística. Ninguno de los dos depende del contexto, porque un contexto lo puede enviar el cliente (`skip_validation_check` de OCA solo protege el encabezado). Un puente que deba escribir líneas de un requerimiento ya enviado lo hace con `sudo` tras comprobar el acceso, como el residente del portal al aprobar otra cantidad. «Hecho» lo escribe el sistema | Las dos | Común (requerimiento de obra) |
| 16-nov-2026 | Valorización de contrata, controles en el servidor: el estado solo da los pasos de `_construction_supervisor_steps` (más «presentar») para las personas; «Aprobada», «Pagada» y la vuelta a «Presentada» tras un rechazo los escribe el sistema con `sudo`. Las líneas las arma el sistema: las personas solo escriben `_construction_user_fields` (decisiones y motivos). El deductivo lo mueve su valorización con `sudo`; el contexto `construction_deduction_sync` deja de existir. Regla general de la suite: un control que protege dinero o lo aprobado no se apoya en un contexto ni en la vista, porque ambos los decide el cliente | Las dos | Común (contratas) |
| 16-nov-2026 | Marcas del servidor: un contexto lo puede enviar el cliente en cualquier llamada, así que una marca de contexto que abre una aprobación o un control vale solo si es un objeto del servidor comparado por identidad (`EXCEED_CHECKED`, `FROM_PROCUREMENT` y `SKIP_RECIPE_AUTHORIZATION` en `al_construction_planner/models/common.py`; `APPROVAL_GRANTED` en el puente de Aprobaciones). Las usan la OC (presupuesto), la OF, la receta real y el paso a «aprobado» del requerimiento y del plan. | Las dos | Común (núcleo y puentes) |
| 16-nov-2026 | El resultado de un control lo escribe el sistema: el estado y las cifras del exceso de la OF y de la OC, la validación del avance (`VALIDATION_FIELDS`), «Autorizado por» de la receta real, los enlaces de la reposición a planta, «Descontado en» del material extra y el saldo del pedido de accesorios solo eran de lectura en la vista. Ahora `write` los rechaza si no viene del sistema (`sudo` tras la comprobación del método de acción). Un campo de solo lectura en la vista no protege nada | Las dos | Común (núcleo y puentes) |
| 16-nov-2026 | `construction_plan_force` y `construction_progress_force` son marcas del servidor (`PLAN_FORCE`, `PROGRESS_FORCE`): los asistentes y el sistema las ponen para escribir líneas de un plan aprobado o mover un avance validado; enviadas por el cliente no valen. El estado del plan, para quien no planifica: Ejecución solo de «Aprobado» a «En ejecución» (`_construction_state_step_allowed`); cerrar y volver a borrador, quien aprueba planes; cancelar uno vigente, el grupo de la compañía; «Reemplazado» y el rechazo de una revisión, el sistema | Las dos | Común (núcleo y puentes) |
| 16-nov-2026 | Ruta del ingreso, controles en el servidor: el estado de la valorización al cliente y de la entrega semanal lo escriben sus acciones con `sudo` tras su comprobación (una escritura directa se rechaza); el cambio de obra solo admite descartar y retomar, y «Aprobado» lo escribe «Aprobar». Lo confirmado por el cliente no cambia después de la conformidad | Las dos | Común (ventas) |
| 17-nov-2026 | Paquete 1.22, etapa 1: el portal de obra sigue el perfil de vertical de la obra. El servicio calcula las funciones activas (`construction.portal.service._portal_features`: perfil de la obra; sin él, el de la compañía; sin ninguno, todas) porque la persona del portal no tiene los grupos de las funciones; cada función se liga a un campo del perfil en `_portal_feature_fields`, que amplían los puentes, y un servicio de una función apagada responde con su mensaje (`_portal_require`). Esto vale por obra: a diferencia de los menús del escritorio (C-01), no depende de grupos de toda la base. El celular recibe los nombres de los niveles de la plantilla y los niveles superiores de cada línea, y los puentes amplían la aplicación por `window.ObraPortal` (mosaicos, pantallas, acciones y botones de grupo) sin tocarla | Las dos | Común (portal) |
| 17-nov-2026 | Paquete 1.22, M122-03: el motivo del re-trabajo es un catálogo por compañía (`construction.portal.reason`, ahora en el núcleo con el uso «Re-trabajo»; el portal suma sus usos). El avance, el registro de excesos y la línea de liquidación guardan `rework_reason_id`; la selección anterior queda para lo que aún la escribe y se traduce al catálogo. Cada perfil trae sus motivos (`rework_reason_names`) y la compañía los recibe al aplicarlo si no tiene ninguno | Las dos | Común (núcleo, contratas, portal) |
| 17-nov-2026 | Paquete 1.22, etapa 2: las funciones de campo de mobiliario del portal (recepción de módulos por departamento, reposición a planta, medición de ambientes, avance por sub etapa y avance de la contrata por departamento) viven en `al_construction_portal_furniture`. Son funciones del perfil, apagadas por defecto y encendidas en el perfil Mobiliario. La medición acepta al personal del portal de la obra solo con una marca del servidor (`PORTAL_MEASURE`). Las sub etapas de instalación son las etapas de campo del perfil que no consume la orden de fabricación | Mobiliario | Mobiliario (puente del portal) |
| 17-nov-2026 | Paquete 1.22, anexo (D1 y D2 del 1.17): la valorización por hitos que lleva una partida a su 100 % toma el total de su línea en la orden menos lo ya valorizado, si la diferencia con sus hitos es de redondeo. Cuando la partida tiene dos líneas en la orden, el hito de cada unidad se parte: lo que ya estaba queda en la línea original y la diferencia va en otra parte del mismo hito en la línea más reciente (`part_sale_line_id`; negativa en un deductivo). Sin `construction_partida` en las líneas nada cambia | Mobiliario | Común (ventas) |
| 20-nov-2026 | Paquete 1.24: el requerimiento de obra pide por tipo del nivel con etapas. El tipo no es un catálogo del núcleo: lo da la vertical con el gancho `project.task._construction_space_types` (mobiliario responde con la familia de la tipología) y, si ninguna lo da, el selector no aparece. La elección se guarda como lista de claves y cada línea traída guarda su tipo; con tipos, la analítica de la línea son las cuentas que comparten todas sus líneas del plan (obra y Rubro). La orientación «?» de cada nivel es un campo de la plantilla de niveles (`request_hint`), con texto por defecto según la función. En los selectores del alcance la tarea se nombra con su camino por contexto (`construction_scope_path`); su nombre no cambia. El formulario del requerimiento ya no tiene pestañas: una vista heredada que se ancle en ellas necesita migrar su ancla antes de actualizar (`al_construction_planner_purchase/migrations/30.20261120`) | Mobiliario | Común (núcleo, requerimiento con plan, requerimiento de obra); el tipo, mobiliario |
| 24-nov-2026 | Paquete 8 de CREVAL, CR-67 y CR-68: un día de obra se guarda en la tarea con la hora de entrada (o de salida) del horario de obra, en la zona horaria del contacto de la compañía (sin ella, la del horario de obra, la del horario de la compañía o la del usuario; un día sin horario, 08:00 y 17:00). Las ayudas son de la compañía (`_construction_site_datetime`, `_construction_site_date`, `_construction_site_day_bounds`); todo el que escribe o lee como día una fecha de tarea las usa: la acumulación del cronograma, la fecha de necesidad, «Cambiar fechas» y «tareas del día» del portal. Las fechas de la pestaña PLAN van primero a las etapas del cronograma de la partida (`construction.space.stage._fit_to_dates`: días hábiles en partes iguales, en el orden del catálogo) y de ahí suben a la partida y a sus títulos | Construcción (CREVAL) | Común (núcleo, ventas, portal) |
| 24-nov-2026 | Paquete 8 de CREVAL, CR-66, CR-69 a CR-71. Al confirmar una cotización cuyo proyecto es una obra sin orden de venta del contrato vigente, la obra toma esa orden; una vigente no se reemplaza. La hoja de planificación trae los títulos de la venta desde la ruta guardada en cada línea de la cotización (`construction_budget_path`); el servidor sigue sin leer hojas. «Etapas del cronograma», «Nivel de obra» de la tarea y «Agrupar por» del requerimiento desde el plan toman los nombres de la plantilla de niveles. La compañía de los asistentes del plan es la del plan o, sin plan, la activa, y «Toda la obra» sigue a la «Selección» | Construcción (CREVAL) | Común (núcleo, ventas, compras, hoja) |
| 27-nov-2026 | Paquete 1.25: el pedido a producción es un documento, el requerimiento de fabricación (`construction.manufacturing.request`, RQF por compañía), en el puente de Fabricación y común a las dos verticales. Su número viaja con una referencia nativa (`stock.reference`) que el asistente agrega a las órdenes y a sus movimientos después de crearlas, para que Odoo conserve la referencia propia de cada orden; Odoo la pasa sola a la orden de corte y a las transferencias. La orden de corte hija lleva el requerimiento pero no cuenta en su estado. El jefe de producción recibe una actividad por requerimiento. El plan de recursos se nombra «número · vN · obra»; las pantallas que ya muestran la obra piden el nombre corto con el contexto `construction_plan_short_name` | Mobiliario | Común (núcleo y puente de Fabricación) |
| 29-nov-2026 | Paquete 9 de CREVAL, entrega 1: el cierre del devengado vive en un puente propio (`al_construction_planner_account`, aplicación «Costos de obra») y ningún módulo compartido cambia. Su función del perfil (`feature_accrual`, apagada) usa el mecanismo del 1.20 desde el puente, extendiendo con `super()` las filas de «Diferencias» y «Aplicar a la compañía» y la aplicación del perfil. El alcance por puesto (`construction.accrual.scope`, por `hr.job`) es el único mecanismo de alcance del módulo y se aplica en el servidor: menús en `load_menus` (caché por usuario, no por grupos), obras e importes en cada pantalla; las personas solo leen sus documentos y las acciones escriben con `sudo` tras comprobarlo. El periodo es uno por compañía y mes con el día de corte de la compañía; el avance al corte se guarda por obra y periodo, siempre por cantidad validada (se lee la obra con esa regla en un registro en memoria, sin tocar la suya), con los indicadores a la fecha de corte para el Inicio. Entran al cierre las obras en ejecución con contrato y la función encendida en su perfil o el de su compañía | Construcción (CREVAL) | Común (puente de contabilidad) |
| 29-nov-2026 | Paquete 9 de CREVAL, entrega 2: el cierre del devengado se reparte en puentes de combinación que se instalan solos (personal, inventario, contratas y portal), para que «Costos de obra» no exija nómina, inventario ni contratas. Cada documento del cierre (tareo de obra, reporte de consumo) usa la validación por niveles con reglas de datos (coordinador = responsable de la obra; RR. HH. o gerencia por grupo); OCA revisa primero la secuencia más alta. Los asientos del cierre llevan su periodo y su origen; lo calculado por el sistema se revierte el primer día del mes siguiente con la reversión programada de Odoo (`construction_accrual_reversal`), y anular no modifica asientos validados: los revierte con un contraasiento. Cada fuente de costo llega al «Cierre de costos del mes» por el gancho `_accrual_cost_sources` y deja líneas del cierre (`construction.accrual.cost.line`) de las que leen el Inicio y los reportes. El costo «a hoy» de la obra (`_construction_accounting_amounts`, con `super()`) no baja por esas reversiones mientras el cierre siguiente siga en borrador. El portal suma la función por `_portal_feature_fields` y sus pantallas por `window.ObraPortal` | Construcción (CREVAL) | Común (puentes de contabilidad del planificador) |
| 29-nov-2026 | Paquete 9 de CREVAL, entrega 3: el ingreso de cada obra se reconoce a lo largo del tiempo por el avance al corte (método de producto, NIIF 15) en un cierre de ingresos por obra y periodo; su asiento sale por diferencia contra la posición del contrato del cierre anterior (activo, valorizaciones por facturar, pasivo y provisión por contrato oneroso), así el periodo siguiente corrige solo. La factura al cliente sigue en su cuenta de ingreso. Cerrar el periodo exige cada obra contabilizada o excluida con motivo. La cuenta del contrato y la ficha de costos de la obra son una pantalla transitoria que lee lo guardado; el real contable de la línea del plan es un campo aparte que no toca el «Real» operativo ni el control de excesos | Construcción (CREVAL) | Común (puente de contabilidad del planificador) |
| 29-nov-2026 | Paquete 9 de CREVAL, tarjetas sobre las listas: las listas de «Costos de obra» usan una sola vista `accrual_dashboard_list` (componente sobre `ListRenderer`) con el patrón del tablero de Compras (`purchase_dashboard_list`), pero sin sus defectos: las cifras se piden con el dominio de la lista (menú y búsqueda), solo cuando cambia; la tarjeta agrega su filtro sin borrar los demás; sin datos se ve «—»; los importes respetan el alcance por puesto. Cada modelo hereda `construction.accrual.dashboard.mixin` y declara sus tarjetas en `_accrual_dashboard_cards`; la situación de la aprobación por niveles («Por aprobar: …») sale del nombre de la definición pendiente con la secuencia más alta | Construcción (CREVAL) | Común (puentes de contabilidad del planificador) |
| 30-nov-2026 | Paquete 10 de CREVAL, CR-91: el cierre de ingresos lee el costo contable de la obra en el momento del cálculo (`_accrual_cost_indicators`), no el guardado en el avance al corte; «Pasar al cierre de ingresos» vuelve a guardar los indicadores del avance (`_accrual_refresh_indicators`), que siguen siendo la única fuente del Inicio y de la Cuenta del contrato. La revisión la hace el puesto con «Revisa el cierre de ingresos» (casilla nueva de «Alcance por puesto»), con permisos del sistema. Los pasos entre roles del periodo se avisan con actividades en el periodo (`_accrual_handoff`), dirigidas a los usuarios de los puestos con la casilla del paso, que se cierran solas al terminar | Construcción (CREVAL) | Común (puente de contabilidad del planificador) |
| 30-nov-2026 | Paquete 10 de CREVAL, entrega 2 (CR-84 y CR-73): catálogo de partidas en el núcleo (`construction.partida`, sub-especialidad `construction.partida.group`, alias `construction.partida.alias`) detrás de la función del perfil «Catálogo de partidas», que nace apagada y vale para toda la base. El código del catálogo sale del prefijo de la cuenta de la especialidad (`construction_prefix`), nunca del ítem del presupuesto; cada nivel de la plantilla dice qué nivel del catálogo es (`construction_catalog_role`), y su plan recibe la cuenta que crea el sistema. «pto» = «und» es configuración de unidades (mismo factor), no código. La tarea guarda partida del catálogo e ítem en campos propios y, con el nivel en «Catálogo» o «Mixto», usa la cuenta del catálogo. La línea de venta guarda su partida del catálogo aparte; `construction_partida` (mobiliario) no cambia. El paso al catálogo reescribe la analítica de toda la base por `analytic_distribution` y por los many2one a cuentas analíticas, cambiando solo la cuenta del nivel en cada clave. La hoja de presupuesto (plantilla 5) agrega sus columnas al final para no mover fórmulas. El permiso del catálogo lo sincroniza «Alcance por puesto» | Construcción (CREVAL) | Común (núcleo, venta, hoja, contabilidad del planificador) |
| 30-nov-2026 | Paquete 10 de CREVAL, entrega 3: el cambio de obra que nace de un consumo no tiene aprobación propia; lo aprueba el sistema (`env.su`) cuando el consumo termina su validación por niveles, y `action_approve` del cambio admite esa llamada. El tareo y el consumo usan `_tier_validation_manual_config = True`: un solo juego de botones propios, la validación por niveles sigue decidiendo quién y en qué orden. El costo del consumo se lee del promedio ponderado móvil de las entradas a la ubicación de la obra (Odoo 19 no valoriza las transferencias internas y `stock.move.standard_price` es el costo actual: se usa el costo del producto en la fecha del movimiento). El ingreso previsto por día del Cronograma valorizado es un método del puente de ventas (`_construction_revenue_by_day`) | Construcción (CREVAL) | Común (puentes de contabilidad, venta) |
| 01-dic-2026 | Paquete 10 de CREVAL, CR-79: las líneas de precio del contrato desde la venta y su reparto a partidas son modelos propios del puente de ventas (`construction.contract.sale.price`, `construction.contract.sale.allocation`), encendidos con la función «Catálogo de partidas»; las líneas por tipología no cambian. El cierre de ingresos lee el reparto por `env.get(...)`, sin depender del puente. |
| 01-dic-2026 | Paquete 11 de CREVAL: la venta enlazada a una obra no crea otra (`_timesheet_service_generation` fija la obra en las líneas «Crea una obra» antes de `super()`); la venta que crea obra exige código y nombre únicos al confirmar y al solicitar aprobación (gancho neutro `_sale_approval_check_request` en `al_sale_approval`). |
| 02-dic-2026 | Paquete 12 de CREVAL: los nodos de nivel de una obra no llevan línea de venta (ni la heredan de la obra ni de su padre); la partida es el nodo con APU más alto con su línea (`project.task._construction_partida_by_line`). El precio y el costo que salen de las capas de la cotización se redondean a «Product Price». Con «Redondear globalmente» el total sin impuestos sigue la regla de Odoo (Σ cantidad × precio), que puede diferir en céntimos de la suma de subtotales | Construcción (CREVAL) | Común (puente de ventas) |
| 02-dic-2026 | Paquete 1.26: con «Orden de corte global por requerimiento» (por compañía, apagado), el requerimiento pide su material por etapa y tiene una sola orden de corte, sin lista de materiales, cuyas salidas son los paquetes de piezas existentes; las órdenes de armado se confirman con su abastecimiento en espera (`stock.move.construction_supply_hold`) y la regla de fabricación enlaza las piezas con la orden global. Corte y armado salen de las plantas del catálogo de etapas. El mueble del requerimiento lleva sus piezas, su armado y su costo; el despiece entra por Excel y el complementario es una orden de corte con aprobación. La vertical solo agrega los lotes de sus módulos (`_before_assembly_close`) | Mobiliario | Común (puente de Fabricación) |
| 07-dic-2026 | Paquete 1.23, M123-04: el pegado por bloques común (`paste_blocks.js`) admite un gancho por hoja abierta (`pasteHooks`, clave: los `getters` del modelo). La vertical que lo registra decide ampliar, guardar versión y avisar, y con gancho el `ClipboardPlugin` no comprueba los paneles inmovilizados del pegado que escribe el plugin. Sin gancho (construcción), el pegado no cambia. Mobiliario lo registra en sus dos hojas | Mobiliario | Común (hoja de trabajo) |
| 07-dic-2026 | Paquete 1.23, M123-12: en el común, «Ver filas» de Traer muestra el valor anterior y el nuevo (`changeLabel`), `norm` se exporta, e «Ir» de ERRORES lleva a la celda con un enlace propio `construction-cell://<hoja>/<col>/<fila>` (`urlRegistry`). Sirve igual a construcción y a mobiliario | Mobiliario | Común (hoja de trabajo) |
| 07-dic-2026 | Paquete 1.27, M127-08: la fabricación en bloque del 1.26 sale del puente de Fabricación a `al_construction_planner_mrp_furniture` (depende del puente y de la vertical de mobiliario, no se instala solo); el requerimiento del 1.25 se queda en el puente. Los identificadores se trasladan con una migración del puente (`ir_model_data`, sin mover filas). El interruptor `construction_global_order` pasa a «Fabricación en bloque» y oculta sus menús en `load_web_menus` según la compañía activa; el perfil «Mobiliario» lo prende. Ganchos nuevos en el puente: `mrp.production._construction_cut_starts_with_excess()` y `construction.manufacturing.request._construction_title_suffix()`. Planchas enteras y retazos se quedan en `_mrp_request` | Mobiliario | Común (puente de Fabricación) |
| 07-dic-2026 | Paquete 1.27, M127-07: el árbol de recursos del núcleo filtra por tipo de ambiente con el gancho `_construction_space_types()` (sin tipos, el bloque no aparece); con el filtro, las acciones reciben solo los ambientes de esos tipos (`get_selection_spaces`) y `construction_selection_space_types` en el contexto. `plural_label()` en `common.py` | Mobiliario | Común (núcleo) |
| 07-dic-2026 | Paquete 1.27, entrega 2: el requerimiento de fabricación en bloque tiene estado de análisis aparte del documento; el desvío se mide al aprobar con la política «Exceso en producción» del plan y el control de la orden (`_excess_rows`). «Solo alerta» nunca pide aprobación, con ningún motor. Con «Aprobación adicional» y el motor Aprobaciones, la solicitud usa la ruta del documento «Orden de fabricación» (puente `al_construction_planner_mrp_furniture_approvals`, se instala solo). Lo aprobado no se vuelve a pedir en el corte (`_cut_excess_preapproved`) | Mobiliario | Mobiliario (fabricación en bloque) |
| 07-dic-2026 | Paquete 1.27, entrega 3: lo real del requerimiento puede venir del despiece o de un registro a mano desde la orden impresa (`real_source`); manda el último. Las piezas del despiece pueden quedar sin mueble: su costo se reparte en proporción al plan | Mobiliario | Mobiliario (fabricación en bloque) |
| 07-dic-2026 | Paquete 1.27, entrega 4: el Inicio tiene un gancho genérico de franjas por obra (`construction.planner.home._work_bands`); el núcleo no aporta ninguna. El tablero de requerimientos por etapa es una acción del puente de mobiliario y reemplaza al menú del 1.25 solo en la compañía con «Tablero por etapa» | Núcleo (gancho) · Mobiliario | Todas (gancho) · Mobiliario (tablero) |
| 10-dic-2026 | Paquete 13 de CREVAL: las líneas de venta con «Rol en la obra» distinto de Partida son el pie del presupuesto: la lista de la cotización las oculta (parche de `SectionAndNoteListRenderer`) y no las suma en las secciones; el pie se muestra en un bloque propio y se imprime con una plantilla heredada de la cotización, usada solo si hay partidas del libro o pie. El pie no se asigna a partidas: el reparto de ingresos lo prorratea por costo directo con la regla de la obra. Las hojas nuevas toman sus filas del parámetro de la compañía «Filas de la hoja de trabajo» (600) en las dos verticales | Construcción (CREVAL) | Común (puente de ventas, hoja de trabajo) |
| 11-dic-2026 | Paquete 1.28, M128-11 y M128-13: el árbol de recursos del núcleo tiene dos ganchos neutros, `construction.resource.plan._tree_node_marks(tasks)` (marcas por nodo, `{id: [rótulo]}`) y `_selection_marks_text(spaces)` (texto del resumen de la selección); el núcleo no aporta ninguno y mobiliario marca «En OF». El asistente de requerimiento del puente de Fabricación nombra los ambientes con `project.task._construction_space_label()` (departamento · ambiente · tipología, en las dos verticales) y, sin líneas, deja el botón deshabilitado. El Inicio del núcleo carga en diferido: el cliente pide `get_home_data(defer=True)` y aparte `get_home_pending` y `get_home_bands`; sin `defer` todo llega junto, como antes. Saldo y avance de la obra solo se calculan para la tabla de planes (sin indicadores). `_progress_amounts` decide «por horas» una vez por unidad y el reparto diario del puente de ventas calcula los días hábiles una vez por tramo: mismas cifras | Mobiliario | Común (núcleo, puente de Fabricación, puente de ventas) |
| 11-dic-2026 | Paquete 1.28, M128-03: quien confirma una orden de fabricación con el exceso ya aprobado pasa `construction_excess_preapproved=True` en el contexto; el puente de Aprobaciones de Fabricación entonces no publica el aviso «no empieza / no se termina hasta que se apruebe el exceso». Quien pasa la clave anota la aprobación enseguida | Mobiliario | Común (puente de Aprobaciones de Fabricación) |
| 12-dic-2026 | Paquete 1.29, M129-05: los contadores y saldos de contrata de la orden de compra se calculan con `sudo()` y solo si la orden usa condiciones de contrata; en las demás valen cero sin leer nada. Abrir deductivos, adelantos o pagos sigue con los permisos del usuario. Ningún motor de aprobación de la suite interviene en la orden de compra | Las dos | Común (puente de subcontratas) |
| 12-dic-2026 | Paquete 1.29, M129-06: el selector «Plan:» del Cronograma deja de ser un `<select>` nativo y pasa a un desplegable propio: cerrado dice «obra · plan · versión · estado» (hasta 600 px, con el texto completo al pasar el cursor) y abierto busca por obra o número de plan. El rótulo de la obra sale del campo del plan, no del código | Las dos | Núcleo |
| 12-dic-2026 | Paquete 1.30, M130-01 y M130-02: cinco partes de la planificación (Alcance, Tiempo, Costo, Materiales, Mano de obra) por elemento (el nivel con función «ambiente») con tres estados; el núcleo las calcula del plan y del cronograma y cada puente o vertical completa con `_construction_planning_element_states`. La compañía elige las partes exigidas para operar (Alcance siempre; por defecto Alcance, Costo y Materiales, lo que ya se exigía) y una obra opera con menos por una solicitud aprobada (`construction.operation.request`, validación por niveles o Aprobaciones, documento «Operación de la obra»). `_construction_operation_check` es la función de control común; la llama el árbol antes de fabricar | Las dos | Núcleo, Aprobaciones, Ventas, Mobiliario |
| 12-dic-2026 | Paquete 1.30, M130-04: la lista de fabricación dice qué etapa fabrica (`mrp.bom.construction_stage`, puente de fabricación) y `_construction_order_stages` la suma a las de sus líneas, así una lista sin líneas fabrica solo su etapa. El asistente del requerimiento tiene el gancho `_construction_before_emit`; mobiliario lo usa para crear, con la tabla «Fabricación por tipo de mueble» de la compañía, la estructura de la tipología sin receta | Mobiliario | Fabricación, Mobiliario |
| 12-dic-2026 | Paquete 1.30, M130-03: la obra que no exige Costo fabrica sin plan de recursos. El árbol trabaja sin plan con el contexto `construction_tree_project_id` (plan sin guardar de la obra); el asistente y el requerimiento de fabricación aceptan `plan_id` vacío y guardan la autorización; lo que leía el plan sale de `_construction_plan_or_site()`. Sin plan no hay exceso: el análisis solo alerta. Un requerimiento no mezcla elementos con plan y sin plan | Núcleo, Fabricación | Planificador, Fabricación, Mobiliario |
| 12-dic-2026 | Paquete 1.31: el encargado de producción es un dato del almacén (`construction_production_manager_id`), configurado en Manufactura › Configuración › «Plantas de producción»; los administradores de Fabricación escriben solo ese campo. Cada parte del requerimiento global es del encargado de su planta (`_stage_heads`, `_check_stage_operator`); la fecha de una orden suelta y la reposición van al encargado de la planta de la orden, sin tocar el puente ni las reposiciones. Los accesorios de armado se comparan con el plan en el requerimiento y la orden de armado hereda la aprobación por lo que le toca del reparto | Mobiliario | Mobiliario (fabricación en bloque) |
| 12-dic-2026 | Paquete 1.32, M132-01 y M132-02: la tabla de rutas, los tramos, el documento de origen de la solicitud y el motor de la compañía son del módulo genérico `al_approval_route` (OL-TOOLS), sin dependencia del planificador; conserva los nombres técnicos `construction_*`, así que no se movieron datos. Un documento nuevo hereda `approval.route.mixin`; si es de obra, `construction.approval.mixin` y su entrada en `_construction_document_changes()`. La receta real ya no pide autorización | Las dos | `al_approval_route`, puente de Aprobaciones, mobiliario |
| 12-dic-2026 | Paquete 1.32, M132-05 y M132-06: con el motor «Aprobaciones», la valorización de contrata, la meta y el metrado también usan la tabla de rutas. La valorización tiene su tipo «Aprobación de contrata» y el tipo de cambio «Pago repetido o % manual» reemplaza a «Autorizar (jefatura)». El motor de un documento lo escribe solo el sistema | Las dos | Puentes de Aprobaciones (`_approvals_subcontract`, `_approvals_sale`) |
| 14-dic-2026 | Paquete 14 de CREVAL, CR-118: las etapas que se ofrecen en asistentes, tableros y campos «Etapa» salen del perfil de la obra; sin obra, del perfil de la compañía. El catálogo sigue siendo de toda la base (C-01) | Las dos | Núcleo y puentes |
| 14-dic-2026 | Paquete 14 de CREVAL, CR-114, CR-117 y CR-123: «Por ordenar» sale de la cantidad de las órdenes no canceladas, no de la tabla de asignación de OCA. El requerimiento de compra se cierra solo con todo ordenado y confirmado, y se reabre si la orden baja; cerrarlo con saldo es un permiso propio. El servidor exige lo mismo que los botones (`_al_check_state_change`) | Las dos | Requerimiento de obra (todas las compras de la base) |
| 14-dic-2026 | Paquete 14 de CREVAL, CR-115: la compra masiva directa a la obra que entra por el almacén central encadena un traslado hasta la obra. La analítica de la partida va en la recepción o en la entrega final, nunca en las dos (`construction_direct_purchase`) | Las dos | Puente de Compras |
| 14-dic-2026 | Paquete 14 de CREVAL, CR-110: la hoja de planificación de obra es una copia de los datos (JSON) de la hoja de presupuesto, a la que el servidor le pone INICIO, PLAN y CONTROL (`plan_sheet.py`). Si la hoja tiene cambios en revisiones, se copian y el navegador la termina al abrirla (`construction_plan_setup`). La contrata de una partida sale de CONTRATAS y llega a la receta por el contexto `construction_contract_services` | Construcción por partidas | Puentes de hoja de trabajo y de Ventas; gancho en el núcleo |
| 14-dic-2026 | Paquete 14 de CREVAL, CR-111: un título con fechas propias las conserva como marco (`project.task.construction_frame_start` y `_end`); el nodo va del menor al mayor entre su marco y sus hijos. Sin marco, como antes | Las dos | Núcleo |
| 14-dic-2026 | Paquete 14 de CREVAL, CR-120 y CR-124: el revisor de respaldo, la actividad «Aprobar (regla)», la bandeja «Por aprobar» y el filtro «Por revisar» viven en el núcleo y valen para todo documento `construction.*` con validación por niveles. `tier.review.construction_todo` dice qué nivel toca ahora y lo mantiene el sistema; un documento nuevo solo hereda `tier.validation` y `mail.activity.mixin`. Con «Ve solo sus obras» o sin permiso de escritura, lo que sigue a una aprobación lo escribe el sistema (`_construction_reviewing`) | Las dos | Núcleo |
| 14-dic-2026 | Paquete 14 de CREVAL, CR-121: un documento con un solo paso de aprobación hereda `construction.tier.document.mixin`: sin reglas sigue como siempre; con reglas, `_construction_tier_waiting()` dice si todavía no surte efecto y `_construction_tier_approved()` lo aplica. Estos documentos usan reglas por niveles con los dos motores, porque no tienen ruta en la app Aprobaciones | Las dos | Núcleo, contratas, Ventas |
| 14-dic-2026 | Paquete 14 de CREVAL, CR-125: la visibilidad por obra es el grupo «Ve solo sus obras» con reglas globales (`security/own_sites_rules.xml` de cada módulo) que llaman a `res.users.construction_sites_domain()`. Lista en el apartado 7.1 | Las dos | Núcleo y puentes |
| 14-dic-2026 | Paquete 14 de CREVAL, CR-112 y CR-113: plantilla 6 de las hojas de construcción (`SHEET_LAYOUT`). Lo visible (PRESUPUESTO, ARMAR APU, CRONOGRAMA) es de la persona; APU, APU_DETALLE e INSUMOS son calculadas y siguen siendo el contrato con el envío. Las fórmulas de cada pestaña viven una sola vez en su fila plantilla, marcada en `_CLAVES`, y `sheet_rows.js` las repone. La comparación con Odoo la hace el servidor (`construction_sheet_bring`). La predecesora de la hoja es `depend_on_ids`; el envío solo reemplaza las dependencias entre tareas de la hoja | Construcción por partidas | Puentes de hoja de trabajo y de Ventas |
| 14-dic-2026 | Paquete 15 de CREVAL, CR-126: una obra siempre tiene gerente de proyecto (`user_id`). Al crearla sin él toma `res.company.construction_default_manager_id`; reasignarlo es del grupo `group_planner_assign_manager`. Todo documento que pide aprobación llama a `project.project._construction_check_manager()` antes de elegir el motor | Las dos | Núcleo, puentes de Ventas y Compras |
| 14-dic-2026 | Paquete 15 de CREVAL, CR-127: al cambiar el estado de un plan, los requerimientos de obra en borrador toman el vigente (`_construction_refresh_draft_requests`). Desde «Solicitar aprobación» conservan el suyo | Las dos | Puente de Compras |
| 14-dic-2026 | Paquete 15 de CREVAL, CR-128: el asistente de OCA lleva el proveedor en cada línea y se divide en un asistente por proveedor; cada uno sigue el `make_purchase_order` completo (contexto `al_single_supplier`), así las herencias de los puentes valen por solicitud | Las dos | `al_construction_material_request` |
| 14-dic-2026 | Paquete 15 de CREVAL, CR-129: el texto de «Pedir aprobación» del aviso de exceso sale de `_approval_text()`; cada puente pone el de su documento | Las dos | Núcleo y puentes |
| 16-dic-2026 | Paquete 17 de CREVAL: el importe se redondea una sola vez, donde nace, y el comprobante lo copia. La factura de la valorización lleva cantidad 1 × importe y la venta registra lo facturado por `construction.valuation.invoiced` (sobrescrituras de `_prepare_qty_invoiced` y de los importes facturados, con `super()` para lo que no es de valorización). El fondo de garantía es una cuota de la cuenta por cobrar (`construction_guarantee_amount`/`_date`, mismos nombres que en contratas) y la amortización usa la deducción de anticipos nativa. La cotización de obra por partidas totaliza con el importe de cada línea redondeado (`_prepare_base_line_for_taxes_computation`, solo en esas ventas); el ajuste de redondeo de la compañía no cambia | Construcción (CREVAL) | Puentes de Ventas y de subcontratas; portal de caja chica |

## 9. Conflictos abiertos

Tipo: C configuración · D desarrollo · P decisión pendiente.

| ID | Conflicto | Evidencia | Tipo | Estado |
|---|---|---|---|---|
| C-01 | El catálogo de etapas y los interruptores de función son de toda la base, y el perfil es por compañía. En una base con una compañía de construcción y otra de mobiliario, aplicar el perfil de una compañía apaga o enciende funciones (metrado, por ejemplo) para todas | `construction_stage.py` (sin `company_id`); interruptores con `implied_group` sobre `base.group_user` (`res_config_settings.py`); `construction_vertical_profile.py` | D | Etapas: resuelto en el 1.16 (M116-01), se ofrecen por el perfil de la obra. Interruptores de función: abierto; los grupos de Odoo no se separan por compañía. Por redactar |
| C-02 | Las ayudas que eligen la etapa de consumo en obra (`_consumption_code`, `_field_codes`) recorrían todo el catálogo por secuencia. En una base con las dos verticales, un consumo de construcción sin etapa caería en una etapa de mobiliario | `construction_stage.py` | D | Resuelto en el 1.16 (M116-01): las ayudas reciben la obra y buscan entre las etapas de su perfil |
| C-03 | «Generar plan» de mobiliario tenía escritas cuatro etapas (`production`, `assembly`, `installation`, `finishing`). Descartaba sin aviso cualquier otra, entre ellas 2.3 Limpieza | `al_construction_planner_furniture/wizards/plan_generate_wizard.py` | D | Resuelto en el 1.16 (M116-01): toma las etapas del perfil de la obra |
| C-04 | La hoja de cálculo de mobiliario se elige porque el código del perfil no es `construction`. Un tercer perfil recibiría la hoja de mobiliario | `al_construction_planner_spreadsheet_furniture/models/project_project.py` | D | Baja prioridad mientras haya dos perfiles |
| C-05 | Con el puente de mobiliario instalado, toda tipología tiene familia obligatoria (por defecto Cocina) | `al_construction_planner_furniture/models/construction_typology.py` | P | Sin efecto mientras las obras de construcción no usen tipologías: su receta es la plantilla de ejecución |
| C-06 | La industria Constructora no apaga el metrado, que el núcleo enciende al instalarse | `al_industry_construction/data/construction_data.xml`; `planner_groups.xml` | C | Se apaga en Ajustes. Corregir el dato de la industria es opcional |
| C-07 | La plantilla «Construcción por partidas» trae la compra masiva directa a la obra (`purchase_destination = project`). La decisión del 15 y 16-oct-2026 es stock general (requerimiento 1.8, «Decisiones») | `construction_vertical_profile_data.xml` | D menor | Corregir el dato a `general`. Cada obra puede cambiarlo en su propio campo de destino |
| C-08 | El campo «Rótulo» de la línea de plantilla, previsto en `DISENO_CREVAL_v1.0` 6.3, no existe. El nombre de la línea ya es el rótulo en pantallas e impresos (`construction_level_labels.py`; `construction_contract_valuation.py`), y una plantilla propia con sus nombres lo resuelve por configuración | `construction.level.template.line` | — | Cerrado el 26-oct-2026: se retira del alcance de 6.3. Queda por quitar la lectura condicional de `label` en el impreso |

## 10. Deuda conocida

| ID | Deuda | Evidencia | Decisión |
|---|---|---|---|
| D-01 | Casillas de comportamiento del nivel. «Lleva receta», «Se mide con metrado», «Se valoriza o factura», «Lleva etapas» y «Unidad de entrega» se muestran y se exportan, pero el código no las lee; el comportamiento lo decide la función del nivel. Solo «Recibe avance» tiene efecto, en el portal de contratas | `construction_level_template.py`; `al_construction_planner_subcontract/controllers/portal.py` | 26-oct-2026: se dejan y se anotan. No se configuran creyendo que cambian el comportamiento. Con «APU en cualquier nivel» (1.16), el comportamiento lo decide «Lleva APU» de la tarea |
| D-02 | Restos de mobiliario en el núcleo. Ancestros piso, departamento, ambiente, mueble y módulo en tarea y línea; estados del módulo; tipos de unidad; metro lineal en la actividad; dependencias de encimera y electrodomésticos con etapa por defecto `installation`; semana de jueves y pago el sábado como valores por defecto de la compañía; categorías de armado e instalación | `common.py`; `construction_labor.py`; `construction_dependency.py`; `res_company.py` | 12-nov-2026 (1.20, M120-06): se ocultan en construcción; los campos siguen en el modelo. Sus vistas, filtros y ajustes están en el puente de mobiliario. No se agrega más |
| D-03 | Funciones de nivel con nombres de edificio. En construcción, las funciones `group` y `space` llevan nombres de obra | `construction_vertical_profile_data.xml` | Es el diseño de P1. Los requerimientos usan el nombre de pantalla y, entre paréntesis, la función |

## 11. Posibles duplicados de funciones nativas

Los revisa el chat de coherencia con la regla de la sección 3, en las bases
reales. Mientras no se prueben, son hipótesis:

- Dos motores de aprobación: Aprobaciones y validación por niveles.
- Personal de contrata en la asistencia de obra, frente a empleados de tipo
  «Contratista» en el quiosco nativo.
- División entre stock y compra del requerimiento de obra, frente a la regla
  «Tomar del stock y, si no hay, activar otra regla».
- Hitos de cobro del puente de ventas, frente a la facturación basada en
  objetivos.
- Tablero de abastecimiento, frente a reabastecimiento y MPS.
- Informe de precios de compra, frente al análisis de compras.
- Versiones de la hoja de obra, frente al historial de Documentos.

## 12. Mantenimiento de este documento

- Se actualiza en el mismo cambio que lo afecta: una decisión nueva va a la
  sección 8; un conflicto resuelto cambia de estado en la sección 9.
- Lo que no puede contradecir: los principios de la sección 2 y la regla de la
  sección 3. Cambiarlos requiere la aprobación de Vicente.
- No lleva datos de clientes: nombres, cifras, obras ni usuarios. El
  repositorio es público.
