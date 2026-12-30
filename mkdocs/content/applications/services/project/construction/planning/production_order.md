---
modulos: [al_construction_planner_production, al_construction_planner_approvals_mrp, al_construction_planner_mrp, al_construction_planner_mrp_request, al_construction_planner_mrp_furniture]
---

# Orden de fabricación del mueble

La orden de fabricación que sale del plan lleva sus accesorios de armado,
pedidos sobre lo proyectado de sus módulos, y compara lo **presupuestado**,
lo **requerido** y lo **consumido** por material. El planificador suma esa
comparación de módulo a obra y por etapa.

## Configuración

1. El puente **Planificación de obra: orden de fabricación del mueble**
   (`al_construction_planner_production`) se instala solo con las
   [aprobaciones en fabricación](approvals.md#orden-de-fabricación).
2. Asigne el grupo **Planificación de obra: jefe de producción**. En cada
   orden, el jefe de producción puede elegir **Pide los accesorios** para que
   otra persona los pida.
3. En **Rutas de aprobación** queda la fila **Accesorios de armado: oficina
   técnica**, con el jefe de proyectos como seguidor.

## Requerimiento de fabricación

El pedido a producción queda guardado como **Requerimiento de fabricación**,
con número propio (RQF/AAAA/NNNNN). Sirve igual en mobiliario (tipologías) y en
construcción por partidas (líneas de producción del plan).

### Pedir a producción

1. En la obra, pestaña **Planificación**, abra **Árbol de recursos**. El plan
   debe estar aprobado o en curso.
2. Marque los ambientes, por ejemplo los de un piso.
3. Haga clic en **Requerimiento de fabricación**, revise la vista previa y
   elija **Una OF por** (Piso o Selección).
4. Haga clic en **Crear requerimiento de fabricación**. Se abre el
   requerimiento con sus ambientes («Piso / Departamento / Ambiente ·
   Tipología») y sus órdenes en **Borrador**.

Cada orden lleva el requerimiento a la vista (etiqueta junto al número y
botón **Requerimiento**) y su **Documento origen** es «RQF/AAAA/NNNNN ·
agrupador · tipología». El plan de recursos deja un mensaje con el enlace al
requerimiento.

Los requerimientos se abren en **Planificación de obra ‣ Abastecimiento ‣
Requerimientos de fabricación**, en **Fabricación ‣ Operaciones ‣
Requerimientos de fabricación** y con el botón **Requerimientos de
fabricación** de la pestaña **Planificación** de la obra.

### Volver a fabricar lo ya pedido

Para rehacer un mueble dañado o perdido, elija **Reposición** en **Tipo** del
mismo asistente y su **Motivo**. La reposición acepta ambientes que ya tienen un
requerimiento, se corta y arma en la planta de las reposiciones de Ajustes (o la
de **Forzar planta**) y no se mide contra el plan: el material empieza con lo que
el plan tiene para esos muebles y su costo va a la etapa analítica del motivo. El
tablero la marca **Reposición**; el filtro y la agrupación **Tipo** la separan.
Al terminar, la pestaña **Costo y cobro** crea el cambio de obra.

### Estado

| Estado | Cuándo (sin contar las órdenes canceladas) |
|---|---|
| Borrador | Todas en borrador |
| Confirmado parcial | Unas confirmadas, otras en borrador |
| Confirmado | Ninguna en borrador y no todas hechas |
| Producido | Todas hechas |
| Cancelado | Todas canceladas |

### Seguir el pedido

- **Órdenes de fabricación**: las órdenes del requerimiento. El menú
  **Planificación de obra ‣ Abastecimiento ‣ Órdenes de fabricación** las abre
  en borrador y agrupadas por requerimiento; el menú de Fabricación abre como
  siempre.
- **Órdenes de corte**: las órdenes hijas de otra planta. Llevan el
  requerimiento, pero no cuentan en su estado.
- **Entregas a producción**: las transferencias que llevan el número. En
  **Inventario ‣ Transferencias**, busque **Requerimiento de fabricación**
  para encontrar todas las entregas, salidas y recepciones de un pedido.

### Cancelar

**Cancelar** en el requerimiento abre un diálogo:

- si todas sus órdenes siguen en borrador, las cancela todas y el
  requerimiento queda **Cancelado**;
- si alguna ya pasó a producción, la muestra arriba (no se cancela) y debajo
  las que siguen en borrador, con **Cancelar las órdenes en borrador** y
  **Volver**;
- sin órdenes en borrador, solo informa.

Los ambientes de las órdenes canceladas vuelven a la vista previa del
asistente. El historial del requerimiento dice quién canceló y qué órdenes.

## Analizar y aprobar un requerimiento en bloque

En mobiliario, con **Fabricación en bloque** activo, el requerimiento se pide
para un piso, un tipo de ambiente o una selección del árbol de recursos. Con
**Analizar y aprobar antes del corte** activo (en **Ajustes ‣ Fabricación ‣
Órdenes del plan de obra**), el jefe de planta compara el material real con el
plan y lo aprueba antes de pedir para corte. La barra de pasos de la vista de
trabajo muestra el paso **Analizar y aprobar**.

El análisis tiene su propio estado. Sale en la cabecera y en la tarjeta del tablero:

| Estado | Qué significa |
|---|---|
| En análisis | El material aún no se aprueba; **Pedir material para corte** no aparece |
| Por aprobar desvío | El desvío espera a la jefatura |
| Aprobado | Se puede pedir para corte |

Sin el ajuste, el requerimiento nace **Aprobado** y se pide para corte
directamente.

### Versus

El segmento **Versus** de la vista de trabajo compara, material por material
(tableros primero, luego cantos), el **Plan** con el **Real**, con la
diferencia y el desvío. Tiene dos bloques, **Para corte** y **Para armado**, cada uno con su
planta, cuántos materiales lleva y cuántos pasan la tolerancia:

- **Real** es lo que se va a pedir para corte. Con despiece cargado, sale del
  despiece; sin despiece, es el plan corregido en el bloque con − / +.
- Al elegir un nivel del árbol (piso, departamento o tipo de ambiente), el
  versus se limita a ese nivel. Con despiece, el real del bloque se reparte por
  el área (tableros) o el canto (cantos) de las piezas de cada mueble.
- **Soles · Cantidad** cambia entre importes y planchas o metros. El costo es el
  del plan para ese material; sin línea en el plan, el costo del producto. La
  elección se recuerda en el navegador.
- Sin el grupo **Ve montos**, solo se ven cantidades.

Si los accesorios cambian después de aprobado el requerimiento y pasan la
tolerancia con la regla **Aprobación adicional**, **Pedir material para armado**
abre **Enviar a aprobación** solo con ellos. El pedido se crea al aprobarse.
Para corregir antes, use **⋯ ‣ Retirar la solicitud del armado**. Las órdenes de
armado heredan lo aprobado y no vuelven a pedirlo.

**Ver por** cambia el árbol entre **Departamento** y **Tipo de ambiente**
(Piso ‣ Cocinas ‣ Cocina · Dpto 201). Aparece si la obra tiene tipos de
ambiente y se recuerda mientras dura la sesión.

### Reparto de los accesorios

Lo cargado en **Para armado** se reparte entre los muebles por armar del nivel
elegido: en unidades enteras, con el resto de a uno. Si el plan ya trae
accesorios, el cambio se reparte en proporción a la receta de cada orden. Debajo
de cada material se lee el reparto («3 en 12 y 2 en 2») y **Ver reparto** lo abre
por orden y mueble.

### Un encargado por planta

En **Manufactura ‣ Configuración ‣ Plantas de producción**, el administrador de
Fabricación elige el **Encargado de producción** de cada planta. Desde entonces:

- el encargado de la planta de corte recibe los avisos del corte, y el de la
  planta de armado, los del armado;
- cada uno trabaja solo su parte; la otra la ve sin poder cambiarla;
- **Mis requerimientos** dice en cada tarjeta si le toca **Corte** o **Armado**.

Una planta sin encargado usa el **Jefe de producción** de la compañía. Este y los
administradores de Fabricación pueden trabajar las dos partes.

### Aprobar

1. En la vista de trabajo, haga clic en **Aprobar requerimiento** (o **Enviar a
   aprobación**, si el material pasa la tolerancia y la regla pide aprobación).
2. Revise el material del plan, el real y el desvío, y la regla de la obra:
   política **Exceso en producción** y tolerancia (del plan, de la obra o de la
   empresa).
3. Escriba, si hace falta, un **Comentario para la jefatura** y confirme.

El resultado depende de la política cuando algún material pasa la tolerancia:

| Política | Al aprobar |
|---|---|
| Solo alerta | Queda **Aprobado**. El jefe de proyectos de la obra recibe una actividad con el versus y la obra un mensaje |
| Aprobación adicional | El botón dice **Enviar a aprobación** y queda **Por aprobar desvío**. Con el motor Aprobaciones sigue la ruta de **Orden de fabricación**; sin él, la jefatura usa **Aprobar desvío** en la vista de trabajo |
| Bloquear | No se aprueba: corrija el material |

El desvío aprobado o informado queda en **Excesos autorizados** y la orden de
corte nace con él: no se vuelve a pedir aprobación al pedir para corte, salvo
que el material haya subido después.

**Volver a analizar** (menú **⋯**) anula la aprobación mientras no se haya
pedido para corte y cancela la solicitud abierta en Aprobaciones. Subir el
material de corte después de aprobar también lo devuelve a **En análisis**.

### Registrar a mano

Si el material real viene de la orden impresa de OptiPlanning y no de un
archivo de despiece:

1. Con el requerimiento **En análisis**, abra el menú **▾** junto a **Cargar
   despiece** y elija **Registrar a mano**. Si la compañía no usa despiece, es
   un botón propio. Solo lo usa el jefe de planta.
2. Corrija cada material con − / + y use **Agregar material** para lo que no
   está en el plan (se compara contra cero).
3. Opcionalmente, **Adjuntar la orden** impresa, y haga clic en **Terminar
   registro**.

El versus dice «Real: registrado a mano» con la fecha, y el historial guarda la versión
anterior. El último registro manda: un despiece cargado después reemplaza lo
manual, y al revés. Lo registrado a mano cuenta como real para **Despiece
obligatorio**, pero es del total: los niveles no tienen real propio.

### Despiece que no calza mueble a mueble

Si el archivo de despiece trae muebles que no calzan con el árbol, la carga
sigue: asignarlos es opcional. El real del requerimiento es el archivo
completo y el versus dice cuántos muebles calzan («N de M muebles calzan con
el plan»). Un nivel sin piezas propias no tiene real.

En el costo **Por área**, la parte de las piezas sin mueble se reparte entre
los muebles en proporción a lo que el plan les asignaba de ese material, o en
partes iguales si el plan no lo trae. La ficha del mueble dice «En proporción
al plan».

### Derivar el corte a otra planta

Antes de pedir el material para corte, **Más ‣ Derivar el corte a otra planta**
cambia la planta de corte de ese requerimiento. El diálogo muestra cuántos
requerimientos tiene en corte cada planta y pide el motivo.

El corte, la entrega del material y el packing de piezas pasan a la planta
elegida, su encargado recibe **Revisar y pedir material** y la cabecera muestra
**Derivado de** la planta anterior. Si el requerimiento se arma en esa misma
planta, las piezas pasan al armado sin traslado.

Lo usan el jefe de producción, los administradores de Fabricación y quienes
tienen el permiso **Deriva el corte a otra planta**. Se ofrecen las plantas con
una operación marcada **Corta piezas**.

### Pedir el material

La vista de trabajo tiene una tabla para **Corte** y otra para **Armado**, con el
plan, lo que se va a pedir, la diferencia y con qué se cubre.

1. Elija todo el requerimiento o un mueble del árbol de la izquierda.
2. Escriba tres letras del material, o escanéelo, y la cantidad. Primero salen
   los materiales con stock en la planta.
3. Corrija las cantidades en la tabla: se guardan al salir del campo.
4. Haga clic en el botón principal. Con lo pedido dentro del plan dice
   **Aprobar y pedir**; si lo excede y la obra pide aprobación, **Enviar a
   aprobación**.

Lo que falta en la planta se trae de la otra y lo que ninguna tiene se manda a
comprar, según **Ajustes ‣ Fabricación**. Para cambiarlo en un material, haga
clic en **Se cubre con**.

Antes de pedir, el menú **Más** permite **Partir requerimiento** o **Fusionar
con otro** de la misma obra. Las dos acciones retiran la solicitud abierta. Si
hay varios para fusionar, elija cuál: ese se cancela y sus muebles pasan aquí.

Un requerimiento cancelado abre en lectura. Dice cuándo y por qué se canceló o
con cuál se fusionó, y **Abrir** lleva al que quedó.

## Del corte a la obra

Cada requerimiento pasa por las etapas en este orden. Una pantalla por etapa;
la barra de pasos muestra la actual.

| Etapa | Quién | Termina cuando |
|---|---|---|
| Por aprobar | Jefe de planta | El material se aprueba |
| Corte | Producción de la planta de corte | Se declara el corte terminado |
| Packing de la planta de corte | Almacén de piezas | Se despachan los bultos |
| Traslado | Almacén de la planta de armado | Se confirma la recepción |
| Armado | Producción de la planta de armado | Los muebles están armados |
| Packing de la planta de armado | Producción embala, almacén da conformidad | Los muebles quedan listos para despacho |
| Despacho a obra | Almacén | La obra recibe en el portal |

Si el corte y el armado son en la misma planta, no hay traslado y queda un solo
packing.

### Tipos de pieza

Los bultos se arman por tipo de pieza (puerta, base, lateral…). Al cargar el
despiece, el sistema reconoce el tipo por su nombre; los textos nuevos se
preguntan una vez y quedan guardados.

- El catálogo está en **Manufactura ‣ Configuración ‣ Tipos de pieza**. Un tipo
  admite varios nombres en **Otros nombres en el despiece**.
- **Asignar tipos a lo ya cargado** completa los despieces anteriores.

### Packing de piezas

1. Elija un tipo y escriba las piezas contadas de cada medida, o haga clic en
   **Todo completo**.
2. Si falta una pieza, elija el **Mueble que espera**. Puede hacer el pedido
   complementario en ese momento.
3. Haga clic en **+ Bulto** para repartir las piezas en más de un bulto e
   imprima las etiquetas.
4. Haga clic en **Cerrar packing** y luego en **Despachar piezas**. Marque los
   bultos que viajan y complete el transporte.

Sin despiece no se compara con la orden: se escriben los bultos y las piezas de
cada tipo.

### Recepción de piezas

Cada tipo llega **Completo**, con **Falta** o **Dañado**. Con falta o daño,
escriba cuántas piezas llegaron, la medida y el mueble que espera. A la derecha,
**Muebles al confirmar** muestra cuántos quedan listos para armar y cuántos
esperan una pieza. Una falta declarada en el packing no se vuelve a preguntar.

### Piezas pendientes

La pestaña **Piezas pendientes** reúne lo que falta de cada mueble:

- **Pedido complementario** abre el pedido de corte con el material y los muebles
  ya elegidos;
- **Recibir pieza** cierra la espera cuando llega la reposición;
- **Apareció la pieza** la cierra sin reposición.

### Pedido complementario para corte

Repone piezas de muebles que siguen en planta. Está en **Más ‣ Pedido
complementario para corte**.

1. Elija por qué se pide, el **Motivo de fabricación** y los muebles.
2. Elija qué planta lo corta. Odoo propone la planta donde están las piezas.
3. Agregue el material y la fecha, y haga clic en **Pedir complementario**.

Si usted es el encargado de esa planta, el pedido queda aceptado. En los demás
casos aparece en la franja **Por aceptar** hasta que el encargado lo acepte o lo
rechace con un motivo; quien lo pidió puede cancelarlo mientras espera. El almacén
entrega el material después de la aceptación.

Para ofrecer una planta, marque **Corta piezas** en su tipo de operación de
fabricación. Para proponer el motivo, complete **Se propone para** en los motivos
de fabricación.

### Armar con una pieza pendiente

Con **Armar con piezas pendientes** activo, un mueble incompleto se puede
empezar; **Armado** se habilita cuando el almacén recibe la pieza. Sin el ajuste,
no se puede empezar.

### Packing y despacho a obra

1. Producción escribe los bultos de cada mueble armado y hace clic en
   **Embalar**.
2. El almacén marca los muebles y hace clic en **Dar conformidad**. Quien embaló
   no puede darla. **Observar** devuelve el mueble con lo que falta corregir.
3. **Despachar a obra** crea una entrega por departamento, con su guía. El mueble
   queda **En camino a obra** hasta que la obra lo recibe en el portal.

La conformidad se activa en **Ajustes ‣ Fabricación**. Apagada, el mueble queda
listo al embalar.

## Tablero de requerimientos en bloque

Está en **Manufactura ‣ Requerimientos ‣ Tablero** y en **Planificación de obra ‣
Abastecimiento ‣ Requerimientos de fabricación**. Tiene una columna por etapa,
con línea morada en las de producción y ámbar en las de logística. La tarjeta
cambia de columna sola al cerrarse la etapa: no se arrastra.

- El requerimiento está en la etapa de su mueble más atrasado. La tarjeta dice
  cuántos ya pasaron: «11 de 14 muebles recibidos».
- Las estrellas fijan la prioridad. La columna se ordena por prioridad y luego
  por fecha; lo que no tiene fecha va al final.
- Si la fecha confirmada no es la del plan, la tarjeta muestra las dos: «para el
  23/12 · plan 14/08».
- Las columnas de obra abren plegadas en Manufactura.

En **Manufactura ‣ Configuración ‣ Etapas del requerimiento** se cambia el
nombre, el subtítulo, si la columna abre plegada y si la etapa se usa.

### Filtros

**Abiertos** está activo por defecto. **Excede el plan**, **Por aprobar
desvío** y **Mis obras** se combinan entre sí: marcar dos muestra los
requerimientos que cumplen los dos. Agrupe por **Etapa** u **Obra**.

Si la búsqueda no encuentra ninguno abierto, dice cuántos cerrados hay. **Ver
también cerrados** los muestra.

### Lista

**Plan** y **Real** son los de la vista de trabajo, en planchas o en soles según
**Soles · Cantidad**. **Desvío** es real menos plan; en soles, un porcentaje.
Pase el cursor sobre **Excede el plan** para ver qué materiales exceden.

### Franja Producción del Inicio

En **Planificación de obra ‣ Inicio**, cada obra con requerimientos en bloque
lleva debajo una franja **Producción** con los requerimientos por etapa y su
estado:

| Texto | Color | Cuándo |
|---|---|---|
| Sin desvíos | Verde | Ningún requerimiento sobre la tolerancia |
| N requerimientos +X %: por aprobar desvío | Rojo | Desvío que espera aprobación |
| N requerimientos +X % sobre el plan (se informó) | Ámbar | Desvío aprobado con la política **Solo alerta** |
| N requerimientos +X % sobre el plan | Ámbar | Desvío sobre la tolerancia sin aviso, por ejemplo aprobado antes del paso de análisis |

Si hay varios casos, la franja muestra el primero de la tabla en orden de
gravedad: rojo, luego ámbar. Sin **Ve montos**, el texto dice «N materiales
sobre la tolerancia».

**Ver** abre el tablero filtrado por esa obra.

## Fecha confirmada por el jefe de producción

Con **El jefe de producción confirma la fecha de cada orden** activado en
**Ajustes ‣ Fabricación ‣ Órdenes del plan de obra**, el **Jefe de
producción** (vacío: los responsables de Fabricación) recibe **una actividad
por requerimiento**: «Revisar y confirmar las órdenes del requerimiento». La
nota lista cada orden con la fecha del cronograma de sus etapas de producción
o el aviso de que sus ambientes no la tienen.

El jefe de producción abre el requerimiento, entra a cada orden, escribe la
**Fecha confirmada** y la confirma. Esa fecha:

- queda como **Fecha límite** nativa de la orden;
- es el nuevo fin de la etapa de producción de sus ambientes en el
  cronograma, con la misma duración, y empuja las etapas siguientes como al
  arrastrar la barra.

Cuando ninguna orden del requerimiento queda en borrador, la actividad se
cierra sola, con la fecha confirmada de cada orden en el comentario. Una orden
creada fuera del asistente con plan de obra conserva su propia actividad
**Revisar y confirmar fecha**. Con la casilla apagada no hay actividad.

Los avisos del asistente (**Ya en una OF**, metrado por aprobar, sin lista de
materiales, sin marcar como medidos) nombran cada ambiente con su
departamento: «Dpto 501 / Cocina, Dpto 502 / Cocina».

## Estación de cada etapa

Con la cadena de plantas en **Configuración ‣ Etapas** (columna **Planta**),
el importador arma una lista de fabricación por etapa. Para que sus órdenes
pasen por una estación y generen órdenes de trabajo:

1. En **Configuración ‣ Etapas**, elija en la etapa su **Estación de la
   etapa** y, si quiere medir la carga, sus **Minutos por unidad** (puede ser
   0). Las dos son de la compañía activa.
2. Al importar el maestro, cada lista por etapa que no tiene operaciones
   recibe una con el nombre de la etapa, esa estación y ese tiempo. Una lista
   con operaciones puestas a mano conserva las suyas; una etapa sin estación
   deja la lista sin operaciones.
3. Para obras importadas antes, use **Completar operaciones** en la obra.

Las cantidades de cada lista suman las de los módulos ya redondeadas como el
plan, así que la orden no sale **Excede lo presupuestado** por céntimos.

## Pedir accesorios de armado

1. En la orden de fabricación, haga clic en **Pedir accesorios**. Se abre un
   pedido con lo proyectado en la sub etapa **Armado** para los módulos de la
   orden: por nivel, el accesorio, su **Saldo** (lo planificado menos lo ya
   pedido) y la cantidad propuesta.
2. Ajuste cantidades, cambie un accesorio por otro o agregue líneas. La
   columna **Cambio** marca **Cambio de material** (otro producto o uno que no
   está en el plan) o **Cambio de cantidad** (más que el saldo).
3. Haga clic en **Enviar**:
    - sin cambios, lo pedido se suma a los componentes de la orden y sale del
      almacén con la preparación de componentes;
    - con cambios, escriba el motivo: el pedido va a Oficina Técnica por
      Aprobaciones y, al aprobarse, se suma a la orden. Si se rechaza, vuelve a
      borrador con el motivo.

La orden se puede confirmar sin pedir accesorios: en ese caso avisa en su
historial al jefe de proyectos de la obra y a Logística. Supervisores y
Proyectos no piden accesorios de armado.

## Presupuestado frente a real

La pestaña **Presupuestado frente a real** de la orden muestra por material
lo presupuestado en el plan, lo requerido en sus componentes y, al cerrarla,
lo consumido, en cantidad y en soles. Los montos solo los ve quien tiene el
permiso de montos.

En **Planificación de obra ‣ Informes ‣ Plan ‣ Presupuestado frente a real de
fabricación**, las mismas cifras se reparten por obra, piso, departamento,
ambiente, mueble, módulo, etapa y material. Lo requerido y lo consumido de
una orden se reparten entre sus niveles en proporción a lo presupuestado; un
material que no está en el plan se reparte en partes iguales entre sus
ambientes. Así el piso suma lo mismo que sus órdenes.

## Tableros en planchas enteras

El almacén entrega tableros solo en planchas enteras, aunque el sistema
matriz pida fracción. La orden de corte guarda la **necesidad** en fracción
(la de la optimización o la de la lista de materiales) y pide planchas
enteras.

### Configurar

1. En **Ajustes ‣ Fabricación ‣ Planchas y retazos**, active **Pedir tableros
   en planchas enteras** y, si se quiere, una **Tolerancia de redondeo** (con
   0.1, una necesidad de 3.08 pide 3).
2. En **Inventario ‣ Configuración ‣ Unidades de medida**, marque **Plancha
   entera** en las unidades «Plancha L×A m»; su área sale del factor en m².
   Un producto puede forzar la regla con **Plancha indivisible** (Sí o No) en
   su pestaña de inventario.
3. Para retazos: en cada tablero, **Crear producto retazo** (una variante por
   banda R25, R50, R75 y R99, con lote); marque **Pool de retazos** en las
   ubicaciones donde se guardan y elija la **Ubicación de retazos** de cada
   planta (almacén). Con **Exigir «Declarar sobrantes»**, la orden no se
   termina sin declarar los tableros entregados.
4. En el mismo bloque se elige dónde actúa el redondeo (**Aplicar en el
   despacho a producción**, **en el requerimiento de obra** y **en compras**),
   la **Tolerancia del cuadre** (0.5 % por defecto), si se puede corregir
   **Piezas (m²)** al declarar, el **Formato del lote del retazo** (claves
   `{codigo}`, `{banda}`, `{largo}`, `{ancho}`, `{numero}`, `{obra}` y
   `{orden}`) y si se exige la casilla del despiece al cubrir con retazo.

### Confirmar la orden

Al confirmar, cada tablero se redondea por producto en toda la orden: con
7.2 de necesidad se piden 8, y si el mismo tablero está en dos líneas (3.14 y
0.5) se suman (4) y la diferencia va a la línea con más necesidad. El
despacho a producción nace en planchas enteras, reserva solo planchas enteras
(con 7.6 libres reserva 7) y no se valida con fracción. Un aviso arriba de la
orden resume necesidad, a entregar y redondeo; en los componentes se ven
**Necesidad**, **Redondeo** y **Cubierto con retazo**.

El control de exceso y **Presupuestado frente a real** comparan la necesidad:
el redondeo va en su propia columna y no cuenta como exceso, ni para el aviso
de consumo al terminar.

### Cubrir con retazo

En el despacho a producción, la columna **Retazo disponible** avisa si hay un
retazo libre del mismo tablero que alcanza para la fracción (el más chico
primero). Es un aviso, no una asignación: el almacenero pulsa **Cubrir con
retazo** en la línea del tablero. El asistente muestra la fracción a cubrir (necesidad 7.2 →
0.2 plancha, 1.04 m²) y los retazos libres del mismo tablero que alcanzan, del
más chico al más grande. Al marcar uno y confirmar que las piezas entran
(despiece), la plancha baja a 7 y el retazo se agrega reservado con su lote.
**Quitar retazo** lo deshace mientras el despacho no esté hecho. Si el retazo
cubre todo el tablero (necesidad 0.16 con un R25), la plancha queda en 0 sin
cancelarse y **Quitar retazo** la vuelve a pedir. El retazo no cuenta como
material sin presupuesto en la comparación, y cambiar la cantidad de la orden
no lo multiplica.

### Declarar sobrantes

Después del corte, producción pulsa **Declarar sobrantes**. Por tablero se ve
lo entregado (planchas y retazos, en m²) y las piezas; se escriben las
**Planchas sin tocar** y los retazos (largo, ancho y cantidad). Odoo calcula
área, % de plancha y banda; hasta 10 % es merma y sobre 99 %, plancha sin
tocar. La merma es lo que queda del cuadre y no puede ser negativa más allá
de la tolerancia (0.5 % de lo entregado por defecto). Mientras no se cargue el
despiece, **Piezas (m²)** se puede corregir y el historial registra quién lo
cambió y de cuánto a cuánto. Un tablero aún sin entregar sale marcado **Sin
entregar**: no se declara ahora y el asistente lo vuelve a mostrar cuando
llegue. El jefe de producción con **Fabricación: Usuario** declara sin otros
permisos. Al confirmar:

- las planchas sin tocar vuelven al stock con una devolución del despacho;
- cada retazo entra con su lote (`3101508-R50-1830x1200-0001`) a la
  ubicación de retazos, como subproducto de la orden;
- el retazo vale área × costo de la plancha ÷ área de la plancha y no entra
  al reparto de las piezas; con el [costeo de piezas por
  medida](../../../../inventory_and_mrp/mrp/piece_costing.md), su costo se
  descuenta del tablero del que sale;
- la pestaña **Sobrantes del corte** guarda el cuadre por tablero.

!!! info "Ver también"
    - [Aprobaciones del plan y del requerimiento](approvals.md)
    - [Metrado](measurement.md)
