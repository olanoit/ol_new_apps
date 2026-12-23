---
modulos: [al_construction_planner, al_construction_planner_sale]
---

# Cronograma valorizado e inicio

El **cronograma valorizado** muestra la obra de un vistazo: por semana, el
costo, el ingreso devengado, el margen, lo valorizado, lo facturado y lo
cobrado, en dos escenarios (plan y real), con la curva S. El **inicio** de la
aplicación lista las obras con su próximo hito y lo que cada usuario tiene que
atender hoy.

![Cronograma valorizado con la curva S y la tabla semanal](valued_schedule/valued-schedule.png)

## Configuración

1. Lo ven la Jefatura (**Administrador** del planificador) y Administración y
   Finanzas (**Planificación de obra: ingresos**).
2. Necesita la orden de venta del contrato de la obra (ver
   [Ruta del ingreso](income.md)).
3. En **Proyecto ‣ Ajustes ‣ Supervisión de obra**, indique los **Supervisores
   de obra**. Con el responsable del proyecto, son las obras de cada supervisor.

## Cronograma valorizado

1. Vaya a **Planificación de obra ‣ Informes ‣ Cronograma valorizado ‣ Cronograma valorizado**, o haga
   clic en el botón de la obra o en el ícono de gráfico del inicio.
2. Elija la obra y el escenario:
    - **Plan**: cada línea del plan se reparte en los días hábiles de su etapa
      (lunes a viernes) y el ingreso sale del avance previsto de cada partida y
      del calendario de la obra; la última semana absorbe el redondeo;
    - **Real**: lo ejecutado valorizado, las entregas y valorizaciones
      confirmadas, las facturas publicadas (sin IGV) y los cobros conciliados,
      en proporción a la base imponible.
3. Revise la curva S (costo, ingreso y cobrado acumulados: la brecha de caja de
   la obra) y la tabla semanal. Después del último cobro de una valorización, la
   tabla lleva solo las semanas con movimiento, como las devoluciones del fondo.
   **Excel** la exporta; **Análisis del cronograma
   valorizado** abre las mismas filas en pivote y gráfico por obra, semana,
   concepto y escenario.

En **Previsto**, la **Venta sin IGV** incluye los gastos generales, la utilidad, el
descuento y los cambios de obra. Lo facturado es lo valorizado menos la
amortización; el adelanto se factura y se cobra al inicio. Si hay partidas sin
fechas en el plan, un aviso dice cuántas y por cuánto: **Ver partidas** las lista.
El IGV y la detracción no se incluyen.

El cronograma se recalcula al abrirlo (para esa obra) y cada día con la acción
programada «Planificación de obra: actualizar el cronograma valorizado»; el
pivote lee la última actualización. El plan es siempre el de la versión
vigente, o el de la versión en preparación si aún no hay una aprobada.

!!! note "Nota"
    Es un reporte de gestión: el costo es devengado (lo ejecutado al costo del
    plan), no lo pagado ni lo contabilizado, y los montos van sin IGV. Por eso no
    coincide con la contabilidad.

Ejemplo: con la partida de S/ 159,231.23, un plan de S/ 170,764.10 y las etapas
repartidas entre el 12/10 y el 18/12, el escenario plan cierra el costo en
S/ 170,764.10 y el ingreso en S/ 159,231.23: margen −S/ 11,532.87. La
valorización 2 (corte del 11/11) aparece confirmada en la semana 12/11–18/11
(conformidad prevista el 18/11), facturada en la 19/11–25/11 (20/11) y cobrada
en la 17/12–23/12 (21/12), por su neto sin el 5 % del fondo. Con el fondo de
garantía (fila «al cierre»), el cobrado acumulado llega a S/ 159,231.23.

En el escenario real, S/ 29,975.79 de material consumido el 20/10 caen en la
semana 15/10–21/10, S/ 18,008.92 de contrata del 22/10 en la 22/10–28/10 y
S/ 25,338.96 en la 29/10–04/11.

## Obras

**Planificación de obra** abre en **Obras**: la cartera en una tabla, con una fila por
obra y la fila **Total cartera** fija arriba. En cada celda, arriba va lo ejecutado y
debajo, en gris, lo presupuestado para el mismo periodo, en miles y sin IGV.

| Bloque | Periodo |
|---|---|
| A hoy · venta, costo y margen | Acumulado de la obra a hoy |
| Avance y valorización | Acumulado de la obra a hoy |
| Mes | Solo ese mes; elíjalo en el encabezado del bloque |
| Al cierre | Obra completa |
| Índices | CPI y SPI a hoy |

- El nombre de la obra abre su ficha. El botón **⋯** abre también el cronograma, el
  cronograma valorizado y el plan de recursos.
- Las pestañas y los filtros **Favoritas**, **Mis obras** y **En rojo** cambian la tabla y
  su total. **Mis obras** reúne aquellas donde usted es residente, coordinador o gerente.
- Sin el grupo **Ve montos** no se muestran las columnas en soles.
- La ayuda de cada encabezado dice de dónde sale la cifra.

### Avances y costo de la ficha

- **Avance físico**: todas las partidas de la venta, según su precio. Es el de la
  valorización.
- **Avance de contratas y personal propio**: lo validado del plan, según su costo. No
  incluye el material ni las partidas sin líneas en el plan. El tablero y el portal
  muestran los dos.
- **Costo ejecutado** de la curva S: el costo contable de la obra, el mismo del CPI, sin
  la pérdida estimada del contrato. Con acceso a los apuntes, la leyenda los abre.

### Señales de la obra

Van junto a la etapa, hasta dos:

| Señal | Cuándo sale |
|---|---|
| Vencida hace N d | Pasó el fin de contrato y el avance físico no llega a 100 % |
| Fin estimado +N d | No está vencida y su proyección pasa del fin de contrato |
| Sin costo programado | Pasó el fin de contrato y el costo programado a hoy es 0 |
| Plan aprobado, sin avance | El plan está aprobado y el avance físico es 0 |

Rojo y ámbar comparan lo ejecutado con lo presupuestado según los umbrales de
**Ajustes ‣ Planificación de obra**. **Adelantado**, en **Por valorizar**, indica que se
valorizó más que el avance físico. El semáforo toma el peor de margen, CPI y SPI; una
obra vencida queda por lo menos en ámbar.

### Pendientes de hoy

La franja sobre la tabla trae un botón por cada pendiente con casos: área, número y
texto. Haga clic para abrir la lista filtrada; al volver, los números están al día. Los
que no tienen casos se agrupan al final.

Las obras todavía sin plan salen en **Por planificar**, la más antigua primero,
con su venta y el estado de su hoja de planificación. **Crear hoja** o **Abrir
hoja** la abre en un clic. La ficha de la obra también tiene el botón **Hoja de
trabajo**, en la sección **Controlar**.

Cada grupo ve sus pendientes: el supervisor, los avances y liquidaciones por
validar de sus obras (si no supervisa ninguna, los de todas); la Jefatura, los
de todas más las entregas por confirmar; Finanzas, las valorizaciones
confirmadas por facturar; Logística, las alertas de abastecimiento, que abren
el tablero de la obra.

## Casos especiales

| Situación | Qué pasa | Qué hacer |
|---|---|---|
| Sin ingreso, valorización ni cobro | La obra no tiene orden de venta del contrato | Elegirla en **Calendario e ingresos** |
| Todo el ingreso del plan cae en las primeras semanas | Las etapas del ambiente no tienen fechas | Revisar el [cronograma](schedule.md) |
| El costo real está en cero | La obra no empezó o no hay avances validados, horas ni consumos | Validar avances y registrar consumos |
| El cobro real no aparece | El pago no está conciliado con la factura | Conciliar el extracto o el pago |
| El supervisor no ve un avance en **Obras** | No es responsable ni supervisor de esa obra | Agregarlo en **Supervisión de obra** |
| Un pendiente no aparece | El grupo del usuario no lo atiende | Es lo esperado; revisar los grupos |

!!! info "Ver también"
    - [Ruta del ingreso](income.md)
    - [Control y personal propio](control.md)
    - [Planificación de obra](../planning.md)
