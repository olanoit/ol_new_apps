# Diseño · paquete 14 de CREVAL: hojas, compras, etapas y aprobaciones

Requerimiento: paquete 14 (14-dic-2026), CR-110 a CR-125. Se entrega en cinco
partes, en el orden del requerimiento.

| Entrega | Códigos | Estado |
|---|---|---|
| 1 | CR-114, CR-115, CR-116, CR-117, CR-118, CR-123 | Programada |
| 2 | CR-110, CR-111 | Programada |
| 3 | CR-119, CR-120, CR-121, CR-124, CR-125 | Programada |
| 4 | CR-112, CR-113 | Programada |
| 5 | CR-122 | Programada |

CR-116 se adelantó a la entrega 1 porque comparte archivos con CR-123.

## 1. Dónde va

| Código | Módulo | Archivos |
|---|---|---|
| CR-110 | `al_construction_planner_spreadsheet`, `_sale`, núcleo | `models/plan_sheet.py`, `models/documents_document.py`, `static/src/plan_setup.js`, `plan_bring.js`, `bring_preview.js`; `wizards/budget_book_wizard.py`; `wizards/plan_recipe_wizard.py` |
| CR-111 | `al_construction_planner_sale`, núcleo | `models/sale_order.py`, `wizards/budget_book_wizard.py`; `models/construction_space_stage.py` |
| CR-112, CR-113 | `al_construction_planner_spreadsheet`, `_sale` | `models/budget_sheet.py` (generador), `sheet_tab.py`, `sheet_work.py` (lectura, comparación y actualización), `sheet_keys.py`; `static/src/sheet_rows.js`, `sheet_bring.js`; `wizards/budget_book_wizard.py` |
| CR-114 | `al_construction_material_request`, `al_construction_planner_purchase` | `models/purchase_request.py`, `models/purchase_request_line_make_purchase_order.py`; `models/construction_supply_board.py`, `static/src/supply_board/`, `wizards/plan_purchase_wizard.py` |
| CR-115 | `al_construction_planner_purchase` | `models/stock_move.py` |
| CR-116 | `al_construction_planner_purchase` | `models/res_company.py`, `models/purchase_request.py` |
| CR-117, CR-123 | `al_construction_material_request` | `models/purchase_request.py`, `models/purchase_request_close_wizard.py`, `views/purchase_request_views.xml`, `security/`, `translations/` |
| CR-118 | núcleo y puentes | `models/construction_stage.py` y los asistentes |
| CR-119 | núcleo, `_subcontract`, `_sale` | `project_manager_id` en cada documento; `models/construction_contract_settlement.py` |
| CR-120, CR-124 | núcleo | `models/tier_definition.py`, `views/tier_review_views.xml`, `migrations/20261214.2/` |
| CR-121 | núcleo, `_subcontract`, `_sale` | `models/tier_document_mixin.py`; `construction_contract_deduction.py`, `construction_contract_intervention.py`, `construction_guarantee_fund.py`, `wizards/account_payment_register.py`; `construction_change.py` |
| CR-125 | todos | `models/res_users.py`, `security/own_sites_rules.xml` |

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

## 5. CR-119, CR-120, CR-121, CR-124 y CR-125 · Aprobaciones

1. Cada vez que cambia el estado de una revisión, el sistema marca el nivel que
   toca (`construction_todo`) y crea o cierra las actividades de sus revisores.
   De esa marca salen la bandeja, el permiso para ver el documento y la
   actividad.
2. El cambio, el deductivo, la intervención y el fondo surten efecto con el
   último nivel. Mientras esperan:
   - el deductivo no entra a la valorización, que lo avisa; la liquidación
     final no se presenta con deductivos por aprobar;
   - la intervención no toca la orden, y al aprobarse se recalcula con el
     avance validado de ese día;
   - el pago de una factura no puede incluir la cuota del fondo.
3. «Gerencia aprueba sola» (CR-121, punto 3) se configura: la gerencia es el
   respaldo del primer nivel y el segundo lleva la opción «Approve Sequence
   Bypass» de OCA.
4. La actualización activa los avisos en las reglas existentes del planificador
   y crea las actividades de lo que ya esperaba a un revisor.

Reglas provisionales de staging: con el grupo nuevo asignado a las mismas
personas, el grupo provisional y sus reglas se archivan. El asistente «Precios
de compra del producto» no lleva regla propia: solo lo ve quien lo abre y lee el
plan, que sí la tiene.

## 6. CR-112 y CR-113 · Plantilla 6 de las hojas

1. El envío no cambia: APU, APU_DETALLE e INSUMOS siguen siendo lo que lee el
   asistente. Quedan ocultas y las calcula ARMAR APU. CRONOGRAMA se lee como PLAN.
2. APU y APU_DETALLE tienen primero la biblioteca de la compañía y luego una fila
   por cada fila de ARMAR APU. Por eso un error del asistente se lleva a la fila
   de ARMAR APU que lo causó. Solo se envían los APU que usa alguna partida.
3. Cada pestaña guarda una fila plantilla oculta con sus fórmulas, y `_CLAVES`
   dice dónde está (`template:row`, `template:blue`). `sheet_rows.js` la copia en
   las filas insertadas y en las celdas calculadas que se vacían. Una hoja sin esa
   marca (mobiliario, plantillas anteriores) no se toca.
4. Los días se calculan con `WORKDAY.INTL`, la semana de la obra y sus feriados,
   que van en LISTAS.
5. La predecesora es una dependencia nativa de la tarea. El envío reemplaza solo
   las dependencias entre tareas de la hoja; las demás se conservan.
6. Las hojas anteriores siguen con su plantilla hasta «Actualizar a la plantilla
   vigente».

Tiempo de apertura, medido en el motor de la hoja (sin el navegador), en el equipo
de desarrollo:

| Hoja | Antes | Plantilla 6 |
|---|---|---|
| Presupuesto, 400 partidas | 34 s | 11.5 s |
| Planificación, 400 partidas | 22 s | 14.6 s |
| Planificación, 4 partidas | 21 s | 5.2 s |

## 7. CR-122 · Comprobante con el diseño de la compañía

`OL-INVOICING/al_l10n_pe_invoice`, `reports/cpe_company_style.xml`: reglas propias
en la hoja de estilos por compañía de Odoo (`web.styles_company_report`), que se
rehace sola al cambiar el diseño. Solo existen si la compañía tiene color
principal, y solo alcanzan al A4 (`cpe-a4`). Los demás documentos que usan el
formato común (guía, boleta de pago) no cambian: el requerimiento pide el
comprobante.

## 8. Diferencias frente al requerimiento

| Código | Pide | Queda | Por qué |
|---|---|---|---|
| CR-114 | El asistente no muestra líneas en 0 | Con todo en solicitudes de presupuesto sin confirmar, las muestra en 0 y la cantidad se escribe | Sin esto, Compras no podía cotizar lo mismo a varios proveedores, que ya funcionaba |
| CR-110 | La hoja nace al abrirla por primera vez | Con cambios recientes en la hoja de presupuesto, se arma en el navegador en esa misma apertura | Odoo solo aplica las revisiones de una hoja en el navegador |
| CR-110 | «Traer la venta» muestra lo que cambia | Una partida nueva entra al final de PRESUPUESTO, no en su lugar | Insertar filas movería las fórmulas del usuario; el orden sale del ítem |
| CR-120, CR-124 | Van en el puente de Aprobaciones | Van en el núcleo | El puente exige la app Aprobaciones; la validación por niveles ya es del núcleo y debe funcionar sin esa app |
| CR-121 | Reglas por niveles con los dos motores | Con el motor «Aprobaciones» estos cuatro documentos siguen las reglas por niveles | No tienen ruta en la app Aprobaciones; el requerimiento solo pide niveles |
| CR-121 | Intervención con reglas | La registra también quien ejecuta la obra; sin reglas, solo quien aprueba la ejecución | Con reglas, la decisión la toman los revisores |
| CR-125 | El administrador y la gerencia no llevan el grupo | El grupo se asigna por persona; ningún rol lo trae | Evita quitar acceso al actualizar |
| CR-112 | INSUMOS e INICIO marcan «Falta» mientras un insumo no tiene precio | Cuentan solo los insumos que usa la obra | La biblioteca trae insumos sin precio que nadie usa |
| CR-112 | Pestañas ocultas: APU, APU_DETALLE, LISTAS, REFERENCIAS, `_CLAVES` | También INSUMOS | INSUMOS DEL PROYECTO la reemplaza; el precio cotizado se guarda allí |
| CR-113 | Subpartidas con clic derecho | Clic derecho o «Insertar subpartida», que además propone el ítem y la modalidad | El clic derecho de la hoja no sabe de ítems |
| CR-113 | Cabecera con la obra y el plazo, fija sobre la tabla | El plazo, con sus días hábiles, va en INICIO | El encabezado de la tabla queda en la fila 1, como en las demás pestañas de datos |
