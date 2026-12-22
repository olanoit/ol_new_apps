# Paquete 21 de CREVAL: código de la obra y números de sus documentos

Requerimiento: «Planificación paquete 21» (22-dic-2026), CR-164 a CR-166. La rama
va encima del paquete 20.

## Entregas

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-164 | «Código de obra automático» y «Formato» por compañía (inicial `SO{venta}-{aa}-{cliente}`), con «Ejemplo» en vivo. «Abreviatura» en el contacto de empresa. La cotización muestra el código (lo que falta sale como «?») y pide la abreviatura si el cliente no la tiene. Al confirmar se fija con el año de ese día en la zona horaria de la compañía | `al_construction_planner_sale/models/site_code.py` |
| CR-165 | «Documentos con el código de la obra»: el plan nuevo es «‹código›-PL-v‹versión›»; sus versiones comparten el número. Un plan anterior conserva el suyo, también en su versión nueva | `construction.resource.plan`: `_construction_plan_number`, `_construction_has_version_number` |
| CR-166 | «‹código›-OC-01», «-RQO-0001», «-VAL-0001» y «-CAM-0001» con el método común del paquete 18, que admite cifras y campo de la obra. La orden de contrata se numera en `purchase.order.create`, sin gastar la secuencia de Compras | `project.project`: `_construction_number_vals`, `_construction_document_name`, `_construction_lock_numbers` |

## Decisiones de diseño

- El código fijado se guarda en la venta (`construction_site_code_fixed`). Lo leen
  la obra que nace y las hojas con un solo método, `_construction_code_for_site()`:
  con el interruptor apagado devuelve la «Referencia del cliente».
- La abreviatura se guarda en el contacto principal. Quien cotiza la llena con sudo,
  solo ese campo y solo si está vacío. Dos clientes pueden tener la misma.
- La versión del plan se lee del número (termina en «-PL-v‹versión›»), sin campo
  nuevo.
- Un número a la vez por obra: dar un número escribe un contador en la fila de la
  obra. Si dos personas coinciden, la segunda choca en esa escritura y Odoo repite
  su operación. Un bloqueo sin escritura no basta: la segunda leería los números
  con una foto anterior.

## Diferencias frente al requerimiento

- **Hoja de mobiliario (CR-164, punto 8), sin hacer.** El módulo
  `al_construction_planner_spreadsheet_furniture` quedó fuera de esta entrega, que
  no toca los módulos de mobiliario. Falta cambiar `client_order_ref` por
  `_construction_code_for_site()` en los dos lugares de `models/sale_order.py`.
  Con el interruptor apagado no cambia nada.
- CR-164: si el formato no usa `{cliente}`, no se pide la abreviatura.
- CR-164: una línea que crea obra, agregada a una venta ya confirmada, fija el
  código en ese momento.
- CR-165: un plan creado a mano en una obra con planes anteriores conserva el número
  de esos planes, igual que «Replanificar».
- CR-166: una obra sin código usa la secuencia de cada documento, igual que el plan.
  Los documentos del paquete 18 siguen con la primera palabra del nombre.

## Pruebas

- `al_construction_planner_suite/tests/test_creval_package_21.py` y
  `test_creval_package_21_documents.py`, con vendedor, jefatura de proyectos y
  residente sin derechos de administrador.
- Recorrido `al_planner_creval21_code`: escrito, **sin ejecutar en local** por el
  periodo vencido de Enterprise de la base de pruebas. Las pantallas se validan en
  la base de desarrollo.
