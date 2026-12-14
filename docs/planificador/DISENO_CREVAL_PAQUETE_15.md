# Diseño · paquete 15 de CREVAL: requerimiento de obra, compras y jefe de proyecto

Requerimiento: paquete 15 (14-dic-2026), CR-126 a CR-129, con las propuestas [P]
tal como están. Reglas de entrega: `REGLAS_DE_ENTREGA.md`.

## 1. Dónde va

| Código | Módulo | Archivos |
|---|---|---|
| CR-126 | núcleo | `models/project_project.py`, `res_company.py`, `res_config_settings.py`, `tier_document_mixin.py`, `construction_resource_plan.py`, `construction_operation_request.py`; `security/planner_groups.xml`; `views/project_views.xml` |
| CR-126 | `_sale`, `_purchase`, `_approvals_mrp` | `models/sale_order.py`, `sale_order_line.py`; `models/construction_material_request.py`; `models/mrp_production.py` |
| CR-127 | `_purchase` | `models/project_project.py`, `construction_resource_plan.py`, `construction_material_request.py`, `migrations/20261214.4/` |
| CR-128 | `al_construction_material_request` | `models/purchase_request_line_make_purchase_order.py`, `purchase_request.py`, `views/purchase_request_views.xml`, `static/src/order_links/` |
| CR-129 | núcleo, `_purchase`, `_budget`, `_mrp` | `plan_exceed_wizard.py` de cada uno |

## 2. CR-126 · Gerente de proyecto en toda obra

- El parámetro es de la compañía. Lo toma `create` cuando la obra llega sin
  gerente y `write` cuando un proyecto pasa a ser obra. Con el parámetro vacío y
  el dato vacío, el alta lo pide. Las plantillas de proyecto quedan fuera.
- El servidor exige el grupo para reasignar y no deja la obra sin gerente; la
  vista solo lo refleja.
- `_construction_check_manager()` se llama antes de elegir el motor de
  aprobación, por eso vale para los dos.

## 3. CR-127 · El borrador sigue al plan vigente

El plan avisa al cambiar de estado; no se agregó una dependencia al campo
calculado porque el requerimiento en aprobación debe conservar el suyo. Al
actualizar, los borradores existentes toman su plan sin nota.

## 4. CR-128 · Proveedor por línea

El asistente de OCA crea una orden con un proveedor. Se conserva: las líneas de
cada proveedor pasan a un asistente propio que corre el proceso completo, con la
moneda, el origen y la analítica de las herencias de los puentes.

## 5. CR-129 · Texto del exceso

`_approval_text()` en el núcleo; cada puente devuelve el de su documento.

## 6. Diferencias frente al requerimiento

| Código | Pide | Queda | Por qué |
|---|---|---|---|
| CR-126 | Obra creada sin gerente toma el del parámetro | Con el parámetro vacío y sin escribir el campo (una carga sin esa columna), queda quien la crea | Es el valor por defecto de Odoo en todo proyecto; escrito vacío, sí se pide |
| CR-126 | «Solicitar aprobación» en los documentos de la obra | El requerimiento interno no se detiene, aunque lleve obra | Lo aprueba la jefatura del área, no la obra |
| CR-126 | Grupo con la jefatura de proyectos y la gerencia | Lo trae el eje «Ejecución: Aprueba», que heredan los dos | Se puede dar también por persona |
| CR-128 | Los requerimientos de fuera de una obra no cambian | Usan el mismo asistente, con proveedor por línea | Es una sola pantalla de OCA; con un solo proveedor el resultado es el de siempre |
| CR-128 | Columna «Proveedor» en la lista | Muestra el de sus órdenes; sin órdenes, el preferido | Es lo que enseña la maqueta después de ordenar |
| CR-129 | El texto de la orden de compra va en el puente de Compras | Va en el de presupuesto analítico | Ese puente es el que controla la orden y abre el aviso |
- CR-129, orden de fabricación: con el motor «Aplicación Aprobaciones» la orden se confirma sin
  el aviso (M19-04) y queda «no empieza hasta que se apruebe el exceso». El texto nuevo se ve con
  el motor por niveles.
