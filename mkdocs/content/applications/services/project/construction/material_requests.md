---
modulos: [al_construction_material_request, al_construction_planner_mrp_request, al_construction_planner_mrp_request_sale, al_construction_planner_mrp_request_subcontract, al_construction_portal]
---

# Requerimientos de materiales

El **requerimiento de obra** es el documento con el que la obra pide
materiales a la oficina. El residente lo crea para una obra, se aprueba por
niveles y Logística lo procesa con un botón: por cada material, lo que hay
libre en el almacén central sale a la obra por transferencia interna y lo que
falta pasa a compras como requerimiento de compra ya aprobado. Así el pedido no
viaja por correo ni Excel, todos ven si se aprobó, el almacén despacha
reservando y Compras no vuelve a comprar lo que ya había.

Lo usan residentes y personal de obra (piden), jefes de proyecto y gerencia de
operaciones (aprueban), Logística (procesa y despacha) y Compras (compra).

El consumo del material en la obra, el control de presupuesto por partida y la
aprobación de las órdenes de compra quedan fuera. El control del saldo contra
el plan de la obra lo agrega la [planificación de obra](planning.md).

![Requerimiento procesado con lo despachado y lo que pasa a compra](material_requests/request-processed.png)

## Configuración

1. Instale **Requerimientos de obra** (`al_construction_material_request`).
   Instala los módulos de la comunidad (OCA) **Requerimiento de compra**
   (`purchase_request`) y **Aprobación por niveles** (`base_tier_validation`).
2. Vaya a **Requerimientos de obra ‣ Configuración ‣ Ajustes** y complete el
   **Almacén por defecto** (existencias del almacén central, incluidas sus
   sububicaciones; lo usan las líneas que ninguna ruta abastece),
   la ubicación padre **OBRAS**, el tipo de operación **Despacho a obra** y la
   recepción de compras. **Completar configuración** rellena lo que falte.
   Si los proyectos se llaman «código nombre» (`ROOFG-04-25 ROOF GARDEN`),
   active **El nombre del proyecto empieza con el código de obra**: el código
   se toma de la primera palabra, la ubicación se llama `ROOFG-04-25` y la
   cuenta analítica lleva ese código y el nombre `ROOF GARDEN`.
3. En cada obra, vaya a **Proyecto ‣ (proyecto) ‣ Ajustes**, active **Es obra**
   y asigne el **Jefe de proyecto**. Al marcarla se hace el **alta de obra**:
   la cuenta analítica de la obra (plan de proyectos) y su ubicación
   `OBRAS/<código>`, o `OBRAS/<obra>` si no tiene **Código de obra**. Si ya
   existe una ubicación con ese nombre bajo la ubicación padre, se reutiliza.
4. En **Requerimientos de obra ‣ Configuración ‣ Reglas de aprobación**, defina
   los niveles, los revisores, el dominio por monto y **Aprobar por
   secuencia**.
5. Asigne los grupos: **Solicitante** (obra), **Aprobador** (jefes),
   **Logística** (almacén), **Administrador** y **Gerencia de operaciones** para
   el nivel por monto. El **Valor estimado** solo lo ven **Ve montos**
   (incluido en Administrador y en Gerencia de operaciones) y, con el
   planificador, quien ve montos en él.
6. Si los materiales salen de varios almacenes, Logística configura las rutas
   nativas de Inventario: cada regla dice «para abastecer este destino, toma de
   este almacén» y se asigna a la categoría de producto (por ejemplo, «Obras
   desde Puente Piedra» para las categorías que salen de allá). En el almacén,
   la pestaña **Requerimientos de obra** tiene su **Tipo de despacho a obra**;
   vacío, se usa el de la compañía. Pruebe cada ruta nueva con una compra y un
   requerimiento: una ruta entre almacenes puede imponerse sobre «Comprar».
7. Contabilidad configura la cuenta de compra en las categorías de producto.

![Ajustes del requerimiento de obra con el origen y los tipos de operación](material_requests/settings.png)

!!! warning "Importante"
    Si se instala `purchase_request_tier_validation`, los requerimientos de
    compra pedirían otra aprobación. Agregue el dominio
    `[('construction_request_id', '=', False)]` a sus reglas para excluir los
    que nacen de un requerimiento de obra.

## Conceptos

| Término | Significado |
|---|---|
| Obra | Proyecto marcado como obra, con su ubicación `OBRAS/<código>` y su cuenta analítica |
| Código de obra | Código corto de la obra (`ROOFG-04-25`): nombra su ubicación y es el código de su cuenta analítica |
| Pedir al almacén | Almacén del que sale cada línea: el que da la ruta nativa de su destino o, sin ruta, el almacén por defecto |
| Disponible en origen | Stock libre hoy (no reservado) en el almacén de la línea, en su unidad |
| Disponible al procesar | Foto del stock libre en el momento de procesar |
| Vía almacén central / Directo a obra | Cómo llega lo que se compra, por línea (**Si hay que comprar**) |
| Valor estimado | Cantidad × costo de cada material; lo usan las reglas de aprobación |

Todo traslado de bienes entre establecimientos de la misma empresa se sustenta
con guía de remisión remitente, motivo **04, Traslado entre establecimientos de
la misma empresa**. El despacho a obra lleva ese motivo para que la guía
electrónica salga correcta.

## Pedir materiales

1. Vaya a **Requerimientos de obra ‣ Requerimientos ‣ Requerimientos ‣ Nuevo**.
2. Elija la **Obra** y la **Fecha requerida**, y agregue los materiales con su
   cantidad. El requerimiento toma la ubicación de la obra y su analítica, y
   recibe el número `RQO/AAAA/#####`. La cabecera muestra el **Almacén por
   defecto** del que se pide (lo cambia solo Logística), la **Distribución
   analítica** y el **Jefe de proyecto**; debajo, escriba las **Indicaciones
   para logística** (acceso a la obra, horario de recepción).
3. Haga clic en **Solicitar aprobación**. El requerimiento pasa a **En
   aprobación** con una revisión por nivel; si ninguna regla aplica, pasa
   directo a **Aprobado**.

![Requerimiento en borrador con la obra y los materiales](material_requests/request-draft.png)

El formulario y las líneas se adaptan al celular: los materiales se muestran
como tarjetas.

Para material no previsto, marque **Material extra** y elija el **Motivo del
extra** (**Merma**, **Error de medida**, **Cambio del cliente** o
**Reposición**): sin motivo no se envía. El filtro **Material extra** los
separa en la lista. Con el planificador de obra, todo extra lo revisa la
Jefatura de Proyectos y se puede descontar a una contrata: vea
[Material extra y descuento a la contrata](planning/extra_material.md).

### Elegir niveles y etapas desde el plan

Con la [planificación de obra](planning.md) instalada, el borrador muestra el
recuadro **¿Para qué es el material?** debajo de la obra. Lo usan el
supervisor, el jefe de producción, el jefe de proyectos y el asistente de
proyectos, con el grupo **Solicitante**.

Las **Etapas** van primero: si elige una de Producción, debajo aparece la
**Planta**, y los selectores de nivel solo muestran los niveles que llevan esa
etapa en la plantilla. Con niveles, el campo **Tarea** de la cabecera se oculta.

Cada campo del recuadro tiene un **?** con la orientación de qué se elige y
qué pasa si se deja vacío. La de cada nivel se escribe en **Planificación de
obra ‣ Configuración ‣ Plantillas de niveles**, columna **Orientación en el
requerimiento**; vacía, se usa el texto por defecto de la función del nivel.

1. Elija los niveles en cascada. Hay un selector por cada nivel de la
   plantilla de la obra (Piso, Departamento, Ambiente, Mueble en mobiliario;
   Disciplina, Subpartida, Partida en una constructora) y cada lista muestra
   solo lo que cuelga de lo elegido arriba. Un nivel sin elegir significa
   «todos los de arriba»: si solo elige pisos, entra todo lo que cuelga de esos
   pisos. Un nivel que la obra no tiene no aparece. Cada opción de la lista
   muestra su camino y su tipología («Piso 19 · 1907 · Closet 2 · CL-09») y
   la búsqueda mira todo ese texto: escribir «1907» deja los ambientes de ese
   departamento.
2. Elija las **Etapas** (vacío: todas). La lista trae las etapas del perfil
   de vertical de la obra y las que usa su plan: una obra de mobiliario no
   ofrece las de construcción por partidas. Cada línea guarda su etapa en la
   columna **Etapa**.
3. En una obra de mobiliario, elija el **Tipo de ambiente** (Cocina, Closet,
   Baño, Lavandería, Ducto…; varios a la vez). La lista muestra cuántos
   ambientes de cada tipo hay bajo lo elegido arriba, y **Sin tipo** reúne los
   ambientes sin tipología. Vacío: todos. Con tipos elegidos, **Ambiente** es
   opcional y ofrece solo los de esos tipos. Así, «las cocinas de cinco pisos»
   se piden eligiendo la etapa, los pisos y el tipo, sin abrir la lista de
   ambientes.
4. Si el material es para una tarea del Gantt que no es nivel del plan
   (movilización, obras provisionales), elíjala en **Tarea del Gantt** (una
   sola). Esa tarea no tiene líneas en el plan: **Traer materiales del plan**
   no la usa y los materiales que agregue a mano quedan cargados a ella. Si
   eligió niveles y tarea, un aviso lo recuerda.
5. Revise la línea que está a la izquierda del botón: dice lo que se va a
   traer («Se traerá el saldo del plan de 14 ambientes de Piso 02: 11 closets
   y 3 cocinas, etapa Acabado.»). Haga clic en **Traer materiales del plan**.
   Se crea una línea por material, nivel y etapa con lo que falta pedir del
   plan, agrupada en el nivel más bajo que eligió. La columna **Nivel**
   muestra la ruta corta («Dpto 102 / Cocina»). Con tipos elegidos, sale una
   línea por cada tipo, con la columna **Tipo de ambiente** y la analítica de
   la obra y del Rubro de ese tipo.
6. Corrija cantidades o borre líneas antes de **Solicitar aprobación**. Una
   línea que agrega a mano toma el nivel y la etapa del recuadro cuando hay
   uno solo elegido; si eligió varios, indíquelos en la línea.

La **Fecha requerida** sale de la fecha de necesidad más temprana del plan. Si
esa fecha ya pasó, se propone la de hoy para que el requerimiento no nazca
vencido.

Cada línea traída queda enlazada a sus líneas del plan: **Saldo** y
**Control** muestran el saldo y marcan **Excede el plan** si pide más. Pulsar
otra vez el botón solo agrega lo que falta: una línea ya traída no se repite.
Una obra sin plan vigente funciona como siempre: se agrega el material a mano.
Si el plan se aprueba después, el borrador lo toma solo: aparece en **Plan de
recursos** y el historial avisa que ya puede traer los materiales. Desde
**Solicitar aprobación**, el requerimiento conserva el plan con el que se pidió.

El asistente **Requerimiento de obra** del plan sigue siendo la vía completa
(agrupa por piso, departamento o ambiente y crea un requerimiento nuevo); este
botón llena el requerimiento abierto.

#### Material de producción

Mientras la orden de fabricación del planificador no esté en uso, el jefe de
producción también pide por aquí eligiendo la etapa **Producción**. Aparece el
campo **Planta**: elija la preproducción de la planta (por ejemplo,
`BRE/Preproducción` o `PPD/Preproducción`). El material de Producción se
despacha a esa ubicación y el de las demás etapas a la obra, en una
transferencia por destino; el costo sigue yendo a la obra por la analítica de
la línea.

Configuración:

- Marque **Preproducción de planta** en la ubicación (Inventario ‣
  Configuración ‣ Ubicaciones) para que se pueda elegir como planta.
- **Planificación de obra ‣ Configuración ‣ Ajustes ‣ Abastecimiento ‣
  Permitir la etapa Producción en el requerimiento de obra** (activo por
  defecto). Al desactivarlo, la etapa Producción deja de aparecer y un
  requerimiento con líneas de Producción no se envía.

## Aprobar

1. Los revisores filtran **Necesita mi revisión** y abren el requerimiento.
2. Haga clic en **Validar** o **Rechazar**. Con la última validación queda
   **Aprobado**; un rechazo deja **Rechazado**.
3. Para corregir un rechazado, haga clic en **Volver a borrador**: se borran las
   revisiones y se puede pedir aprobación de nuevo.

Con la regla de demostración, el jefe de proyecto revisa todos los pedidos y
la gerencia de operaciones además los que superan S/ 10 000.

!!! tip "Consejo"
    Con el planificador y el motor **Aplicación Aprobaciones**, el requerimiento
    sin cambios frente al plan va directo al almacén y los cambios de material o
    de cantidad se aprueban en **Aprobaciones**, según la tabla de rutas (ver
    [Aprobaciones del plan y del requerimiento](planning/approvals.md)).

![Regla de aprobación por niveles con el umbral por monto](material_requests/approval-rule.png)

## Procesar el pedido

Logística abre el requerimiento aprobado y hace clic en **Procesar**. Por cada
línea:

- lo que hay libre en el central entra en una transferencia **Despacho a obra**
  reservada;
- lo que falta pasa a un requerimiento de compra ya aprobado, porque el de obra
  ya pasó su aprobación;
- si la compra llega **Vía almacén central**, se crea además la transferencia
  central → obra en espera de la compra.

Sale una transferencia por almacén de origen y destino: si un material viene
de Puente Piedra y otro de Breña, salen dos despachos, cada uno con el tipo de
despacho de su almacén. La cabecera resume **Pedir al almacén** («ALMACEN
BREÑA · 22 · ALMACEN PUENTE PIEDRA · 2») y lo libre se lee en el almacén de
cada línea. Logística puede cambiar el almacén de una línea antes de procesar.

El requerimiento pasa a **En proceso** y el chatter anota la división de cada
material («… libres en ALMACEN BREÑA · Reservado para despacho desde ALMACEN
BREÑA: 884 Unidades (BRE/DO/00028, por validar)»). Al validar cada despacho,
otra nota dice qué salió, de qué almacén, quién lo validó, cuántos materiales
quedan pendientes (por despachar y en compra) y la orden parcial si la hubo. Si al reservar se obtiene menos de lo calculado (otro pedido se llevó
el stock), la diferencia pasa a compra y el chatter lo anota. Un pedido en una
unidad distinta (por ejemplo, docenas) se divide en la unidad de la línea.

### Despachar

En **Transferencias** del requerimiento, el almacén valida el despacho. El
material queda en `OBRAS/<obra>` y la guía de remisión sale con el motivo 04.
Cada línea del requerimiento tiene su propio movimiento, aunque el mismo
producto se pida para dos niveles: lo validado llega a cada línea. Hasta que
el almacén valida, la línea dice **Por despachar**.

Si el tipo de operación del despacho está marcado **Despacho a obra por
unidad**, la transferencia toma el departamento de sus líneas cuando todas son
de un mismo departamento. El departamento solo es obligatorio si el despacho
lleva productos de módulo: el material de un requerimiento (tornillos,
accesorios) se valida sin él, aunque se haya pedido para varios departamentos
o para todo el piso.

Para pegar en el bulto, imprima en la transferencia **Imprimir ‣ Vale de
despacho** (la opción solo sale en transferencias con requerimiento). El vale
lista todo el requerimiento, sin precios ni stock del almacén:

| Columna | Qué dice |
|---|---|
| Pedido | Lo pedido en la línea |
| Despachado antes | Lo despachado a la obra en otras transferencias |
| En este bulto | Lo preparado en esta transferencia o, ya validada, lo hecho |
| Pendiente | Pedido menos despachado antes menos este bulto |
| Situación | **Completo**, **Va completo en este bulto**, **Por despachar** con la transferencia, **En compra** con el requerimiento de compra (y la OC con su fecha de llegada) o **Cancelado** |

Las filas que no van en el bulto salen en gris. Bajo la tabla, un resumen
(«En este bulto: 1 de 2 materiales. Pendientes: 1 (en compra).») y las firmas
de quien despacha y de quien recibe en obra (o en el área, en un interno).
**Despachado por** es quien validó la transferencia (queda en **Logística PE ‣
Validado por**) o, si aún no se valida, quien imprime. Marcando varias
transferencias sale un vale por cada una.

En **Ajustes ‣ Vale de despacho** se cambian los textos de las firmas, se deja
en blanco **Despachado por** mientras la transferencia no está validada y se
quita la columna **Despachado antes**.

#### Productos por despachar

El almacenero trabaja por producto en **Inventario ‣ Operaciones ‣ Traslados
‣ Productos por despachar** (basta **Inventario: Usuario**). La lista muestra
los productos de los despachos de requerimientos que aún no se validan,
agrupados por requerimiento y luego por transferencia, con demanda, cantidad y
estado. Al hacer clic en una fila se abre su transferencia para validarla; al
validarla, sale de la lista. En el buscador están **Por almacén** y **Obra**, y
con las filas marcadas, **Imprimir ‣ Vale de despacho** saca un vale por
transferencia.
Un traslado interno entre el central y la obra no genera asiento contable: la
analítica viaja en el movimiento solo como trazabilidad.

### Despacho en dos pasos (con tránsito)

Cuando el material viaja varios días o la obra debe confirmar lo que llega, el
despacho se hace en dos pasos: el almacén lo saca a una ubicación de tránsito y
la obra lo recibe. Logística no hace nada distinto: lo decide la configuración
del almacén.

**Configuración** (una vez por almacén, en Inventario):

1. Cree una ubicación de tipo **Tránsito** del almacén (por ejemplo,
   `BRE/Tránsito a obra`).
2. Cree un tipo de operación de salida con esa ubicación como **Ubicación de
   destino predeterminada**, y uno interno de recepción del tránsito a la
   ubicación padre de las obras.
3. Cree una ruta con una regla **Empujar a**: del tránsito a la ubicación padre
   de las obras, con el tipo de recepción. Márquela para el almacén.
4. En el almacén, pestaña **Requerimientos de obra**, elija la salida como
   **Tipo de despacho a obra**.

**Qué pasa:**

1. **Procesar** crea la salida al tránsito. Cada movimiento lleva la obra como
   ubicación final, y el encabezado lleva la obra, el requerimiento y la
   **Dirección de entrega** para la guía: la de la venta de la obra o, sin
   venta, la del cliente del proyecto. En mobiliario lleva también el
   departamento.
2. Al validar la salida, Odoo crea la recepción en obra en **Listo**, con el
   mismo requerimiento, la obra y el origen. Sale el aviso **Entrega en camino**.
3. Mientras la recepción está pendiente, lo enviado cuenta como **Despachado** y
   no como **Recibido en obra**. El botón **En tránsito** del requerimiento
   lleva a esas recepciones.
4. El residente confirma la recepción en el portal de obra, donde aparece como
   «Requerimiento de obra · RQO/… · …». Lo recibido sube y, si llegó todo, el
   requerimiento pasa a **Hecho**. Si falta algo, queda en proceso con la
   entrega parcial. Los faltantes o daños se anotan en el texto de la recepción.

Si el tipo de despacho del almacén no va a un tránsito, el despacho sigue en un
paso.

### Tableros en planchas enteras

Si la compañía tiene activo **Pedir tableros en planchas enteras** (Ajustes ‣
Fabricación ‣ Planchas y retazos), los tableros cuya unidad es una «Plancha
entera» se reparten en planchas enteras: la fracción sube (13.3 → 14), solo se
despachan planchas enteras libres y el resto del entero va a compra. Con 10.6
planchas libres se despachan 10 y se compran 4; la columna **Redondeo a plancha
entera** muestra 0.7. Los demás materiales se reparten como siempre.

Cada movimiento de un tablero guarda su **Necesidad**: el despacho, la parte
que cubre (10), y la entrega que espera la compra, el resto (3.3). Así el
**Redondeo** (0.7) se ve en el movimiento donde está la última plancha.

En el despacho, la columna **Retazo disponible** avisa si hay un retazo libre
del mismo tablero que alcanza para la fracción. Es solo un aviso: para usarlo,
el almacenero pulsa **Cubrir con retazo** en la línea del tablero, como en el
[despacho a producción](planning/production_order.md#cubrir-con-retazo). Con
necesidad 7.2 se despachan 7 planchas y el retazo (por ejemplo, un R25 del 20.7
%) va en el mismo despacho con su lote. La línea del requerimiento cuenta el
retazo por su fracción de plancha (7 + 0.21 cubren 7.2) y su redondeo queda en
0.01. **Quitar retazo** vuelve a pedir la plancha entera.

### Despacho a la preproducción de una planta

Lo que el requerimiento lleva a una ubicación marcada **Preproducción de
planta** sale con el tipo **Elegir componentes** del almacén de la planta, el
mismo que usa Odoo para llevar material a producción (fabricación en dos o tres
pasos). Lo que va a la obra sale con **Despacho a obra**. Los dos los valida el
almacén.

### Pedir reposición a planta

Cuando un mueble o una pieza llega mal o se daña en la obra, el residente crea
una reposición en **Requerimientos ‣ Reposiciones a planta** o desde el celular.

1. Elija el **Nivel**: el mueble o el ambiente. La obra define hasta qué nivel
   hay que precisar en **Nivel de la reposición**. El nivel se busca por partes:
   «201 CL03» encuentra el closet CL03 del Dpto 201.
2. Elija el **Motivo** y escriba qué pasó. Adjunte las fotos.
3. En **Piezas**, haga clic en **Elegir del despiece del mueble** y marque las
   piezas con su cantidad, o escriba la pieza a mano. Para fabricar un producto
   completo, elija **Producto**.
4. Haga clic en **Enviar a la planta**.

El encargado de la planta de las reposiciones recibe la actividad **Aprobar
reposición**. Al **Aprobar** elige el material que usará, con lo que hay en su
almacén, y Odoo crea la orden de fabricación confirmada. Si la **Rechaza**,
escribe por qué y quien la pidió recibe el aviso. Después, la reposición muestra
**Pedida a planta**, **En fabricación**, **Despachada a obra** y **Recibida en
obra** sin que el residente entre a Fabricación.

La planta de las reposiciones se elige en **Ajustes ‣ Fabricación**, en **Tipo
de la reposición a planta**. La aprueba el encargado de producción de ese
almacén o el jefe de producción.

### Costo y cobro de una reposición

La pestaña **Costo y cobro** muestra el costo real de la orden y quién lo asume.
Se propone según **Quién asume** del motivo: la empresa, la contrata o el
cliente. La jefatura de proyectos puede cambiarlo hasta que se apruebe el
documento. Al terminar la orden, Odoo crea:

- el **cambio de obra** en borrador: «Rehacer», o «Adicional» por cobrar si se
  marca **Cobrar al cliente**;
- el **deductivo** pendiente en la orden de la contrata, si se marca **Cobrar a
  la contrata**.

En una obra sin plan el cambio también se aprueba; sus líneas entran al plan
cuando se apruebe el primero.

### Comprar y recibir

1. Desde **Req. de compra**, Compras crea la orden de compra. Toma la fecha
   requerida y la analítica de cada línea; lo que va al central y lo que va
   directo a obra no se mezclan en una misma línea.
2. Al recibir:
    - **Vía almacén central**: entra al central y la salida a la obra queda
      reservada con exactamente lo recibido;
    - **Directo a obra**: entra a la ubicación de la obra.
3. Cuando todo lo pedido está en la ubicación de la obra, el requerimiento pasa
   solo a **Hecho**. Una devolución de la obra al almacén resta de **Recibido en
   obra**.

#### Comprar a varios proveedores

**Crear solicitud de presupuesto** muestra, por línea, lo **Pedido**, lo que
está **Ya en órdenes** y lo que queda **Por ordenar**.

1. Revise **Cantidad a comprar** (propone lo que queda por ordenar) y el
   **Proveedor** de cada línea (propone el preferido del producto). Una línea
   con cantidad 0 queda fuera.
2. Para poner el mismo proveedor en varias, marque las líneas, elija el
   **Proveedor para las líneas marcadas** y pulse **Aplicar**.
3. Lea el resumen: cuántas solicitudes salen y con cuántas líneas.
4. Pulse **Crear solicitudes de presupuesto**: nace una por proveedor. Si eligió
   una **Solicitud de presupuesto** existente, recibe solo las líneas de su
   proveedor.

En **Compras ‣ Órdenes ‣ Líneas de solicitud de compra**, cada línea muestra su
proveedor y sus órdenes con el estado, y el filtro **Por ordenar** deja las que
aún tienen saldo. Cancelar una solicitud devuelve su cantidad a **Por ordenar**.

### Compra masiva consolidada

Compras junta en una sola orden lo que piden varias obras:

1. Vaya a **Compras ‣ Pedidos ‣ Compra masiva**. Aparecen las líneas de las
   solicitudes de compra aprobadas de todas las obras que todavía no están en
   una orden, agrupadas por producto, con su total **Por ordenar**.
2. Marque las líneas que va a comprar y use **Acción ‣ Crear petición de
   oferta**. Elija el proveedor y, si quiere sumarlas a una orden en borrador,
   la **Orden de compra**.
3. Se crea una sola línea por producto con la suma exacta, a stock general, sin
   analítica de las obras.

| Solicitud | Obra | Pedido | Comprado |
|---|---|---:|---:|
| PR00005 | ACACIAS 353 | 100 | 100 |
| PR00006 | TORRE A | 40 | 40 |
| PR00007 | ACACIAS 353 | 25 | 25 |
| **Orden** | | | **165** |

- Cada solicitud, y el requerimiento de obra que la originó, muestra como
  comprado solo su parte, aunque la orden tenga una sola línea.
- El origen de la orden nombra todas las solicitudes con su obra: «PR00005
  (ACACIAS 353), PR00006 (TORRE A), PR00007 (ACACIAS 353)».
- Si la orden compra más que lo pedido (mínimo del proveedor, redondeo), el
  exceso se reparte en proporción a lo que pidió cada solicitud.
- Lo que va directo a una obra conserva su destino y no se mezcla con el stock
  general.
- Una línea ya puesta en una orden sale de la lista; si la orden se cancela,
  vuelve.

### Devoluciones desde la obra

Lo que vuelve de la obra al almacén se descuenta de lo entregado: la columna
**Devuelto de la obra** lo muestra en cada línea, quien lleva el requerimiento recibe
una actividad para revisarlo, y el plan cuenta solo lo que quedó en la obra.

Si una línea no va a completarse, use **Cerrar con lo recibido** en un requerimiento
en proceso. Marque las líneas que da por terminadas y confirme: quedan cerradas con lo
recibido, y el plan cuenta ese neto como lo pedido.

### Cancelar

Solo Logística cancela un requerimiento en proceso: se anulan las
transferencias pendientes y las líneas de compra que aún no están en una orden.
Lo despachado se queda en la obra y lo ya pedido al proveedor no se toca; el
chatter lo avisa.

## Requerimiento interno

Administración, Comercial y las demás áreas piden material de oficina o de
consumo (papel, plumones, material de marketing) con el mismo documento:

1. En **Requerimientos de obra ‣ Configuración ‣ Ajustes ‣ Requerimientos
   internos**, elija el plan analítico de las **Áreas** (si existe un plan
   «Área», se toma solo) y pulse **Completar configuración**: cada almacén
   recibe la ubicación **Consumo interno** y el tipo de operación **Consumo
   interno** (secuencia CI). Contabilidad pone la cuenta de gasto en la
   **Cuenta de valoración** de esa ubicación.
2. Con **Todos los usuarios pueden hacer requerimientos internos** (activo por
   defecto), todo usuario interno tiene **Solicitante interno**: pide solo
   internos y ve solo los suyos. Apagado, el grupo se asigna a mano. El
   **Solicitante** sigue haciendo los dos tipos.
3. En **Requerimientos ‣ Requerimientos internos**, el usuario crea el pedido
   con su **Área** (sin obra) y los materiales, y lo envía. Lo aprueba el jefe
   de su departamento (regla «Requerimiento interno: jefe del departamento»);
   si quien pide no tiene jefe en su ficha, lo aprueba el grupo de **Aprueba el
   requerimiento interno si quien pide no tiene jefe** (por defecto,
   Logística; vacío, se aprueba al solicitarlo). La regla de gerencia por monto
   se agrega en **Reglas de aprobación**.
   Con el motor **Aplicación Aprobaciones**, el interno va a Aprobaciones con
   los mismos aprobadores (el jefe del departamento o ese grupo) y se aprueba
   desde el mismo requerimiento.
4. Logística lo procesa igual que uno de obra: lo disponible sale por
   **Consumo interno** y lo que falta va a un requerimiento de compra con la
   analítica del área. El pedido aparece en **Productos por despachar** y su
   vale muestra **Área** en lugar de **Obra**.

Al validar la salida baja el stock y el costo va a la cuenta de gasto de la
ubicación con la analítica del área. Los requerimientos internos no muestran
los controles del planificador (plan, niveles, etapas ni exceso).

## Ejemplo

Datos de demostración «DEMO RQO»: obra **Colegio A**, almacén central con 60
bolsas de cemento libres. Requerimiento `RQO/2026/00245`:

| Material | Pedido | Costo | Libre al procesar | Transferencia | Compra | Llega |
|---|---|---|---|---|---|---|
| Cemento bolsa 42.5 kg | 100 | 29,50 | 60 | 60 | 40 | Vía almacén central |
| Fierro 1/2" | 50 | 46,00 | 200 | 50 | 0 | — |
| Arena gruesa | 8 m³ | 65,00 | 5 m³ | 5 m³ | 3 m³ | Directo a obra |

**Valor estimado**: 100 × 29,50 + 50 × 46,00 + 8 × 65,00 = 2 950,00 + 2 300,00
+ 520,00 = **S/ 5 770,00**. Solo revisa el jefe de proyecto; un pedido de 400
bolsas (S/ 11 800,00) pasaría además por gerencia.

1. **Procesar** crea el despacho a obra con 60 bolsas, 50 fierros y 5 m³ de
   arena, reservado; un requerimiento de compra con 40 bolsas (vía central) y
   3 m³ (directo a obra); y la transferencia central → obra de 40 bolsas en
   espera de la compra.
2. El almacén valida el despacho, sin asiento contable y con guía motivo 04.
3. La orden de compra pide 40 bolsas con destino el central y 3 m³ con destino
   final la obra.
4. La factura del proveedor la registra Contabilidad como cualquier compra; la
   cuenta sale de la categoría del producto. Por ejemplo:

    | Cuenta | Descripción | Debe | Haber |
    |---|---|---|---|
    | 6031 | Compras: 40 × 29,50 + 3 × 65,00 | 1 375,00 | |
    | 40111 | IGV 18 % sobre 1 375,00 | 247,50 | |
    | 4212 | Facturas por pagar al proveedor | | 1 622,50 |
    | | **Totales** | **1 622,50** | **1 622,50** |

5. Las 40 bolsas entran al central y su salida a la obra queda reservada; los
   3 m³ entran directo a la obra.
6. Con las 100 bolsas, los 50 fierros y los 8 m³ en `OBRAS/Colegio A`, el
   requerimiento pasa a **Hecho**.

## Reportes

- **Vale de requerimiento** (PDF A4): materiales, división, aprobaciones,
  documentos relacionados y firmas.
- **Vale de despacho** (PDF A4): desde la transferencia, para el bulto; desde
  el requerimiento (**Imprimir vale de despacho**, en proceso o hecho), la
  situación de cada material sin la columna **En este bulto**.
- **Materiales pedidos** (Logística): todas las líneas con su situación.
- Lista, tablero, calendario por fecha requerida y actividades.
- Stock por obra: **Inventario ‣ Informes ‣ Existencias**, filtrando la
  ubicación de la obra. El [kárdex valorizado](../../../inventory_and_mrp/inventory/kardex.md)
  registra los traslados.

![Vale del requerimiento con materiales, aprobaciones y firmas](material_requests/request-voucher.png)

## Casos especiales

| Situación | Qué pasa | Qué hacer |
|---|---|---|
| No se pidió aprobación | Ninguna regla aplicó (sin jefe de proyecto o bajo el umbral) | Revisar las reglas y el jefe de proyecto de la obra |
| **Disponible en origen** en 0 aunque hay stock | El stock está reservado por otro documento o en otro almacén | Revisar reservas, la ruta del producto y el almacén de la línea |
| El residente no ve el requerimiento | Solo ve los suyos y los de obras que sigue o dirige | Hacerlo seguidor de la obra o asignarlo |
| «Indique el motivo del material extra» | Es un extra sin motivo | Elegir el **Motivo del extra** |
| «El almacén … no tiene ubicación de consumo interno» | Falta configurar el consumo interno | **Completar configuración** en los ajustes |
| El interno no pidió aprobación | El solicitante no tiene jefe y el ajuste del aprobador sin jefe está vacío | Completar su ficha o elegir el grupo en los ajustes |
| «… se entrega en planchas enteras: 7.5 no es válido» | Se validó fracción de un tablero | Validar planchas enteras |

Cada compañía tiene su configuración y sus reglas.

!!! info "Ver también"
    - [Planificación de obra](planning.md)
    - [SUNAT: guía de remisión remitente](https://orientacion.sunat.gob.pe/02-guia-de-remision-remitente)
    - [MEF: Plan Contable General Empresarial](https://www.mef.gob.pe/es/consejo-normativo-de-contabilidad/plan-contable)
    - [Ubicaciones en Odoo 19](https://www.odoo.com/documentation/19.0/applications/inventory_and_mrp/inventory/warehouses_storage/inventory_management/use_locations.html) y [Compras](https://www.odoo.com/documentation/19.0/applications/inventory_and_mrp/purchase.html)
    - OCA: [purchase_request](https://github.com/OCA/purchase-workflow/tree/19.0/purchase_request) y [base_tier_validation](https://github.com/OCA/tier-validation/tree/19.0/base_tier_validation)
    - Referencia técnica: [al_construction_material_request](../../../../developer/reference/modules/al_construction_material_request/index.md)
