# Paquete 18 de CREVAL: trazabilidad del avance a la liquidación de la contrata

Requerimiento: «Planificación paquete 18» (16-dic-2026). Se entrega después
del paquete 16 (`DISENO_CREVAL_PAQUETE_16.md`).

## Entregas

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-144 | Numeración por obra con un método común del núcleo, `project.project._construction_document_name(modelo, tipo)`: el siguiente al mayor número de la obra con ese prefijo; sin código de obra, el primer término de su nombre. Avance «‹obra›-AVN-0001» (también en mobiliario); valorización periódica y de apertura «‹obra›-VC-0001»; liquidación «‹obra›-LQ-0001»; el deductivo usa el mismo método («‹obra›-DED-0001», sin cambio visible). Las valorizaciones sin condiciones de contrata (mobiliario) siguen con «LIQ/año/». Los números ya dados no cambian | `al_construction_planner/models/project_project.py`, `construction_task_progress.py`; `construction_contract_valuation.py` (`create`, `write`), `construction_contract_deduction.py` |
| CR-145 | El avance guarda «Línea de la orden» y «Orden de contrata» (calculados al validar con la regla de `_get_service_line`; se vacían si vuelve a «Reportado», si la orden se anula o sin contrata; ya valorizado, la línea con la que se pagó) y «Estado de valorización» con seis valores y su nota de ayuda. `settlement_id` se rotula «Valorización de contrata». Lista: columnas a la vista, agrupaciones «Orden de contrata», «Estado de valorización» y «Valorización de contrata», filtros «Por valorizar», «En valorización», «Valorizados sin pagar» y «Pagados». Ficha: grupo «Valorización» con orden, valorización, estado, factura y estado del pago. Los campos guardados se llenan en la actualización | `al_construction_planner_subcontract/models/construction_task_progress.py`, `views/progress_views.xml` |
| CR-146 | Botón «Valorizar» en la lista de avances (grupo «Ejecuta»), ventana «Valorizar avances» con una fila por orden (contratista, avances, desde y hasta, valor estimado, resultado) y los avances que quedan fuera con su motivo: sin validar, ya está en ‹número›, sin orden de contrata, de otra obra, orden sin condiciones o no vigente, orden con una valorización por aprobar. «Crear valorizaciones» crea una periódica por orden con origen «Selección de avances» o suma a la de borrador. La de selección arma sus líneas solo con sus avances, no corre `_terms_next_start` y no choca con la valorización del periodo que empieza el mismo día | `wizards/progress_valuation_wizard.py`, `construction_contract_valuation.py` (`_refresh_terms_lines`, `_terms_next_start`, `_compute_dates`), índice `_period_order_unique` |
| CR-147 | Pestaña «Estado de cuenta» en la orden con condiciones: cuatro tarjetas (contratado con ampliaciones, valorizado con por valorizar, facturado con borradores, pagado con por pagar y fondo retenido) y movimientos por fecha con enlace: la orden, ampliaciones, adelanto, valorizaciones (periodo, avances, título), deductivos con la valorización que los descuenta, facturas con su estado, pagos conciliados y devoluciones del fondo; columnas Contratado, Valorizado, Facturado, Pagado, Fondo de garantía y Adelanto con total. «Imprimir estado de cuenta» (A4 horizontal) y «Exportar» (Excel). Botón «Avances» de la orden agrupado por estado de valorización. Se arma al vuelo con sudo, como «Saldo de la orden» | `models/purchase_order_statement.py`, `views/purchase_order_statement_views.xml` |
| CR-148 | En la liquidación: pestaña «Valorizaciones de la orden» (número, título, periodo, avances con enlace, cantidad, valorizado con total, estado, factura y estado del pago) con el aviso de lo que falta para «Cerrar orden»; pestaña «Avances de la orden» en solo lectura; botón «Avances de la orden» agrupado por valorización. Se muestra el origen de la valorización periódica | `construction_contract_liquidation.py`, `views/settlement_order_history_views.xml` |

## Diferencias frente al requerimiento

- Propuestas [P] tomadas: los números existentes se conservan (CR-144, 7) y la
  valorización por selección no corre el periodo de «Preparar valorizaciones»
  (CR-146, 5).
- El botón «Valorizar» no muestra la cantidad marcada en su rótulo: Odoo la
  muestra al lado al marcar.
- La leyenda de los estados es la ayuda del campo (al pasar el cursor por la
  columna o el campo), no un bloque bajo la búsqueda.
- En «Avances de la orden» de la liquidación la lista va ordenada por
  valorización con su columna; la lista dentro de un formulario no agrupa. El
  botón «Avances de la orden» sí abre la lista agrupada.
- Las valorizaciones que no están aprobadas aparecen en el estado de cuenta
  sin importe («no suma»), y el deductivo es una fila informativa: su importe
  ya está dentro de la valorización que lo descuenta.
- Estado de cuenta: los movimientos están en una tabla HTML con enlaces, no en
  una lista de Odoo; se recalcula al abrir la orden.
- El avance de personal propio se reconoce por no tener contrata.

## Pruebas

`al_construction_planner_subcontract/tests/test_creval_package_18.py` (5
pruebas, una por requerimiento, con un residente «Ejecuta» y un usuario de
facturación). `al_construction_planner_suite` `TestContracts` (mobiliario, 12
pruebas) pasa con el avance numerado por obra. Pantallas y capturas quedan para
el consultor.
