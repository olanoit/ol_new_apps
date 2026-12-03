# Diseño del paquete 1.26 · Orden de fabricación global por requerimiento

Requerimiento: `docs/md/ALTA_Planificacion_Paquete_1.26_Orden_Fabricacion_Global.pdf`
(versión 5, 02-dic-2026). Se programa en las tres entregas que propone.

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M126-00 a M126-05 | Programada |
| 2 | M126-06, M126-07, M126-12 y M126-13 | Programada |
| 3 | M126-08 a M126-11 y M126-14 | Programada |

## 1. Ubicación y archivos

Todo en el puente de Fabricación (`al_construction_planner_mrp`), sin
condiciones por vertical: qué es corte y qué es armado sale de las plantas del
catálogo de etapas, y los nombres de los niveles, del árbol de la obra.

| Qué | Dónde |
|---|---|
| Interruptor, familias de material, nombres para planta, almacenero y «Piezas cortadas» del almacén | `models/global_order_config.py` |
| Material por etapa y armado por contrata | `models/request_material.py` |
| Pedidos, orden de corte global, anulación y costo por mueble | `models/request_global.py` |
| Orden global en `mrp.production` | `models/request_global_production.py` |
| Movimientos, agrupación de entregas y regla de fabricación | `models/request_global_stock.py` |
| Datos de las pantallas y entrega del almacén | `models/request_global_screens.py` |
| Mueble del requerimiento y línea de tiempo | `models/request_unit.py` |
| Corte, piezas, llegada, armado, terminados y complementario | `models/request_flow.py` |
| Reglas de costo del corte | `models/request_cost.py` |
| Despiece: lectura, emparejamiento, piezas | `models/request_breakdown.py` |
| Datos de las pantallas 7 a 19, etiquetas y hojas | `models/request_flow_screens.py` |
| Lotes de los módulos al cerrar el armado | `al_construction_planner_furniture/models/manufacturing_request_modules.py` |
| Productos-pieza (lógica compartida del importador) | `al_mrp_piece_costing/wizards/piece_import_wizard.py` |
| Pantallas | `static/src/request_work/` |

## 2. Técnica de las pantallas

**Acciones de cliente en OWL** para las pantallas 1, 2, 3 y 6 y **ventanas de
diálogo** para la 4 y la 5. Una vista de formulario no da el árbol que cambia el
panel, la barra contra el plan ni el tamaño táctil; un tipo de vista nuevo
obligaría a pasar por el modelo de registro, y estas pantallas juntan plan,
órdenes y entregas. El servidor manda todo en palabras (`get_work_data`,
`get_prepare_data`): los códigos no llegan a la pantalla.

## 3. Cómo entrega las piezas la orden global (M126-03, punto 3)

La orden global es **una orden de fabricación sin lista de materiales**. Sus
salidas son los paquetes de piezas que ya existen (uno por tipología) y los
muebles de solo corte: la de mayor costo es la principal y las demás,
subproductos. No se crea ningún producto. No hace falta activar los
subproductos nativos: el grupo solo muestra sus campos.

1. Las órdenes de armado se confirman con sus componentes marcados «piezas» o
   «armado» y **en espera**: no abastecen hasta que se pide su parte. Por eso el
   armado se pide antes, junto o después del corte.
2. Al pedir para corte, las «piezas» se abastecen por las reglas de siempre
   (recepción, tránsito, salida). Cuando la cadena llega a la regla de
   fabricación, la salida de la orden global se enlaza en vez de crear una orden
   de corte (`stock.rule._run_manufacture`).
3. Los traslados de un requerimiento global se agrupan por parte y ubicación:
   una entrega de corte, una de accesorios y una salida de piezas.
4. Las órdenes de solo corte quedan canceladas con «Reemplazada por». Al anular,
   vuelven como una copia en borrador; la cancelada queda como historia.

Costo: cada salida toma el costo de las partidas del plan de sus muebles. Sin
material de corte en el plan, lo cargado en cada nivel se reparte en partes
iguales entre sus muebles. La diferencia con lo consumido queda en «Diferencia
del requerimiento». Se aplica a productos con costo promedio o FIFO; con costo
estándar manda el estándar, como en Odoo.

### Del corte al almacén

El stock lo llevan los documentos nativos; el **mueble del requerimiento** dice a
cuál corresponde cada paso.

1. «Terminar corte» declara los retazos con «Declarar sobrantes», cierra la
   orden y deja el costo de cada mueble. Cerrarla en su vista nativa hace lo mismo.
2. «Despachar» valida la salida con lo elegido; el resto queda en la salida
   pendiente. Lo de solo corte se suma a la misma salida o sale a la obra.
3. «Confirmar recepción» valida la entrada. Un mueble con falta o daño entra,
   pero no se puede armar.
4. «Armando» entrega las piezas a producción e inicia el tiempo de la orden de
   trabajo. Con Enterprise, el tiempo va al empleado del usuario; sin empleado
   queda a nombre del usuario.
5. «Recibir en almacén» cierra la orden de armado. Si una orden tiene varios
   muebles, se parte con la orden pendiente nativa.

### Despiece

El Excel se lee a un registro temporal; al aplicar se guardan piezas,
equivalencias y asignaciones. El porcentaje de coincidencia pondera palabras
(60), espesor (25) y medida (15); lo que el archivo no trae no cuenta, y el mismo
código da 100. Sin ninguna palabra en común no hay coincidencia.

Con «Costeo por medida» encendido al pedir, las salidas del corte son los
productos-pieza y el armado los consume en lugar del paquete; el costo lo calcula
`al_mrp_piece_costing` y el requerimiento lo suma por mueble.

### Complementario

Es una orden de corte corta, con su entrega y siempre con aprobación. En un
mueble por armar entrega un paquete más, que se suma a los componentes de su
orden: el costo llega al mueble y el stock queda en cero. En uno de solo corte la
unidad repuesta se da de baja y lo consumido queda en «Complementarios» del
mueble en el reporte, sin subir su valor de inventario.

## 4. Permisos

| Rol del requerimiento | Grupo |
|---|---|
| Jefe de planta de producción | Nuevo: «Jefe de planta de producción» (incluye Fabricación: usuario) |
| Almaceneros de las dos plantas | Inventario: usuario; recibe el aviso quien figura en «Almacenero» de su almacén |
| Almacén de productos intermedios | Inventario: usuario; «Almacenero de productos intermedios» del almacén |
| Supervisor de armado | Nuevo: «Supervisor de armado» |
| Jefatura de proyectos | El del planificador; ve y aprueba excesos |

El material y los pedidos los escribe el sistema después de comprobar el grupo:
una llamada directa de otro usuario se rechaza (lo prueban las pruebas).

## 5. Alternativas descartadas

| Alternativa | Por qué no |
|---|---|
| Producto «paquete del piso» | Entra al inventario y al costeo; descartado el 27-nov |
| Fusión nativa de órdenes | Solo une órdenes del mismo producto y lista |
| Un subproducto por mueble | Odoo une las salidas del mismo producto y trata aparte el principal; el mueble se identifica en la recepción (M126-07) |
| Borrar las órdenes de solo corte | Se pierde su historia y sus asignaciones |

## 6. Diferencias frente al requerimiento

| Punto | Diferencia | Motivo |
|---|---|---|
| General | Interruptor «Orden de corte global por requerimiento» por compañía, apagado | Los requerimientos en curso y las otras compañías no cambian hasta encenderlo |
| M126-00, 1 | La actividad del sistema abre la lista nativa de Odoo; el formulario trae «Vista de trabajo» o «Preparar material» | El menú de actividades de Odoo abre siempre la vista del modelo |
| M126-00, 1 | Sin tarjeta en «Información general» | Es un kanban de tipos de operación |
| M126-00, 5 | Íconos de la fuente de Odoo según la familia de la tipología, sin catálogo configurable | Pendiente; los trazos del prototipo son [P] |
| M126-00, 6 | «Detalle para planta» (marca y espesor) es un campo de texto del producto | No hay marca ni espesor estructurados |
| M126-03, 7 | Si el armado ya se pidió, al anular el corte sus órdenes siguen confirmadas | Su entrega de accesorios ya existe |
| M126-03, 2 | Sin la aplicación Aprobaciones, el exceso es un aviso a quien pidió el requerimiento y se aprueba en la vista de trabajo | El motor por niveles no tiene solicitud de la orden |
| M126-04, 1 | Los muebles sin contrata se agrupan por tipo | El plan no dice cómo repartirlos |
| M126-07, 3 | Vehículo, conductor y ruta son texto en el historial de la salida | Los datos de la guía electrónica los pide su propio flujo |
| M126-07, 2 | Etiquetas en PDF; sin ZPL | La etiqueta es un reporte QWeb; ZPL era [P] |
| M126-08 | «Pedir reposición» está en el requerimiento y en «⋯», no dentro de la actividad | Las actividades de Odoo no llevan botones propios |
| M126-09, 7 | La orden se cierra al recibir el mueble en el almacén, no al marcar «Armado» | Una orden hecha no se reabre en Odoo: así «deshacer» no exige desarmar ni duplica asientos |
| M126-09, 7 | Los muebles de una orden con varios comparten su orden de trabajo | Las órdenes son por tipología |
| M126-12, 5 | En el despiece posterior al pedido, las piezas no cambian si el costeo es por pieza | Ya están pedidas como salidas del corte |
| M126-13, 4 | Con «Por pieza», lo de solo corte llega y se despacha como sus piezas | Sus piezas son los productos que entrega el corte |
| M126-14 | En solo corte el valor de inventario del mueble no sube | Ver sección 3 |
| M126-14, 4 | Lo ya entregado se avisa; la devolución se hace en la entrega nativa | Sin asistente propio |

## 7. Configuración para encenderlo

1. Ajustes › Manufactura › «Orden de corte global por requerimiento».
2. Grupo «Jefe de planta de producción» y «Jefe de producción» de la compañía.
3. En cada almacén, «Almacenero» y «Piezas cortadas». En los tableros y cantos,
   nombre, detalle y color para planta; en las ubicaciones, nombre para planta.
4. Manufactura › Configuración › «Familias de material»: sus categorías.

5. Despiece: «Usar despiece», sus umbrales y la categoría de los productos-pieza
   (Ajustes › Manufactura); columnas en «Formato de carga del despiece».
6. «Costeo por medida» en el tipo de operación de corte, cuando se decida.

## 8. Pruebas

`al_construction_planner_suite/tests/test_package_126_stage1.py`, cada rol con su
usuario y sin administrador.

Entregas 2 y 3: `test_package_126_stage2.py`, con salida, tránsito, recepción y
entrega a producción. Los recorridos de pantalla comprueban en 1280 × 800 que no
haya desplazamiento horizontal y que todo objetivo mida 44 × 44 px. Incluye las
cuatro reglas de costo con su cuadre, 2,000 piezas y el exceso con los dos motores
(Aprobaciones, sin ruta configurada).

Se cambió en `test_package_125.py` el texto de la actividad («Revisar y pedir
material»).

### Verificación en newallcenter-dev1 (03-dic-2026)

Con usuarios de prueba, uno por rol, y la ruta de Aprobaciones de la base: un
requerimiento de 14 muebles desde el pedido hasta el almacén, otro con «Costeo
por medida» y otro sin plan, en una obra de prueba. Capturas por criterio
junto a la pantalla del prototipo, fuera del repositorio. Los costos cuadran:
lo entregado por el corte es igual a lo consumido.

Defectos que encontró la verificación y sus pruebas:

| Defecto | Corrección | Prueba |
|---|---|---|
| Al cargar el menú sin caché, el jefe de planta no podía leer la acción de inicio y Odoo no abría | Se lee con `sudo` | `test_package_126_stage1` (sin caché) |
| Con Aprobaciones y exceso pendiente, el corte no iniciaba | Solo se bloquea terminarlo (M126-03) | `test_excess_pending_cuts_but_does_not_finish` |
| Con «Piezas cortadas» fuera de Existencias y la ruta «de existencias o, si no hay, otra regla», la salida dejaba stock negativo | El traslado se enlaza con la salida del corte | `test_pieces_leave_from_where_the_cut_leaves_them` |
| Con costeo por medida, los productos-pieza sin ruta no viajaban, y un tránsito bajo la planta de corte se saltaba la guía | Toman las rutas de su paquete; el enlace solo aplica a ubicaciones internas | `test_piece_costing` |
| Con costeo por medida, el tiempo previsto era por pieza | Es por mueble | — |
| La obra del despiece escrita con su código daba aviso | Se compara con código y nombre | — |
| El total de planchas al pie y en la ventana difería si un retazo cubría la fracción | Siempre planchas enteras: el almacén cubre después | — |
| Textos («Almacén ALMACEN…», plurales), orden de departamentos y 8 filas en la tablet | Corregidos | Recorridos de pantalla |

Condiciones vistas: un mueble cuya lista de materiales no está por etapas frena el
pedido para corte con su nombre; un retazo de la banda R10 es merma y no crea retazo.

Pendiente: la plantilla oficial v1.0 del despiece (se probó con un archivo propio
de sus columnas) y el escaneo con una tablet real.
