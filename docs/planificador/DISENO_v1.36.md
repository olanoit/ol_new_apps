# Diseño del paquete 1.36 · Reposiciones y permisos por planta

Requerimiento: paquete 1.36 (30-dic-2026). El PDF no se sube al repositorio
porque trae datos del cliente.

Orden de entrega: M136-03, M136-06, M136-01, M136-04, M136-07, M136-05, M136-02.

## 1. Pedido complementario con planta, motivo y aceptación (M136-03)

`al_construction_planner_mrp_furniture`, `models/request_complement.py` reúne lo
que antes estaba en tres archivos.

- **Plantas.** Se ofrecen la de corte del requerimiento y las que tienen una
  operación de fabricación con «Corta piezas» (casilla nueva del tipo de
  operación). Si la «Planta de urgencias» de Ajustes está en esa planta, se usa esa
  operación. Las plantas con «Corta piezas» también pueden tener encargado.
- **Planta propuesta.** La de armado cuando algún mueble elegido ya salió de corte;
  la de corte en los demás casos. Lo elegido a mano no se vuelve a proponer.
- **Motivo.** `construction.production.reason` lleva «Se propone para» (la respuesta
  de «¿Por qué?»). Es obligatorio y se copia a la orden, así que el consumo usa la
  etapa analítica del motivo, como ya hacía el puente de manufactura.
- **Aceptación.** La orden nace en borrador. `_confirm_complement` la confirma, suma
  el paquete a la orden de armado, deja la pieza pendiente y avisa al almacén. Si
  pide el encargado de esa planta o su respaldo, se confirma al pedir. Rechazar
  exige motivo; cancelar puede quien pidió, mientras espera.
- **Sin jefatura de proyectos.** El complementario no pasa por el control de exceso
  con ninguno de los dos motores de aprobación. La migración libera los que
  esperaban.
- **Cortar donde se arma.** El armado toma la pieza de donde la deja el corte
  (`move_dest_ids`), sin traslado.
- **Quién opera.** `_can_operate_order` pregunta por la planta de la orden: el
  encargado de armado corta lo que se corta en su planta.

## 2. Avance sobre el alcance (M136-06)

- **Base.** `construction.task.progress` dice contra qué se mide: el plan o el
  alcance. En una obra sin plan el avance guarda ambiente, etapa y porcentaje
  acumulado (`scope_pct`); no pide actividad ni línea del plan.
- **Etapa del ambiente.** Al validar, la etapa del ambiente avanza como con plan.
- **Con el primer plan.** Al aprobarse, `_construction_link_scope()` pasa esos
  avances a las líneas del plan del mismo ambiente y etapa.
- **Contratas.** Mientras no haya plan quedan «Por valorizar» y no se liquidan.
- **Portal y tablero de instalación.** Usan el mismo dato.

## 3. Reposición de piezas con aprobación de la planta (M136-01)

- **Estado nuevo «Por aprobar».** `construction.replacement.request` pasa por el
  encargado de la planta antes de crear la orden. Aprobar elige el material y
  confirma la orden; rechazar pide el motivo.
- **Nivel exigido.** La obra lo define; se ofrece ese nivel o uno más preciso.
- **Piezas.** `construction.replacement.piece` (puente de mobiliario): del
  despiece del mueble o escritas a mano. Sus reglas de acceso son las de la
  reposición.

## 4. Costo y cobro (M136-04)

- **Motivo.** «Quién asume»: empresa, contrata o cliente. «Genera adicional» se
  calcula de ahí.
- **`construction.replacement.cost.mixin`** calcula el costo real de las órdenes y
  sincroniza los documentos al terminar la última. Lo usan la reposición y el
  requerimiento de tipo «Reposición».
- **Dos puentes de instalación automática**: `…_mrp_request_sale` (cambio de obra)
  y `…_mrp_request_subcontract` (deductivo). Sin ellos la pestaña solo muestra el
  costo.
- **Cambio sin plan.** Se aprueba con `without_plan` y entra al plan en
  `_write_approved`.

## 5. Correcciones de la prueba del 1.35 (M136-07)

El cierre del corte dice «obra sin plan»; el packing sin despiece guarda en serie
lo escrito y «Cerrar packing» espera a que termine; el nivel se muestra con piso y
departamento (`construction_short_route`); la línea de cerrados va en 14 px.

## 6. Derivar el corte (M136-05)

- **`cut_picking_type_id`** reemplaza a la planta del catálogo en ese
  requerimiento. Todo lo demás (entrega, packing, encargado, tablero) ya
  preguntaba por `_cut_picking_type()`.
- **Sin traslado.** Si se corta donde se arma, `_pieces_stay()`: el consumo del
  armado toma las piezas de donde las deja el corte y el packing se las entrega.
- **Quién.** Jefe de producción, administradores de Fabricación y el permiso
  `group_derive_cut`.

## 7. Requerimiento de tipo «Reposición» (M136-02)

- **No se enlaza al plan.** Ni el requerimiento ni sus órdenes llevan plan, así que
  ningún control lo mide ni lo descuenta. El asistente sí usa el plan para saber
  qué se fabrica, y el material empieza con sus cantidades.
- **Planta.** La de las reposiciones, o la forzada: corte, armado y etapas.
- **Motivo.** `mrp.production.create` lo pone en toda orden del requerimiento,
  también la de corte y las que nacen al dividir o restaurar.
- **Módulos.** No cambian de estado: siguen siendo los del mueble original. Al
  recibirse en obra, el requerimiento se cierra sin esperar la instalación.

## Diferencias frente al requerimiento

| Código | Diferencia | Por qué |
|---|---|---|
| M136-03 | Si ninguna planta tiene encargado, acepta quien tenga el rol de jefe de planta, así que el pedido queda aceptado al pedirlo. | Es lo que pasaba antes; de otro modo una base sin configurar quedaría detenida. |
| M136-03 | Mientras espera, el estado del requerimiento puede verse como parcial. La etapa del tablero no cambia. | El estado sale de todas sus órdenes. |
| M136-06 | Si la etapa de un ambiente tiene varias líneas en el plan, el avance registrado antes se reparte: un avance por línea. | Con plan, el avance es por línea. |
| M136-06 | El avance sobre el alcance no se liquida a la contrata hasta que haya plan. | La tarifa está en la línea del plan. |
| M136-01 | Se ofrece el nivel exigido o uno más preciso, nunca el módulo. Sin muebles en el alcance, el ambiente ocupa su lugar. | Muchas obras no cargan el nivel Mueble y quedarían sin poder pedir. |
| M136-01 | Después de aprobada, la cancela la planta. | Ya hay una orden confirmada. |
| M136-01 | Las piezas de un mueble sin despiece se fabrican con el producto «Piezas de reposición» de Ajustes. | La orden necesita un producto. |
| M136-04 | Una sola pestaña «Costo y cobro», que muestra lo que permita cada puente. | Es la misma para la reposición y el requerimiento. |
| M136-04 | El precio al cliente se propone igual al costo. Con costo cero no se crea deductivo. | La jefatura pone el margen al aprobar el cambio. |
| M136-04 | Con varias contratas en la obra se propone la única que trabaja en el departamento; si hay más de una, se elige. | No hay un dato que diga cuál lo dañó. |
| M136-05 | Si el corte se deriva a la planta que arma, el packing no se reabre después de cerrarlo. | Las piezas ya pasaron al armado. |
| M136-05 | Cuando se corta donde se arma, la ruta dice «Packing de piezas» en vez del nombre de la planta. | Habría dos pasos «Packing BREÑA» seguidos. |
| M136-05 | En el tablero, el derivado en packing sigue en la columna del packing de la planta del catálogo; la tarjeta dice su planta. | Las columnas son de la compañía, no de cada requerimiento. |
| M136-02 | El requerimiento no guarda el plan aunque la obra lo tenga. | Es lo que hace que no se mida ni lo consuma. |
| M136-02 | En la tarjeta del tablero, «Reposición» ocupa el lugar de la etiqueta «Plan de material». | Las dos dirían lo mismo. |
| M136-02 | Una reposición solo se fusiona con otra del mismo motivo. | El costo va a la etapa del motivo. |
