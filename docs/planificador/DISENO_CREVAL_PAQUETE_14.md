# Diseño · paquete 14 de CREVAL: hojas, compras, etapas y aprobaciones

Requerimiento: paquete 14 (14-dic-2026), CR-110 a CR-125. Se entrega en cinco
partes, en el orden del requerimiento.

| Entrega | Códigos | Estado |
|---|---|---|
| 1 | CR-114, CR-115, CR-116, CR-117, CR-118, CR-123 | Programada |
| 2 | CR-110, CR-111 | Programada |
| 3 | CR-119, CR-120, CR-121, CR-124, CR-125 | Pendiente |
| 4 | CR-112, CR-113 | Pendiente |
| 5 | CR-122 | Pendiente |

CR-116 se adelantó a la entrega 1 porque comparte archivos con CR-123.

## 1. Dónde va

| Código | Módulo | Archivos |
|---|---|---|
| CR-110 | `al_construction_planner_spreadsheet`, `_sale`, núcleo | `models/plan_sheet.py`, `models/documents_document.py`, `static/src/plan_setup.js`, `plan_bring.js`, `bring_preview.js`; `wizards/budget_book_wizard.py`; `wizards/plan_recipe_wizard.py` |
| CR-111 | `al_construction_planner_sale`, núcleo | `models/sale_order.py`, `wizards/budget_book_wizard.py`; `models/construction_space_stage.py` |
| CR-114 | `al_construction_material_request`, `al_construction_planner_purchase` | `models/purchase_request.py`, `models/purchase_request_line_make_purchase_order.py`; `models/construction_supply_board.py`, `static/src/supply_board/`, `wizards/plan_purchase_wizard.py` |
| CR-115 | `al_construction_planner_purchase` | `models/stock_move.py` |
| CR-116 | `al_construction_planner_purchase` | `models/res_company.py`, `models/purchase_request.py` |
| CR-117, CR-123 | `al_construction_material_request` | `models/purchase_request.py`, `models/purchase_request_close_wizard.py`, `views/purchase_request_views.xml`, `security/`, `translations/` |
| CR-118 | núcleo y puentes | `models/construction_stage.py` y los asistentes |

## 2. CR-110 · La hoja de planificación nace de la de presupuesto

1. `action_construction_open_plan_sheet` busca la hoja de presupuesto vigente
   de la venta. Si existe, la hoja de planificación nace con sus datos: todas
   las pestañas, fórmulas, valores y formatos, también las del usuario.
2. `_construction_plan_sheet_data` pone INICIO del planificador, PLAN (títulos
   y partidas, con modalidad, contratista y fechas) y CONTROL. Las columnas de
   PRESUPUESTO se ubican por `_CLAVES`, no por su letra.
3. Los cambios recientes de una hoja de Odoo viven en revisiones que solo el
   navegador aplica. En ese caso se copian también y la hoja se termina de
   armar sola la primera vez que se abre.
4. «Traer la venta» compara OBRA por dato y PRESUPUESTO por ítem, en la vista
   previa. Un vacío de la venta no borra lo escrito en la hoja.
5. El envío lee CONTRATAS: la contrata de la partida reemplaza a la de su
   receta. Sin la pestaña, se lee INSUMOS, como antes.

## 3. CR-111 · Fechas de la obra y del plan

- OBRA → cotización («Plazo de la obra») → obra al confirmar la venta → plan.
- Una obra que ya tiene un plazo distinto no se pisa: queda una nota en la
  venta.
- Las fechas de un título se guardan como su marco.

## 4. CR-114 a CR-118 y CR-123 · Compras y etapas

Ver las decisiones del 14-dic-2026 en `ARQUITECTURA_COMUN.md`, sección 8, y el
reemplazo de `_calc_new_qty` en la 7.

## 5. Diferencias frente al requerimiento

| Código | Pide | Queda | Por qué |
|---|---|---|---|
| CR-114 | El asistente no muestra líneas en 0 | Con todo en solicitudes de presupuesto sin confirmar, las muestra en 0 y la cantidad se escribe | Sin esto, Compras no podía cotizar lo mismo a varios proveedores, que ya funcionaba |
| CR-110 | La hoja nace al abrirla por primera vez | Con cambios recientes en la hoja de presupuesto, se arma en el navegador en esa misma apertura | Odoo solo aplica las revisiones de una hoja en el navegador |
| CR-110 | «Traer la venta» muestra lo que cambia | Una partida nueva entra al final de PRESUPUESTO, no en su lugar | Insertar filas movería las fórmulas del usuario; el orden sale del ítem |
