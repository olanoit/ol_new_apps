# Diseño del paquete 1.29 · Correcciones de la prueba integral

Requerimiento: paquete 1.29, «Correcciones de la prueba integral» (12-dic-2026).
El PDF no se sube al repositorio porque trae datos del cliente.

Vertical de mobiliario, salvo dos cambios comunes:

- la orden de compra sin permisos de contrata, en el puente de subcontratas
  `al_construction_planner_subcontract` (M129-05);
- el selector «Plan:» del Cronograma, en el núcleo (M129-06).

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M129-05 y M129-03 | Programada (ac6df0a7) |
| 2 | M129-01 y M129-02 | Programada (ac17402c, bcc917d6, e7a0d3dd) |
| 3 | M129-04 | Programada (beb94439) |
| 4 | M129-06 | Programada (efe491d3) |

## 1. Entrega 1 · permisos acotados

### M129-05 · La orden de compra abre sin permisos de contrata

La orden de compra muestra contadores («Deductivos», «Adelantos») y saldos de
contrata (valorizado, facturado, pagado, adelantos, fondo de garantía). Se
calculaban leyendo deductivos, valorizaciones, facturas y fondos con los
permisos del usuario: un usuario de Compras sin rol de Planificación recibía
«Failed to read field purchase.order.construction_deduction_ids» al abrir
cualquier orden, de material o de contrata.

- `_compute_construction_counts` y `_compute_construction_balances` devuelven
  cero sin leer nada cuando la orden no usa condiciones de contrata
  (`construction_uses_terms`). Con condiciones, leen con `sudo()`: son cifras
  para mostrar; abrir los deductivos, adelantos o pagos sigue con los permisos
  del usuario.
- Los botones «Deductivos» y «Adelantos» llevan los grupos que pueden abrir lo
  que cuentan: Planificación (Ejecuta, Reporta avance, Consulta) y Facturación.
  «Pagos de la orden» queda como estaba.
- No se crean permisos nuevos.

La aprobación de la orden de compra es la nativa de Compras (doble
validación); ninguno de los dos motores de aprobación de la suite interviene
en ella. Las pruebas corren con los dos motores: la clase del puente
(`TestPackage129PurchaseAccess`, motor por defecto) y su repetición en la
suite con el motor «Aprobaciones» (`TestPackage129PurchaseAccessApprovals`).

### M129-03 · Pantallas del requerimiento con almacén limitado

Un usuario limitado a un almacén por reglas de registro (grupos tipo
«Almacén – solo X» con reglas sobre almacén, tipos de operación,
transferencias, movimientos, cuantos y ubicaciones) recibía «Error de acceso»
en la vista de trabajo: el encabezado nombra el almacén del corte y el del
armado, y uno de los dos no es el suyo.

- `_warehouse_label` y `_warehouse_name` leen con `sudo()` el tipo de
  operación y el nombre del almacén. Es lo único que se muestra del otro
  almacén: nunca existencias ni importes.
- Igual en las lecturas del almacén de «Planta de corte», la búsqueda de
  material, la disponibilidad del corte, «Preparar material» (lista y
  cabecera) y el almacenero de la entrega (`_check_keeper`).
- Los métodos públicos comprueban el acceso al requerimiento o a la entrega
  antes; las acciones siguen limitadas (`_check_warehouse_role`,
  `_check_keeper` y las reglas de registro sobre las transferencias).

Pruebas (`TestPackage129Delivery1`): crean los dos grupos de límite con las
mismas reglas que la base del cliente y recorren las pantallas con el
almacenero del corte, el de piezas, el del armado y un encargado de producción
con cada límite. Validar la entrega del otro almacén sigue negado. Prueba de
pantalla: la vista de trabajo con el almacenero limitado, clic a clic
(`al_construction_package129_limited_work`).

## 2. Entrega 2 · el requerimiento en las transferencias

### M129-01 · «Documento origen» = el requerimiento

- `stock.move._assign_picking_post_process` (nativo, con `super()`): al
  asignar movimientos a una transferencia, si llevan una referencia de un
  requerimiento de fabricación, el origen pasa a ser el requerimiento (varios,
  separados por coma). Sale enseguida en los movimientos sin referencia.
- Las recepciones de compra (movimientos con línea de compra) conservan la
  orden de compra. Las órdenes de fabricación no cambian; el botón
  «Fabricación» las encuentra por su grupo, no por el origen.
- La salida a obra y los traslados de piezas ya nacían con el requerimiento.
- Migración `20261212.2`: corrige las que ya existen en todos los estados,
  salvo las que tienen guía de remisión electrónica, y deja «Documento
  origen: anterior → RQF» en el historial.
- Agrupar por requerimiento es un filtro favorito por «Documento origen»
  (configuración), no un campo nuevo.

### M129-02 · Qué atiende la transferencia

- Campos calculados, sin guardar, en `stock.move` (departamento, ambiente,
  mueble, lista para el tooltip, grupo y orden del grupo) y en
  `stock.picking` (franja completa y texto corto de la lista). Se leen con
  `sudo()` solo los nombres: el almacenero no lee órdenes ni tareas.
- Cada movimiento se sigue por `move_dest_ids` hasta la orden que lo consume
  (`raw_material_production_id`) y toma sus ambientes; la orden global de
  corte atiende todo el requerimiento. Un movimiento de varios muebles
  muestra «Varios (N)» y la lista al pasar el ratón.
- Las familias son los rótulos de la tipología de la vertical en plural
  («cocinas», «closets»); lo que no cuelga de un departamento se nombra «…
  del piso» (ductos). El ambiente se muestra sin el mueble si su nombre lo
  trae al final.
- Formulario: franja informativa sobre las pestañas; Operaciones: tres
  columnas primeras y filas de grupo «Piso · Dpto · N muebles» con un parche
  de `MovesListRenderer` de Inventario (solo si las líneas traen grupo).
- Lista: columna «Atiende» opcional, visible, 360 px; las columnas nativas se
  mueven con `position="move"` al orden acordado.
- Impresos: la franja en el albarán y en la hoja de operaciones (el XML de la
  guía electrónica no cambia).
- «Preparar material»: el número del requerimiento en la línea de contexto,
  la franja sin la obra y «Ver muebles» por departamento.
- Pruebas: `TestPackage129Delivery2` (7) y el tour
  `al_construction_package129_serves`.

## 3. Entrega 3 · muebles sin lista de fabricación por etapa

### M129-04 · No detienen el pedido con «Pedirlos a mano»

- Ajustes › Manufactura › Fabricación en bloque: «Muebles sin lista de
  fabricación por etapa» (`construction_no_stage_bom`), «Detener el pedido»
  por defecto (el comportamiento de antes) o «Pedirlos a mano». El valor de
  la base del cliente lo pone la asesoría.
- Un mueble sin lista por etapa es una orden de primer nivel que no es de
  armado pero fabrica etapas de armado (`_no_stage_bom_orders`): su lista lo
  trae todo junto.
- Con «Pedirlos a mano» y otros muebles con lista, `_check_cut_ready` ya no
  detiene el pedido. Esos muebles se piden con la orden global de corte como
  los de solo corte; su material es el que el jefe de planta agrega con
  «Agregar material» o «Registrar a mano» (1.26 y 1.27) y entra a la misma
  orden y a la misma entrega. Si ninguno trae lista, sigue el registro a mano
  del 1.27.
- Al pedir, los muebles quedan guardados en `manual_space_ids` (marca «A
  mano»); anular el pedido la borra.
- Vista de trabajo: en el árbol, «modelo <código> · sin lista de
  fabricación» con la etiqueta ámbar «A mano»; sobre el panel, el aviso con
  las familias y «Ver los N muebles», que deja en el árbol solo esos muebles
  y sus niveles («Ver todos los muebles» vuelve).
- Exceso sobre el plan: el material agregado se compara con el plan como
  cualquier otro (propuesta [P] del requerimiento).
- Pruebas: `TestPackage129Delivery3` (3) y el tour
  `al_construction_package129_manual`. El mueble sin lista se simula con la
  etapa de su orden.

## 4. Entrega 4 · selector de plan del Cronograma

### M129-06 · La obra en el selector y búsqueda

- `get_schedule_plans` añade a cada plan `title` («<obra> · <plan> · v<n> ·
  <estado>») y devuelve `project_label`, el rótulo del campo de obra del plan.
- El `<select>` con grupos por obra pasa a un desplegable propio
  (`o_cp_plan_picker`): cerrado muestra el `title` del plan abierto, hasta
  600 px, con puntos suspensivos y el texto completo al pasar el cursor.
  Abierto, una caja «Buscar obra o plan» filtra por obra o número (todas las
  palabras), la lista mide hasta 400 px y conserva el orden de antes: la obra
  del plan abierto primero, las demás por nombre, y los planes del más nuevo
  al más antiguo. Enter elige el primero; Esc o un clic fuera cierran.
- Pruebas: `TestPackage129Delivery4` y el tour
  `al_construction_package129_plan_picker`; el tour antiguo del Cronograma
  sigue verde.

## Alternativas descartadas

- **M129-05, dar a Compras lectura de deductivos, valorizaciones y fondos.**
  Abre a Logística datos de contrata que no le tocan; el requerimiento pide no
  crear permisos.
- **M129-05, ocultar los saldos con `groups=` en los campos.** Los campos se
  usan en `invisible=` de la vista y en reportes; con `groups` el formulario
  deja de cargar para quien no los tiene.
- **M129-03, ampliar las reglas de registro a «el almacén del usuario o el del
  requerimiento».** Deja ver existencias y transferencias del otro almacén;
  solo hace falta su nombre.
- **M129-03, guardar el nombre del almacén en el requerimiento.** Duplica un
  dato que cambia con la configuración de las etapas.
- **M129-01, una orden madre por requerimiento.** Descartada en la decisión del
  12-dic: el requerimiento es la unidad de trazabilidad.
- **M129-01, un campo nuevo para agrupar.** Basta el filtro favorito por
  «Documento origen».
- **M129-02, agrupar con `group_by` en la lista de Operaciones.** Las listas
  dentro del formulario no se agrupan; se insertan filas de grupo en el
  renderizador.
- **M129-04, crear una orden de corte aparte para los muebles sin lista.**
  El requerimiento pide la misma orden global y la misma entrega.
- **M129-04, deducir la marca «A mano» de las órdenes después de pedir.**
  Las órdenes absorbidas se cancelan; la marca se guarda en el requerimiento.
- **M129-06, mantener el `<select>` nativo.** No admite caja de búsqueda ni
  un texto cerrado distinto de la opción elegida.

## Diferencias frente al requerimiento

- M129-05: el requerimiento pide probar con los dos motores de aprobación. La
  orden de compra no pasa por ninguno de ellos; se prueba el flujo de Compras
  con la compañía en cada motor.

## Tabla final

| Código | Commit | Versión | Pruebas | Diferencias |
|---|---|---|---|---|
| M129-05 | ac6df0a7 | subcontract 20261212.1, suite 20261212.1 | `TestPackage129PurchaseAccess` (4), `TestPackage129PurchaseAccessApprovals` (4) | Los motores de aprobación no intervienen en la orden de compra |
| M129-01 | ac17402c | mrp_furniture 20261212.2 | `TestPackage129Delivery2` (3) | — |
| M129-02 | ac17402c, bcc917d6, e7a0d3dd | mrp_furniture 20261212.4, suite 20261212.2 | `TestPackage129Delivery2` (4), tour `al_construction_package129_serves` | En el piso de prueba las líneas de accesorios van a dos cocinas iguales: se ven como «Varios (2)» |
| M129-04 | beb94439 y siguiente | mrp_furniture 20261212.6, suite 20261212.3 | `TestPackage129Delivery3` (3), tours `al_construction_package129_manual` y `_manual_ordered` | El valor de Allcenter queda a la asesoría (por decidir) |
| M129-06 | efe491d3 y siguiente | planner 20261212.2, suite 20261212.4 | `TestPackage129Delivery4` (1), tour `al_construction_package129_plan_picker` | — |
| M129-03 | ac6df0a7 | mrp_furniture 20261212.1, suite 20261212.1 | `TestPackage129Delivery1` (5), tour `al_construction_package129_limited_work` | — |

## Corrección M129-07 · «Operaciones» estándar y pestaña «Detalle RQF»

Módulo `al_construction_planner_mrp_furniture` (y pruebas en
`al_construction_planner_suite`).

- **Se retira** de «Operaciones» lo que añadió M129-02: los campos por
  movimiento `construction_serve_apartment/space/furniture/tooltip/group/sequence`,
  su cálculo, el parche de `MovesListRenderer` (filas de grupo), el widget
  `construction_serve_char` («Varios (N)») y su SCSS. La franja «Atiende»,
  la columna «Atiende» de la lista, «Necesidad», los retazos, «Preparar
  material», los reportes y la GRE no cambian.
- **Pestaña «Detalle RQF»** después de «Operaciones», visible solo con
  `construction_serves_text`. Campo HTML calculado `construction_detail_html`
  (solo lectura, sin enlaces ni botones) a partir de
  `_construction_detail_rows()`: los mismos muebles que cuenta la franja
  (`_construction_serve_data`), leídos con sudo como la franja, ordenados con
  la clave de «Ver muebles» (requerimiento, piso, departamento, orden del
  árbol); el grupo de ductos («PISO 4 · DUCTOS») cae al final de su piso.
  Anchos 14/22/32 % y el resto; con varios requerimientos se suma
  «Requerimiento» como primera columna. Pie «N muebles» / «1 mueble».
- **Carga**: `picking_request_views.xml` pasa a cargarse antes que las otras
  vistas de la transferencia del módulo; si no, la actualización valida la
  vista guardada que aún nombra los campos retirados y falla.

### Diferencias frente al requerimiento (M129-07)

- Criterio 3: retirar las tres columnas no bastó; con «Necesidad», los
  retazos y «Paquetes» la tabla sigue desbordando y Odoo encoge «Producto» a
  su mínimo. Se fija «Producto» a 240 px, como Odoo fija «Paquetes» a 200 px.
  Afecta a toda transferencia (solo el ancho de la columna).
- Criterio 13: comprobado en dev1 con los almaceneros reales de Breña y de
  Puente Piedra (sin administrador) desde la consola; en el navegador se
  validó con el administrador (no se escriben contraseñas de usuarios).
- Criterio 14: la ventana del navegador de validación no baja de 1854 px;
  el ancho de la tabla se comprobó con el formulario y el chatter lateral
  (área de la hoja ≈ 1000 px, menor que a 1280 px con el chatter abajo).

### Tabla final M129-07

| Commit | Versión | Pruebas | Diferencias |
|---|---|---|---|
| 995b169e | mrp_furniture 20261212.10, suite 20261212.8 | 15/15 (TestPackage129Delivery2, TestScreens129Delivery2, TestPackage129Correction7, TestScreens129Correction7) | — |
| f6c38c5f | mrp_furniture 20261212.11 | validado en dev1 | «Producto» a 240 px (criterio 3) |

Validado en newallcenter-dev1 el 12-dic con PPD/PC/00112 (23 filas: 7/7/6
y 3 de «PISO 4 · DUCTOS», CL01A y CL01B en dos filas, pie «23 muebles»),
BRE/PC/00096 (247 líneas en «Operaciones»; 13 filas 4/5/4), BRE/PC/00095
(4 filas, Piso 05) y la recepción de compra BRE/IN/02230 (sin pestaña).
Capturas en `~/capturas_paquete_1.29/M129-07-*`.
