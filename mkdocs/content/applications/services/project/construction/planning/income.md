---
modulos: [al_construction_planner, al_construction_planner_hr, al_construction_planner_sale]
---

# Ruta del ingreso

La obra cobra por avance: cada semana la **entrega** devenga el ingreso de cada
partida del contrato (precio de la partida × su avance, con el material
consumido), la **valorización** agrupa las entregas confirmadas hasta un corte,
el cliente la observa y la confirma, y Administración y Finanzas factura lo
confirmado desde la orden de venta. El **calendario de la obra** da las fechas
previstas de cada paso.

![Calendario e ingresos de la obra con las valorizaciones previstas](income/income-calendar.png)

## Obra desde la venta

Un servicio con **Crea obra** (producto, pestaña Ventas) crea la obra al
confirmar la venta. Si la orden lleva la **referencia del cliente** (el código
de obra, p. ej. `ROOFG-04-25`) y el **Nombre de la obra** (`ROOF GARDEN`), la
obra se llama `ROOFG-04-25 ROOF GARDEN`, toma la referencia como código de
obra y nace con su cuenta analítica y su ubicación.

### Código de obra automático

La compañía puede dejar que el código salga solo, por ejemplo `SO54-26-BCP`:
orden de venta, año y cliente.

1. En **Planificación de obra ‣ Configuración ‣ Ajustes ‣ Obras**, active
   **Código de obra automático** y escriba el **Formato**. `{venta}` es
   obligatorio; también valen `{aa}`, `{aaaa}` y `{cliente}`. **Ejemplo** muestra
   el resultado.
2. En el contacto de empresa, escriba la **Abreviatura**: hasta 10 letras o
   números. Si falta, la cotización la pide y la guarda en el contacto.
3. En la cotización, escriba el **Nombre de la obra**. **Código de obra** se fija
   al confirmar, con el año de ese día.

La **Referencia del cliente** queda libre para el número de orden de servicio del
cliente, que pasa al contrato de obra. Las obras que ya existen conservan su
código.

### Documentos con el código de la obra

Con **Documentos con el código de la obra**, en los mismos ajustes, los documentos
nuevos dicen a qué obra pertenecen:

| Documento | Ejemplo |
|---|---|
| Plan de recursos | `SO54-26-BCP-PL-v2` |
| Orden de contrata | `SO54-26-BCP-OC-01` |
| Requerimiento de obra | `SO54-26-BCP-RQO-0001` |
| Valorización al cliente | `SO54-26-BCP-VAL-0001` |
| Adicional o deductivo | `SO54-26-BCP-CAM-0001` |

Los documentos anteriores, las compras de materiales, los requerimientos internos y
las obras sin código siguen con su secuencia.

### Responsables de la obra

Toda obra tiene tres responsables. Se ven en la obra y, en solo lectura, en cada
uno de sus documentos.

| Responsable | Qué hace | Quién lo asigna |
|---|---|---|
| Residente de obra | Planifica y ejecuta: pide materiales, compra y registra avances. Puede ser usuario interno o del portal | El coordinador de esa obra, la gerencia de operaciones o el administrador |
| Coordinador de obra | Supervisa y da el primer visto bueno | La gerencia de operaciones o el administrador |
| Gerente de operaciones | Da la aprobación final, solo en sus obras | La gerencia de operaciones o el administrador |

1. En **Planificación de obra ‣ Configuración ‣ Ajustes ‣ Obras**, elija el
   **Gerente de operaciones por defecto**. Lo recibe toda obra nueva. El residente y
   el coordinador por defecto son opcionales.
2. Confirme la venta. La cotización no pide responsables: nace la obra y el gerente
   recibe la actividad **Asignar responsables**.
3. El gerente elige al coordinador en la obra, y el coordinador, al residente. No hace
   falta que el plan exista.

Mientras falte alguno, la obra muestra un aviso que nombra lo que falta:

| Falta | Qué no se puede hacer |
|---|---|
| Coordinador o gerente de operaciones | Pedir aprobaciones y procesar requerimientos |
| Quien ejecuta, con **Exigir quien ejecute para operar la obra** encendido | Además, pedir materiales, emitir órdenes y registrar avances |

Cargar el cronograma y armar el plan siempre se puede.

!!! warning "Antes de exigir a quien ejecuta"
    Complete primero las obras vigentes: el filtro **Sin responsables completos** de la
    lista de obras las reúne. Para asignar varias a la vez, márquelas y use
    **Acciones ‣ Asignar responsables**.

- El residente y el coordinador son personas distintas. Las obras que ya repetían a la
  persona siguen operando y salen en el filtro **Residente y coordinador iguales**.
- El residente de la obra y el del portal son el mismo dato: cambiarlo en un lado lo
  cambia en el otro.
- Al cambiar un responsable, lo que tenía por aprobar en esa obra pasa a la persona
  nueva. Así se cubre también una ausencia. Lo ya aprobado no cambia.
- **Analista de presupuesto**, en la cotización, dice quién la elabora. Es opcional y no
  interviene en las aprobaciones.

#### Forma de trabajo

La gerencia de operaciones la elige en la ficha de la obra. El dato se ve cuando
no es **Completa** o cuando falta un responsable.

| Forma | Quién ejecuta | Quién aprueba primero |
|---|---|---|
| Completa | El residente | El coordinador, y después el gerente |
| Sin coordinador | El residente | El gerente |
| El coordinador ejecuta | El coordinador | El gerente |

El puesto que no aplica queda vacío y no cuenta como faltante. Los documentos,
los avisos y las aprobaciones siguen la forma elegida. Si cambia, lo pendiente
de aprobar pasa a quien corresponde.

Para las obras existentes, use el filtro **Forma de trabajo por revisar**,
márquelas y elija **Acciones ▸ Aplicar la forma de trabajo propuesta**.

#### Función en obra y dependencia

Cada usuario tiene, en la pestaña **Planificación de obra** de su ficha, su
**Función en obra** y **A cargo de**.

1. Abra **Planificación de obra ▸ Configuración ▸ Ajustes** y haga clic en
   **Proponer función y dependencia**.
2. Revise la lista **Personal de obra** y corrija lo que haga falta.

Desde que alguien tiene la función, la lista muestra solo a esas personas: los
coordinadores a cargo del gerente de la obra y los residentes a cargo de su
coordinador. La gerencia puede marcar **Ver a los de otros equipos** para
prestar a una persona. Quien no tiene la función no se puede elegir, tampoco por
importación.

Con Empleados instalado, la tabla **Función según el puesto** da la propuesta.

!!! note "Nota"
    La función **Gerente de operaciones** da el permiso del mismo nombre.

## Configuración

1. La orden de venta del contrato lleva una línea por **partida**, con cantidad
   1 y un producto de servicio facturado por entregas. Con varias partidas, cada
   línea lleva su **familia** (columna opcional): cocina, closet… La familia
   dice qué ambientes pertenecen a la partida.
2. En **Ajustes ‣ Planificación de obra ‣ Ingresos**, revise los valores por
   defecto: frecuencia de valorización, días para presentar, para la
   confirmación del cliente y para facturar, plazo de cobro, adelanto y fondo de
   garantía. Elija también los **días hábiles del ingreso** (por ejemplo, un
   horario de lunes a viernes aunque la obra trabaje los sábados) y, si
   contabilidad lo decide, las cuentas del fondo de garantía y del adelanto.
3. En la obra, pestaña **Calendario e ingresos**, elija la orden de venta y
   revise el calendario.
4. Quien factura necesita el grupo **Planificación de obra: ingresos** y el de
   facturación.

## Calendario de la obra

La pestaña **Calendario e ingresos** de la obra calcula las valorizaciones
previstas desde cada corte:

- presentación = corte + días para presentar;
- confirmación = presentación + días del cliente;
- factura = confirmación + días para facturar;
- cobro = factura + plazo de cobro.

Una fecha que cae en un día no hábil o feriado pasa al siguiente día hábil, para
no adelantar ingresos. Los feriados son los del calendario de la compañía y,
con **Feriados de Perú** instalado, también los feriados nacionales de día
completo (no los de un solo régimen, como el 25 de octubre de construcción
civil). El cobro previsto es neto del fondo de garantía y de la
amortización del adelanto; el fondo se cobra a los días de devolución que dice
el contrato o, si no los indica, al cierre de la obra o en una fecha fija.

### Condiciones del contrato

Con [contrato de obra](client_contracts.md), el adelanto, su amortización, el
fondo de garantía y su devolución, el plazo de cobro y los cortes son los del
contrato. La pestaña los muestra en solo lectura, con un aviso que dice de qué
contrato salen; se cambian en el contrato y la previsión se actualiza. En la
obra siguen los días para presentar, para la confirmación y para facturar.

| Contratos de la obra | De dónde salen las condiciones |
|---|---|
| Uno vigente de la orden de venta de la obra | De ese contrato |
| Solo uno en borrador | Del borrador, con un aviso amarillo |
| Uno cerrado y ninguno vigente ni en borrador | Del contrato cerrado |
| Ninguno, o solo anulados | De la obra, donde se editan |
| Varios vigentes de la misma venta, o con hitos por unidad | De la obra, con un aviso amarillo |

El **Monto previsto** cierra en la venta sin IGV: cada partida lleva su parte de
los gastos generales, los imprevistos, la utilidad y el descuento. Los
adicionales y deductivos van con su precio, sin amortizar el adelanto. Una
partida sin fechas en el plan se suma en la última valorización y la pestaña lo
dice.

Ejemplo: la obra va del 12/10 al 18/12/2026, con semanas de jueves a miércoles y
valorización cada 2 semanas: cortes el 28/10, 11/11, 25/11, 09/12 y 23/12. Con 2
días para presentar, 5 para la confirmación, 2 para facturar y 30 de cobro, la
valorización 1 se presenta el 30/10, se confirma el 04/11, se factura el 06/11 y
se cobra el 07/12 (el 06/12 es domingo). La 5 se presentaría el viernes 25/12,
feriado: pasa al lunes 28/12, la confirmación al 04/01/2027 (el 02/01 es
sábado), la factura al 06/01 y el cobro al 05/02. El fondo de garantía (5 %) se
cobra al cierre.

## Entrega semanal

1. Cada día de liquidación, una acción programada prepara en borrador la entrega
   de la semana de cada obra (o **Ingresos ‣ Entregas semanales ‣ Actualizar**).
2. Por partida, la entrega muestra el **avance de la partida**: contratas a
   tarifa, horas a costo y material consumido a costo del plan, divididos entre
   lo planificado de la partida. El ingreso devengado es el precio de la partida
   × el avance de la semana; también muestra el costo y el margen.
3. La Jefatura de Proyectos la **Confirma**. Las entregas se confirman en orden
   y lo confirmado no cambia: un avance validado después entra en la entrega
   siguiente.

![Entrega semanal con el avance, el ingreso devengado, el costo y el margen](income/weekly-delivery.png)

Ejemplo: la partida «Cocinas» vale S/ 159,231.23 y su plan S/ 170,764.10. Hasta
el 28/10 hay S/ 47,984.71 ejecutados a tarifa y a costo del plan (28.10 %); en la
semana del 29/10 al 04/11 se suman S/ 5,552.96 de contratas y S/ 19,786.00 de
material consumido y el avance llega a 42.94 %. El ingreso devengado es
159,231.23 × (42.94 % − 28.10 %) = S/ 23,627.65 (con el avance sin redondear),
el costo S/ 25,338.96 y el margen −S/ 1,711.31.

!!! note "Nota"
    El avance de la partida no es el del árbol de recursos. El del árbol mide
    contratas y personal propio, para pagar y controlar; el de la partida suma
    el material consumido y se divide entre todo lo planificado de la partida,
    para el ingreso.

## Valorización con el cliente

1. Al pasar el corte se prepara la valorización en borrador (o **Ingresos ‣
   Preparar valorización**) según la **Base de la valorización** de la obra
   (pestaña **Calendario e ingresos**):
    - **Entregas semanales**: las entregas confirmadas hasta el corte; entrega el
      avance de la última entrega menos lo ya confirmado.
    - **Avance validado de la partida**: una línea por partida de la venta con su
      avance validado al corte (lo ejecutado al costo del plan ÷ lo planificado
      de la partida), sin entregas, tipologías ni hitos.

    En las dos van el fondo de garantía y la amortización del adelanto. Las
    líneas de la venta de **gastos generales**, **imprevistos**, **utilidad** y
    **descuento** (campo **Rol en la obra** de la línea, que se propone por su
    nombre) no son partidas: no se crean como niveles de la obra ni entran al
    plan, y se valorizan en la proporción del costo directo valorizado; el
    descuento va como línea negativa.
2. Si hace falta, valorice una partida a otro porcentaje (ver [Porcentaje
   escrito a mano](#porcentaje-escrito-a-mano)).
3. Atienda los avisos en amarillo, si los hay, y haga clic en **Imprimir** para
   revisar el documento. Con **Enviar al cliente** el mismo PDF queda en el
   historial (ver [Qué recibe el cliente](#que-recibe-el-cliente)).
4. Si el cliente observa, registre la **Observación del cliente** con fecha y
   autor, levante las observaciones y reenvíe.
5. Con la conformidad, haga clic en **Confirmar** y registre la fecha, el nombre,
   el cargo y el documento del cliente. Las entregas pasan a **Valorizadas**. Lo
   que el cliente no confirma queda «por valorizar» y vuelve en la siguiente.

![Confirmación de la valorización con los datos de la conformidad del cliente](income/client-approval.png)

### Qué recibe el cliente

En una obra por partidas, el PDF va en hoja horizontal:

- **Resumen**: el contrato por especialidad, su pie, la amortización del adelanto,
  los adicionales y deductivos, y la tabla de valorizaciones con IGV, fondo de
  garantía y neto a cobrar. Con más de tres valorizaciones, las primeras se suman
  en **Anteriores**.
- **Detalle por partida**, en hoja nueva: unidad, metrado, precio unitario, avance
  e importe de cada valorización, y una tabla por cada cambio de obra.

Las obras que valorizan por hitos reciben el formato vertical con el detalle por
unidad. Ninguno lleva el costo del plan, los motivos ni quién escribió un
porcentaje.

El **% de avance** de la tabla de valorizaciones es lo cerrado antes de amortizar,
entre el contrato más los adicionales. El texto de la factura usa el mismo.

### Adicionales y deductivos

Un cambio de obra aprobado tiene su propia línea en la valorización:

- no amortiza el adelanto ni mueve los gastos generales, la utilidad y el descuento
  del contrato, porque su precio ya los incluye;
- un adicional avanza con lo que se registra en sus propias líneas del plan;
- un deductivo avanza con la partida que reduce, en negativo.

Si el cambio no llegó a la venta, la valorización lo avisa con un enlace.

### Porcentaje escrito a mano

Cada partida de la valorización en borrador propone el **% de la regla** de la
vertical (el avance acumulado de la partida o sus hitos por unidad) y admite
otro en **% escrito**, con su **Motivo del porcentaje** obligatorio. La línea
queda **Manual**, con quién la escribió y cuándo; lo entregado y lo confirmado
pasan a ese porcentaje menos lo ya confirmado, y el historial de la
valorización guarda el cambio. El porcentaje no puede quedar por debajo de lo
ya confirmado al cliente.

Ejemplo: una partida con 42 % de avance calculado se valoriza al 50 % escrito,
con motivo. La valorización muestra el 50 % marcado como manual; el PDF del cliente,
solo el porcentaje y el importe.

## Facturar y cobrar

1. En la valorización confirmada, haga clic en **Crear factura**. La factura
   lleva la línea de la orden de venta con la cantidad al % acumulado confirmado
   (0.42 si el acumulado es 42.31 %) por el monto confirmado; el precio unitario
   se ajusta para que el subtotal sea exactamente lo confirmado. La valorización
   pasa a **Facturada**.
2. Por defecto, el fondo de garantía no va en la factura: la factura electrónica
   peruana no admite líneas negativas. Queda en la valorización y en el cobro
   previsto. Con una cuenta en Ajustes, va como línea negativa; la decisión es de
   contabilidad.
3. Tesorería concilia el pago o el extracto. **Ingresos ‣ Cobranza de la obra**
   lista las facturas de las valorizaciones y su estado de pago.

Ejemplo con los datos de demostración (solo el piso 05): la partida vale
S/ 8,698.43 y la valorización 1 entrega S/ 408.31 (4.69 %), con S/ 20.42 de
fondo de garantía y S/ 387.89 neto.

### Forma de la factura

La forma se elige en **Crear factura**. Propone la del contrato o, si no la indica,
la **Forma de la factura por defecto** de los ajustes de la compañía:

| Forma | Qué lleva la factura |
|---|---|
| Por partida | Una línea por partida de la orden de venta |
| Una línea por valorización | Una sola línea con el **Producto de la factura de valorización** y su texto, y el detalle en un anexo adjunto |
| Una línea con concepto escrito a mano | Una sola línea con el texto que escriba, hasta 500 caracteres |

El **Texto de la factura de valorización** admite `{numero}`, `{obra}`, `{os}`,
`{fondo}`, `{amortizacion}`, `{avance}`, `{avance_acumulado}`, `{corte}` y
`{valorizado}`. Si falta el dato de una de ellas, por ejemplo la orden de
servicio del contrato, la factura no se crea y el mensaje dice cuál falta.

**Crear factura** muestra antes una vista previa. Lo facturado queda registrado por
partida, así que el avance de la siguiente valorización se calcula igual con las tres
formas. La valorización guarda la forma y el concepto usados.

## Casos especiales

| Situación | Qué pasa | Qué hacer |
|---|---|---|
| No se prepara la entrega semanal | La obra no tiene orden de venta o plan vigente, o aún no es el día de liquidación | Elegir la orden de venta en **Calendario e ingresos**; esperar o crearla a mano |
| «Confirme primero las entregas anteriores» | Hay una entrega anterior en borrador | Confirmarlas en orden |
| «Tiene N partidas sin familia» | Más de una línea de la orden de venta sin familia | Poner la familia de cada partida |
| «Para confirmar la valorización falta…» | Falta fecha, nombre, cargo o documento del cliente | Completarlos |
| «No alcanza una unidad facturable» | El % confirmado es menor que la precisión de la cantidad (0.01) | Facturar con la siguiente valorización o subir la precisión de la unidad |
| «El total de la valorización es negativo» | Los deductivos superan lo valorizado del periodo | Descontarlo en la siguiente valorización o con una nota de crédito |
| «La valorización … no está confirmada: esta no la descuenta» | Hay una anterior enviada u observada | Confirmarla y pulsar **Actualizar entregas** |
| «La factura … supera lo confirmado» | Se cambió la cantidad o el precio de la factura | Dejarla en lo confirmado |
| «Un porcentaje escrito a mano pide su motivo» | Falta el motivo del % escrito | Escribir el motivo |
| «… el porcentaje es menor que lo ya confirmado al cliente» | El % escrito no cubre lo ya confirmado | Escribir un porcentaje mayor |
| Las fechas previstas caen en sábado | El horario de la compañía trabaja los sábados | Elegir los días hábiles del ingreso en Ajustes |

!!! info "Ver también"
    - [Cronograma valorizado e inicio](valued_schedule.md)
    - [Ventas en Odoo 19](https://www.odoo.com/documentation/19.0/applications/sales/sales.html)
    - [Comprobante impreso](../../../../finance/fiscal_localizations/peru/electronic_invoicing/invoice_report.md)
