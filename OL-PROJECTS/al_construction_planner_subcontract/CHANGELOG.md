Historial de cambios — Planificación de obra: contratas (AL)
============================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_subcontract.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261228.2 — 28/12/2026

- Una orden de contrata emitida cuida el inicio de su partida.

## 20261228.1 — 28/12/2026

- CR-215: la plantilla de la apertura de contratas se descarga sin elegir antes un archivo.

## 20261225.11 — 23/12/2026

- Paquete 27 de CREVAL, CR-208: el valorizado de contrata usa la dirección de la obra del núcleo.

## 20261225.1 — 23/12/2026

- La línea del plan dice con qué orden se ejecuta, o «sin orden», al registrar y validar avances.

## 20261224.1 — 23/12/2026

- «Pagado» tiene una sola regla y cuenta el pago desde que se registra, también «En proceso de pago»: resumen de valorizaciones, «Pagos de la orden», saldos de la orden y estado de cuenta.
- Valorizado: la ubicación sale de la dirección de entrega de la venta; «Títulos del valorizado» en las condiciones muestra todos los niveles de la obra; «Ítem» lleva el código de la partida y la descripción no lo repite.
- Valorizado: «Pagos de la orden» con solicitado, total pagado y saldo, la fila «Adelanto» aunque no se haya pedido y la fila «Total».
- Resumen de valorizaciones: número por semana de la obra («código-RV-0001»), dirección y residente de obra.
- Resumen de valorizaciones: «P. base» con el esquema de la contrata, «Adelanto otorgado», «Saldo por pagar» del contrato y «Por pagar aprobado»; total por moneda.
- Despacho semanal con la semana de cada obra, la orden de cada pago y sus totales con IGV y sin IGV.

## 20261223.5 — 23/12/2026

- «Asignar contrata» con «Toda la obra» deja fuera, con un aviso, lo que el plan ya da a otra contrata.

## 20261223.4 — 23/12/2026

- Quien no tiene acceso a facturas puede abrir la orden de contrata.

## 20261223.2 — 23/12/2026

- El residente puede asignar una contrata cuyas condiciones cambian el cierre de la semana de la obra.

## 20261223.1 — 23/12/2026

- Una línea del plan con orden de contrata emitida conserva su contratista al enviar la hoja.

## 20261222.3 — 22/12/2026

- El coordinador y el residente del documento siguen la forma de trabajo de la obra.

## 20261222.2 — 22/12/2026

- Paquete 23 de CREVAL: la orden de contrata, la valorización y el deductivo muestran a los responsables de la obra (CR-182).

## 20261222.1 — 22/12/2026

- Paquete 21 de CREVAL, CR-166: la orden de contrata nueva se numera «‹obra›-OC-01» sin gastar la secuencia de Compras.

## 20261214.2 — 14/12/2026

- Paquete 14 de CREVAL, CR-121: el deductivo, la intervención y la devolución del fondo de garantía admiten reglas por niveles. Con reglas, el deductivo no entra a la valorización, la intervención no cambia la orden y la cuota del fondo no se paga hasta el último nivel.
- Paquete 14 de CREVAL, CR-119: la valorización de contrata la valida quien designa la regla por campo (y su respaldo); sin esa regla, el supervisor, como antes.
- Paquete 14 de CREVAL, CR-125: «Ve solo sus obras» en órdenes de compra, valorizaciones, deductivos, intervenciones, fondos y resumen de contratas.

## 20261212.2 — 12/12/2026

- Paquete 1.32, M132-05: el registro de la autorización de la jefatura queda en un método que usa el puente de Aprobaciones.

## 20261212.1 — 12/12/2026

- Paquete 1.29, M129-05: la orden de compra abre, se edita y se confirma sin roles de Planificación; los contadores y saldos de contrata se calculan solo en órdenes con condiciones y los botones «Deductivos» y «Adelantos» se muestran a quien puede abrirlos.

## 20261112.27 — 17/11/2026

- Paquete 1.22: las líneas de re-trabajo de la liquidación y de la valorización agrupan por el motivo del catálogo de la compañía.

## 20261112.26 — 16/11/2026

- Las escrituras del sistema sobre un plan aprobado usan la marca del servidor PLAN_FORCE (un contexto enviado por el cliente ya no abre el plan).

## 20261112.25 — 16/11/2026

- Seguridad: el estado de la valorización solo cambia por sus acciones. Quien prepara ya no puede validarla ni aprobarla con una escritura directa; «Aprobada» y «Pagada» las escribe el sistema.
- Seguridad: las líneas de la valorización (partida, avance del periodo, tarifa y retención) las arma el sistema; las personas solo escriben sus decisiones (porcentaje manual, pago del re-trabajo y sus motivos).
- Seguridad: un deductivo en una valorización o aplicado no se reabre cambiándole el estado ni con una llamada directa; solo se anula uno pendiente o se retoma uno anulado.

## 20261101.18 — 01/11/2026

- CR-20 e I-13: asistente «Intervenir contrata» en la OC de contrata confirmada y en el Cronograma: preliquidación por partida, la línea del plan queda libre para otra contrata y las cuotas del fondo se retienen con el motivo «Contrata intervenida».
- CR-20: la OC intervenida rechaza avance nuevo en esas partidas y acepta deductivos; tipo de deductivo «Defecto de la contrata intervenida»; las intervenciones quedan en «Contratas › Intervenciones».
- CR-20: en la liquidación final, los deductivos que exceden lo que queda por pagar van a una nota de crédito del proveedor que se concilia con las cuotas del fondo, de la más antigua a la más nueva.
- CR-24 con M116-06: «Asignar contrata» no abre si nada queda por asignar, lista lo omitido por contrata y avisa cuando la partida tiene «Personal propio»; la nueva modalidad se guarda en la partida.
- M116-01 e I-11: el asistente ofrece las etapas del perfil de la obra; el portal de contratas filtra por «Lleva APU» cuando la plantilla tiene «APU en cualquier nivel».

## 20261027.14 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261016.13 — 26/10/2026

- CR-11: el ajuste de redondeo se guarda también con la revisión por niveles abierta (al aprobar la valorización).

## 20261016.12 — 26/10/2026

- CR-11 (re-prueba E14): el ajuste de redondeo se mide contra la base sin redondear (cantidad × tarifa) con la precisión del precio, así cuadran también el IGV y el total (1.111 × 221.30 daba IGV 44.26 frente a 44.25). La valorización deja en su historial el ajuste exacto.

## 20261016.11 — 26/10/2026

- CR-15: «Actualizar avances» actualiza las líneas en vez de rehacerlas y conserva las decisiones del validador (pago del re-trabajo, porcentaje escrito, cantidad final reducida) con su motivo y su autor. Si el avance cambia después de la decisión, la línea avisa y el validador la confirma; la que se queda sin avances queda en 0 y no se borra.
- CR-11: la factura de la valorización suma lo mismo que sus líneas redondeadas. Con el redondeo global de impuestos, Odoo calculaba la base sin redondear y salía un céntimo distinto: ahora va una línea de ajuste de redondeo (hasta 0.05, cuenta en Ajustes) que queda visible en la valorización, y la factura avisa si su total difiere del de la valorización.

## 20261016.10 — 24/10/2026

- Un plan en ejecución no se cancela con liquidaciones de contrata sin anular.

## 20261016.9 — 24/10/2026

- Corrección CR-07 de la prueba CREVAL: «Asignar contrata» toma el precio de cada partida del costo del plan (o la tarifa de la actividad, a elección), editable en cada línea con el total a la vista.
- Corrección CR-11: la tarifa de la valorización guarda los decimales de «Precio del producto», como la orden; cada línea se redondea una sola vez y la factura da lo mismo que la valorización.
- Corrección CR-13: la factura de adelanto y su regularización ya no llevan la analítica de la obra; el costo entra con las líneas del servicio de cada valorización.
- Corrección CR-02 (parcial): si la cuenta del producto de anticipo es por pagar o por cobrar, «Registrar adelanto» lo dice antes y pide una cuenta de activo; la vía contable definitiva espera la decisión de contabilidad.

## 20261016.8 — 24/10/2026

- Corrección CR-10 de la prueba CREVAL: la valorización semanal usa la semana de la obra, la misma del avance. El corte semanal de la orden fija el cierre de esa semana al asignar la contrata (con un mensaje en la obra); si la obra ya tiene valorizaciones con otra semana, pide corregir el corte. La migración alinea las obras con órdenes de corte semanal.
- «Preparar valorizaciones» ya no se detiene en una semana sin avances: salta al periodo del primer avance o deductivo pendiente, incluidos los adicionales aprobados.

## 20261016.7 — 24/10/2026

- Corrección CR-08 de la prueba CREVAL del 24-oct: el avance de re-trabajo entra a la valorización con 0 a liquidar y queda en la revisión; solo se paga si quien valida la ejecución marca «Pagar el re-trabajo» con su motivo. Sin pagar, no va en la factura.
- Corrección CR-09: «Actualizar» la valorización conserva los deductivos que ya estaban en ella y recalcula los montos; antes los soltaba y volvían a Pendiente.

## 20261016.6 — 24/10/2026

- Deductivos: los creados a la vez ya no repiten número, y borrar uno pendiente no hace que el siguiente repita el del último; el número sigue al mayor de la obra.

## 20261016.5 — 24/10/2026

- Con detracciones instaladas, la factura de adelanto lleva el código de detracción del servicio de la orden (requerimiento CREVAL v1.0, 3.6); antes tomaba el del producto de anticipo, que no tiene código, y el adelanto salía sin detracción.

## 20261016.4 — 24/10/2026

- Valorización con condiciones: aprobar la revisión por niveles de la liquidación ya no falla al recalcular el resumen; antes el control de la revisión abierta bloqueaba la escritura de los totales.

## 20261016.3 — 23/10/2026

- Requerimiento CREVAL v1.0, capítulo 3: condiciones de contrata con su esquema de cálculo, copiadas a la orden de contrata; valorización por orden con periodicidad semanal, quincenal, mensual o al término, resumen del periodo (contractual, anterior, actual, acumulado y saldo), adelanto y su regularización, deductivos, fondo de garantía en una cuota propia de la factura y su reporte, liquidación y cierre de la orden, carga inicial con valorización de apertura, valorizado impreso con casillas de firma, resumen y análisis de valorizaciones y despacho semanal.
- Sin condiciones, la orden se comporta como antes. «OC de servicio» pasa a «Órdenes de contrata» y «Liquidaciones semanales» a «Valorizaciones de contrata»; los XMLID no cambian.
- Capítulos 4 y 5: contratas en el tablero de obra, en el menú Ejecutar y en la sección Obra del proyecto; preparar y presentar la valorización es de Ejecución: ejecuta y validarla, de Ejecución: valida.

## 20261016.2 — 16/10/2026

- Liquidaciones con re-trabajo y repeticiones (v1.8, M18-21): las de más del plan esperan la autorización de la jefatura; porcentaje manual con motivo por línea y alcance adicional del contrato con justificación.

## 20261013.1 — 15/10/2026

- Puente nuevo (v1.7, M17-07): las contratas salen del núcleo; la OC de servicio se gestiona en Compras.
