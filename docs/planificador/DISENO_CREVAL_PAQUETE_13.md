# Diseño · paquete 13 de CREVAL: pie del presupuesto, asignación de la venta, valorizaciones y hoja de presupuesto

Requerimiento: `docs/md/` (paquete 13, 10-dic-2026). Estado: una sola entrega
(CR-104 a CR-109), 10-dic-2026.

## 1. Dónde va

| Código | Módulo | Archivos |
|---|---|---|
| CR-104 | `al_construction_planner_sale` | `models/sale_order_footer.py`, `report/sale_order_budget_report.xml`, `static/src/sale_footer/`, `wizards/budget_book_wizard.py` (`_apply_footer`), `views/budget_import_views.xml`, migración `20261210.1` |
| CR-105 | `al_construction_planner_sale` | `models/construction_contract_sale_price.py`, `views/construction_contract_views.xml` |
| CR-106 | `al_construction_planner_subcontract` | `models/construction_contract_valuation.py`, `models/construction_contract_settlement.py`, `views/construction_valuation_views.xml`, `views/construction_settlement_views.xml` |
| CR-107 | `al_construction_planner_sale` | `wizards/valuation_wizard_views.xml` |
| CR-108 | `al_construction_planner_spreadsheet`, `_spreadsheet_furniture`, parámetro en `al_construction_planner_sale` | `models/project_project.py`, `models/sale_order.py`, `models/documents_document.py`, `models/res_company.py` |
| CR-109 | `al_construction_planner_sale` | `models/construction_valuation_progress.py`, `models/construction_valuation.py`, vistas de entrega, valorización y asistentes, `report/construction_valuation_report.xml` |

Sin condiciones por vertical: el pie depende del «Rol en la obra» de la línea
de venta y del ítem del libro de presupuesto; las filas, de un parámetro de la
compañía.

## 2. CR-104 · Pie del presupuesto

1. **Porcentaje guardado.** Campo `sale.order.line.construction_footer_pct`
   («% del pie»), que llena `_apply_footer`. La migración lo saca del nombre
   en las líneas anteriores («Gastos generales 6.0 %»).
2. **Al final.** `_apply_footer` numera el pie después de la mayor secuencia
   de toda línea que no sea del pie.
3. **Pantalla.** Un parche de `SectionAndNoteListRenderer` oculta las filas
   con rol distinto de Partida y las saca de los subtotales de las secciones.
   El bloque «Pie del presupuesto» es un campo HTML calculado
   (`construction_footer_html`) que se muestra en lugar de `tax_totals` cuando
   la cotización tiene pie. Las líneas del pie no se editan en la cotización:
   no están en la lista.
4. **Impresión.** Herencia de `sale.report_saleorder_document` y de
   `sale.sale_order_portal_content` con la misma plantilla
   (`construction_quote_body`): se usa cuando la cotización tiene partidas del
   libro (con ítem) o líneas del pie (`_construction_is_budget_quote`). «Solo
   precios»: detalle y pie. «Desglosado»: resumen por especialidad con el pie,
   salto de página y el detalle. Las líneas del pie con importe 0 no se
   imprimen. IGV y total salen de `tax_totals`. «Consideraciones» antes de los
   términos. La impresión, el PDF del correo y la vista previa del portal usan
   la misma plantilla.

## 3. CR-105 · El pie fuera de la asignación

- `construction.contract.sale.price.line_role` (relacionado y guardado) e
  `is_footer`. La línea del pie cuenta como completa; queda una fila sin
  partida ni porcentaje con estado «Pie» y su importe en la columna «Pie»; una
  restricción impide asignarle partida o porcentaje.
- `_construction_revenue_shares` reparte el pie en proporción al importe
  asignado de las partidas, de toda la venta o de su sección según
  «Prorrateo de gastos generales» de la obra.

## 4. CR-106 · Valorización de contrata con «Nuevo»

- «Orden de contrata» editable en borrador sin líneas (atributo de la vista;
  en la liquidación semanal sigue de solo lectura). Dominio: órdenes
  confirmadas de la contrata y de la obra.
- Al elegirla, el `onchange` llena contrata, obra, «Con condiciones», número y
  el inicio del periodo siguiente (`_terms_next_start`). Con una sola orden
  abierta con condiciones de la contrata (en la obra, si ya está elegida), se
  propone sola y trae la obra.
- «Actualizar avances» sin orden, con órdenes con condiciones en la obra,
  devuelve el aviso «Elija la orden de contrata…».
- `write` numera y marca «Con condiciones» si la orden se cambia después.

## 5. CR-107

`force_save="1"` en `valuation_line_id` del asistente.

## 6. CR-108

- OBRA: reglas de validación con flecha y bloqueo en Moneda (monedas activas),
  Tipo de contrato y Formato de impresión.
- Parámetro de la compañía «Filas de la hoja de trabajo»
  (`construction_worksheet_rows`, 600) en Ajustes › Hoja de presupuesto; las
  hojas nuevas de presupuesto, de planificación y de venta (mobiliario) lo
  usan. «Filas» de la obra sigue mandando; la regla de +100 no cambia.
- INICIO: «Total con IGV» = `'PIE DE PRESUPUESTO'!$B$11`.

## 7. CR-109

`sale.order.line._construction_line_label()`: ítem y descripción para el
cliente, o concepto y porcentaje en el pie. Las columnas «Partida» lo muestran
con el contexto `construction_line_label` (`display_name`). La línea de la
valorización tiene `is_footer` guardado y su orden es
`valuation_id, is_footer, sale_line_id`; las líneas del pie van en gris
(fondo gris claro por SCSS) y «Rol en la obra» se ve por defecto. El PDF de la
valorización, que es el anexo de la factura, usa el mismo texto.

## 8. Diferencias frente al requerimiento

| Código | Diferencia | Motivo |
|---|---|---|
| CR-104 | La plantilla de partidas se usa también en cotizaciones con partidas del libro y sin pie (no solo «con líneas con rol»): todas las líneas tienen rol (Partida por defecto) | Un presupuesto sin gastos generales ni utilidad pasa de costo directo a IGV, como pide el requerimiento |
| CR-104 | La cabecera agrega «Obra» (el proyecto de la cotización) a la fila de datos nativa | Pedido en la disposición de la impresión |
| CR-104, CR-106, CR-107, CR-109 | Las pruebas de pantalla son con `Form` (formulario de la vista) y la verificación en el navegador de creval-dev; no hay recorridos JS nuevos | Tiempo de la entrega; quedan por agregar si se piden |
| CR-106 | «Actualizar avances» de una valorización con condiciones lee los adelantos de la orden: quien la usa necesita lectura de contabilidad | Comportamiento previo al paquete |
| CR-108 | El parámetro vive en el puente de ventas (Ajustes › Hoja de presupuesto) | Es el módulo común a las dos hojas |

## 9. Pruebas

- `al_construction_planner_suite/tests/test_package13_footer.py` (11).
- `al_construction_planner_subcontract/tests/test_package13_new_valuation.py` (4).
- `al_construction_planner_spreadsheet/tests/test_package13_sheet.py` (3).
- Regresión dirigida: valorización por avance y manual, libro de presupuesto,
  ingresos, asignación del paquete 10, paquete 12 y condiciones de contrata
  (52 pruebas, verdes).
