# Diseño · paquete 12 de CREVAL: correcciones para la carga de obras

Requerimiento: `docs/md/CREVAL_Planificacion_Paquete_12_Correcciones_Carga_Obras.pdf`
(01-dic-2026). Estado: una sola entrega (CR-101 y CR-102), 02-dic-2026.

## 1. Dónde va

Todo en el puente de ventas (`al_construction_planner_sale`), sin condiciones
por vertical: la regla depende de la plantilla de niveles (nodo con APU o no)
y de la precisión decimal «Product Price».

## 2. CR-101 · Los nodos de nivel no heredan la línea de venta de la obra

Causa: `project.task._compute_sale_line` (sale_project) da a una tarea sin
línea de venta la de su padre o la del proyecto. La obra que nace de sus
partidas (paquete 11) lleva como «Línea de venta» la primera partida; los
nodos de nivel la heredaban y `_apply_plan` tomaba el nodo más alto con esa
línea por la partida.

Cambios (`models/project_task.py`):

1. **Puntos 1 y 2.** `_compute_sale_line` deja sin línea a los **nodos de
   nivel**: tarea con nivel de plantilla, sin APU y sin ningún padre con APU
   (`_construction_is_level_node`). Al resto le aplica el cálculo de Odoo
   (`super()`), así que la partida, que recibe su línea al enviar
   (`_construction_partida_values`, sin cambios), la pasa a sus subpartidas
   como siempre. Vale para el envío y para un nodo de nivel creado a mano.
2. **Obras ya cargadas.** Los dos ayudantes `node()` del envío (con «APU en
   cualquier nivel» y con niveles fijos) llaman a
   `_construction_clear_level_sale_line`: el nodo de nivel que encuentran con
   línea heredada la suelta. Volver a importar el libro deja la obra como si
   hubiera nacido con el paquete 12, sin duplicar nodos.
3. **Punto 3.** El mapa de partidas por línea de venta de `_apply_plan` pasa a
   `project.task._construction_partida_by_line`: entre las tareas con la
   línea, si alguna lleva APU solo cuentan esas, y se elige la más alta (la
   partida, no sus subpartidas). Sin nodos con APU se mantiene la regla
   anterior (la tarea cuyo padre no tiene esa línea).
4. **Punto 4, evaluado y no cambiado.** La obra que nace de un servicio «Crea
   una obra» conserva su «Línea de venta» nativa. Vaciarla quitaría a la obra
   su «Orden de venta» nativa (botón «Orden de venta» del proyecto, cálculo de
   `sale_order_id` y del cliente facturable, y el filtro de horas facturables)
   y obligaría a tocar el alta del paquete 11, que el requerimiento deja
   fuera. Con los cambios 1 a 3 ya no influye en los niveles; la facturación
   sigue saliendo de las líneas de partida.

`ARQUITECTURA_COMUN.md`: sección 7 (el cálculo nativo se salta para los nodos
de nivel) y sección 8.

## 3. CR-102 · Precio de las capas con los decimales de «Product Price»

`sale.order.line._construction_layer_values` redondea con `float_round` a la
precisión «Product Price» el precio unitario (costo ofertado × (1 + margen %)
+ margen) y el costo de ventas (`purchase_price`). Es el único cálculo de las
capas que escribe `price_unit`: lo usan la creación de la línea, la edición de
las capas (`write`) y su `onchange`, así que al volver a importar o editar las
capas la línea se recalcula; sin migración de datos (punto 3). La fórmula y
los campos de las capas no cambian.

### Hallazgo: el total con «Redondear globalmente»

Odoo 19 (`sale.order._compute_amounts` → `account.tax._round_base_lines_tax_details`)
calcula el total sin impuestos con la suma **sin redondear** de cantidad ×
precio, redondeada una vez, y reparte la diferencia de céntimos en la factura;
el subtotal que se ve en cada línea, en cambio, se redondea línea a línea.
Redondear el precio a 4 decimales no basta para que coincidan cuando las
cantidades tienen decimales. Medido en una venta real de 80 partidas en
dólares de `creval_sta_1` (los importes no se guardan aquí):

| Cálculo | Diferencia con la suma de subtotales por línea (= hoja PRESUPUESTO) |
|---|---|
| Hoy: Σ cantidad × precio sin redondear | −0.02 |
| Con CR-102 (precio a 4 decimales) | **−0.01** |
| Con el precio a 2 decimales | −0.07 |

El criterio 1 (total = suma de las líneas) solo se cumple con «Redondeo de impuestos» = «Por
línea», que el requerimiento deja fuera como decisión contable. Se entrega
CR-102 tal como se pide (puntos 1 a 3 y criterio 3) y la diferencia queda en
la sección 5 para decisión de CREVAL.

## 4. Pruebas

`al_construction_planner_suite/tests/test_package12_level_sale_line.py`, con un
usuario de Ventas y Planificación (`sales_team.group_sale_salesman`,
planificador e importes) sin derechos de administrador:

- CR-101: venta nueva con «Crea una obra», plantilla con «APU en cualquier
  nivel» y tres niveles (y un segundo envío sin duplicar); plantilla de tres
  niveles fijos; venta adicional enlazada a la obra (CR-99); obra cargada antes
  del paquete (niveles con la línea de la obra) que vuelve a importar sin
  duplicar; nodo de nivel creado a mano; la subpartida sigue heredando la
  línea de su partida.
- CR-102: «Product Price» en 4 y en 2 decimales, venta en soles y en dólares,
  «Redondear globalmente» y «Redondear por línea»; editar una capa recalcula
  con el redondeo.
- Se ajustó `test_quotation_layers_creval.py`: el precio 69.344 se compara con
  la precisión configurada.
- Comprobado que las pruebas de CR-101 fallan sin el cambio (4 de 8).

Registros completos en `docs/planificador/pruebas_paquete12/`:
`suite_paquete12.log` (puente de ventas, paquetes 4, 8, 10, 11, 12, libro,
capas y analítica 1.16: 74 pruebas, 0 fallos) y `suite_hoja_paquete5.log`
(hoja: 24 pruebas, 0 fallos). Sin regresión completa.

## 5. Diferencias frente al requerimiento

| Punto | Diferencia | Motivo |
|---|---|---|
| CR-102, criterio 1 | Con «Redondear globalmente», la venta de 80 partidas queda a 0.01 de la suma de sus líneas (antes 0.02) | Regla de Odoo 19 (sección 3): el total usa Σ cantidad × precio. Para igualarla hace falta «Redondeo de impuestos» = «Por línea» (decisión contable de CREVAL) |
| CR-101, punto 4 | La obra conserva su «Línea de venta» | Sección 2, punto 4 |
| CR-101, criterio 3 | Sin el libro de la obra en dólares en la base: verificado con su venta | El libro no estaba adjunto en `creval_sta_1` |

## 6. Verificación en `creval_sta_1` y despliegue

02-dic-2026, con `odoo shell` en una transacción que se deshizo al final (la
base no cambió). Con el libro de la obra en soles adjunto en su venta:

| Criterio | Resultado |
|---|---|
| CR-101, 1 | Venta nueva desde el libro, confirmada (la obra nace con «Línea de venta»): «Presupuesto y plan» crea 28 nodos y el plan en borrador con 15 líneas y el costo del libro, sin tocar la obra; mensaje «Plan … · v1 · …: 15 partidas con su receta.» |
| CR-101, 2 | 0 de 13 nodos de nivel con línea de venta; las 15 partidas con la suya |
| CR-101, 3 | Obra en dólares: 80 partidas, una por línea de venta, y su plan con 80 líneas |
| CR-101, 4 | La obra ya cargada con el arreglo manual vuelve a importar: mismos nodos (28) y mismo plan en borrador con 15 líneas |
| CR-102, 1 | Venta en dólares recalculada: total a 0.01 de la suma de sus líneas (antes 0.02); ver sección 5 |
| CR-102, 2 | Venta en soles: total igual al de antes y a la suma de sus líneas |
| CR-102, 3 | Precios con 4 decimales como máximo (antes hasta 6) |

Capturas: no se tomaron (pendientes de la validación del usuario).

Desplegado el 02-dic-2026 (`al_construction_planner_sale` 20261202.11) en
`creval_dev_1`, `creval_sta_1` y producción (`creval_main_1`, respaldo previo
completo), sin errores.

## 7. Tabla final por código

| Código | Commit | Versión | Pruebas | Diferencias |
|---|---|---|---|---|
| CR-101 | 2ac8fe54 | `al_construction_planner_sale` 20261202.11 | 7 | Sección 5 |
| CR-102 | 2ac8fe54 | ídem | 3 + 1 ajustada | Sección 5 |
