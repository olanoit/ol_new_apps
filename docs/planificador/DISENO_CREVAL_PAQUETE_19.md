# Paquete 19 de CREVAL: correcciones de los paquetes 16 a 18

Requerimiento: «Planificación paquete 19 · correcciones de los paquetes 16 a
18» (16-dic-2026). Corrige lo que falló en la prueba manual de los paquetes
16, 17 y 18 (`DISENO_CREVAL_PAQUETE_16.md`, `_17.md`, `_18.md`).

## Entregas

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-149 | Campo «Plazo de cobro (días)» en el contrato de obra (pestaña «Condiciones», primero de la columna derecha), obligatorio y de 1 día como mínimo. Al crear el contrato se toma el mayor plazo de las condiciones de pago de su orden de venta (pago inmediato o sin condiciones: 1). La factura de la valorización por partidas guarda el plazo (`construction_collection_days`), no lleva condiciones de pago y su primera cuota vence a fecha de la factura más el plazo; se recalcula al cambiar la fecha y al publicar. Publicar se detiene si una cuota vence el día de emisión o antes: «… Revise el plazo de cobro del contrato ‹nombre›». La migración llena el plazo de los contratos existentes | `al_construction_planner_sale/models/construction_contract.py`, `account_move.py`, `construction_valuation.py` (`action_create_invoice`), `migrations/20261217.1` |
| CR-150 | Las cuotas de esa factura se rehacen siempre desde sus datos (total, plazo de cobro, importe y fecha del fondo) y no desde las cuotas del cálculo anterior: cambiar la fecha varias veces da siempre dos cuotas. Si alguien elige condiciones de pago en la factura, un aviso dice que las cuotas las fija el contrato. La valorización por hitos (mobiliario) sigue con sus condiciones de pago y el fondo apartado de la última cuota, como en el paquete 17 | `account_move.py` (`_compute_needed_terms`, `_construction_split_guarantee`) |
| CR-151 | La línea guarda qué escribió la persona (`closed_by`: importe o % cerrado). El % que sale de un importe escrito no vuelve a calcular el importe (el cambio en cascada del formulario se corta), y al actualizar la valorización por avance o por entregas se conserva el importe escrito tal cual. El % se ve atenuado cuando sale del importe | `construction_valuation.py` (línea: `write`, `_onchange_pct_manual`), `construction_valuation_progress.py`, `views/construction_income_views.xml` |
| CR-152 | «Confirmar» pide motivo solo en las líneas escritas: cerradas a mano antes o cambiadas en el asistente. El pie que sigue a las partidas muestra «Sigue a las partidas» en lugar del motivo, también en la ficha. El error nombra solo las líneas escritas sin motivo | `wizards/valuation_wizard.py`, `valuation_wizard_views.xml`, `construction_valuation_progress.py` |
| CR-153 | Campo «Contrato» (`works_contract_id`) en la valorización, con enlace, después de «Orden de venta del contrato». Toda valorización (entregas o avance) toma el contrato vigente de la obra o, si solo hay uno en borrador, ese, y copia fondo, amortización del adelanto y detracción con un método común (`_construction_contract_values`); la forma de la factura y el plazo salen del contrato enlazado. Con el contrato en borrador se ve el aviso pedido y «Crear factura» se detiene con el mismo texto. Activar el contrato copia sus condiciones a las valorizaciones de la obra en borrador, enviadas u observadas | `construction_valuation.py`, `construction_valuation_progress.py` (`_construction_terms_contract`), `construction_contract.py` (`action_activate`) |
| CR-154 | «Cerrar orden» se ve, primero en la barra, en la liquidación aprobada o pagada de una orden no cerrada (grupos de siempre). Con algo pendiente no pide confirmación: dice «Para cerrar la orden ‹orden› falta:» con cada falta en una línea y no cierra. El documento requerido se nombra por su tipo: «Carta de no deuda (sin adjuntar)» | `al_construction_planner_subcontract/models/construction_contract_liquidation.py`, `construction_guarantee_fund.py`, `views/construction_valuation_views.xml` |
| CR-155 | Excepción de la validación por niveles en el código: `order_document_ids` en la liquidación y `construction_document_ids` en la orden de contrata se pueden escribir en revisión y después de aprobar. Con la app Aprobaciones nada los bloquea. Con la orden cerrada, la lista es de solo lectura en las dos fichas y el servidor rechaza cambiar un documento. La lista sigue sin crear ni quitar filas en la liquidación | `construction_contract_liquidation.py`, `purchase_order_terms.py`, `construction_guarantee_fund.py`, vistas de la liquidación y de la orden |
| CR-156 | «Actualizar entregas» actualiza las líneas en vez de rehacerlas: la cerrada a mano conserva su % o su importe, su motivo, autor y fecha; la que ya no tiene entregas sale salvo que esté cerrada a mano. Deja en el historial «Se tomaron ‹n› entregas. Se conservaron ‹m› valorizaciones cerradas escritas.» | `construction_valuation.py` (`action_refresh`, `_construction_refresh_keep_manual`) |
| CR-157 | La cuenta del contrato va por bloques: título «Partidas», sus líneas y su subtotal; después «Pie del presupuesto» igual, y «Total general». «Por valorizar» nunca es negativo; lo cerrado por encima del alcance va en la columna nueva «Valorizado por adelantado». La pestaña, la exportación y el PDF usan el mismo orden y las mismas columnas. La migración rehace las cuentas ya calculadas | `construction_contract_account.py`, `views/construction_contract_views.xml`, `construction_contract_account_views.xml` |
| CR-158 | Ficha del avance con orden de contrata con condiciones: una sola sección «Valorización» (orden, valorización, estado, factura, «Valorización prevista», «Semana de valorización»), sin «Liquidación» ni «Liquidado»; sin condiciones, como antes. Tarjeta «Valorizado» de la orden cerrada: «Orden cerrada · no ejecutado:». «1 avance» o «n avances». Notas al pie de la valorización al cliente y de la liquidación con el texto pedido. «%» del resumen con dos decimales y vacío en las filas de subtotal. El título del valorizado lleva su periodo («Valorizado 01 - Arquitectura · 11 al 17-dic»); la migración lo rehace. «Valuation» ya estaba corregido (029421d6) | `al_construction_planner_subcontract` (`construction_task_progress.py`, `progress_views.xml`, `purchase_order_statement*.py/xml`, `construction_contract_valuation.py`, `construction_settlement_views.xml`, `construction_valuation_views.xml`), `al_construction_planner_sale/views/construction_income_views.xml`, `migrations/20261217.1` de los dos puentes |

## Diferencias frente al requerimiento

- CR-153: el contrato de obra va en un campo nuevo, «Contrato»
  (`works_contract_id`), y no en `contract_id`, porque en el código
  `contract_id` marca la valorización por hitos de mobiliario. Una
  valorización que ya tenía `contract_id` escrito (como la de creval_sta_1
  escrita por RPC) sigue usándolo. La valorización por hitos se reconoce por
  sus hitos valorizados. «Crear factura» se detiene solo si la valorización
  tiene enlazado un contrato de obra que no está vigente; una obra sin ningún
  contrato factura como antes, con las condiciones de la obra.
- CR-149: el bloqueo al publicar vale para toda factura de valorización (también
  la de hitos), porque SUNAT rechaza la cuota vencida el día de emisión en
  cualquier factura.
- CR-149 y CR-150: la factura de la valorización por partidas no lleva
  condiciones de pago; si alguien elige unas, el aviso lo dice y las cuotas no
  cambian.
- CR-155: la lista de documentos de la orden de contrata permite quitar filas
  antes de aprobar, como hoy; después de aprobar no se crean ni se quitan filas
  desde la liquidación. Si `purchase_tier_validation` no está instalado, la
  excepción de la orden no se usa.
- CR-158: «Orden cerrada · no ejecutado» usa el mismo importe que «Por
  valorizar» (lo contratado no valorizado).
- Según la forma de trabajo acordada para este paquete (desarrollar, comprobar
  la instalación y desplegar, sin regresión ni recorridos de pantalla),
  quedan para el consultor: las pruebas de pantalla, las capturas por
  criterio, el envío real de la factura al OSE de pruebas (CR-149 y CR-150) y
  la verificación de la valorización por hitos en newallcenter-dev1.

## Pruebas

`al_construction_planner_suite/tests/test_creval_package_19.py` (13 pruebas:
CR-149 a CR-153, CR-156 y CR-157, con «Proyectos» y «Factura valorizaciones»)
y `al_construction_planner_subcontract/tests/test_creval_package_19.py` (4
pruebas: CR-154, CR-155 con los dos motores y CR-158, con un coordinador sin
derechos de administrador). Las clases de los paquetes 16, 17 y 18, de la
liquidación y de las condiciones de contrata pasan. En `TestIncome`,
`TestPackage117Invoice` y `TestPackage13Footer` fallan 9 pruebas anteriores a
este paquete: sus datos no llevan IGV (control del paquete 17, CR-130) o
cierran sin motivo (paquete 16, CR-131).
