# Paquete 27 de CREVAL: formato de valorización para clientes

Requerimiento: «Planificación paquete 27», versión 3 (22-dic-2026), CR-204 a CR-209. La rama
`19.0-paquete-27` nace de `19.0-paquete-26`; CR-204 va además sola en `19.0-cr-204`, desde `19.0`.

## Entregas

| CR | Qué se hizo | Dónde (`al_construction_planner_sale`) |
|---|---|---|
| CR-204 | El impreso ya no lleva el costo del plan ni las notas internas; los porcentajes salen del importe cerrado | `report/construction_valuation_report.xml` |
| CR-205 | Resumen por especialidad, pie, adicionales y valorizaciones con IGV; botón «Imprimir» y avisos | `models/construction_client_report.py`; `report/construction_valuation_partidas_report.xml` |
| CR-206 | Detalle por partida y por cambio, en hoja nueva | los mismos |
| CR-207 | Adicionales y deductivos con su propio avance, sin adelanto ni pie | `models/construction_change_valuation.py`, `construction_change.py`; devengado en `al_construction_planner_account` |
| CR-208 | «Atención» en el contrato y una sola dirección de la obra | `construction_contract.py`; dirección en `al_construction_planner/models/construction_responsibles.py` |
| CR-209 | Forma y concepto de la factura elegidos al facturar | `models/construction_invoice_concept.py`; `wizards/valuation_invoice_wizard.py` |

## Decisiones de diseño

- El impreso se arma en un solo método, `_construction_client_report_data`. Lee con `sudo` y la
  plantilla no toca la venta ni las facturas: así lo imprime un residente. No devuelve costos.
- Son dos informes con distinta hoja y una sola opción «Valorización» en «Imprimir»: cada informe
  tiene su dominio sobre `client_format`.
- El precio de cada línea es el guardado en la valorización. Al reimprimir una anterior no entran
  los cambios que aún no tenían línea en ella.
- «Facturado sin valorización» es lo que la línea ya contaba como cerrado antes y no está en
  ninguna valorización. Va en «Anteriores»; en la tabla «Valorizaciones» no hay una fila para eso.
- La amortización queda fija al confirmar (`amortization_locked`). La actualización marca las
  valorizaciones confirmadas y facturadas, que no se recalculan.
- `_construction_lines_by_partida` reparte las líneas del plan: lo que un cambio agrega va a su
  línea de la venta y lo que quita sigue en su partida. `_construction_progress_lines` dice con
  qué se mide el avance; en un deductivo, con la partida que reduce, sin contar su costo otra vez.
- La actualización devuelve su cambio a las líneas de los planes ya replanificados.

## Respuestas a las consultas

1. **Avance del adicional.** Confirmado: hoy las líneas del cambio cuentan en la partida y el
   adicional queda en 0 %. Un cambio «neto» se mide por lo que agrega, como propone ALTA. Lo que
   quita resta en su partida.
2. **Informe por tipo de obra.** Dos informes con el mismo nombre; cada valorización ofrece solo el
   suyo.
3. **Reparto de ingresos por especialidad.** `_construction_revenue_shares` excluye los cambios al
   repartir el pie. Los cierres contabilizados no cambian. En una obra con adicionales, el siguiente
   cierre puede mover algo entre especialidades; el total es el mismo.
4. **Largo del concepto.** La localización envía la descripción completa y cambia cada salto de línea
   por un espacio. No la corta. SUNAT admite 500 caracteres y ese es el límite de la ventana.

## Diferencias frente al requerimiento

- **CR-205.** En la ficha, «IGV» pasa a ser el del comprobante y la amortización va antes, para que
  la resta se pueda seguir: confirmado, menos amortización, más IGV, igual a total.
- **CR-205.** Con cuatro columnas, el detalle abrevia «Ant.» en el porcentaje.
- **CR-206.** El número corto del cambio empieza en «CAM»; con otra numeración sale completo.
- **CR-207.** El rótulo del avance dice «Adicional», «Deductivo» o, en los demás cambios,
  «Cambio», con su número. Sale de `_construction_executor_parts` (paquete 26).
- **CR-207.** El total negativo se detiene en la misma ventana «Crear factura» y al crearla.
- **CR-207.** La entrega semanal mide lo valorizado, no la cantidad: en ella el avance del adicional
  pesa también sus materiales. Con «Cantidad validada», la valorización y el avance físico dicen lo
  mismo.
- **CR-208.** Los contratos que ya existen reciben «Atención» si su venta se hizo a una persona.
- **CR-209.** «La del contrato» va como nota bajo las opciones y no al lado de una de ellas.

## Tiempos

El PDF de 400 partidas con cinco valorizaciones demora unos 4 segundos en el equipo de desarrollo
y sale en 12 hojas, con el encabezado repetido.

## Pruebas

| CR | Archivo (`al_construction_planner_suite/tests`) |
|---|---|
| CR-204 | `test_creval_package_27_print.py` |
| CR-205, CR-206 | `test_creval_package_27_report.py` |
| CR-207, CR-208 | `test_creval_package_27_changes.py` |
| CR-209 | `test_creval_package_27_invoice.py` |

La obra ZZ-FMC del documento está en `fmc_common.py`.

## Comprobado en la base de desarrollo

En `creval_dev_1`: el PDF de la valorización 1 de ZZ-FMC, sus avisos y el botón «Imprimir»; «Atención»
en el contrato; el rótulo del adicional en el portal; y la ventana «Crear factura» con concepto a mano.
Las valorizaciones que ya existían conservaron sus importes al actualizar.

La valorización 2 de ZZ-FMC no está en esa base: la 1 espera la aprobación de un administrador real.
Sus cifras se comprueban en las pruebas del servidor.

Sin comprobar: envío de la factura al entorno de prueba del OSE y mobiliario en `newallcenter-dev1`,
que corre con la rama `19.0`.
