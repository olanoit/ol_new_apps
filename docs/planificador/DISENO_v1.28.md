# Diseño del paquete 1.28 · Correcciones del pedido de material para corte

Requerimiento: paquete 1.28, «Correcciones del pedido de material para corte:
del requerimiento de fabricación al corte» (11-dic-2026). El PDF no se sube al
repositorio porque trae datos del cliente.

Vertical de mobiliario. Casi todo vive en `al_construction_planner_mrp_furniture`.
Hay tres excepciones:

- la aprobación en la orden de corte va en el puente con Aprobaciones de
  Fabricación, `al_construction_planner_mrp_furniture_approvals` (M128-03);
- el asistente del puente de Fabricación, en `al_construction_planner_mrp`
  (M128-11);
- el rendimiento de «Inicio» del núcleo (M128-13).

Construcción por partidas no cambia.

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M128-01, M128-03 y M128-06 | Programada (adccc901) |
| 2 | M128-02 y M128-07 | Programada (7604a05f) |
| 3 | M128-04, M128-05, M128-08 y M128-09 | Programada (acfb9723) |
| 4 | M128-10 a M128-13 | Programada (6bc331a0) |

## 1. Entrega 1 · fechas y aprobación

### M128-01 · Fecha pedida en la entrega y en los avisos

- **Inicio previsto del corte.** `_cut_start_moment(date)` da el inicio
  previsto de la orden de corte global:
  - si la fecha es hoy o ya pasó, ahora;
  - si es un día futuro, la primera hora de trabajo de ese día en el
    calendario de la compañía (las 8:00 si no hay calendario), en la zona
    horaria de quien pide.
- **Fecha de la entrega.** Odoo fecha la entrega de componentes con el inicio
  de la orden. Aun así, `_schedule_cut_pickings` fija explícitamente la fecha
  programada de la entrega de corte, para no depender de la regla de
  abastecimiento.
- **Vencimiento de los avisos.** `_schedule(..., date=)` vence el aviso el día
  pedido; si ese día ya pasó, vence hoy (`_activity_day`). Solo usan la fecha
  «Preparar material» y «Iniciar corte». El desvío y los faltantes siguen
  venciendo el día en que se generan.
- **Lo que no cambia.** La fecha confirmada de la orden
  (`construction_date_confirmed`) y el inicio real del corte, que se registra
  al pulsar «Iniciar corte».

### M128-03 · Aprobación del desvío

- **Dónde se aprobó.** El campo nuevo `analysis_approved_in` guarda si el
  desvío se aprobó en la vista o en Aprobaciones. Lo llena
  `_analysis_set_approved(..., channel=)`, y el puente con Aprobaciones pasa
  `channel='approvals'`.
- **Ventana de pedido.** El gancho `_cut_dialog_excess(rows)` separa lo
  cubierto por la aprobación de lo que subió después, comparando cada producto
  con `qty_approved`.
  - Lo cubierto se resume en una sola línea verde: quién, cuándo, dónde y
    cuántos materiales, con «Ver versus», que cierra la ventana y abre la
    pestaña Versus.
  - Solo se avisa material por material lo que subió después de aprobar.
- **Orden de corte.** El gancho nuevo `_cut_mark_preapproved(cut)` reemplaza
  la escritura directa del estado. El puente con Aprobaciones lo extiende:
  rehace la comparación de la orden y escribe estos campos con los datos del
  análisis:
  - `construction_excess_approved_by`;
  - `construction_excess_approved_date`;
  - `construction_excess_approved_amount`, igual a
    `construction_excess_amount`.

  Así, el recálculo de `_construction_refresh_versus` al terminar el corte
  compara contra ese monto y deja la orden «aprobada» mientras el exceso no
  crezca.
- **Línea de tiempo.** La aprobación pasa a ser un evento
  (`construction.manufacturing.request.event`), además del mensaje del
  historial. El texto depende del caso:
  - sin desvío, «Aprobó el requerimiento»;
  - aprobado en la vista, «Aprobó el desvío»;
  - aprobado en Aprobaciones, «Aprobó el desvío en Aprobaciones».

  En los tres casos el puesto es el de quien aprueba.

### M128-06 · Fecha propuesta

- **Fecha propuesta.** `_proposed_cut_date(needed)` propone la fecha de
  necesidad si no pasó. Si pasó, propone el día hábil siguiente según
  `resource.calendar._works_on_date` del calendario de la compañía.
- **Datos para el aviso.** La ventana recibe `needed_date` y `late`. El aviso
  ámbar se arma en el cliente, porque depende de la fecha que el usuario elija
  en ese momento.
- **Pie de la ventana.** Dice para qué día recibe el almacén «Preparar
  material».

## 2. Entrega 2 · lo que ve y decide el jefe de planta

### M128-02 · Desvío de tableros en planchas enteras

- **Plan de comparación.** `_compare_plan(product, plan_qty)` devuelve el plan
  redondeado con `_construction_whole_qty` cuando el tablero se entrega en
  planchas enteras (`_construction_is_whole(company, 'production')`). En los
  demás casos devuelve el plan exacto.
- **Desvío por material.** `_excess_rows` mide el exceso contra el plan de
  comparación:
  - descuenta del exceso el redondeo;
  - calcula la tolerancia sobre las planchas.

  `_excess_rows` alimenta el aviso, el contador, la ventana de aprobación, la
  solicitud de Aprobaciones y el registro de excesos.
- **Versus.** `_versus` devuelve dos campos nuevos, `plan_whole` y
  `diff_whole`. Con ellos calcula el desvío y «sobre la tolerancia». El total
  en soles sigue comparando contra el plan exacto.
- **Pantallas.**
  - La grilla del versus muestra «N en planchas» bajo el plan y la diferencia
    en planchas («+1 plancha», «igual»).
  - El material del registro muestra la diferencia, el plan y el plan en
    planchas.
  - El pie del análisis cuenta «Sobre la tolerancia» con la misma regla.
- **Casilla apagada.** Si se apaga «Aplicar en el despacho a producción», todo
  vuelve a la regla anterior.

### M128-07 · Stock a la vista

- **Ventana de pedido.** `_cut_stock_data` da el stock libre de cada material
  en la ubicación de existencias del almacén del corte.
  - Stock libre = `stock.quant._get_available_quantity`, es decir, existencias
    menos lo reservado.
  - Los tableros en planchas enteras se comparan pedidos en planchas.
  - Los materiales incompletos van en una tabla (pedido, disponible, falta);
    los completos, en una sola línea.
  - El pedido sale igual.
- **«Preparar material».** `_construction_move_available(move)` calcula el
  disponible de cada fila: lo libre en el origen de la entrega más lo ya
  reservado para ese movimiento, en su unidad.
  - Sin stock suficiente, la casilla queda deshabilitada.
  - «Falta» propone entregar lo que hay.
  - Arriba aparece el aviso «N materiales no tienen stock suficiente en
    <almacén>».
  - `action_prepare_move` rechaza en el servidor marcar más de lo disponible,
    así que la pantalla nunca deja stock negativo.
  - Lo que falta sigue con el aviso de faltantes al jefe de planta, como
    antes.
- **Permisos.** No cambian: el almacenero entrega y el jefe de planta solo ve.

## 3. Entrega 3 · ventanas, pie y tablero

### M128-04 · Registro a mano

- **Cabecera.** Con «Registrar a mano» disponible, la cabecera muestra dos
  botones con texto, «Cargar despiece» y «Registrar a mano». El «▾» se quita.
- **Pie.** Durante el registro, el pie lleva «Terminar registro» y el panel ya
  no lo muestra. Como el pie está fijo, el botón se ve en cualquier posición
  del desplazamiento.
- **Totales en vivo.** En análisis, cada cantidad que se confirma recalcula el
  pie (Plan, Real, Desvío y Sobre la tolerancia) con `get_versus`.

### M128-05 · Ventana «Enviar a aprobación»

- **Título.** Es el mismo rótulo del botón más la obra, el piso y el tipo.
- **Regla.** `get_analysis_dialog_data` devuelve `rule`, la regla en una línea
  con lo que pasa al aprobar. Se quitan las tres tarjetas.
- **Tabla.** `excess_rows` da los materiales sobre la tolerancia con plan, real,
  diferencia y desvío. Usa las unidades y los decimales del versus y el plan
  en planchas de M128-02.
- **Espera.** Con la solicitud enviada, `pending_info` dice dónde y quién
  aprueba:
  - en la vista, «En esta vista: lo aprueba …», con la hora del envío;
  - con el puente de Aprobaciones, «En Aprobaciones · tramo N de M: <quién> ·
    enviado <día hh:mm>», con «Ver solicitud».

  El tramo y los aprobadores salen de `construction_current_step`,
  `construction_step_count` y `construction_todo` de la solicitud. No se cambia
  la ruta ni el motor.

### M128-08 · Botón del paso y línea de tiempo

- **Botón del paso.** El botón principal y el del pie muestran la acción del
  paso en curso:
  - «Pedir material para corte»;
  - «Ver entrega», que abre «Preparar material» con la entrega pendiente
    (`delivery_id`);
  - «Ver corte»;
  - «Ver piezas»;
  - «Ver armado».

  Si el paso no tiene acción, no hay botón. Ya no se ve un botón desactivado
  de otro paso.
- **Evento resumido.** «Envió el requerimiento a aprobación del desvío» se
  escribe en una línea: «N materiales sobre la tolerancia · +X %». La lista
  completa queda en el historial (chatter).
- **«ver detalle».** Los eventos con materiales guardan el versus del momento
  en el campo nuevo `rows` (Json) de `construction.manufacturing.request.event`.
  «ver detalle» lo despliega bajo el evento.
- **Día, hora y puesto.** Cada evento lleva día, hora y puesto («vie 11/12
  10:54 · Jefe de planta de producción»). El puesto sale de la ficha del
  empleado (`job_title` o el puesto) y, sin ficha, del grupo del usuario.

### M128-09 · Tablero, inicio y 1041 px

- **Tarjeta.** El desvío va en su propia línea, con el punto a la izquierda.
  Bajo 1280 px, la tarjeta reduce el relleno y el tamaño del título, que ya no
  se parte a media palabra.
- **Inicio.** Usa los nombres del tablero en seis columnas: «Análisis», «Corte ·
  por pedir», «Corte · esperando material», «Corte · cortando», «Despacho de
  piezas» y «Armado». La columna sale de `board_stage` (`_home_column`). Las
  columnas son `minmax(0, 1fr)` y no hay desplazamiento horizontal.
- **Vista de trabajo.** Los botones de segmento y de cabecera no parten el
  texto, y la cabecera del panel pasa a una segunda línea si no cabe.

## 4. Entrega 4 · textos, asistente y rendimiento

### M128-10 · «Plan»

El módulo trae `i18n/es.po` con «Plan» → «Plan». En Odoo 19, `_t` busca primero
la traducción del módulo y solo después la global. Antes tomaba «Planificar»
de `web_gantt` y `hr_work_entry_enterprise`. Se revisaron todos los textos JS y
XML del módulo contra los `es`, `es_419` y `es_PE` de todos los módulos
instalables, y «Plan» es el único que se leía distinto.

### M128-11 · Asistente con ambientes ya en una orden (puente de Fabricación)

- **Botón y aviso.** Sin líneas, «Crear requerimiento de fabricación» queda
  deshabilitado. El aviso lista cada ambiente con su orden («Los N ambientes
  elegidos ya están en una orden de fabricación. No hay nada nuevo que pedir.
  Ya en una OF: …») y ofrece «Ver órdenes», con `busy_production_ids` y
  `action_view_busy_orders`.
- **Etiquetas.** `project.task._construction_space_label()` da «401 · Cocina ·
  COCINA07». La usan el aviso y, con el contexto `construction_space_label`,
  las etiquetas de la selección. En construcción por partidas queda solo el
  nombre.
- **Árbol de recursos.** El núcleo suma dos ganchos neutros,
  `_tree_node_marks` y `_selection_marks_text`. Mobiliario los usa
  (`plan_tree_marks.py`) para marcar «En OF» los ambientes con una orden no
  anulada y para agregar «N ya en OF» al resumen.

### M128-12 · Textos y avisos

1. **Necesidad vencida.** `_late_text`: «Atrasado N días» en rojo junto a «Se
   necesita el …», mientras el corte no termine.
2. **Tipo con un solo ambiente.** No se repite: el ambiente queda bajo el
   departamento, con «modelo …» en su detalle.
3. **Sin el grupo.** `readonly_text`: «Solo lectura: analiza y pide el jefe de
   planta de producción».
4. **Nota de la actividad.** «Fecha del cronograma: sáb 14/08 (vencida)», con
   `_construction_review_day` del puente.
5. **Menú de Manufactura.** Con «Fabricación en bloque» y su tablero, quien no
   es jefe de planta abre el tablero y la lista del 1.27
   (`_legacy_home_action`). El jefe de planta sigue en su inicio.
6. **Formulario.** El estado del análisis se muestra junto al número.

### M128-13 · Carga del Inicio del planificador

Medido en dev1 el 11-dic, con la jefatura de proyectos y 56 obras (10 con
plan). Se perfiló con `cProfile` y se cronometró sin el perfilador, siempre en
una sesión sin guardar.

- **La primera medición fallaba en la primera obra.** Cuatro módulos del
  paquete 13 estaban atrasados en la base y el Inicio no podía leer las
  ventas. Con permiso del usuario se actualizaron en dev1 y dev2.
- **Antes: 27,5 s reales.**

  | Parte | Tiempo | Origen |
  |---|---|---|
  | Saldo del plan | 14 s | `amount_remaining` → `_compute_execution` → cantidades pedidas, compradas y consumidas de cada línea (`_compute_execution_qty` y `_compute_quantities` de las asignaciones), que no se guardan |
  | Pendientes | 5 s | Alertas de abastecimiento: el tablero de cada plan |
  | Indicadores | 5,5 s | Recálculo diario de la cartera y franjas |
  | Hito | 2,2 s | |

- **Cambios, con las mismas cifras y la misma pantalla.**
  1. Saldo y avance solo se muestran en la tabla de planes, que aparece
     cuando ninguna obra trae indicadores. En ese caso el Inicio los calcula
     para todas las obras; si alguna trae indicadores, no los calcula para
     ninguna.
  2. Carga diferida. El cliente pide la cartera con `defer` y, en paralelo,
     `get_home_pending` (pendientes) y `get_home_bands` (franjas por obra). El
     panel muestra «Cargando pendientes…» hasta que llegan. Sin `defer`,
     `get_home_data` devuelve todo, como antes.
  3. `_progress_amounts` decide «por horas» una vez por unidad.
  4. El planificado por día calcula los días hábiles una vez por tramo de
     etapa.
  5. Indicadores vacíos. Una obra sin indicadores (por ejemplo, una venta
     con partidas sin familia) guarda `{}`, y el Inicio la recalculaba en
     cada carga: 2 obras de dev1, unos 3 s. Ahora la recalcula si está
     vencida, si es otro día o si su plan o su venta cambiaron después de
     guardarla (`_construction_indicators_inputs_changed`).
  6. `test_progress_amounts_are_the_same` compara el avance nuevo con el
     cálculo anterior, por obra, piso y ambiente.

### Correcciones vistas al tomar las capturas

- **M128-02, sin real.** Sin despiece ni registro a mano, el versus comparaba
  lo pedido (el plan exacto, 48.77) contra el plan en planchas enteras (49):
  salían −0.23 planchas y hasta −38 %, aunque la pantalla decía «Sin real: se
  compara el plan consigo mismo». Ahora, sin real, lo pedido del tablero
  también se mide en planchas enteras, como sale del almacén. Los montos en
  soles no cambian. Prueba:
  `TestPackage128Delivery2.test_without_real_the_exact_plan_is_not_a_deviation`.
- **M128-02, pestaña Material.** El mismo defecto en el cliente: la barra y el
  texto comparaban lo pedido sin redondear contra el plan en planchas. La fila
  trae `qty_whole` (lo pedido en planchas enteras cuando no hay real) y la
  pantalla la usa. La misma prueba lo comprueba.
- **M128-09, columna del inicio.** Después del corte, el inicio del jefe de
  planta sacaba la columna del avance de las unidades y el tablero de su
  etapa: RQF con piezas por recibir y un mueble en armado salían en
  «Despacho de piezas» en uno y en «Armado» en el otro. Ahora el inicio sigue
  la etapa del tablero; el paso solo reparte el corte en por pedir, esperando
  material y cortando. Prueba:
  `TestPackage128Delivery4.test_home_column_follows_the_board_stage`.
- **M128-03, aviso falso en la orden de corte.** Con el motor de Aprobaciones,
  el puente publicaba al confirmar la orden «no se termina hasta que se
  apruebe el exceso», y la aprobación del análisis se copiaba después. El
  pedido pasa ahora `construction_excess_preapproved` en el contexto y el
  puente no publica el aviso. Prueba:
  `TestPackage128Delivery1.test_approved_in_the_approvals_app`.
- **M128-03, monto de la solicitud.** La solicitud de Aprobaciones medía el
  monto en planchas enteras (S/ 122.87 en RQF 22) y la ventana de envío y la
  orden de corte, contra el plan exacto (S/ 196.59): la orden registraba
  aprobado un monto que el aprobador no vio. Decisión del 11-dic: la
  solicitud usa el plan exacto. Las cantidades de sus líneas siguen en
  planchas enteras (M128-02); el monto de cada línea y el total, contra el
  plan exacto, y el porcentaje sobre el plan de todo el requerimiento, como
  la orden. Prueba:
  `TestPackage128Delivery1.test_approval_amount_uses_the_exact_plan`.

## 5. Alternativas descartadas

- **M128-01, cambiar `date_deadline` de la orden de corte.** El requerimiento
  pide que la fecha límite no cambie, y la fecha programada de la entrega
  sale del inicio previsto. Se movió el inicio previsto.
- **M128-02, un parámetro nuevo de tolerancia por plancha.** La regla de
  redondeo de la compañía (M111-18 y M111-19) ya dice cuántas planchas salen.
  Basta con medir contra ese número.
- **M128-03, aprobar de nuevo la orden con el asistente de exceso.** Eso
  pediría una segunda aprobación de lo ya aprobado. Se copian los datos de la
  aprobación del análisis.
- **M128-07, reservar al pedir.** El requerimiento pide leer el disponible sin
  reservar ni mover stock. La prioridad de reserva es una decisión de
  configuración pendiente (CFG-128-04).

## 6. Diferencias frente al requerimiento

- **M128-01.** Si la fecha pedida es hoy o ya pasó, los avisos vencen hoy y la
  entrega queda para ahora. Un aviso con fecha pasada nacería vencido.
- **M128-06.** El día hábil siguiente se calcula con el horario semanal del
  calendario de la compañía. Los feriados no se descuentan.
- **M128-04.** Cada cantidad se sigue guardando al salir del campo, como en el
  1.27. Así lo escrito no se pierde si se cierra la pestaña y sigue el aviso
  «Lo cambió otra persona». Hasta «Terminar registro», el registro no queda
  como «registrado a mano» y la versión anterior se guarda al empezar.
- **M128-08.** «ver detalle» despliega los materiales del momento bajo el
  evento, en vez de abrir el versus completo.
- **M128-12, punto 5.** El jefe de planta sigue abriendo su inicio de
  requerimientos desde Manufactura (paquete 1.26). Los demás abren el tablero.
- **M128-13.** La cartera llega antes de 5 s. Los pendientes de abastecimiento
  siguen tardando unos 15 s en dev1 y llegan después. Mientras tanto se ve
  «Cargando pendientes…». Su costo sale de lo consumido por línea del plan,
  que se calcula en cada lectura y comparte el tablero de abastecimiento de
  las dos verticales. Guardarlo o cachearlo por día es un cambio del núcleo de
  abastecimiento: queda propuesto para un paquete aparte.
- **M128-11 y M128-12, pruebas del 1.11.** `TestPackage111V3Production`
  comprobaba los textos que este paquete cambia («Dpto 501 / Cocina» y la
  fecha ISO en la nota). Sus dos aserciones se ajustaron al texto nuevo. Las
  demás pruebas de la suite (840) pasan sin cambios.
- **M128-07.** En la ventana de pedido, el disponible se lee en la ubicación de
  existencias del almacén del corte, que es el origen de la entrega de dos
  pasos. Con otra ruta, el disponible real de «Preparar material» sale del
  origen de cada movimiento.

## 7. Pruebas

En `al_construction_planner_suite`, base `test_pe_creval`, con usuarios sin
administrador: jefe de planta, jefatura de proyectos y almacenero.

- `TestPackage128Delivery1` (9 pruebas): fecha en la entrega y los avisos,
  fecha pasada, fecha propuesta con el calendario, línea verde, aviso sin
  aprobación, aprobación en la orden de corte y su recálculo, evento en la
  línea de tiempo y aprobación en la aplicación Aprobaciones.
- `TestPackage128Delivery2` (6 pruebas):
  - un tablero con plan de 6.3 y real de 7 queda «igual»;
  - con real de 8 queda sobre la tolerancia;
  - con la casilla apagada vuelve a la regla anterior;
  - el stock de la ventana;
  - «Preparar material» no deja marcar lo que no hay ni dejar stock negativo;
  - el flujo con stock suficiente.
- `TestPackage128Delivery3` (7 pruebas):
  - la regla en una línea y la tabla de la ventana;
  - la espera en la vista;
  - la espera en Aprobaciones, con el tramo;
  - el evento resumido con su detalle;
  - el día, la hora y el puesto de cada evento;
  - «Ver entrega» con la entrega pendiente;
  - las columnas del inicio según el tablero.
- `TestPackage128Delivery4` (11 pruebas):
  - la traducción propia de «Plan»;
  - el asistente con todo en una orden;
  - las etiquetas con el departamento;
  - «En OF» en el árbol y en el resumen;
  - «Atrasado N días»;
  - el tipo con un solo ambiente;
  - la línea de solo lectura;
  - la nota con día y «(vencida)»;
  - el menú de Manufactura;
  - el estado en el formulario;
  - el avance igual al de antes.
- `TestPackage127Tree.test_tree_by_apartment` ya no espera el nivel «Cocina»
  con un solo ambiente (M128-12).
- `TestPackage127Analysis.test_new_request_is_in_analysis` busca la tarjeta en
  la columna «Análisis». Los tours 1.27 E2 y E3 cambian por la columna nueva y
  por la regla en una línea.

## 8. Tabla final por código

| Código | Commit | Versión | Pruebas | Diferencias |
|---|---|---|---|---|
| M128-01 | adccc901 | mrp_furniture 20261211.1 | Delivery1 | 5 |
| M128-02 | 7604a05f | mrp_furniture 20261211.2 | Delivery2 | — |
| M128-03 | adccc901 | mrp_furniture 20261211.1, _approvals 20261211.1 | Delivery1 | — |
| M128-06 | adccc901 | mrp_furniture 20261211.1 | Delivery1 | 5 |
| M128-07 | 7604a05f | mrp_furniture 20261211.2 | Delivery2 | 5 |
| M128-04 | acfb9723 | mrp_furniture 20261211.3 | Delivery3, tour 1.27 E3 | 5 |
| M128-05 | acfb9723 | mrp_furniture 20261211.3, _approvals 20261211.2 | Delivery3, tour 1.27 E2 | — |
| M128-08 | acfb9723 | mrp_furniture 20261211.3 | Delivery3 | 5 |
| M128-09 | acfb9723 | mrp_furniture 20261211.3 | Delivery3 | — |
| M128-10 | 6bc331a0 | mrp_furniture 20261211.4 | Delivery4 | — |
| M128-11 | 6bc331a0 | mrp 20261211.1, mrp_furniture 20261211.4, núcleo 20261211.2 | Delivery4 | — |
| M128-12 | 6bc331a0 | mrp_furniture 20261211.4, mrp 20261211.1 | Delivery4 | 6 |
| M128-13 | 6bc331a0, d1216067, e5722e21 | núcleo 20261211.2, sale 20261211.2 | Delivery4 | 6 |
