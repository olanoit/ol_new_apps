# Diseño del paquete 1.32 · Aprobaciones centralizadas

Requerimiento: paquete 1.32, versión 4 (12-dic-2026). El PDF no se sube al
repositorio porque trae datos del cliente.

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M132-01 y M132-02 | Programada |
| 2 | M132-03 | Programada |
| 3 | M132-05 y M132-06 | Pendiente |
| 4 | M132-04 | Pendiente |
| 5 | M132-07 | Pendiente |

## 1. Módulo genérico (M132-01)

`OL-TOOLS/al_approval_route`, depende de `approvals` y `mail`.

- **Nombres técnicos**: se conservan los del planificador
  (`construction.approval.route`, `construction_res_model`,
  `construction_approval_engine`…). El módulo genérico pasa a ser el dueño de
  las mismas tablas y columnas.
- **Documentos**: cada puente agrega el suyo con `selection_add` en
  `document_type`. `_approval_change_types()` dice qué tipos de cambio admite;
  lo que no está ahí admite solo «Todo el documento».
- **Escalera**: «Reemplaza los tramos anteriores» manda dentro de su tipo de
  cambio. Si un envío trae dos cambios distintos, el tramo de uno no quita la
  aprobación del otro.
- **Tipo de aprobación**: la ruta toma el de su documento
  (`approval.category._approval_route_category`), que se crea la primera vez.
  Se puede cambiar por cualquier categoría que use rutas (`route_managed`).
- **Mixin `approval.route.mixin`**: cada documento implementa
  `_construction_approval_info` (valores, líneas y monto),
  `_construction_approval_pending_state`, `_construction_approval_release` y
  `_construction_approval_back`. La marca `APPROVAL_GRANTED` es un objeto del
  servidor: el cliente no puede reproducirla.

## 2. El planificador sobre el módulo genérico (M132-02)

- `al_construction_planner_approvals` conserva sus documentos, los cambios de
  material y de cantidad, la obra, el jefe de proyectos como seguidor y la
  categoría del requerimiento interno.
- **Migración**: ninguna fila se mueve ni se copia. Odoo reconoce los modelos
  por su nombre y reutiliza las tablas; solo cambia el módulo dueño. Los ids,
  los tramos, el historial y las solicitudes abiertas quedan igual.
- Los permisos sobre la tabla: la jefatura del planificador y los
  administradores de Aprobaciones. Los demás solo leen.
- La receta real pierde «Autorizar (jefatura)», su umbral en Ajustes y la espera
  de la orden. Una premigración quita la vista de Ajustes antes de validar las
  demás.

## 3. Orden de compra (M132-03)

`OL-TOOLS/al_approval_route_purchase`, sin instalación automática.

- `_approval_allowed` decide: con el motor «Aprobaciones», la orden se confirma
  si ningún tramo aplica y queda «Por aprobar» si aplica alguno. La doble
  validación nativa no interviene. Con el otro motor, `super()`.
- La solicitud aprobada llama a `button_approve` con la marca del servidor. El
  administrador de Compras no puede aprobar por fuera, tampoco escribiendo el
  estado.
- La orden que ya esperaba con la doble validación termina con ella.
- El control de presupuesto corre antes: si abre su asistente, la orden sigue en
  borrador y no hay solicitud.
- El monto es el total en la moneda de la compañía. Si sube después de enviarse,
  aprobar da un error: se aprobó otro monto.

## Alternativas descartadas

| Alternativa | Por qué no |
|---|---|
| Modelo nuevo `approval.route` con copia de datos | Obliga a mover rutas, aprobadores y solicitudes abiertas, y a cambiar el portal y cuatro puentes, sin nada que ver para el usuario |
| Campo relacionado para el motor | Dos campos para un mismo dato; el nombre actual ya lo lee el portal |
| Categorías nativas con mínimo de aprobadores | No tienen tramos ni enlace al documento |
| Dejar la tabla en el planificador | Obligaría a instalarlo para aprobar compras |

## Diferencias frente al requerimiento

| Punto | Qué se hizo | Por qué |
|---|---|---|
| M132-01, nombres | El módulo genérico usa nombres técnicos con `construction_` | Ver «Alternativas descartadas» |
| M132-01, «Reemplaza» | Manda dentro de cada tipo de cambio, no sobre toda la escalera | Con dos cambios en un envío, quitaría la aprobación de uno de ellos |
| M132-01, Ajustes | El motor también está en Ajustes › Aprobaciones | Sin el planificador no habría dónde elegirlo |
| M132-03, orden editada | Si el monto sube mientras espera, no se puede aprobar | El pedido no lo menciona; sin esto se aprobaría un monto y se compraría otro |
| M132-02, prueba de migración | Se compararon rutas, aprobadores y solicitudes antes y después de actualizar las dos bases de prueba | La migración no mueve filas |

## Pruebas y despliegue

Solo las pruebas del cambio, sin la regresión de los paquetes anteriores (pedido
del 12-dic-2026).
