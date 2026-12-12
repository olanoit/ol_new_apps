# Diseño del paquete 1.29 · Correcciones de la prueba integral

Requerimiento: paquete 1.29, «Correcciones de la prueba integral» (12-dic-2026).
El PDF no se sube al repositorio porque trae datos del cliente.

Vertical de mobiliario, salvo dos cambios comunes:

- la orden de compra sin permisos de contrata, en el puente de subcontratas
  `al_construction_planner_subcontract` (M129-05);
- el selector «Plan:» del Cronograma, en el núcleo (M129-06).

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M129-05 y M129-03 | Programada |
| 2 | M129-01 y M129-02 | Pendiente |
| 3 | M129-04 | Pendiente |
| 4 | M129-06 | Pendiente |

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

## Diferencias frente al requerimiento

- M129-05: el requerimiento pide probar con los dos motores de aprobación. La
  orden de compra no pasa por ninguno de ellos; se prueba el flujo de Compras
  con la compañía en cada motor.

## Tabla final

| Código | Commit | Versión | Pruebas | Diferencias |
|---|---|---|---|---|
| M129-05 | — | subcontract 20261212.1, suite 20261212.1 | `TestPackage129PurchaseAccess` (4), `TestPackage129PurchaseAccessApprovals` (4) | Los motores de aprobación no intervienen en la orden de compra |
| M129-03 | — | mrp_furniture 20261212.1, suite 20261212.1 | `TestPackage129Delivery1` (5), tour `al_construction_package129_limited_work` | — |
