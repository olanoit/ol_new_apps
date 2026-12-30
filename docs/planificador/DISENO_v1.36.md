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

## Diferencias frente al requerimiento

| Código | Diferencia | Por qué |
|---|---|---|
| M136-03 | Si ninguna planta tiene encargado, acepta quien tenga el rol de jefe de planta, así que el pedido queda aceptado al pedirlo. | Es lo que pasaba antes; de otro modo una base sin configurar quedaría detenida. |
| M136-03 | Mientras espera, el estado del requerimiento puede verse como parcial. La etapa del tablero no cambia. | El estado sale de todas sus órdenes. |
