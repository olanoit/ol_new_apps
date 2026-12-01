# Diseño · paquete 11 de CREVAL: la venta crea la obra

Requerimiento: `docs/md/CREVAL_Planificacion_Paquete_11_Venta_Crea_Obra.pdf`
(01-dic-2026). Estado: entregado en `creval_dev_1` el 01-dic-2026, una sola
entrega (CR-99 y CR-100).

## 1. Dónde va

Todo en el puente de ventas (`al_construction_planner_sale`), sin condiciones
por vertical: la regla depende del producto («Crea una obra») y del enlace de
la venta con una obra. En `al_sale_approval` se agrega un gancho neutro.

## 2. CR-99 · Una venta enlazada a una obra no crea otra obra

Punto elegido: `sale.order.line._timesheet_service_generation` (sale_project),
antes de `super()`. Odoo crea un proyecto para la línea de seguimiento
«Proyecto» que no tiene `project_id`; si la línea ya lo tiene, lo usa. Por eso,
antes de llamar a `super()`, las líneas de un servicio «Crea una obra» de una
venta enlazada a una obra reciben esa obra como «Proyecto» (con `sudo()`:
quien confirma es de Ventas).

- Venta enlazada (`sale.order._construction_linked_site`): su «Proyecto» es
  una obra, o la venta es la «Orden de venta del contrato» de una obra
  (`construction_sale_order_id`), por ejemplo al volver a confirmarla.
- Sin enlace, Odoo sigue creando una sola obra para todas las líneas «Crea una
  obra» de la venta (caso 3), con el nombre, el código, la cuenta, la
  ubicación y el contrato en borrador de siempre.
- El enlace y el aviso del CR-66 no cambian (corren después, en
  `action_confirm`).

Seguimiento «Proyecto» del producto de partida: con `project_only` la línea
solo guarda la obra en «Proyecto» y no crea tareas. El contrato desde la venta
(CR-79) lee las líneas de la orden y los campos del catálogo (CR-84) son
campos propios de la línea: ninguno depende del seguimiento.

## 3. CR-100 · Código y nombre obligatorios y únicos

`sale.order._construction_check_site_code` corre:

- en `action_confirm`, antes de `super()`;
- en «Solicitar aprobación»: `al_sale_approval` llama al gancho
  `_sale_approval_check_request` antes de crear la solicitud; el puente lo
  sobrescribe y llama a `super()` si existe (el puente no depende de
  `al_sale_approval`).

Solo valida la venta que crea obra (`_construction_creates_site`: una línea
«Crea una obra» y sin enlace a una obra). Un solo aviso con todo lo que
falta, con los textos del requerimiento. El código se compara sin mayúsculas
ni espacios al inicio y al final, contra las obras activas de la compañía (las
archivadas no cuentan, como propone el requerimiento).

## 3 bis. Hallazgo al capturar: aviso nativo de órdenes duplicadas

Odoo avisa en la cotización las órdenes del mismo cliente con la misma
«Referencia del cliente» (`_fetch_duplicate_orders`, con SQL y sin reglas de
acceso). Con el código de obra en esa referencia, un vendedor que solo ve sus
documentos no podía abrir su cotización si el código ya estaba en la venta de
otro vendedor: error de acceso al leer el aviso. El puente filtra el aviso a
las órdenes que el usuario puede leer; el código repetido lo sigue avisando
la validación del CR-100. Prueba en la suite.

## 4. Pruebas

`al_construction_planner_suite/tests/test_package11_sale_creates_site.py`, con
un vendedor (`sales_team.group_sale_salesman`) sin derechos de administrador ni
permisos de Proyecto o Inventario: criterios 1 a 4 del CR-99 y 1 a 5 del
CR-100 (el 5 del CR-100 es el 4 del CR-99). Se ajustaron dos pruebas
anteriores que confirmaban una venta que crea obra sin código o sin nombre.

Corridas el 01-dic: 12 pruebas en verde (las del paquete y las dos
ajustadas). Por pedido del usuario no se corrió la regresión completa.

## 5. Diferencias frente al requerimiento

| Punto | Diferencia | Motivo |
|---|---|---|
| Pruebas | No se comprobó que el criterio 2 falle con el commit `6c7c64a` | Pedido del usuario: sin regresión; la prueba nueva cubre el caso 4 |
| Capturas | Tomadas el 01-dic en `creval_dev_1` (201 a 216, en `~/capturas_paquete_11`), con el vendedor «Vendedor P11 (PRUEBA ALTA)» (solo Ventas) y un usuario de revisión. Ventas de prueba S00042 a S00050 | — |
| Registro de la suite | Solo de las 12 pruebas del paquete | Sin regresión completa |
| CR-100, decisión | Las obras archivadas no cuentan para la unicidad | Propuesta [P] del requerimiento, aceptada el 01-dic |

## 6. Configuración después de instalar

- «Partida de presupuesto» (PARTIDA-PPTO): seguimiento «Proyecto», «Crea una
  obra» y política «según lo entregado» (manual).
- El servicio «Obra» deja de hacer falta y se archiva.

Hecho en `creval_dev_1` el 01-dic-2026 (aceptado por el usuario): «Partida de
presupuesto» con seguimiento «Proyecto», «Crea una obra» y «según lo
entregado» (manual); archivados los servicios de prueba «Obra (PRUEBA ALTA)» y
«Partida (PRUEBA ALTA)». Decisión aceptada: las obras archivadas no cuentan
para la unicidad del código.

Producción (`creval_main_1`), 01-dic-2026: módulos actualizados (núcleo
20261201.3, venta 20261201.10, hoja 20261201.4) y «Partida de presupuesto»
configurada igual (antes facturaba «según lo pedido»). `al_sale_approval` no
está instalado allí: el aviso del código sale al confirmar.

## 7. Tabla final por código

| Código | Commit | Versión | Pruebas | Diferencias |
|---|---|---|---|---|
| CR-99 | ver `git log` (paquete 11) | `al_construction_planner_sale` 20261201.9 | 4 | Sección 5 |
| CR-100 | ídem; gancho en `al_sale_approval` 20261201.1 | ídem | 4 + 2 ajustadas | Sección 5 |
