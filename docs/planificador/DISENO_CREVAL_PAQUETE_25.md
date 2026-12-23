# Paquete 25 de CREVAL: formato del valorizado y del resumen de valorizaciones

Requerimiento: «Planificación paquete 25» (22-dic-2026), CR-191 a CR-195. La rama
`19.0-paquete-25` nace de la del paquete 24.

## Entrega

| CR | Qué se hizo | Dónde (`al_construction_planner_subcontract`, salvo que se diga otra cosa) |
|---|---|---|
| CR-194, punto 2 | «Pagado» de una factura con una sola regla | `models/account_move_paid.py`; la usan el resumen, los pagos del valorizado, los saldos de la orden y el estado de cuenta |
| CR-191 | Ubicación, títulos por nivel, ítem y descripción | `project.project._construction_site_address`; `_report_groups` y `_report_item`; `valuation_titles` en las condiciones |
| CR-192 | Pagos de la orden con solicitado, pagado y saldo | `_report_payments` y `_report_payments_total` |
| CR-193 | Número por semana, dirección y residente | `_report_number`; `_construction_site_resident` en `al_construction_planner`, extendido en `al_construction_portal` |
| CR-194 | P. base, adelanto otorgado, saldo por pagar, total por moneda | `construction_amount_contract` en la orden; `_table_query` y `_report_blocks` |
| CR-195 | Despacho con la semana de cada obra, la orden y sus totales | `_week_domain`, `_report_week` y `_report_weekly_dispatch` |

## Decisiones de diseño

- «Pagado» vive en una consulta (`_construction_paid_query`) porque el resumen agrupa y
  suma en la base. `_construction_paid_amounts` corre esa misma consulta para los demás
  lectores: no hay una segunda versión de la regla.
- Pagado = total menos saldo de la factura + pagos sin asiento en proceso + pagos sin
  asiento ya marcados como pagados que el banco aún no concilió, sin pasar del total. Al
  conciliar el extracto, el mismo pago no se cuenta dos veces.
- Un pago que cubre varias facturas se reparte por vencimiento, como la conciliación
  bancaria. Una nota de crédito resta. Un pago en otra moneda se convierte al tipo de
  cambio de la factura.
- «P. base» es un campo guardado de la orden. El esquema de cálculo está en Python y el
  resumen necesita sumarlo en la base.
- El «%» de un grupo de la lista es el de sus sumas, no el promedio de sus filas.
- La semana sale de `project.project._construction_period`, la misma del avance y de la
  valorización. `_week_bounds`, de lunes a domingo, ya no existe.
- El número del resumen se cuenta al imprimir con `sudo`: es de la obra y no depende de
  qué valorizaciones ve quien imprime.

## Respuesta a las consultas

1. **Por qué «En proceso de pago» conserva el saldo.** La hipótesis es correcta. Si el
   método de pago del diario no tiene cuenta de pagos pendientes, `account.payment` no crea
   asiento (`account_payment.py`, `_generate_journal_entry`: solo con
   `outstanding_account_id`). Sin asiento no hay conciliación y `amount_residual` no baja.
   La factura cambia de estado porque `_compute_payment_state` mira sus pagos enlazados sin
   asiento (`account_move.py`, líneas 1320 a 1325). El importe registrado se lee en
   `account.move.matched_payment_ids`, que enlaza «Registrar pago»
   (`account_payment_register.py`, línea 1216): los pagos con `move_id` vacío y estado
   `in_process` o `paid`. Con cuenta de pagos pendientes sí hay asiento, y el saldo baja al
   registrar el pago.
2. **«RV» y el interruptor «Documentos con el código de la obra».** No se cruzan. El
   interruptor (`construction_document_code`) decide si los documentos que usaban una
   secuencia de la compañía pasan a numerarse por obra. El avance, la valorización, la
   liquidación y el deductivo llevan siempre el código de la obra
   (`_construction_document_prefix`), y «RV» sigue esa regla. El resumen lleva
   «código-RV-0001» con el interruptor encendido o apagado. Una obra sin código usa la
   primera palabra de su nombre, igual que las valorizaciones.
3. **Código de la partida.** `project.task.construction_item`, «Ítem del presupuesto». Lo
   escribe el libro del presupuesto al crear el árbol. No es el código del catálogo
   (`construction_partida_id`).

## Diferencias frente al requerimiento

Valorizado (CR-191 y CR-192):

- El impreso lista las partidas que la valorización tiene, como hoy: las que tuvieron
  avance. La maqueta muestra también las dos partidas de P00091 sin avance (01.02 y 02.02).
  El requerimiento no pide agregarlas y el esquema de cálculo sí las cuenta en «Contractual».
- «Condiciones» no imprime el descuento. Las imágenes «Hoy» y maqueta lo muestran, pero la
  plantilla actual no lo tiene y el pedido no lo menciona.
- Los títulos se leen de la condición de la que se copió la de la orden, para que corregirla
  valga en el siguiente impreso. En la copia de la orden el campo no se muestra.
- El primer nivel lleva fondo gris también con «Primer nivel», como en las dos imágenes. La
  plantilla no lo tenía.
- Una obra creada a mano, sin ítem en sus partidas, imprime la celda «Ítem» vacía y el
  nombre completo, aunque el nombre empiece con un número.
- «Estado» es el de la factura en Odoo: con el pago registrado y sin conciliar dice «En
  proceso de pago», y «Pagado» al conciliar. Con el neto pagado y el fondo pendiente, la
  factura no está pagada por completo y su estado lo dice.
- Cuando se devuelve el fondo de garantía, su pago va en una fila propia («Fondo de garantía
  devuelto»). Sin ella, el saldo de esa valorización saldría negativo.
- El residente no podía imprimir el valorizado sin permiso de lectura en Compras. Ahora
  puede.

Resumen (CR-193 a CR-195):

- «Residente de obra» sin portal es quien ejecuta la obra (`construction_executor_id`) y, si
  no hay, su responsable. Desde el paquete 23 la obra tiene ese dato y el impreso ya lo usaba.
- El número puede cambiar si después se aprueba una valorización con fecha de pago en una
  semana anterior que no tenía pagos: se cuenta, no se guarda.
- «Fondo de garantía» es lo retenido que aún no se devuelve. Antes sumaba también lo
  devuelto, que ahora está en «Pagado» y se restaría dos veces. Mientras no haya
  devoluciones da lo mismo que hoy.
- El fondo nace al publicar la factura de la valorización. En ZZ-FMT, el fondo de 118.00 de
  P00092 pide que su factura esté publicada; el requerimiento no lo dice.
- «Deductivos» va sin IGV, como se registra. Un deductivo que baja la base de la factura
  también baja su IGV: al terminar de pagar el contrato, «Saldo por pagar» queda con el IGV
  de esos deductivos. Es la fórmula pedida; el criterio 5 supone que no hay deductivos.
- Una valorización sin condiciones de contrata no incluye impuesto en su neto. En el
  despacho suma lo mismo en «Total con IGV» y en «Total sin IGV».
- En la lista, «Obra» y «Especialidad» quedan como columnas opcionales ocultas: la lista abre
  agrupada por obra y el orden pedido no las incluye.
- El título del despacho usa la banda del formato común de los impresos, no el texto simple
  de la maqueta.
- Cambiar el día de inicio de la semana de una obra recalcula la fecha de pago de sus
  valorizaciones. Ya ocurría. Para comprobar el criterio 4 de CR-195 hay que volver a poner
  el 15/01/2027.

## Comprobación

- `tests/test_creval_package_25.py`: cifras de ZZ-FMT con usuarios de obra y de tesorería
  sin administrador. Pago en proceso, conciliado con el banco, con asiento y de varias
  facturas; deductivo, apertura, dos monedas, valorización exonerada, cinco niveles.
- `al_construction_portal/tests/test_creval_package_25_resident.py`: residente del portal.
  Ejecutada en una base con el portal instalado.
- Los tres PDF se generaron en `creval_dev_1` con los datos ZZ-FMT y se compararon con las
  maquetas. Ahí las órdenes se numeran con el código de la obra: P00091 y P00092 son
  ZZ-FMT-OC-01 y ZZ-FMT-OC-02. El RUC de ejemplo de los contratistas no es válido y no se
  imprime.

## Al instalar

- La actualización calcula «Total contractual» en las órdenes de compra existentes.
- En cada condición de obra por partidas, elegir «Títulos del valorizado: Todos los niveles».
- En la cotización de cada obra, elegir la dirección de entrega.
