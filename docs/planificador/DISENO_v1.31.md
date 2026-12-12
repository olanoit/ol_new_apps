# Diseño del paquete 1.31 · Fabricación con dos plantas

Requerimiento: paquete 1.31, versión 3 (12-dic-2026). El PDF no se sube al
repositorio porque trae datos del cliente.

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M131-03 y M131-04 | Programada |
| 2 | M131-02 | Programada |
| 3 | M131-01 | Programada |

Todo va en la vertical de mobiliario (`al_construction_planner_mrp_furniture` y
su puente de aprobaciones `al_construction_planner_mrp_furniture_approvals`).
El puente de Fabricación, las reposiciones y el núcleo no cambian.

## 1. Reparto de los accesorios (M131-03)

`models/request_assembly_split.py`.

- **Unidad de reparto**: la terna (orden, mueble, producto). De ahí salen la
  cantidad de cada orden, la línea «Se reparte entre…», la tabla «Ver reparto»,
  los accesorios de cada contrata y el versus de un nivel.
- **Sin material del plan en la etapa**: cada línea cargada va en partes iguales
  a los muebles por armar de su nivel; la raíz son todos. Un mueble que está en
  más de una orden divide su parte entre ellas.
- **Con material del plan**: si el total no cambió, cada orden queda como su
  receta; si cambió, la cantidad nueva se reparte en proporción a la receta de
  cada orden, así que nunca queda en negativo. Un accesorio que ninguna receta
  trae se reparte por mueble.
- **Enteros**: lo que se cuenta por unidades (unidad de medida con referencia
  común a «Unidades») da la parte entera y el resto de a uno a los primeros
  muebles, en el orden del árbol. Los metros y demás, con la precisión
  «Product Unit». La suma del reparto es siempre la cantidad cargada.
- **Solo corte**: no recibe. Cargar un accesorio en un nivel sin muebles por
  armar da un error que lo explica.
- **Ya pedidos**: no se recalculan. «Ver reparto» muestra lo que cada orden
  lleva de verdad.

## 2. Textos y grupos (M131-04)

- El origen del material de corte lo calcula el servidor (`_cut_origin`):
  «despiece cargado», «registrado a mano», «material del plan» o «despiece por
  cargar». La raíz, la tarjeta «Para corte» y la alerta del inicio usan el mismo.
- `_tree_state()` del mueble: el de solo corte que llegó a la planta figura «Por
  recibir en almacén», también en la cuenta de estados.
- Una fila por contrata al guardar; las pantallas y la hoja juntan las filas
  repetidas de los requerimientos anteriores. En la ventana, elegir la misma
  contrata junta los grupos y «Separar» lo deshace.
- «1 producto» y «1 material» con dos funciones comunes (`productsText`,
  `materialsText`).

## 3. Accesorios en el versus y en la aprobación (M131-02)

`models/request_assembly_versus.py`.

- `_versus(space_ids, stage)` compara una parte; `_versus_by_stage` arma los dos
  bloques y los totales. El pie, la ventana de aprobación, el historial y la
  tarjeta del tablero usan los totales de las dos partes.
- **Una aprobación**: en el análisis, el aviso y la solicitud llevan los
  materiales de las dos partes. Al aprobar, cada línea guarda la cantidad
  aprobada.
- **Armado cambiado después**: al pedirlo se compara lo que la aprobación no
  cubre. «Solo alerta»: el pedido sale y la jefatura recibe el aviso.
  «Bloquear»: no sale. «Aprobación adicional»: la ventana dice «Enviar a
  aprobación», el requerimiento guarda la fecha, las contratas y quién pidió, y
  el pedido se crea al aprobarse, con los permisos de quien lo envió. Si al
  crearlo hay un error, la aprobación queda y el encargado recibe «Pedir
  material para armado». «Retirar la solicitud del armado» permite corregir.
- **Órdenes de armado**: heredan la aprobación por el exceso que les toca del
  reparto (monto, quién y cuándo). Lo que consuman de más vuelve al control de
  la orden. Solo las órdenes de un requerimiento global; las demás no cambian.
- **Sin «Analizar y aprobar»** (interruptor apagado en Ajustes) o sin plan, el
  pedido de armado funciona como antes.

## 4. Encargado por planta (M131-01)

`models/plant_heads.py`.

- **Dato**: `stock.warehouse.construction_production_manager_id`. La lista
  «Plantas de producción» muestra los almacenes que aparecen en el catálogo de
  etapas o en las listas de fabricación; «Hace» une etapas y centros de trabajo.
  El administrador de Fabricación tiene escritura en el almacén solo para ese
  campo (lo controla `write`).
- **Requerimiento**: guarda `cut_head_id` y `assembly_head_id` al emitirse y los
  actualiza, si está abierto, cuando cambia el encargado de la planta.
  `production_head_ids` queda con los dos.
- **Permisos**: `_check_stage_operator(parte)` se llama en cada acción del
  servidor. Con encargados distintos, la parte es solo de su encargado, del jefe
  de producción de la compañía y de los administradores de Fabricación. El
  almacenero y el supervisor de armado siguen igual.
- **Avisos**: `_plant_managers(parte)`. «Revisar y pedir material» del armado
  sigue abierto hasta que se pide el armado, aunque el corte ya se haya pedido.
- **Otras órdenes**: «Revisar y confirmar fecha» y la reposición a planta van al
  encargado de la planta de la orden por extensión, sin tocar sus módulos.

## 5. Alternativas descartadas

| Alternativa | Por qué no |
|---|---|
| Guardar el reparto en un modelo propio | El reparto se calcula igual siempre desde las líneas del bloque y las órdenes; guardarlo obligaría a rehacerlo en cada cambio |
| Repartir al cargar cada accesorio | Las órdenes en borrador cambiarían con cada tecla y lo cargado perdería su nivel |
| Comparar el armado en cada orden | Es lo que había: el exceso aparece al recibir, con el mueble armado |
| Crear el pedido de armado «en espera» y liberarlo al aprobar | Dejaría entregas en el almacén que nadie debe atender si se rechaza |
| Encargado en el formulario del almacén | Decisión del requerimiento: la configuración va en Manufactura |

## 6. Diferencias frente al requerimiento

| Punto | Diferencia | Motivo |
|---|---|---|
| M131-03, tabla por orden | Una fila por orden y mueble, sin agrupar filas iguales | Se lee la cantidad de cada mueble; la línea ya resume los grupos |
| M131-03, línea del reparto | Con receta dice «Se reparte según la receta entre…» | Las partes no son iguales y conviene decirlo |
| M131-02, accesorios con el análisis sin aprobar | Con «Aprobación adicional» y accesorios sobre la tolerancia, el pedido de armado espera la aprobación del requerimiento | Sin eso habría dos solicitudes por lo mismo |
| M131-02, orden que pasa la tolerancia solo por el redondeo a enteros | Queda aprobada con el total del requerimiento | El control se hace sobre el total; detener una orden por un tornillo de reparto contradice el punto 4 |
| M131-01, almacén sin almacenero | El encargado de la planta puede recibir o despachar lo que le avisan | El aviso ya le llegaba; sin esto no podría atenderlo |
| M131-01, «Pedido complementario» | Lo pide cualquiera de los dos encargados | La incidencia la ve el armado y el material es de corte |
| M131-01, cambio de encargado | Los requerimientos abiertos toman el nuevo al guardar, no en el siguiente aviso | Así los permisos y los avisos dicen siempre lo mismo |
| M131-01, «Hace» | Los centros de trabajo salen de las listas de fabricación de la planta; un centro sin listas no aparece | El centro de trabajo no guarda su almacén |
| M131-01, dependencia | Mobiliario pasa a depender de las reposiciones a planta | Es lo que pide la extensión del aviso |

## 7. Resultado por código

| Código | Entrega | Versión de mobiliario | Pruebas |
|---|---|---|---|
| M131-03, M131-04 | 1 | 20261212.12 | `test_package_131_e1.py` y `package131_split_tour.js` |
| M131-02 | 2 | 20261212.13 | `test_package_131_e2.py` y `package131_versus_tour.js` |
| M131-01 | 3 | 20261212.14 | `test_package_131_e3.py` y `package131_heads_tour.js` |

Los 40 casos y los tres recorridos se ejecutaron con usuarios sin administrador.
La regresión de los paquetes anteriores no se completó: se validó en dev1, en el
navegador y con los usuarios de planta.
