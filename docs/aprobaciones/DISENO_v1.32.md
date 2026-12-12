# Diseño del paquete 1.32 · Aprobaciones centralizadas

Requerimiento: paquete 1.32, versión 4 (12-dic-2026). El PDF no se sube al
repositorio porque trae datos del cliente.

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M132-01 y M132-02 | Desplegada en desarrollo (b6a652ef) |
| 2 | M132-03 | Desplegada en desarrollo (a18c1053) |
| 3 | M132-05 y M132-06 | Desplegada en desarrollo (2f2690dd) |
| 4 | M132-04 | Desplegada en desarrollo (fe48b3e3) |
| 5 | M132-07 | Desplegada en desarrollo (0099bc8b y 0968cdb9) |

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

## 4. Contratas, metas y metrado (M132-05 y M132-06)

- El metrado es del núcleo: su documento va en
  `al_construction_planner_approvals`. La valorización y la meta van en dos
  puentes de instalación automática, `_approvals_subcontract` y
  `_approvals_sale`.
- Los tres siguen el mismo patrón: al enviar se fija el motor, no se piden
  revisiones por niveles y el método que aprobaba crea la solicitud. La marca del
  servidor deja pasar la aprobación.
- **Valorización**: `needs_head_authorization` no se usa con Aprobaciones; su
  condición agrega el tipo de cambio «Pago repetido o % manual». Quien aprueba ese
  tramo queda en «Autorizada por».
- **Firmas**: cada aprobador guarda la fecha en que aprobó
  (`construction_date_approved`), y el impreso toma una casilla por tramo.
- **Seguridad**: con Aprobaciones, el estado aprobado del metrado y de la meta no se
  escribe a mano, y el motor del documento lo fija solo el sistema.

## 5. Orden de venta (M132-04)

- `al_sale_approval` depende de `al_approval_route` y hereda su mixin. Aprobar no
  confirma la orden: solo habilita «Confirmar».
- **Migración**: una ruta desde 0 por compañía con los aprobadores de su categoría.
  La categoría es la misma y pasa a usar rutas, así que conserva su tarjeta y sus
  solicitudes. Con aprobadores obligatorios, la regla es «Todos» sobre ellos.
- Las solicitudes anteriores se reconocen como antes: por la orden enlazada o por
  la referencia.
- El mínimo de aprobadores de la categoría no cuenta en una solicitud con ruta: lo
  reemplaza la regla del tramo.

## 6. Bandeja del aprobador (M132-07)

- Lista propia (`approval_request_view_list_review`) para «Por revisar» y para
  «Aprobaciones por revisar» de «Gerente». La lista nativa conserva sus columnas.
- `construction_my_turn` es buscable: la bandeja, los botones por fila y la tarjeta
  del tablero usan la misma condición. Las solicitudes sin ruta pendientes del
  usuario también entran, sin botones.
- El monto que muestran las vistas (`construction_amount_shown`) respeta el grupo de
  montos en las solicitudes de obra.
- El documento es un enlace propio (`approval_origin`), porque el origen es un modelo
  variable.
- Las tarjetas van juntas por la secuencia del tipo: compra, contrata, obra y venta.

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
| M132-05, pago repetido sin tramo | «Validar» da un error que pide agregar el tramo | Sin él, la valorización se aprobaría sin la autorización que hoy es obligatoria |
| M132-05, exceso sobre lo contratado | También pide el tramo de pago repetido | Hoy espera la misma autorización de la jefatura |
| M132-06, «llega a su Desde» | El tramo aplica cuando el valor supera «Desde»; con 10 %, un exceso de 10.0 % exacto no llega | Es la regla de la tabla para todos los documentos |
| M132-06, meta en aprobación | El monto propuesto no se cambia mientras espera | Se aprobaría un monto distinto del enviado |
| M132-04, motor | Las ventas usan las rutas con cualquier motor | Ya se aprobaban en Aprobaciones en las compañías con validación por niveles |
| M132-04, quien envía | No aprueba su propia orden, aunque esté en la ruta | Es la regla de la tabla para todos los documentos |
| M132-04, monto que sube | Si pide un tramo que no se aprobó, se vuelve a solicitar | Sin esto, los tramos por monto se evitan editando la orden |
| M132-07, solicitudes sin ruta | También salen en «Por revisar», sin botones | Sin ellas, la bandeja no sería única |
| M132-02, prueba de migración | Se compararon rutas, aprobadores y solicitudes antes y después de actualizar las dos bases de prueba | La migración no mueve filas |

## Pruebas y despliegue

Solo las pruebas del cambio, sin la regresión de los paquetes anteriores (pedido
del 12-dic-2026).

## Pruebas

| Entrega | Prueba | Dónde |
|---|---|---|
| 1 | Las solicitudes abiertas antes del cambio se aprueban y su documento continúa | Desarrollo, sin guardar |
| 2 a 5 | Pruebas automáticas de cada documento, con recorrido en pantalla | Base de pruebas |
| 2, 3 y 4 | Compra en uno y dos tramos, valorización con su factura en borrador, orden de venta con la ruta migrada | Desarrollo, sin guardar |
| 4 y 5 | Bandeja, tablero, tabla de rutas y cotización | Desarrollo, en el navegador |

Para que una compra, valorización, meta o metrado pida aprobación, su documento
necesita al menos un tramo en la tabla. Sin tramos se aprueba directamente.
