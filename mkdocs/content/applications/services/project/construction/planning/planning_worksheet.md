---
modulos: [al_construction_planner, al_construction_planner_spreadsheet, al_construction_planner_spreadsheet_furniture, al_construction_planner_furniture]
---

# Pestaña Planificación y hoja de trabajo

## Pestaña Planificación de la obra

La ficha de la obra (**Obras ‣ Obras**) tiene la pestaña **Planificación**
con los accesos al **Árbol de recursos**, al **Cronograma** y a los planes, y
tres márgenes, cada uno con su ingreso, su costo, su margen y su porcentaje:

| Margen | Ingreso | Costo |
|---|---|---|
| Planificado | Contratos de obra con sus cambios aprobados o, sin contratos, la orden de venta de la obra (sin impuestos) | Líneas del plan vigente |
| Devengado | Valorizaciones confirmadas por el cliente o facturadas | Real de las líneas del plan: consumido, recibido en OC de servicio y horas |
| Contable | Apuntes analíticos positivos de la cuenta de la obra | Apuntes analíticos negativos de la cuenta de la obra |

Un margen negativo se muestra en rojo.

### Tarjetas: qué le falta al plan (construcción)

En una obra de construcción, la pestaña muestra una tarjeta por parte. Cada una dice
cuántas partidas están completas y cuántas no:

| Parte | Está completa cuando |
|---|---|
| Alcance | La partida tiene unidad y metrado. Sus subpartidas suman su metrado |
| Tiempo | Tiene inicio y fin, confirmados |
| Costo | Tiene costo, por APU, por contrata o por costo unitario |
| Materiales | Cada material tiene cantidad y precio. No aplica a la contrata a todo costo ni a un APU sin materiales |
| Mano de obra | Con contrata, tiene contratista. Con personal propio, su APU tiene mano de obra o la partida tiene cuadrilla |

1. Pulse una tarjeta para ver sus partidas y qué le falta a cada una.
2. Pulse **Ir a la celda** para completar el dato en la hoja de planificación.
3. En **Tiempo**, use **Confirmar las fechas** si las de presupuestos son correctas.

Las fechas que propone el sistema al crear el plan cuentan como **Falta fecha**. Las de
presupuestos quedan **por confirmar**. Las que escribe quien planifica, las que se
mueven en el Cronograma y las que se cargan de Project cuentan como completas.

Las tarjetas no deciden si la obra opera: eso lo dice la etiqueta **Opera**. Para ver
las partes aprobadas de cada especialidad, use **Ver por especialidad**.

!!! note "Nota"
    Las tarjetas salen en las obras cuya plantilla de niveles tiene **Mide la
    planificación por su contenido**. En mobiliario se conserva la matriz por piso.

## Hoja de trabajo de presupuesto y plan (construcción)

Con **Documentos** y **Hoja de cálculo** (Odoo Enterprise) se instala solo
**Hoja de trabajo del planificador de obra**
(`al_construction_planner_spreadsheet`). En construcción, el presupuestador y la
oficina técnica trabajan el presupuesto, los APU y el plan en una hoja con las
mismas hojas y columnas del [libro de APU y presupuesto](recipe_calc.md#libro-de-apu-y-presupuesto):

- El botón **Hoja de presupuesto** de la cotización crea la hoja en **Presupuestos ‣
  <cotización>** de Documentos, con lo que ya tiene la cotización y la biblioteca de
  APU e insumos de la compañía.
- El botón **Hoja de planificación** de la obra abre una copia de esa hoja con el
  cronograma. Sin hoja de presupuesto, nace de la cotización.
- En las dos, el amarillo lo escribe usted y el gris lo calcula la hoja. Si borra
  una celda calculada, su fórmula vuelve.

- **Archivo ‣ Descargar** da el libro en Excel, que se puede volver a importar.

### Hoja de presupuesto

**INICIO** muestra la ruta: cada paso con su enlace, su estado y qué le falta.

1. En **OBRA**, escriba la moneda, el contrato, los porcentajes y el plazo.
2. En **PRESUPUESTO**, escriba los títulos y las partidas. Elija la partida de la
   lista del catálogo: trae su unidad. Elija la **Modalidad**:
    - con **Contrata a todo costo**, escriba el costo unitario en la fila;
    - con personal propio o contrata de mano de obra, arme su APU en el paso 3.
    - Ponga inicio y fin solo en los títulos.
3. En **ARMAR APU**, elija la partida en la barra azul de una ficha libre y su **APU
   base**. Vea [La ficha de APU](#la-ficha-de-apu).
4. En **INSUMOS DEL PROYECTO**, revise los precios. Para usar el de un proveedor,
   escríbalo en **Precio cotizado**.
5. En **CONTRATAS**, elija el servicio de cada partida por contrata. Para dar el
   mismo a varias, use clic derecho ‣ **Asignar contrata…**: propone la última que
   se usó en esa partida o en su especialidad, y la aplica a las filas elegidas o a
   las partidas de la especialidad que aún no tienen. Un **Deshacer** la revierte.
6. Revise **PIE DE PRESUPUESTO** y use **Planificación de obra ‣ Validar** y
   **Pasar a la cotización**.

Para agregar una fila, use el clic derecho: la fila nueva trae sus fórmulas y
listas, y entra en los subtotales.

Si una celda propone un valor y tiene lista, la flecha, el doble clic, Enter o F2
abren la lista completa. **Esc** deja la propuesta; **Suprimir** borra lo elegido y
la propuesta vuelve.

**Pasar a la cotización** abre la revisión: los avisos con su hoja, fila, columna e
**Ir**, y los montos con que quedará la cotización. **Costo directo (a costo)** es
lo que cuesta; **Partidas con margen**, la suma de los parciales de venta. Con
avisos, marque **Revisé los avisos y quiero continuar** para activar **Enviar**.

!!! tip "Consejo"
    En **Planificación de obra ‣ Configuración ‣ Ajustes**, la **Categoría de las
    contratas** limita la lista de contratas a los servicios de esa categoría y de sus
    subcategorías. Vacía, la lista trae todos los servicios.

!!! warning "Advertencia"
    Si la partida lleva margen y el pie lleva utilidad o gastos generales, el precio
    se recarga dos veces. INICIO lo avisa y **Pasar a la cotización** lo pregunta.

### La ficha de APU

Cada APU es una ficha con su cabecera y cuatro grupos: mano de obra, materiales, equipos
y herramientas, y subcontratas y servicios. Lo morado viene del catálogo; lo negro es lo
que cambió en esta obra.

1. Elija la partida y su **APU base**: la ficha se llena con su receta.
2. Ajuste **Rend. M. O.** y **Rend. equipos**. Cada uno mueve las cantidades de su grupo.
3. Cambie, agregue o borre recursos. Para agregar uno, use una fila libre del grupo o
   inserte una fila.
4. Para probar otro rendimiento sin tocar el costo, escríbalo en **SIMULADOR**. Con
   **¿Usar lo simulado?** en **Sí**, la ficha cuesta lo simulado.
5. Para guardar la ficha como un APU nuevo, use **APU ‣ Guardar APU en el catálogo…**.
   Vea [Catálogo de APU](recipe_calc.md#catalogo-de-apu).

La ficha es la misma en la hoja de presupuesto y en la de planificación.

### Cargar el libro de APU y presupuesto

Un presupuesto hecho en el libro de Excel entra a la hoja, no a la cotización.

1. En la cotización, use **Importar libro de APU y presupuesto**. En una hoja abierta, use
   **Planificación de obra ‣ Cargar Excel a la hoja…**.
2. Elija el archivo .xlsx, de hasta 60 MB.
3. Revise la vista previa: cuántas filas son nuevas, cambian o no se aplican, por
   pestaña. Si hay errores, dice la hoja, la fila y el motivo, y no se carga nada.
4. Pulse **Cargar a la hoja**. Antes se guarda una versión de la hoja.
5. Revise la hoja y use **Pasar a la cotización**.

La obra, el cliente y la moneda salen de la cotización. Lo que está en la hoja y no en el
libro se conserva. Con la cotización confirmada no se carga.

!!! warning "Advertencia"
    La carga rehace la hoja: las fórmulas propias escritas en las pestañas de la plantilla
    quedan como valor y no hay **Deshacer**. Para volver atrás, use la versión guardada.

### Armar el presupuesto desde Project

Si la obra tiene un cronograma de Microsoft Project, las partidas y sus fechas salen de
él. Es opcional: sin Project se empieza en **PRESUPUESTO**.

1. En la cotización, use **Cargar cronograma de Project ‣ Cargar a la hoja de
   presupuesto**. La hoja se abre en **CRONOGRAMA DE PROJECT**.
2. Revise **Qué es** cada fila:

    | Valor | Qué hace |
    |---|---|
    | Título | No pasa. Si lo cambia a **Partida**, las filas de abajo son sus actividades |
    | Partida | Pasa. Las filas del mismo título con la misma partida forman una sola |
    | Partida aparte | Pasa sin juntarse con otra |
    | Actividad | Lleva solo tiempo |
    | Control, No va | No se presupuesta |

3. Revise **Partida**. La lista abre con las cinco más parecidas a la tarea. Elegir una
   la confirma; para aceptar la propuesta, marque **Confirmada**. En el menú
   **Partidas** están **Confirmar la selección** y **Confirmar todas**.
4. Si una actividad es de dos partidas, use clic derecho ‣ **Repartir en otra partida**.
5. Haga clic en **Pasar a PRESUPUESTO**, a la derecha de la barra. Mientras faltan filas,
   el botón dice cuántas y lo lleva a la primera.
6. Lea el resumen, homologue los nombres nuevos y haga clic en **Pasar**. Un **Deshacer**
   lo revierte.
7. En **PRESUPUESTO**, complete el metrado, la modalidad y el costo.

Al cargar otra versión del archivo se conserva lo elegido. Pulse otra vez el botón: a las
partidas que ya estaban solo les cambia las fechas. Si **Estado** dice **Cambió: páselo
otra vez** o **Se borró de PRESUPUESTO**, **Validar** da error hasta que lo corrija.

Lo que confirma se recuerda para el siguiente cronograma. Se administra en **Configuración
‣ Actividades de Project**.

### Homologar partidas

Un nombre que el catálogo no reconoce se resuelve antes de pasar a la cotización o de
enviar el plan. **Validar** abre la ventana; también está en **Partidas ‣
Homologar partidas…**.

- **Es una partida del catálogo**: el nombre queda como alias, para el cliente o para
  todos.
- **Es una partida nueva**: indique unidad, especialidad y sub-especialidad. Va a
  aprobación.

Mientras se aprueba, la fila dice **En aprobación** y puede seguir trabajando en la hoja.
**Validar** muestra a quién le toca, con **Ir** y **Recordar a quien aprueba**.

### Hoja de planificación de obra

1. En **CRONOGRAMA**, escriba en cada partida los **Días** hábiles y su **Inicio
   fijo** o su **Predecesora**, que debe estar más arriba. La hoja calcula el inicio
   y el fin con el calendario de la obra y dibuja las barras por semana.
2. Elija la **Modalidad final** y el **Contratista**.
3. Para dividir una partida, use **Partidas ‣ Insertar subpartida**.
   Escriba el nombre, el metrado y los días de cada una: la partida termina con la
   última.
4. Si cambia una cuadrilla o un rendimiento, corríjalo en **ARMAR APU**.
5. Revise **CONTROL**, que compara lo vendido con lo planificado.
6. Use **Validar** y **Enviar al planificador: plan**.
    - Si falta Alcance o Tiempo, la ventana **Falta completar el plan** lista cada
      partida con **Ir a la celda**, y el plan no se envía.
    - Lo demás sale como aviso y el plan se envía con **Enviar plan con avisos**.

    Las partes que detienen el envío se eligen en **Ajustes ‣ Planificación de obra ‣
    Partes que detienen el envío del plan**. La solicitud de aprobación aplica la misma
    regla.

    Llegan las fechas de
   partidas, títulos y subpartidas, y la predecesora queda en la tarea como
   **Bloqueada por**.

En una obra con [un solo cronograma](schedule.md#un-solo-cronograma), **Inicio fijo**,
**Días** y **Predecesora** de las partidas que ya están en Odoo salen en gris: la hoja
las pone al día al abrirse y se cambian en **Planificación ‣ Cronograma**. Solo queda
confirmarlas. Una partida nueva se escribe en la hoja hasta su primer envío.

**PRESUPUESTO** es lo vendido, solo de consulta. Si la venta cambia, use **Traer la
venta**: muestra cada diferencia antes de escribir y no marca lo que usted cambió.

### Menús de la hoja

Las opciones están en tres menús, después de **Datos**: **Planificación de obra** para la
hoja entera, **Partidas** para las filas del presupuesto y del cronograma, y **APU** para
las fichas.

- **Validar**: los errores y lo que falta por parte, en ERRORES, con **Ir** a su celda.
- **Traer de Odoo** y **Traer la venta**: comparan la hoja con Odoo y escriben lo que
  marque en la vista previa.
- **Descargar para trabajar en Excel** y **Cargar Excel a la hoja**: ver la sección
  siguiente.
- **APU ‣ Actualizar insumos**: el costo vigente del maestro.
- **APU ‣ Guardar APU en el catálogo…**: crea un APU nuevo con la ficha donde está el
  cursor.
- **Nueva versión**: una copia numerada en la misma carpeta. Cada envío guarda la suya.
- **Actualizar a la plantilla vigente**: pasa una hoja anterior a esta plantilla, con
  sus datos y sus pestañas propias, y trae la biblioteca al día. Las fórmulas propias
  escritas en las pestañas de la plantilla quedan como valor.

### Llenar la hoja en Excel

1. En la hoja de planificación o de presupuesto, use **Planificación de obra ‣
   Descargar para trabajar en Excel**.
2. Escriba en las celdas amarillas. Lo gris viene de la venta o lo calcula la hoja.
    - Para una subpartida, inserte una fila y escriba su ítem, por ejemplo 01.01.01.01.
    - Si no conoce el ítem, escriba el nivel y la descripción: la carga asigna el
      código siguiente.
3. Guarde el archivo en .xlsx y use **Cargar Excel a la hoja…**.
4. Revise la vista previa. Muestra las filas nuevas, las que cambian y lo que no se
   aplica, con su motivo. Desmarque lo que no quiera cargar.
5. Pulse **Cargar filas a la hoja**. Antes se guarda la versión anterior, y un solo
   **Deshacer** revierte la carga.

Las fechas cargadas quedan confirmadas. La carga no envía el plan.

Si un dato cambió en el archivo y también en Odoo, la fila llega sin marcar, con los
dos valores y quién lo cambió. Una fila que falta en el archivo se conserva en la hoja.

!!! note "Nota"
    Se carga el archivo que se descargó de la misma hoja, hasta 600 filas y 5 MB, o el
    [libro de APU y presupuesto](#cargar-el-libro-de-apu-y-presupuesto).
    Con la cotización confirmada, la hoja de presupuesto no admite cargas.

## Hoja de trabajo del maestro (mobiliario)

En las obras de mobiliario la hoja es el maestro de planificación, con el puente
`al_construction_planner_spreadsheet_furniture`, que se instala solo con el
planificador de mobiliario. En mobiliario, la Oficina Técnica
arma en ella todo el presupuesto y la carga de la obra, sin Excel: registra
datos crudos medidos sobre el plano y, aprobado el presupuesto por el cliente,
los envía al planificador.

El botón **Hoja de trabajo** de la pestaña Planificación crea, la primera vez,
la hoja de la obra en Documentos y la abre. Las demás veces abre la misma
hoja. La hoja se trabaja entre varios a la vez y guarda su historial.

!!! note "Nota"
    En una obra del perfil **Construcción por partidas** el botón abre la hoja
    de presupuesto y plan.

### Pestañas

| Pestaña | Qué registra el analista |
|---|---|
| LEEME | Instrucciones paso a paso |
| RESUMEN | Cuatro tablas dinámicas sobre la propia hoja: ambientes por tipología, costo por módulo y sub etapa, despiece por tablero y materiales por tipología, sin el grupo de las filas vacías |
| CATALOGO | Actividades de obra con su driver y su tarifa base |
| OBRA | Datos y condiciones de la obra (inicio, fin, cliente, adelanto %, fondo de garantía %) |
| ARBOL | Piso, departamento, ambiente, tipología y tipo de unidad |
| TIPOLOGIAS, MUEBLES y MODULOS | Código del módulo (el del ETO), nombre, mueble, tipo, ancho, grupo ML, tipo de módulo y método de unión |
| PIEZAS | Despiece de cada módulo: cantidad, largo, ancho, tipo de pieza, color, categoría, producto y cantos |
| BOM | Materiales por módulo: categoría, producto, cantidad, unidad y sub etapa |
| PRODUCTOS NUEVOS | Código provisional, nombre, unidad, categoría y costo estimado |
| ACTIVIDADES, TARIFAS, CONTRATOS, HITOS, VENTA y MO PROPIA | Contratas y su cantidad, tarifas de la obra, contrato con el cliente, hitos de cobro, precio por tipología y mano de obra propia |
| ETO y VARIANTES | Módulos reales de cada ambiente y variantes por unidad |
| REFERENCIAS | Listas vivas de Odoo: actividades, tipologías de la obra, el maestro de productos completo (código, nombre completo, unidad, costo y categoría), las categorías de último nivel y las sub etapas |

Cada pestaña tiene sus encabezados y 300 filas preparadas. Las únicas columnas
calculadas son el código del producto, los m² de la pieza (PIEZAS) y el costo
de la línea con el costo vivo del maestro (BOM); su encabezado va con fondo
verde.

### Cómo se ve la hoja

Toda celda amarilla la llena usted; toda celda gris la calcula la hoja. Cada
pestaña de datos es una tabla con filtro en el encabezado, salvo ARBOL, que se
agrupa por piso. Al desplazarse a la derecha siguen a la vista las columnas que
identifican la fila: en BOM y PIEZAS, hasta **Producto**.

Si la hoja ya existía, **Planificación de obra ‣ Versiones y filas ‣
Actualizar a la plantilla vigente** la rehace con este diseño y este orden de
columnas, y vuelve a escribir sus datos:

- las pestañas del maestro (ARBOL, TIPOLOGIAS, BOM, PIEZAS…), fila por fila;
- las demás pestañas de datos (ACABADOS DE OBRA, VENDIDO, ACT ARMADO, ACT
  INSTALACIÓN…), columna por columna según el encabezado, sin pisar las
  fórmulas de la plantilla;
- PARAMETROS por clave, las entradas de PROGRAMA (fecha de inicio, pisos por
  semana, días por sub etapa) y la tipología elegida en FICHA;
- también los ceros escritos.

Cambian solo los textos de la plantilla y las celdas que la hoja calcula. La
versión anterior queda guardada (**Restaurar versión**). Pulse **Validar**
después para revisarla con las reglas vigentes. Una hoja anterior se actualiza antes
de ampliar sus filas: la ampliación lo pide.

!!! note
    Al actualizar, ACT INSTALACIÓN puede traer actividades nuevas del catálogo
    que se calculan solas (por ml o por módulo), y el costo de materiales suma
    los tableros de PIEZAS. Los indicadores de INICIO pueden subir aunque los
    datos sean los mismos.

### Elegir los materiales

En BOM y PIEZAS, cada fila se llena de izquierda a derecha:

1. **Tipología** y **Módulo**. La lista de módulos muestra solo los de esa
   tipología.
2. **Grupo de categoría**, **Categoría** y **Producto**. Cada lista depende de la
   anterior, y en **Producto** se puede escribir para buscar. Los materiales de la
   obra (MATERIALES OBRA) van primero.
3. **Cantidad**.

**Unidad** y **Costo unitario** son solo para un producto nuevo: si el producto
existe en el maestro quedan en gris, y una unidad distinta de la del producto se
marca en ámbar.

Si **Etapa de consumo** queda vacía, la columna **Etapa usada** muestra la de la
categoría del producto, y el envío usa la misma. Se configura en
**Inventario ‣ Configuración ‣ Categorías de productos**, en **Etapa de consumo
por defecto**; sin valor, vale la de la categoría superior.

Un código que no está en el maestro se ve en rojo y un producto con costo 0, en
ámbar, en cualquier fila de la hoja.

La familia, el tipo de módulo, el método de unión, el grupo ML, la familia de
la tarifa y la sub etapa también se eligen de una lista. Las listas fijas rechazan al
escribir un valor que no está en la lista, para que no llegue a **Validar** ni al
envío.

### Traer los datos del planificador

**Planificación de obra ‣ Traer de Odoo** escribe en la hoja lo que la obra ya
tiene en el planificador. Antes de escribir muestra cuántas filas son nuevas,
cambian o quedan iguales en cada pestaña, y al confirmar guarda una versión. Lo
traído se puede enviar otra vez sin corregirlo.

### Avance de las acciones masivas

Importar, **Traer de Odoo**, **Traer la venta**, **Traer tarifario** y aplicar las
propuestas de tablero muestran un cuadro con la pestaña que se escribe, lo escrito y el
total. La pantalla sigue respondiendo mientras avanza.

**Cancelar** detiene la escritura y devuelve la hoja a la versión que la acción guardó
antes de empezar. Mientras la hoja amplía sus filas, el botón queda desactivado hasta
que empiezan a escribirse los datos: las filas agregadas se conservan.

### Importar un Excel

**Planificación de obra ‣ Importar Excel a la hoja** trae un libro de carga, por
ejemplo el Excel descargado de otra hoja. Antes de escribir, la revisión dice qué
hace con cada pestaña del archivo:

| Acción | Pestañas |
|---|---|
| Importa por clave | Las del maestro y la columna Material de MATERIALES OBRA |
| Ignorada: es de la plantilla | INICIO, LEEME, RESUMEN, REFERENCIAS, FICHA, PROGRAMA, CONTROL, ERRORES, VENDIDO y las que empiezan con `_` |
| Ignorada: es de la hoja de venta | EDIFICIO, ACABADOS, TARIFARIO, PRECIOS, METRADO y RESUMEN VENTA |
| Se copia | Las pestañas propias, como FUENTES, si marca **Conservar columnas y pestañas que no son del maestro** |

La importación escribe solo en las columnas de dato: las fórmulas, las listas y
las marcas quedan como estaban. Al terminar, un mensaje resume las filas escritas
por pestaña, lo copiado, lo ignorado, los errores y los avisos, con un vínculo a
ERRORES.

### Restaurar una versión

Si importó el archivo equivocado, **Planificación de obra ‣ Restaurar versión**
vuelve atrás:

1. Elija la versión. La lista muestra su fecha y la acción que la originó.
2. Revise cuántas filas son nuevas, cambian o quedan iguales en cada pestaña, y
   pulse **Restaurar**.

La hoja sigue vinculada a su obra y guarda antes su estado actual, así que la
restauración también se puede deshacer. Solo se reescriben las columnas de dato;
las pestañas propias, como FUENTES, no cambian.

!!! note
    Las versiones anteriores a esta función no dicen de qué acción salieron.

### Enviar al planificador

En la hoja, **Archivo ‣ Enviar al planificador** lleva los valores de las
pestañas del maestro (no las demás) al asistente [Importar maestro y
ETO](import_master.md) de la obra. El asistente muestra lo que creará o
actualizará, las advertencias y los errores con su hoja y su fila, sin
escribir nada; **Importar** lo aplica. Si la orden de venta de la obra aún no
está confirmada, avisa que el presupuesto no está aprobado por el cliente. Se
puede enviar las veces que haga falta: no duplica.
