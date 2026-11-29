# Diseño del paquete 9 de CREVAL · costo e ingreso devengado de la obra

Fuente: «Requerimiento · paquete 9» versión 3 (29-nov-2026), CR-75 a CR-90.
Las cifras y los nombres de las obras de ejemplo no se copian: el repositorio
es público. Manda `ARQUITECTURA_COMUN.md` en lo común.

Estado: **entrega 1 programada (29-nov-2026)**, versión `20261129.1`; entregas 2 y 3 por diseñar.

## 1. Revisión de configuración

El requerimiento trae su tabla «Revisión de configuración» con las rutas
nativas probadas en la base de desarrollo. Al diseñar se revisó de nuevo el
código (rama 19.0):

- Avance a una fecha: existe (`_construction_physical_values`,
  `_construction_validated_qty` del puente de Ventas), pero no se guarda por
  periodo y depende de la regla de la obra.
- Indicadores a una fecha: existen (`_construction_indicators`); la cartera
  guarda solo los del mes en curso (`construction_indicators_cache`).
- Funciones del perfil: el mecanismo existe (`FEATURES` del perfil, grupo
  implicado, `_construction_feature_menus`), pero la lista `FEATURES` es fija
  en el núcleo: el puente agrega su función por herencia de
  `_get_deviations`, `_get_apply_changes` y `action_apply`, con `super()`.
- Coordinador de la obra: no hay un campo propio; se usa el de «sus obras»
  del núcleo (`_construction_supervised_domain`: responsable o supervisores).

Ninguna ruta cumple lo pedido sin desarrollo.

## 2. Ubicación (ARQUITECTURA_COMUN, sección 4)

| Módulo | Capa | Depende de |
|---|---|---|
| `al_construction_planner_account` | Puente de contabilidad del planificador, común | `al_construction_planner_sale`, `account`, `hr` (entrega 1). Las entregas 2 y 3 suman asistencia, contratas, consumo a costo y nómina. Licencia LGPL-3, como el planificador (`scripts/areas.py`) |
| `al_construction_planner_account_portal` | Puente de combinación (se instala solo) | el anterior y `al_construction_portal` (entrega 2) |

Regla de aislamiento [D, 29-nov]: ningún módulo existente cambia. Todo va por
herencia con `super()`; con la función apagada, el código del puente sale
enseguida.

## 3. Entrega 1 · CR-83, CR-85, CR-88 y la base del CR-90

### CR-83 · Aplicación, función del perfil y alcance por puesto

| Qué | Dónde (propuesto) |
|---|---|
| Función «Cierre del devengado»: `feature_accrual` en el perfil (apagada), grupo `group_planner_feature_accrual`, interruptor en Ajustes (`group_construction_accrual`, implicado en «Usuario interno») y filas en «Diferencias» y «Aplicar a la compañía» | `models/vertical_profile.py`, `models/res_config_settings.py` |
| Aplicar el perfil: tras `super()`, `base.group_user._apply_group` / `_remove_group` del grupo de la función | `vertical_profile.py` (`action_apply`) |
| App «Costos de obra» con icono propio (SVG y PNG 256 px) y carpeta «Costos» bajo `menu_planner_root`, secuencia 37 (después de Contratas, antes de Ingresos 40) | `views/menus.xml`, `static/description/icon.*` |
| Visibilidad: `_construction_feature_menus` (función, por grupo) más una regla por opción según la fila del puesto (`MENU_RULES`). El alcance se aplica en `load_menus`, que Odoo guarda en caché por usuario, y no en `_visible_menu_ids`, que la guarda por grupos: dos personas con los mismos grupos y puestos distintos verían el mismo menú. Cambiar una fila de alcance limpia la caché. Sin fila, nada; administrador del planificador o del sistema, todo | `models/ir_ui_menu.py` |
| Alcance por puesto: `construction.accrual.scope` (compañía, puesto `hr.job`, obras propias o todas, ve cantidades / costos / venta / asientos, aprueba tareo / consumo / cambios / cierres). Único por compañía y puesto | `models/accrual_scope.py` |
| El puesto de la persona: `res.users.employee_id.job_id` de la compañía activa | mismo archivo (`_accrual_scope_for`) |

Seguridad: los usuarios leen; toda escritura pasa por acciones que comprueban
el alcance en el servidor y escriben con `sudo` (regla del 16-nov-2026: un
control no se apoya en la vista ni en el contexto).

### CR-85 · Periodo de cierre

| Qué | Dónde (propuesto) |
|---|---|
| Día de corte en la compañía (1 a 31; 31 = fin de mes; por defecto 31). En meses cortos, el último día | `models/res_company.py` |
| `construction.accrual.period`: compañía, mes, fecha de corte, desde (día siguiente al corte anterior), estados Abierto / En cierre / Cerrado, `mail.thread` | `models/accrual_period.py` |
| «Cambiar la fecha de corte» con motivo (asistente, queda en el historial) | `wizards/` |
| Pasos del cierre: ocho filas fijas del módulo; en la entrega 1 solo el paso 1 opera, los demás quedan «Pendiente» | `accrual_period.py` |
| Estado por obra: filas guardadas y rehechas al iniciar y al calcular; en la entrega 1 solo la columna Avance | `construction.accrual.site.status` |
| Cerrar: gancho `_accrual_close_blockers()` (entrega 1: avance al corte calculado en cada obra; entrega 3 suma el cierre de ingresos). Al cerrar se crea el periodo siguiente | `accrual_period.py` |
| Reabrir: alcance «cierres», grupo de facturación de Contabilidad y motivo | `accrual_period.py` |

### CR-88 · Avance al corte

| Qué | Dónde (propuesto) |
|---|---|
| `construction.accrual.progress` (obra y periodo) con líneas por partida: presupuestado, validado, avance, precio, peso, avance anterior, ingreso acumulado, pendientes y enlace a sus reportes | `models/accrual_progress.py` |
| Regla fija «Cantidad validada»: se llama a `_construction_partida_progress` del puente de Ventas con la obra leída en un registro en memoria (`project.new({'construction_progress_source': 'qty'}, origin=obra)`). No hay sobrescritura y la obra conserva su regla | `models/accrual_progress.py` |
| Cantidad validada hasta el corte sin re-trabajos: `_construction_validated_qty` (sin duplicar la fórmula) | lectura |
| Ingreso acumulado = avance × precio vigente (`_construction_sale_total`); gastos generales, utilidad y descuento en proporción | `accrual_progress.py` |
| Pendientes: avances «Reportado» con fecha hasta el corte | idem |
| Indicadores a la fecha de corte (`_construction_indicators`) guardados en el avance, para que el Inicio no recalcule | idem |
| Recalcular hasta que el cierre de ingresos esté contabilizado (entrega 3) o el periodo cerrado | idem |

La regla de inclusión sale sola: el avance se guarda al calcular y queda fijo
al cerrar; lo validado después entra en el periodo siguiente.

### CR-90 (base) · Inicio

Acción de cliente OWL (la única vista propia): periodo en curso con los ocho
pasos y el siguiente, «Por hacer (míos)» (en la entrega 1: avances por
validar antes del corte) y «Estado de las obras» (de los indicadores
guardados en el avance al corte; sin calcular, de la cartera). Datos de
`construction.accrual.home.get_data()` con el alcance aplicado en el
servidor. Indicadores del periodo, gráficas, reportes y ficha de costos de la
obra van en la entrega 3.

### Lo implementado, archivo por archivo

| Archivo | Qué |
|---|---|
| `models/res_company.py` | Día de corte, fecha de corte de un mes, interruptor de Ajustes |
| `models/vertical_profile.py` | Función del perfil, filas de «Diferencias» y «Aplicar a la compañía», aplicar el grupo |
| `models/accrual_scope.py` | Alcance por puesto y lectura del alcance de una persona |
| `models/accrual_period.py` | Periodo, pasos (`_accrual_available_codes` y `_accrual_step_<código>` para las entregas siguientes), estado por obra, cerrar, reabrir y cambiar la fecha de corte |
| `models/accrual_progress.py` | Avance al corte por obra y partida, pendientes, respaldo y lista con el alcance |
| `models/accrual_home.py` | Datos del Inicio con el alcance aplicado; pendientes por clave (`_accrual_todo_domains`) |
| `models/ir_ui_menu.py` | Menús por función y por alcance |
| `wizards/accrual_reason_wizard.py` | Motivo de reabrir y de cambiar la fecha de corte |
| `static/src/home/` | Inicio (OWL) |
| `static/description/icon.svg` y `icon.png` | Icono propio: fondo morado, tres barras, línea ámbar y corte punteado |

Ganchos para las entregas siguientes: `_accrual_on_start`, `_accrual_close_blockers`,
`_accrual_status_values`, `_accrual_available_codes`, `_accrual_step_values` y
`_accrual_todo_domains`, todos con `super()`.

Pruebas (`tests/test_accrual_delivery1.py`, 12 en `test_pe_creval`, en verde):
fechas del periodo (corte 28/11 desde 29/10; día 31 en febrero), solo cierra
quien tiene el alcance y nadie escribe el periodo directo, cambio de fecha con
motivo, cierre bloqueado por la obra sin avance, avance fijo al cerrar,
validado después de cerrar que entra en diciembre, reabrir con contabilidad,
avance al corte 40.00 % e ingreso S/ 500,000 (criterio 1 del CR-88), la misma
cifra con «Avance valorizado» (criterio 2), pendiente que no cuenta
(criterio 3), menús por alcance y con la función apagada, filas del perfil,
Inicio del contador y del coordinador (sus obras, sin venta), lista de avances
con el alcance y prueba de pantalla del Inicio y del periodo. Aislamiento: con
el puente instalado, las 22 pruebas de `al_construction_planner_sale` y 18 de
la suite (valorización por avance y paquete 7) siguen en verde.

## 4. Entregas 2 y 3

Por diseñar al cerrar la entrega 1: CR-86, CR-75, CR-76, CR-78 y CR-87
(entrega 2, con el puente del portal) y CR-77, CR-89, CR-82 y el resto del
CR-90 (entrega 3).

## 5. Diferencias frente al requerimiento (provisionales)

| Código | Diferencia | Motivo |
|---|---|---|
| CR-90 | El umbral de CPI del punto rojo es «Índices en ámbar desde» de la compañía (ya existe) | Leer antes que crear un parámetro nuevo |
| CR-90 | En la entrega 1, la fila de «Estado de las obras» abre el avance al corte de la obra; la ficha de costos llega en la entrega 3 | Orden de entregas |
| CR-88 | Si una partida no tiene contratas ni personal propio en una sola unidad, el avance sale valorizado, como hoy en `_construction_partida_progress` | Sin driver no hay cantidad que validar |
| CR-83 | «Coordinador de la obra» = responsable o supervisor de obra del proyecto | No existe otro campo |
| CR-85 | Entran al cierre las obras en ejecución con orden de venta del contrato y la función encendida en su perfil (o en el de su compañía) | Sin contrato no hay ingreso que devengar; las obras de otra vertical no cambian |
| CR-85 | En la entrega 1 el periodo se cierra con el avance al corte de cada obra; el control del cierre de ingresos (criterio 4) llega con el CR-77 | Orden de entregas |
| CR-85 | Al cerrar, el avance de cada obra queda fijo; al reabrir, vuelve a recalcularse | El CR-77 lo dejará fijo al contabilizar el cierre de ingresos |
| CR-85 | Para el avance no hay «calculado por el sistema»: la celda va en verde «Validado» o en ámbar con los avances por validar | El avance siempre es lo validado |
| CR-83 | El Inicio, el cierre y la consulta se ven según la fila del puesto; el grupo de contabilidad solo se pide para reabrir | Un solo mecanismo de alcance |

## 6. Pruebas previstas (entrega 1)

Base `test_pe_creval` (tiene `hr`, `account`, el puente de Ventas, asistencia
y portal). Usuarios sin administrador: contador, coordinador, planificador,
RR. HH. Casos: visibilidad con la función apagada y encendida; día de corte
28 (corte 28/11, desde 29/10) y 31 en febrero; avance al corte 40.00 % e
ingreso por proporción; misma cifra con «Avance valorizado»; pendiente que no
cuenta; validado después de cerrar que entra al periodo siguiente; Inicio con
alcance «sus obras» y sin venta; prueba de aislamiento (sin el puente, las
pruebas del puente de Ventas dan lo mismo); recorrido de pantalla del Inicio y
del periodo.
