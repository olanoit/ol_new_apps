# Diseño del paquete 1.34 · Packing, traslado, armado y despacho a obra

Requerimiento: paquete 1.34 (22-dic-2026). El PDF no se sube al repositorio
porque trae datos del cliente.

Los siete requerimientos (M134-01 a M134-07) están programados en
`al_construction_planner_mrp_furniture`. El portal solo cambia el mensaje de
quién puede recibir. El núcleo y la vertical de construcción no cambian.

## 1. Tipos de pieza (M134-01)

- Catálogo `construction.piece.type` con otros nombres. El texto se compara sin
  mayúsculas, tildes ni espacios de más.
- La carga del despiece se detiene solo ante textos nuevos y guarda lo elegido.
- `action_assign_loaded` completa las piezas cargadas antes.

## 2. Packing y traslado (M134-02 y M134-03)

`models/request_packing.py` y `models/request_packing_screens.py`.

- El packing se abre al terminar el corte y copia las cantidades de la orden. Un
  grupo por tipo y destino; sus bultos son `stock.package` nativos.
- La pieza que falta guarda el mueble que espera (`pending_piece.py`).
- La transferencia nativa de los muebles sale con su último bulto.

## 3. Armado, conformidad y obra (M134-04, M134-05 y M134-07)

`models/request_finished.py`, `models/request_site.py` y
`models/pending_piece.py`.

- Embalar es de producción y la conformidad, de otra persona del almacén.
- El despacho crea una entrega por departamento. Las claves de agrupación de
  `stock.move` separan también la recepción en obra.
- La reposición es un pedido complementario enlazado a la pieza pendiente.

## 4. Etapas (M134-06)

`models/request_stage.py`. Las etapas de producción y logística tienen un
comportamiento fijo y nombre, subtítulo, plegado y uso configurables. Las de obra
salen del catálogo `construction.stage`. El requerimiento está en la etapa de su
mueble más atrasado.

## Diferencias frente al requerimiento

| Código | Diferencia | Motivo |
|---|---|---|
| M134-02 | Con bultos por tipo, un viaje parcial puede no completar ningún mueble y sale sin guía («viaje N»). La guía sale con el último bulto | La transferencia se hace por mueble y sus piezas van en varios bultos |
| M134-02 | El destino de un mueble de solo corte recuerda el último usado en la obra | Evita elegirlo en cada piso |
| M134-03 | «Pedir reposición» se hace después de confirmar, en «Piezas pendientes» | La pieza pendiente existe recién al confirmar |
| M134-03 | El almacenero de otra planta conserva el permiso que ya tenía | El requerimiento no pide quitárselo |
| M134-05 | Un mueble con incidencia abierta no cuenta como recibido | Todavía falta resolverla |
| M134-06 | El desvío pendiente es el del análisis | Es el que detiene el requerimiento |
| M134-06 | La primera etapa de obra se cierra con el mueble instalado | Es el dato que registra la obra |
| M134-06 | Una obra «registra su avance» si el mueble tiene etapas de obra programadas o módulos con estado. La etapa de ejecución no programada se salta; la de control se espera | Al recibir se cerraba también lo programado |
| M134-06 | La columna «Entrega» aparece al crear esa etapa, de tipo Control, y agregarla al perfil | No se crea sola: el catálogo es del cliente |
| M134-06 | Con una sola planta queda el packing de muebles; el de piezas se une a Corte | El de muebles es el que alimenta el despacho |
| M134-07 | Con el ajuste apagado se bloquea empezar; lo ya empezado sigue | No se deshace el trabajo en curso |

## Correcciones hechas en la validación

- Las etiquetas de bulto, la hoja de la contrata y la lista de preparación salían
  dos veces (venía del paquete 1.26).
- Imprimir etiquetas ya no abre el diseño de documento de la compañía.
