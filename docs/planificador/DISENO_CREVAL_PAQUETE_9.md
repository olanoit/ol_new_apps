# Diseño del paquete 9 de CREVAL · costo e ingreso devengado de la obra

Fuente: «Requerimiento · paquete 9» versión 3 (29-nov-2026), CR-75 a CR-90.
Las cifras y los nombres de las obras de ejemplo no se copian: el repositorio
es público. Manda `ARQUITECTURA_COMUN.md` en lo común.

Estado (30-nov-2026): **entregas 1, 2 y 3 hechas y desplegadas solo en `creval_dev_1`**; falta la aceptación. Las correcciones de la validación del 30-nov van en el paquete 10 ([`DISENO_CREVAL_PAQUETE_10.md`](DISENO_CREVAL_PAQUETE_10.md)).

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

## 4. Entrega 2

### Reparto en puentes de combinación

El requerimiento propone dos módulos. Para que el módulo base siga
instalable sin nómina, inventario ni contratas, la entrega 2 va en puentes
que se instalan solos cuando están sus dos lados (ARQUITECTURA_COMUN, sección
4, «Puentes de combinación»):

| Módulo | Requerimientos | Se instala con |
|---|---|---|
| `al_construction_planner_account` | Diario del cierre, asientos con periodo y origen, reversión automática, CR-87 | — |
| `al_construction_planner_account_hr` | CR-86 (ERP) y CR-75 | portal de obra y tareaje de la planilla |
| `al_construction_planner_account_stock` | CR-76 (ERP) | consumo a costo de la localización y requerimiento de obra |
| `al_construction_planner_account_subcontract` | CR-78 | contratas |
| `al_construction_planner_account_portal` | Mosaicos «Tareo de obra», «Consumo del mes» y «Conteo físico» y contadores de «Mi día» | portal de obra y los puentes anteriores |

### Común

| Qué | Dónde |
|---|---|
| Diario del cierre en la compañía; cada asiento lleva su periodo y su origen | `al_construction_planner_account/models/account_move.py` |
| Lo calculado se contabiliza con fecha de corte y se revierte el primer día del mes siguiente (`_reverse_moves` con fecha futura: Odoo la contabiliza sola ese día); la reversión lleva `construction_accrual_reversal` | `_accrual_create_move` |
| «Volver a borrador» y «Anular el devengo» no modifican asientos validados: los revierten con un contraasiento de la misma fecha y cancelan la reversión programada | `_accrual_cancel_moves` |
| Sección «Aprobaciones de obra» del menú; la ven quienes aprueban tareo, consumo o cambios | `views/menus.xml`, `MENU_RULES` |

### CR-86 · Tareo de obra (`al_construction_planner_account_hr`)

| Qué | Dónde |
|---|---|
| `construction.site.timesheet`: uno por obra y periodo de planilla (semana de la obra o mes, parámetro de la compañía); fecha límite = día de liquidación | `models/site_timesheet.py` |
| Lo arma el sistema: marcación en las sedes de la obra (`hr.attendance`), horas normales hasta las del horario de obra de ese día, el resto en HE 25 % hasta el tope de RR. HH. (`_split_overtime_hours` del tareaje) y HE 35 %; falta en un día con horario sin marcación; reparto por partida del tareo de la cuadrilla | `_accrual_build` |
| Alertas: marcación en otra obra el mismo día, día trabajado sin partida, horas extras sobre el tope de la compañía | idem |
| Pasos: el maestro de obra corrige con motivo y envía; el residente aprueba o devuelve (portal; su papel incluye el del maestro); el coordinador y RR. HH. aprueban con la validación por niveles (reglas de datos: coordinador = responsable de la obra, secuencia 20; RR. HH., secuencia 10); una devolución vuelve al residente con su motivo | `action_send`, `action_resident_approve`, `action_approve`, `action_return` |
| «Aplicar al tareaje»: pasa horas diurnas, horas extras, faltas y tardanzas a los días del tareaje en borrador que cubre el periodo y rehace sus totales | `action_apply` |
| «Aplicar al periodo» del tareaje: con la función encendida, si hay tareos de obra sin aprobar pide motivo y deja aplicar (marca del servidor `UNAPPROVED_CONFIRMED`); apagada, no avisa | `models/hr_tareaje.py` |

### CR-75 · Costo de personal del periodo (`al_construction_planner_account_hr`)

| Qué | Dónde |
|---|---|
| `construction.accrual.labor`, uno por periodo; paso 2 del cierre | `models/accrual_labor.py`, `models/accrual_period.py` |
| Horas aprobadas de los tareos aprobados; calculadas por la marcación después del último tareo aprobado | `_accrual_approved`, `_accrual_compute` |
| Costo por hora: planilla y provisiones del mes ÷ horas marcadas del mes; sin planilla, el del periodo anterior; sin él, `hourly_cost` de la ficha («Costo de la ficha») | `_accrual_rate` |
| Tratamiento por puesto en una tabla del puente (por asistencia, por distribución, fuera de obra) | `construction.accrual.job.treatment` |
| Reparto: tareo de la cuadrilla; el resto por horas ganadas (cantidad validada × horas planificadas ÷ cantidad planificada); sin avance, la obra sin partida y una actividad al residente | `_accrual_split`, `_accrual_earned_hours` |
| Personal por distribución con la base de la compañía (costo directo del periodo por defecto) | `_accrual_distribute` |
| «Publicar»: reclasificación con fecha de corte por persona y cuenta de gasto de la planilla (neto cero por cuenta); devengo con reversión de lo calculado, de lo aprobado sin planilla contabilizada y de la coordinación | `action_publish`, `_accrual_move_lines` |

Pruebas (`tests/test_timesheet_labor.py`, 6): 48 h normales y 2 h al 25 %;
cadena de cuatro aprobaciones con devolución del coordinador al residente;
aviso del tareaje con y sin la función; S/ 4,400 aprobados y S/ 350
calculados; reparto 3,400 · 1,240 · 160; coordinación 10,200 · 5,100 ·
1,700, asiento con reversión el 01/12 y anulación por contraasiento.

### CR-78 · Devengo de contratas (`al_construction_planner_account_subcontract`)

| Qué | Dónde |
|---|---|
| `construction.accrual.contract`, uno por periodo; paso 4 del cierre | `models/accrual_contract.py`, `models/accrual_period.py` |
| Valorizado aprobado: líneas de las valorizaciones aprobadas o pagadas con corte (`period_end`) hasta la fecha de corte | `_accrual_compute` |
| Avance posterior: avances validados, sin re-trabajo, con fecha hasta el corte y sin valorización aprobada, por el precio de la línea de la orden (`_get_service_line` del puente de contratas; conversión de unidad) | `_accrual_after_amounts` |
| Facturado: líneas de factura de proveedor contabilizadas con fecha de factura hasta el corte; sin anticipos (`construction_advance_order_id`, producto de anticipo, `is_downpayment`) | `_accrual_invoiced` |
| «Devengar el periodo»: un asiento con fecha de corte y reversión; positivo a la cuenta de gasto del producto con la analítica de la línea contra facturas por recibir; negativo a gastos pagados por anticipado | `action_post` |
| Aviso de producto con control «cantidades pedidas»; «Devengo nativo de servicios» abre el asistente de Odoo con las órdenes de servicio no de contrata de las obras | `warning`, `action_native_accrual` |

Pruebas (`tests/test_accrual_contract.py`, 3): valorización aprobada al 25/11
más avance del 27/11, asiento con reversión el 01/12 y celda «Contratas»
calculada; factura parcial, facturado de más a gastos pagados por anticipado y
anticipo excluido; sin alcance o sin cuentas no se devenga.

### CR-76 · Consumo de materiales (`al_construction_planner_account_stock`)

| Qué | Dónde |
|---|---|
| `construction.accrual.consumption`, uno por obra y periodo; nace al iniciar el cierre o desde el paso 3 | `models/accrual_consumption.py` |
| Calculado = avance al corte de la partida (CR-88) × planificado − consumido (consumo del plan + reportes aprobados anteriores), limitado por el saldo de la obra sin «Dañados», al costo del producto | `_accrual_build` |
| Se proyectan las líneas de material con abastecimiento Compra o Almacén, fuera de las etapas que consumen en taller y sin «Suministro del cliente» | `_accrual_projectable` |
| «Material sin partida»: existencias de la obra sin línea en el plan; el residente las clasifica (reemplaza, complementa, no es de esta obra) | idem, `_accrual_check_reasons` |
| El residente corrige «Reportado» con motivo sobre la tolerancia (compañía u obra) y da la conformidad; los reemplazos y complementos arman un cambio de obra neto en borrador (positiva por el nuevo, negativa por el saldo del reemplazado) | `_accrual_report`, `action_send`, `_accrual_build_changes` |
| Validación por niveles: coordinador (secuencia 20) y gerencia = jefatura de proyectos (secuencia 10); aprueban varios a la vez | `data/tier_definition_data.xml`, `action_approve` |
| Al aprobarse: transferencia de la ubicación de la obra a su ubicación de consumo, con fecha de corte y la analítica de la partida en cada movimiento (`analytic_distribution` de la localización); después, el ajuste nativo de lo contado | `_accrual_create_moves` |
| La gerencia devuelve un reporte aprobado mientras el periodo esté abierto: se devuelven sus movimientos | `action_return`, `_accrual_undo_moves` |
| Conteo físico: la solicitud nativa sobre los quants de la obra; el residente registra lo contado; consumo por conteo = inicial + ingresos − salidas − contado | `action_request_count`, `_accrual_count_consumption` |
| «Pactado con el cliente» en la línea del plan; el cambio de obra sigue con su aprobación de siempre y, si reemplaza un material pactado sin conformidad, queda marcado y la gerencia recibe una actividad | `models/project_project.py` |
| Paso 3 avisa si el cierre mensual de almacén ya está hecho a la fecha de corte | `_accrual_warehouse_closed` |

Pruebas (`tests/test_consumption.py`, 5): calculado 105 placas (S/ 3,150),
motivo sobre 5 %, dañados y suministro del cliente fuera, solo el residente da
la conformidad; aprobación en grupo del coordinador y la gerencia con
movimientos al 28/11 y la analítica; reemplazo pactado sin conformidad con
aviso y actividad; reemplazo libre sin aviso; conteo 112.

### CR-87 · Cierre de costos del mes (`al_construction_planner_account`)

| Qué | Dónde |
|---|---|
| `construction.accrual.cost.closing`, uno por periodo, estados Borrador, Asientos generados y Cerrado; paso 5 del cierre | `models/accrual_cost.py`, `models/accrual_cost_period.py` |
| «Traer costos»: por obra y fuente, aprobado y calculado, en `construction.accrual.cost.line` (el modelo de líneas del cierre que leerán el Inicio y los reportes) y una fila por obra | `_accrual_bring_costs` |
| Fuentes por gancho `_accrual_cost_sources` con `super()`: base (equipos, caja chica, servicios sin factura, postventa, otros del contador), personal y coordinación (puente de personal), materiales (puente de inventario), contratas (puente de contratas) | idem y `accrual_cost.py` de cada puente |
| Otros costos del contador: «Agregar costo» (estimado, con reversión) y «Reclasificar un apunte de otro centro de costo» (neto cero por cuenta) | `construction.accrual.cost.other` |
| Costos posteriores al corte: comprobantes con la analítica de la obra entre el corte y el fin del mes; «Diferir» los pasa a gastos por devengar el último día del mes y vuelven el primero | `construction.accrual.cost.deferral` |
| «Generar asientos»: uno por tipo en el diario del cierre (equipos, otros costos, reclasificaciones, caja chica por contabilizar, diferimientos y, desde el puente de inventario, el consumo calculado contra la valoración del inventario) | `action_generate`, `_accrual_entry_lines` |
| Solo el contador escribe sus otros costos y qué diferir; lo demás lo escriben los botones | `write` |
| Costo «a hoy» de la obra: con la función encendida, no baja por las reversiones marcadas mientras el cierre de costos del periodo siguiente siga en borrador | `project.project._construction_accounting_amounts` (con `super()`) |
| Paso 6 «Destinos del periodo»: abre el asistente de la localización con el mes, si está instalado | `_accrual_step_destinations` |
| Reporte «Costo devengado por obra y partida» (tabla dinámica, gráfico y lista) | `views/accrual_cost_views.xml` |

Pruebas (`tests/test_cost_closing.py`, 2, más una comprobación en cada
puente): reclasificación de S/ 2,000 neto cero, otro costo estimado,
diferimiento al 30/11 con reversión el 01/12, nadie cambia el cierre a mano;
el costo del 05/12 no baja por la reversión; personal S/ 4,800, contratas con
lo calculado y materiales calculados llegan al cierre.

### Portal (`al_construction_planner_account_portal`)

| Qué | Dónde |
|---|---|
| La función del perfil se suma a las del portal (`_portal_feature_fields`: `accrual` → `feature_accrual`); apagada, el portal no la ve y los servicios la rechazan | `models/portal_service.py` |
| `sync()` con `super()`: tareo del periodo de planilla en curso (maestro y residente) y reporte de consumo del periodo (residente); contadores `accrual_timesheets`, `accrual_consumption` y `accrual_count` | idem |
| Servicios `/accrual/timesheet` (corregir, enviar, aprobar, devolver) y `/accrual/consumption` (guardar, conformidad y envío, conteo), con identificador por envío para no repetirlo sin señal | `controllers/api.py` |
| Mosaicos «Tareo de obra», «Consumo del mes» y «Conteo físico» por `window.ObraPortal.tiles`; tabla en tableta y tarjetas en celular (menos de 700 px); «Mi día» del residente suma dos contadores con borde ámbar | `static/app/accrual.js`, `accrual.css` |

Pruebas (`tests/test_portal_accrual.py`, 3): mosaicos según el perfil y
servicio rechazado con la función apagada; envío del maestro, envío repetido
sin efecto, contador del residente y aprobación solo del residente; consumo
enviado solo por el residente.

## 5. Entrega 3

Todo en `al_construction_planner_account`, salvo dos reportes en los puentes.

### CR-77 · Cierre de ingresos por obra

| Qué | Dónde |
|---|---|
| `construction.accrual.income`, uno por obra y periodo, estados Borrador, Revisado, Contabilizado y Excluido (con motivo); paso 7 con «Calcular el periodo», «Marcar como revisado» y «Contabilizar seleccionados» | `models/accrual_income.py`, `accrual_income_period.py` |
| Ingreso acumulado = avance al corte (CR-88) × precio vigente; facturado sin anticipos; conformado = valorizaciones confirmadas con corte hasta la fecha de corte | `_accrual_amounts`, `_accrual_invoicing`, `_accrual_conformed` |
| Posición: con neto = acumulado − facturado positivo, valorizaciones por facturar = conformado sin factura (hasta el neto) y activo del contrato el resto; con neto negativo, pasivo del contrato | idem |
| Ingreso del periodo = cambio de la posición frente al cierre contabilizado anterior: el asiento sale por diferencia y el periodo siguiente corrige solo. Se informa también el ingreso contable acumulado | idem |
| Contrato oneroso: costo total estimado (EAC de los indicadores al corte) menos precio; la provisión se ajusta por diferencia | `_accrual_move_lines` |
| Controles antes de «Revisado»: avance al corte, cierre de costos cerrado, plan aprobado o en ejecución, sin asientos de la obra en borrador hasta el corte; revisa el jefe de la línea (`group_planner_project_head`) | `_accrual_controls`, `action_review` |
| Diario propio «Ajustes de ingresos por avance» (o el del cierre) y cuentas de la compañía; ajustes del contador compensados contra el activo del contrato | `res.company` |
| Contabilizar deja fijo el avance al corte; volver a borrador revierte con contraasiento | `action_post`, `action_draft` |
| Cerrar el periodo exige cada obra contabilizada o excluida (CR-85, punto 6) | `_accrual_close_blockers` |

### CR-89 y CR-90, punto 2 · Cuenta del contrato y ficha de costos de la obra

Una sola pantalla de consulta (`construction.accrual.site.sheet`, transitoria)
que se arma con lo guardado: indicadores (precio, devengado, facturado,
devengado por facturar con % y días de venta, adelanto por amortizar, meta del
mes siguiente), pestañas «Por periodo», «Por partida» (por su propio precio),
«Costo por fuente» y «Movimientos», alertas y conciliación al liquidar. La
abren el Inicio, «Consulta › Cuenta del contrato» y el botón «Devengado por
facturar» de la ficha de la obra (con semáforo por días de venta). El alcance
del puesto decide qué bloques se llenan.

### CR-82 · Real contable en las líneas del plan

`construction_accounting_actual` y `construction_accounting_difference` en la
línea del plan: apuntes analíticos con la combinación de cuentas de la línea,
en cuentas de gasto, repartidos por planificado entre las líneas que la
comparten. Los recalcula una acción programada diaria (solo con la función
encendida) y los escribe con `PLAN_FORCE`; el «Real» operativo, el
comprometido y el control de excesos no cambian. «Consulta › Real del plan y
real contable».

### CR-90 · Inicio, alertas y reportes

| Qué | Dónde |
|---|---|
| Indicadores del periodo (costo con variación, ingreso y margen, devengado por facturar con obras y días de venta) y tres gráficas en CSS (costo por fuente de seis periodos, devengado/facturado/cobrado, aprobado frente a calculado), todo de las líneas del cierre y de los cierres de ingresos | `models/accrual_home.py`, `static/src/home/` |
| Alertas: CPI bajo, contrato oneroso, tareo vencido, horas sin partida, consumo sobre la tolerancia, conteo pendiente, cambio sin conformidad, contrata facturada de más (cada una si su puente está) | `_accrual_alerts` |
| Reportes: costo devengado por obra y partida, resultado por obra, aprobado frente a calculado, devengado/facturado/cobrado, historial; en los puentes, costo de personal por obra, consumo planificado y ejecutado, cambios de material | vistas de tabla dinámica, gráfico y lista |

Pruebas (`tests/test_delivery3.py`, 6): asiento de S/ 120,000 (70,000 por
facturar y 50,000 de activo) y diciembre con S/ 70,000 al revés; pasivo del
contrato y provisión por contrato oneroso con la obra en rojo; controles,
cierre bloqueado sin cierre de ingresos y exclusión con motivo; devengado por
facturar 9.6 % y S/ 15,000 por valorizar en una partida; real contable
S/ 17,200; indicadores y gráficas del Inicio, ocultos para quien no tiene
alcance.

### Tarjetas sobre las listas (patrón del tablero de Compras)

Las maquetas de «Cierre de ingresos por obra» (m-001) y de las aprobaciones de
obra (m-005, m-014) ponen cifras o estados encima de la lista. Se toma el
patrón de la lista de Compras de Odoo (`purchase_dashboard_list`: componente
sobre `ListRenderer`, cifras de un método del modelo, filtro al pulsar) en una
vista común `accrual_dashboard_list` del módulo base, corrigiendo lo que en
Compras no sirve para el cierre:

| Compras (nativo) | Costos de obra |
|---|---|
| Cifras de todos los registros, sin importar el menú ni la búsqueda | Cifras sobre el dominio de la lista |
| Recalcula al paginar o seleccionar | Recalcula solo si cambia el dominio |
| Pulsar borra la búsqueda de la persona | Pulsar agrega o quita el filtro de la tarjeta |
| Sin datos muestra 100 % | Sin datos muestra «—» |
| Sin alcance | Importes solo si el puesto ve costo o venta |

Tarjetas: ingresos (obras en curso, ingreso del periodo, activo, pasivo,
pérdida esperada), avance al corte (obras, con avances por validar, fijos,
ingreso acumulado), tareo (por enviar, con el residente, por aprobar: yo,
por aplicar, vencidos, con alertas) y consumos (por aprobar: yo, con el
residente, sobre la tolerancia, conteo pendiente, con cambios de material,
reportado). En tareo y consumos la columna de estado dice quién aprueba
ahora, como en las maquetas.

## 6. Diferencias frente al requerimiento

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
| Entrega 2 | Cinco módulos en vez de dos: el base, tres puentes de combinación (personal, inventario, contratas) y el del portal | Cada base instala solo lo que tiene |
| CR-75 | Sin el detalle por persona en el asiento de planilla, la distribución con que llegó la planilla se toma de la boleta (`_l10n_pe_tareaje_distribution` o la del contrato) y las cuentas de sus reglas | El asiento del lote agrupa el gasto sin la persona |
| CR-75 | Horas ganadas de una línea de personal propio que no se mide en horas: proporcionales a su valor planificado | Solo importa la proporción entre líneas |
| CR-75 | La base «Costo directo del periodo» es el costo contable de la obra en el periodo (la analítica), sin el costo de personal que se está calculando | Una sola fuente por cifra |
| CR-86 | El residente puede hacer también el paso del maestro de obra | En el portal, el papel de residente incluye el de capataz |
| CR-76 | ~~El cambio de material se aprueba con la aprobación de siempre del cambio de obra~~ | **Corregido en el paquete 10 (CR-92)**: se aprueba con los niveles del consumo |
| CR-76 | ~~Costo del consumo: el costo del producto en la compañía~~ | **Corregido en el paquete 10 (CR-92)**: promedio ponderado móvil de la ubicación de la obra |
| CR-87 | «Otros costos» son solo los del contador; el resto del costo contable de la obra se ve en sus fuentes | Una cifra no se cuenta dos veces |
| CR-87 | ~~Los días de asistencia posteriores al corte no se difieren todavía~~ | **Corregido en el paquete 10 (CR-96)** |
| CR-87 | ~~Las pruebas de equipos y postventa quedan para la entrega 3~~ | **Hechas en el paquete 10 (CR-97)** |
| Portal | Las pantallas del portal se prueban por servicio, no con un recorrido de pantalla | La aplicación del portal no es el cliente web de Odoo; las capturas las cubren |
| CR-77 | Las pruebas fijan lo facturado y lo conformado con las cifras de los criterios | La lectura de facturas y valorizaciones se separó en dos métodos; la de facturas se verifica en la base de desarrollo |
| CR-77 | La presentación del adelanto neta de la posición queda informativa | Pendiente de la contadora del proyecto |
| CR-89 | El indicador «Devengado por facturar» va en la ficha de la obra, no en la cartera del Inicio del planificador | La cartera es del núcleo y del puente de ventas |
| CR-90 | Las gráficas son de CSS dentro del Inicio, no de la librería de gráficos | Sin dependencias nuevas; los reportes usan las vistas de gráfico nativas |
| CR-90 | ~~La prueba de tiempo con 50 obras no se automatizó~~ | **Hecha en el paquete 10 (CR-97)**: menos de 2 s con 50 obras |
| CR-77 | ~~El cierre de ingresos tomaba el costo guardado en el paso 1~~ | **Defecto corregido en el paquete 10 (CR-91)** |
| CR-77 | ~~Sin la pestaña «Por especialidad»~~ | **Hecha en el paquete 10 (CR-97)**; ingreso y margen por especialidad esperan la asignación de la venta (CR-79) |
| CR-89 | ~~Días de venta con el ritmo plano del contrato~~ | **Corregido en el paquete 10 (CR-93)**: ritmo programado del Cronograma valorizado |
| CR-86 | El residente aprueba el tareo desde su mosaico; «Mi día» lleva el contador que abre la pantalla | La bandeja de «Mi día» no tiene ganchos para sumar pestañas |

## 7. Pruebas (entregas 1, 2 y 3)

Base `test_pe_creval` (tiene `hr`, `account`, el puente de Ventas, asistencia
y portal). Usuarios sin administrador: contador, coordinador, planificador,
RR. HH. Casos: visibilidad con la función apagada y encendida; día de corte
28 (corte 28/11, desde 29/10) y 31 en febrero; avance al corte 40.00 % e
ingreso por proporción; misma cifra con «Avance valorizado»; pendiente que no
cuenta; validado después de cerrar que entra al periodo siguiente; Inicio con
alcance «sus obras» y sin venta; prueba de aislamiento (sin el puente, las
pruebas del puente de Ventas dan lo mismo); recorrido de pantalla del Inicio y
del periodo.

Entregas 2 y 3 (`al_construction_planner_account*/tests`): tareo con horas,
extras, cadena de aprobación y devolución; costo de personal aprobado más
calculado, reparto por cuadrilla y horas ganadas, distribución de la
coordinación y publicación; consumo calculado, motivos, dañados, aprobación
en grupo y movimientos, reemplazo con y sin conformidad, conteo físico;
devengo de contratas; cierre de costos con reclasificación, otros costos,
diferimiento e indicadores sin las reversiones; cierre de ingresos con
asiento por diferencia, contrato oneroso, pasivo, controles y cierre del
periodo; cuenta del contrato; real contable; Inicio; tarjetas de las listas;
recorrido de pantalla del Inicio y del periodo. El paquete 10 suma equipos
propios, postventa y el tiempo del Inicio con 50 obras.

## 8. Tabla final por código

| Código | Commits | Pruebas | Diferencias |
|---|---|---|---|
| CR-83 | `fba47316` | `test_accrual_delivery1` | Sección 6 |
| CR-85 | `fba47316`, `5c2a0e1e` | `test_accrual_delivery1`, `test_delivery3` | Sección 6 |
| CR-88 | `fba47316` | `test_accrual_delivery1` | Sección 6 |
| CR-90 | `fba47316`, `ae84307a`, `560a9e0d`, `26845323` | `test_accrual_delivery1`, `test_delivery3` | Sección 6 |
| CR-86 | `db620add`, `6e1a5e64` | `test_timesheet_labor` | Sección 6 |
| CR-75 | `db620add` | `test_timesheet_labor` | Sección 6 |
| CR-78 | `83f4564e` | puente de contratas | — |
| CR-76 | `7d3a7e62`, `ec7732df` | `test_consumption` | Sección 6 (corregidas en el paquete 10) |
| CR-87 | `5659aedc`, `943abed2` | `test_cost_closing` | Sección 6 |
| Portal | `6ce9ab02`, `21190eba` | puente del portal | Sección 6 |
| CR-77 | `26845323` | `test_delivery3` | Sección 6 |
| CR-89 | `26845323` | `test_delivery3` | Sección 6 |
| CR-82 | `26845323`, `66cbe060` | `test_delivery3` | — |
| Tarjetas | `1c4dfd65`, `751712c5` | `test_delivery3`, `test_consumption`, `test_timesheet_labor` | — |

Versiones al cierre del paquete 9: `al_construction_planner_account`
20261129.12, `_hr` 20261129.6, `_stock` 20261129.6, `_subcontract`
20261129.2, `_portal` 20261129.2.
