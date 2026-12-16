# Paquete 16 de CREVAL: valorización al cliente, orden de facturación y facturas de contrata

Requerimiento: «Planificación paquete 16» (borrador 5, 15-dic-2026). Se
entrega después del paquete 17 (`DISENO_CREVAL_PAQUETE_17.md`).

## Entregas

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-131 | Cada línea lleva «Valorización por alcance» (`amount_delivered`, lo que calcula la regla, de solo lectura) y «Valorización cerrada» (`amount_confirmed`). La cerrada se escribe como «% cerrado» (`pct_manual`, acumulado) o como importe; el otro se calcula. Va de lo cerrado antes al presupuesto de la línea y pide motivo si difiere del alcance; borrar el % vuelve al alcance. Columna «Diferencia» y «Saldo». El asistente «Confirmar valorización» parte de la cerrada, admite superar el alcance y pide motivo. Rótulos nuevos en entregas semanales y Cronograma valorizado | `construction_valuation.py` (línea), `construction_valuation_progress.py`, `valuation_wizard.py`, vistas |
| CR-132 | El pie admite % cerrado e importe como las partidas. Campo «En la factura» en la línea del pie de la venta («Línea propia» o «Dentro de las partidas»), editable en la lista del pie de la cotización mientras no tenga valorizaciones confirmadas. «Dentro»: la factura por partida reparte la cerrada del pie entre las partidas en proporción a su cerrada (la última lleva el saldo) y enlaza la línea de la factura también al pie | `_construction_inside_lines`, `_construction_inside_shares`, `sale_order_line.py` |
| CR-133 | Pestaña «Cuenta del contrato» (`construction.contract.account.line`): presupuestado, % y valorización por alcance, cerrada, por valorizar (negativo = valorizado por adelantado), facturado, por facturar y saldo. Se rehace con «Actualizar», al confirmar y al facturar; «Exportar» abre la lista agrupada por bloque y «Imprimir» el PDF. Los importes piden el permiso de montos. Columnas opcionales iguales en la línea de la valorización | `construction_contract_account.py`, `construction_contract_account_views.xml` |
| CR-134 | Grupo «Factura valorizaciones» (`group_planner_invoicing`, núcleo). Solo él ve «Crear factura» y la vista previa; el servidor lo exige. Menú Contabilidad › Clientes › «Valorizaciones por facturar» con espera en verde, ámbar (3 días) o rojo (7 días), umbrales en Ajustes. Aviso a cada usuario del grupo al confirmar. «Facturación», «Facturó» y «Facturada el» en la valorización. La migración da el grupo a quien tiene «Ingresos» y Facturación | `planner_groups.xml`, `construction_valuation.py`, migración `20261216.2` |
| CR-143 | La valorización nueva se lleva en la moneda de la venta del contrato; los precios no se convierten y la factura copia los importes. Los indicadores de la obra (ingreso devengado, cronograma valorizado, tablero) convierten la cerrada al tipo de cambio de la conformidad (`amount_confirmed_company`). Las valorizaciones existentes conservan su moneda | `construction_valuation.py`, `sale_order_line._construction_price`, indicadores |
| CR-135 | La liquidación lleva una línea por cada línea de servicio de la orden (del periodo cero si ya se valorizó todo) y se presenta sin cantidad por valorizar, con aviso. La periódica sin avances responde «no tiene avances por valorizar» | `al_construction_planner_subcontract` |
| CR-136 | Sin importe por facturar no se crea factura: «Aprobada sin factura: no hay importe por facturar». «Cerrar orden» exige la liquidación aprobada, los documentos adjuntos y las facturas de las valorizaciones de la orden publicadas, y nombra lo que falta | `construction_contract_settlement.py`, `construction_contract_liquidation.py` |
| CR-137 | Factura de proveedor con botones «Valorización de contrata» y «Avances», columna opcional y filtro «De valorización de contrata»; referencia «orden · número» y etiqueta de línea «producto / título · número». La lista de valorizaciones muestra factura y estado del pago | `account_move.py` y vistas del puente de contratas |

## Diferencias frente al requerimiento

- «Lo que falta» de «Cerrar orden» es un mensaje con la lista, no una
  ventana de 760 px con botones.
- El Inicio de contabilidad no tiene el pendiente; está en el Inicio del
  planificador para el grupo y en el menú de Contabilidad.
- La cuenta del contrato toma el alcance de la última valorización no
  anulada de cada línea.
- Una venta en dólares con valorizaciones anteriores en soles (no hay en la
  base de pruebas) mezclaría monedas en «Confirmado antes».
- La impresión de la cotización no marca el pie «Dentro de las partidas»
  (pendiente 1 del requerimiento).
- Lectura de valorizaciones y avances para Facturación de Contabilidad sin
  grupos del planificador: acceso de lectura agregado; probar con un usuario
  real de contabilidad.

## Pruebas

`al_construction_planner_suite/tests/test_creval_package_16.py` (8 pruebas):
CR-131, CR-132, CR-133, CR-134 y CR-143. CR-135 a CR-137 quedan para la
prueba funcional del consultor.
