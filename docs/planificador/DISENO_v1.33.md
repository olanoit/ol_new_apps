# Diseño del paquete 1.33 · Trabajo del requerimiento de fabricación

Requerimiento: paquete 1.33 (22-dic-2026). El PDF no se sube al repositorio
porque trae datos del cliente.

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M133-08, M133-02 y M133-03 | Programada |
| 2 | M133-01 y M133-04 | Programada |
| 3 | M133-09 | Programada |
| 4 | M133-05, M133-06 y M133-07 | Programada |

Todo va en la vertical de mobiliario (`al_construction_planner_mrp_furniture` y
`al_construction_planner_mrp_furniture_approvals`). En
`al_construction_material_request` solo se separa la regla del jefe de
departamento a `res.users._construction_department_head`, sin cambiar su
resultado. El núcleo y la vertical de construcción no cambian.

## 1. Vista de trabajo (M133-08)

`models/request_workbench.py`, `static/src/request_work/work.*` y `panels.*`.

- Una tabla por parte (corte y armado): plan, a pedir, diferencia y con qué se
  cubre. Lo escrito se guarda al salir del campo y es lo real desde entonces. Si
  otra persona cambió la misma línea, la pantalla muestra lo suyo y la hora.
- Un solo botón principal, que decide el servidor (`_work_main`) por el estado y
  por la parte que opera la persona.
- «Aprobar y pedir» es un paso. Si el pedido excede el plan y la obra pide
  aprobación, la solicitud sale con la fecha y quién pidió
  (`cut_pending_request`), y el pedido se crea al aprobarse, con los permisos de
  quien lo envió. Un error al crearlo no anula la aprobación: queda un aviso.
- Los tableros empiezan en planchas enteras y se comparan en planchas enteras.
  `qty_plan` conserva la cantidad exacta, que es la que consume la orden.

## 2. Buscador y consumibles (M133-02 y M133-03)

- El servidor ordena: primero lo que hay en la planta, luego el nombre. El
  límite es un ajuste de la compañía.
- La familia de material indica en qué parte se usa (corte, armado o las dos).
  El tipo «Consumible» no se reparte entre muebles.

## 3. Material que falta (M133-04)

`models/request_coverage.py`.

- Orden de la cobertura: existencias de la planta, existencias de la otra planta
  (traslado por la ruta de reabastecimiento) y requerimiento de compra.
- Al pedir, la entrega se parte. Lo que hay sale enseguida; el resto espera su
  documento (`move_dest_ids`). El requerimiento de compra nace aprobado porque
  el material ya se aprobó; la orden de compra sigue con su aprobación.
- Anular el pedido cancela el traslado sin despachar y la compra sin ordenar. De
  la ya ordenada se avisa a Compras.
- `_levels()` ya no sigue al traslado ni a la compra del faltante: reponen las
  existencias de donde sale la entrega y no son parte de ella.

## 4. Partir, fusionar y avisar (M133-09)

`models/request_restructure.py`.

- Se permite solo antes de pedir material, al encargado de la planta de corte y a
  la jefatura de proyectos.
- **Partir**: las órdenes cuyos muebles pasan enteras cambian de requerimiento;
  la que tiene muebles de las dos partes se divide en borrador. El material de
  cada parte se compara de nuevo con su plan; lo agregado a mano a todo el
  requerimiento se queda en el original; lo de un nivel va con su nivel. Con
  despiece, el reparto sale de las piezas de cada mueble.
- **Fusionar**: el requerimiento abierto recibe los muebles, las órdenes, las
  piezas y el material. El otro queda cancelado y enlazado (`merged_into_id`).
  Queda la fecha más próxima y la prioridad más alta.
- Los dos casos retiran la solicitud abierta y vuelven a «Por aprobar».
- **Avisos** a quien pidió y a su jefe, nunca a quien hace la acción: partir,
  fusionar y material que ninguna planta tiene. Sin jefe registrado queda una
  nota en el historial.

## 5. Tablero (M133-01, M133-06 y M133-07)

`models/request_board.py`.

- La lentitud venía de leer el plan de recursos una vez por mueble y por
  material. Ahora un lector del contexto (`BoardMemo`) carga las líneas de todos
  los requerimientos una vez y las reparte.
- La prioridad ordena la columna y se cambia desde la tarjeta.

## Diferencias frente al requerimiento

| Código | Diferencia | Motivo |
|---|---|---|
| M133-04 | El menú de la cobertura trae una tercera opción, «Volver a la cobertura automática» | Sin ella no se puede deshacer «Comprar en lugar de traer» |
| M133-08 | Se conserva el aviso de los muebles sin lista de fabricación por etapa | Viene del paquete 1.29 (M129-04) |
| M133-08 | Con la regla «Solo alerta», el panel muestra los excesos y un motivo opcional | El requerimiento solo describe la regla con aprobación |
| M133-08 | «Retirar la solicitud» y «Volver a analizar» van al final de «Más» | No figuran en la tabla y sin ellas no se puede corregir |
| M133-08 | Sin el motor de Aprobaciones, «Ver solicitud» abre un panel | No hay documento que abrir |
| M133-08 | Cada encargado abre en su parte | El de armado no opera el corte |
| M133-01 | El orden dentro de la columna es prioridad y luego fecha de creación | La fecha de entrega es calculada y no se puede ordenar en la base |
| M133-01 | «Desvío» y «Avance» siguen en la lista | No se pidió retirarlos |
| M133-09 | Partir y fusionar exigen además que no se haya pedido el armado | Sus órdenes ya están confirmadas |
| M133-09 | Fusionar solo ofrece requerimientos del mismo plan y de las mismas plantas | Un requerimiento tiene un solo plan y una planta por parte |
| M133-02 | El buscador ordena por stock en la planta y luego por nombre | Es el orden que decide el servidor para todas las partes |
