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
| 2 | M128-02 y M128-07 | Programada |
| 3 | M128-04, M128-05, M128-08 y M128-09 | Pendiente |
| 4 | M128-10 a M128-13 | Pendiente |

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

## 3. Alternativas descartadas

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

## 4. Diferencias frente al requerimiento

- **M128-01.** Si la fecha pedida es hoy o ya pasó, los avisos vencen hoy y la
  entrega queda para ahora. Un aviso con fecha pasada nacería vencido.
- **M128-06.** El día hábil siguiente se calcula con el horario semanal del
  calendario de la compañía. Los feriados no se descuentan.
- **M128-07.** En la ventana de pedido, el disponible se lee en la ubicación de
  existencias del almacén del corte, que es el origen de la entrega de dos
  pasos. Con otra ruta, el disponible real de «Preparar material» sale del
  origen de cada movimiento.

## 5. Pruebas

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

## 6. Tabla final por código

| Código | Commit | Versión | Pruebas | Diferencias |
|---|---|---|---|---|
| M128-01 | adccc901 | mrp_furniture 20261211.1 | Delivery1 | 4 |
| M128-02 | | mrp_furniture 20261211.2 | Delivery2 | — |
| M128-03 | adccc901 | mrp_furniture 20261211.1, _approvals 20261211.1 | Delivery1 | — |
| M128-06 | adccc901 | mrp_furniture 20261211.1 | Delivery1 | 4 |
| M128-07 | | mrp_furniture 20261211.2 | Delivery2 | 4 |
