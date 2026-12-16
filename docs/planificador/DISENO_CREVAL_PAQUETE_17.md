# Paquete 17 de CREVAL: redondeo de comprobantes

Requerimiento: «Planificación paquete 17» y su nota técnica (16-dic-2026).
Regla común: **cada importe se redondea una sola vez, donde nace; el
comprobante lo copia y no lo recalcula**.

## Entregas

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-130 | La factura de la valorización lleva cantidad 1 × importe confirmado (unidad «Unidades»); el metrado y el % van en la descripción («Valorización N: … (pct %) · P.U. …»). Sin línea «Ajuste de redondeo»: la comprobación es al céntimo. La venta registra lo facturado por el registro `construction.valuation.invoiced` (`_prepare_qty_invoiced`, importes facturados). Una línea con importe cero o sin impuesto bloquea la factura. La vista previa revisa cada línea y compara la base con la valorización | `al_construction_planner_sale`: `construction_valuation.py`, `sale_order_line.py`, `valuation_invoice_wizard.py` |
| CR-140 | Resumen de cobro: total del comprobante, detracción (criterio de la localización: total en soles, desde 700, sin decimales), fondo, amortización y «Por cobrar ahora». El bloque «Retenciones» pasa a «Condiciones del contrato» | `construction_valuation_progress.py`, `construction_income_views.xml` |
| CR-142 | El fondo de garantía ya no es línea negativa: la cuenta por cobrar se divide en dos cuotas (cobro ahora y fondo con vencimiento = fecha de factura + «Devolución del fondo (días)» del contrato). La amortización del adelanto se descuenta con las líneas de anticipo de la venta (deducción nativa) | `account_move.py` y `construction_contract.py` del puente de Ventas |
| CR-139 | Valorización de contrata: la línea de redondeo solo si vale al menos un céntimo; la regularización del adelanto toma su base de la factura de adelanto en proporción y la última lleva el saldo | `al_construction_planner_subcontract/models/construction_contract_valuation.py` |
| CR-138 | La cotización de obra por partidas (borrador o enviada) se totaliza con el importe de cada línea redondeado: subtotal = suma de líneas. Al confirmar se guarda `construction_line_rounding`; las ventas confirmadas antes del paquete conservan su total. No se cambia el ajuste de redondeo de la compañía | `sale_order.py`, `sale_order_line.py`, migración `20261216.1` |
| CR-141 | Gasto del fondo fijo desde el portal: el comprobante queda con el total digitado; la base sale del monto y el IGV es la diferencia | `al_construction_portal_cash_fund/models/portal_service.py` |

## Diferencias frente al requerimiento

- La amortización sin anticipo facturado en la venta no se descuenta: la
  vista previa lo avisa en lugar de bloquear.
- Sin «Devolución del fondo (días)» en el contrato la cuenta por cobrar no
  se divide (el vencimiento sería el mismo día).
- Fuera de soles la detracción no se lleva al entero (el umbral de 700 es en
  soles).

## Pruebas

`al_construction_planner_suite/tests/test_creval_package_17.py` (8 pruebas):
CR-130, CR-138, CR-140 y CR-142. CR-139 y CR-141 quedan para la prueba
funcional del consultor.
