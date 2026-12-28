---
modulos: [al_construction_planner]
---

# Cronograma con recursos

El **Cronograma de la obra** es el [diagrama de Gantt](../../gantt.md) de la obra con una
barra por sub etapa de cada ambiente (1.1 Producción de piezas, 1.2 Armado,
2.1 Instalación, 2.2 Acabado y 2.3 Limpieza en mobiliario), con su contrata o
cuadrilla, su monto y su avance. Desde él se
asignan recursos a una selección, se mueven etapas arrastrándolas y se ve la
carga semanal de cada contrata.

![Cronograma de la obra con las etapas de cada ambiente y la carga semanal](schedule/schedule.png)

## Abrir el cronograma

1. Vaya a **Planificación de obra ‣ Obras ‣ Cronograma ‣ Cronograma de la obra**, o haga clic en **Cronograma**
   en el plan.
2. Al generar el plan, cada ambiente recibe sus etapas con líneas, una semana
   por etapa desde el inicio del plan. Contrata, cuadrilla, monto y avance salen
   de las líneas.
3. Las barras sin contrata ni cuadrilla se ven claras.
4. Cada etapa padre es una **barra resumen** bajo el ambiente, con sus sub
   etapas como barras hijas encadenadas en el orden del perfil.
5. La **carga semanal** se abre en la barra inferior. Suma por contrata y etapa
   los montos de contratas y personal propio, repartidos entre los días hábiles
   de cada etapa. **Plan a hoy** suma solo los días hábiles hasta hoy.

El selector lista los planes y las obras sin plan que tienen un cronograma de
Project. Una obra sin plan se abre en **Tareas**.

## Herramientas

| Botón | Contenido |
|---|---|
| **Filtros** | Etapas, plazo, personas, estado y fechas. Muestra cuántos hay puestos |
| **Mostrar** | Columnas de cada modo, código EDT, contraer y **Restablecer la vista** |
| **Línea base** | Con cuál comparar, guardar la de hoy y proponer otra referencia |
| **Exportar** | Excel y PDF |

Las columnas y los paneles abiertos se recuerdan por usuario.

Ejemplo, piso 05 desde el lunes 12/10/2026:

| Etapa | Semana | Contrata | Monto del piso |
|---|---|---|---|
| 1.1 Producción de piezas | 12/10 – 16/10 | (material) | — |
| 1.2 Armado | 19/10 – 23/10 | Sin asignar | según tipologías |
| 2.1 Instalación | 26/10 – 30/10 | Sin asignar | 941.17 |
| 2.2 Acabado | 02/11 – 06/11 | Sin asignar | según tipologías |

Las barras resumen **1 Producción** y **2 Instalación** van del 12/10 al 23/10
y del 26/10 al 06/11.

Los S/ 941.17 de instalación caen en la carga de la semana del 26/10.

!!! note "Nota"
    En el modo **Etapas**, los pisos y departamentos muestran el resumen de sus
    etapas, no sus propias fechas. Para editar las tareas, use el modo **Tareas**
    o el Gantt de Proyecto.

## Asignar recursos desde el cronograma

1. Elija las etapas en el filtro de etapas, un árbol con casillas: marcar una
   etapa padre marca sus sub etapas, y desmarcar una sub etapa deja a la
   etapa padre en selección parcial. El filtro acota las filas, la selección
   y la carga semanal.
2. Marque las casillas: marcar un piso marca sus departamentos, ambientes y
   etapas. El panel muestra los recursos de la selección agrupados por tipo de
   recurso, con el subtotal de cada tipo; **Por etapa** los subagrupa por
   etapa y sub etapa.
3. Use los botones de la barra, que aparece con filas marcadas: **Asignar
   contrata**, **Asignar cuadrilla**, **Compra masiva**, **Requerimiento de
   materiales** o **Desplazar fechas**. La casilla del encabezado marca toda la
   obra con los filtros puestos.
   **Insumo-producto**, en la barra inferior, abre la [matriz insumo-producto](resource_tree.md#matriz-insumo-producto)
   de la selección (o de la obra, sin selección).

![Selección del piso en el cronograma con el panel de recursos](schedule/schedule-selection.png)

Ejemplo: con la etapa **2.1 Instalación** y la casilla del piso 05, **Asignar
contrata** se abre con las 8 actividades del piso y S/ 941.17. Con la contrata
asignada, las barras de instalación muestran su nombre y dejan de ser claras.

## Mover etapas

Arrastre una barra de etapa a otra fecha. Las fechas de necesidad de sus líneas
se desplazan lo mismo; las de las otras etapas no cambian. Los requerimientos de
obra y las compras con fecha anterior a la nueva necesidad reciben una sola
actividad «Fechas del plan cambiadas» para Logística, aunque se muevan varias
barras. Con **Encadenar**, si una etapa pisa la siguiente, la siguiente se corre
al lunes siguiente.

Ejemplo: mover las barras de instalación del piso 05 a la semana del 02/11
desplaza 7 días la necesidad de sus líneas (los tornillos, por ejemplo).

!!! warning "Importante"
    Arrastrar etapas exige permiso de escritura en las tareas del proyecto.

## Cronograma de Project

Si el planificador trabaja en Microsoft Project, la obra puede usar ese mismo
cronograma: sus tareas, duraciones y predecesoras.

### Plazo y calendario de la obra

En la obra, el grupo **Plazo y calendario de la obra** guarda el **plazo
contractual** en días calendario, la **semana laboral** y los **días no
laborables**. Lo vacío se toma de la compañía. También se escriben en la
cotización o en la pestaña OBRA de la hoja, y la obra los recibe al confirmarse
la venta.

### Cargar el archivo

1. En Project, guarde el archivo como **XML**, o expórtelo a Excel con las tablas de
   tareas, recursos y asignación.
2. En **Cronograma de la obra** o en la cotización, haga clic en **Cargar cronograma
   de Project** y elija el archivo. Un archivo `.mpp` se guarda antes como XML.
3. Revise el resumen: tareas, títulos, hitos, dependencias y diferencias de fecha.
   Un error se corrige en Project; el archivo no se carga a medias.
4. Haga clic en **Cargar**. Al volver a cargar, las tareas se actualizan por su N°.

El archivo también se puede cargar en la cotización. Se ve en la pestaña
**CRONOGRAMA DE PROJECT** de la hoja de presupuesto y la obra nace con él. Desde esa
pestaña se [arma el presupuesto](planning_worksheet.md#armar-el-presupuesto-desde-project).

### Plantilla de Project

**Cargar cronograma de Project** ofrece, en la cotización, una plantilla con el
catálogo de partidas y el calendario de la obra. Ábrala en Project y elija la
partida y el metrado de cada tarea en sus columnas. Al cargarla de vuelta, Odoo
reconoce cada partida y no hace falta volver a elegirla. También se descarga desde
la lista del catálogo de partidas, con las que se seleccionen.

La ventana de carga dice qué datos del archivo no se guardan en Odoo y en qué días
difieren los dos calendarios.

### Un solo cronograma

Si el presupuesto se armó desde Project, la obra nace con un solo cronograma en
**Tareas**: cada partida lleva debajo sus actividades. Las partidas se abren
plegadas; despliéguelas para ver qué hacer.

- Mueva las **actividades**. La partida empieza con la primera y termina con la
  última; su etapa y las fechas de necesidad de sus materiales la siguen.
- Una partida sin actividades se mueve ella misma.
- Si una partida tiene dos o más etapas, sus etapas no se mueven y el mensaje la
  nombra: revíselas en **Etapas**.
- Si la obra empieza otro día, use **Mover todo el cronograma al…** en el aviso del
  encabezado. Cada fila conserva sus días hábiles.

### Trabajar en Project y volver

En una obra con un solo cronograma puede ampliar el detalle en Project y
devolverlo a Odoo. Lo vendido no cambia.

1. En el Cronograma, elija **Exportar › Project**, **Planificar en Project** y el
   formato **Project (.xml)**.
2. En Project, agregue actividades, divida una partida en zonas con su metrado o
   cambie fechas y predecesoras. No borre la columna **Clave Odoo**. Guarde como XML.
3. En el Cronograma, pulse **Cargar desde Project** y elija el archivo.
4. Revise las filas. Ubique las que no tienen sub-especialidad, homologue las que
   el catálogo no reconoce y elija una versión donde también cambió Odoo.
5. Pulse **Aplicar**.

| En Project | En Odoo |
|---|---|
| Fila nueva debajo de una partida, sin metrado | Actividad |
| Fila nueva debajo de una partida, con metrado | Subpartida |
| Fila nueva debajo de una sub-especialidad | Partida fuera de la venta |
| Hito nuevo | Va a **Hitos y controles** |
| Nombre, unidad o metrado de una partida vendida | No se aplica |
| Fila borrada | Se conserva; una actividad sin trabajo se puede marcar para eliminar |

Si el plan de recursos está en borrador, el Cronograma cambia al aplicar, y
**Deshacer la carga** lo devuelve a como estaba mientras nadie cambie esas filas.
Si el plan está aprobado, se crea una versión nueva: el Cronograma cambia cuando
se aprueba. Quien aprueba ve el resumen en **Cambios de Project**.

Las partidas y subpartidas nuevas entran a la hoja de planificación la próxima vez
que la abra, para completar sus recursos y costos.

### Partidas con orden o ya empezadas

| La partida | Qué pasa al cambiar su inicio |
|---|---|
| Tiene una orden de contrata o de compra emitida | No cambia: lleva un candado y el mensaje nombra la orden. Su fin se puede ampliar, no adelantar |
| Ya tiene avance, horas o consumo | Se abre **Cambiar el inicio**: muestra qué cambia y qué no, y pide un motivo que queda en el historial de la obra |

Con **Encadenar**, **Mover todo el cronograma** o **Cambiar fechas** del plan, esas
partidas conservan su inicio y el resultado las nombra. Para apagar este control use
**Cuidar el inicio de lo pedido y lo empezado** en la plantilla de niveles.

### Mover una tarea

1. Abra el modo **Tareas**. **Ver** muestra el cronograma de Project, las partidas
   o todas.
2. Con **Encadenar** encendido, arrastre la barra o su extremo derecho. Las tareas
   que dependen de ella se corren según su tipo y su desfase, en días hábiles.
3. Lea el mensaje: cuántas tareas se movieron y el nuevo fin programado. Las
   movidas quedan en ámbar hasta la acción siguiente.
4. **Deshacer** devuelve todas a sus fechas, si nadie las cambió después.

Las predecesoras se leen como en Project: `20FC-1` es fin a comienzo de la tarea
20 con un día menos; `5CC`, comienzo a comienzo de la 5. El encabezado compara el
**fin contractual** con el **fin programado** y dice en cuántos días calendario lo
supera.

### Escribir días, fechas y predecesoras

Las celdas subrayadas se editan con un clic; las grises son calculadas. **Enter**
guarda y baja, **Tab** pasa a la celda siguiente y **Esc** cancela.

| Celda | Resultado |
|---|---|
| **Días** | Conserva el inicio y calcula el fin |
| **Inicio** | Mueve la tarea y conserva sus días |
| **Fin** | Conserva el inicio y calcula los días |
| **Predecesoras** | Reemplaza la lista: `20FC+12; 23CC` |

- La fecha se escribe día/mes/año o se elige en el calendario. Si no es
  laborable, pasa al día hábil siguiente.
- Un error se muestra debajo de la celda sin borrar lo escrito.
- Con **Encadenar** apagado, la tarea conserva sus fechas y la celda alerta desde
  cuándo debería empezar.

## Línea base y desvío

**Fin base** y **Desvío** comparan el cronograma con su
[línea base](baseline.md#línea-base-del-cronograma), en días hábiles: rojo si se
atrasa y verde si se adelanta. La barra gris es la fecha original.

!!! info "Ver también"
    - [Diagrama de Gantt](../../gantt.md)
    - [Contratas y liquidación semanal](contractors.md)
    - [Control y personal propio](control.md)
