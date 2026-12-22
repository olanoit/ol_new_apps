---
modulos: [al_approval_route, al_approval_route_purchase, al_approval_route_stock]
---

# Rutas de aprobación

Los documentos de Odoo se aprueban en la aplicación **Aprobaciones** con una
sola tabla, que dice quién aprueba cada uno y desde qué monto o porcentaje. El
documento crea su solicitud al enviarse y recibe el resultado: aprobado sigue su
curso; rechazado vuelve a borrador con el motivo.

| Documento | Módulo |
|---|---|
| Orden de compra | Rutas de aprobación: compras (`al_approval_route_purchase`) |
| Baja o merma y ajuste de inventario | Rutas de aprobación: inventario (`al_approval_route_stock`) |
| Programación de pagos | [Tesorería](../finance/treasury.md#programacion-de-pagos) (`al_l10n_pe_treasury_approval_route`) |
| Orden de venta | [Aprobación de órdenes de venta](../sales/sales/sale_approval.md) |
| Documentos de obra | [Aprobaciones del planificador](../services/project/construction/planning/approvals.md) |

## Configuración

1. En **Ajustes ‣ Aprobaciones**, elija **Aplicación Aprobaciones** como **Motor
   de aprobación**. Es por compañía.
2. Vaya a **Aprobaciones ‣ Configuración ‣ Rutas de aprobación** y haga clic en
   **Nuevo**.
3. Elija el **Documento**, el **Tipo de cambio**, la **Base** y **Desde**.
4. Escriba el nombre del tramo, agregue los **Aprobadores** (usuarios o grupos) y
   elija la **Regla**.

| Campo | Qué hace |
|---|---|
| Desde | El tramo aplica cuando el valor supera este número; con 0 aplica siempre |
| Regla | **Basta uno**: la primera aprobación cierra el tramo. **Todos**: cada usuario de la lista y una persona de cada grupo |
| Reemplaza los tramos anteriores | Si es el tramo más alto que aplica, la solicitud pide solo ese tramo |
| Tipo de aprobación | La tarjeta del tablero donde aparecen las solicitudes; se propone la del documento |

Un valor que supera varios tramos pasa por todos, del menor al mayor. Un
documento sin ningún tramo que aplique sigue su curso sin solicitud. Los cambios
en la tabla valen para los envíos siguientes.

## Revisar lo pendiente

**Aprobaciones ‣ Mis aprobaciones ‣ Por revisar** muestra solo las solicitudes en
las que le toca el tramo vigente, agrupadas por tipo de aprobación y de la más
antigua a la más reciente. No hace falta ningún permiso de Aprobaciones.

| Para | Haga clic en |
|---|---|
| Ver el documento | Su número, en la columna **Documento** |
| Aprobar o rechazar una | **Aprobar** o **Rechazar**, al final de la fila |
| Aprobar varias | Marque las filas y elija **Acciones ‣ Aprobar** |

Cada tramo crea una actividad para quien aprueba y la cierra al resolverse. La
tarjeta de cada tipo, en el tablero, cuenta lo mismo. En las solicitudes de obra, el
**Monto** solo lo ve quien tiene el grupo de montos del planificador.

## Orden de compra

Con las rutas activas, la doble validación de **Ajustes ‣ Compras** no
interviene.

1. El comprador hace clic en **Confirmar orden**. Si aplica algún tramo, la orden
   queda **Por aprobar** y el botón **Aprobación** muestra «Tramo 1 de 2».
2. Quien aprueba el tramo hace clic en **Aprobar** en la orden o en la solicitud.
   Al aprobarse el último, la orden se confirma.
3. **Rechazar** pide el motivo y devuelve la orden a solicitud de cotización.

El monto es el total de la orden en la moneda de la compañía. Si sube mientras
espera, no se puede aprobar: hay que rechazarla y enviarla de nuevo. Cancelar la
orden cancela su solicitud. Las órdenes de servicio de una contrata no pasan por
esta ruta.

### Ejemplo

| Tramo | Desde | Aprobador |
|---|---:|---|
| Compra: gerencia de finanzas | 0 | Gerencia de finanzas |
| Compra: gerencia general | 30,000 | Gerencia general |

Una orden de 1,000 pide solo el primer tramo. Una de 40,000 pide los dos, en
orden; si el segundo tiene **Reemplaza los tramos anteriores**, solo el segundo.

## Inventario

Cada documento se detiene solo si la compañía tiene su ruta. Las recepciones, los
despachos, la fabricación y el punto de venta no intervienen.

### Baja o merma

1. En *Inventario ‣ Operaciones ‣ Desechar*, o desde una transferencia, haga clic en
   **Validar**. La baja queda **Por aprobar**: no mueve existencias ni genera asiento.
2. Al aprobarse el último tramo, la baja se valida sola.
3. Rechazada, vuelve a borrador con el motivo. **Retirar** la devuelve a borrador
   para corregirla.

El monto es la cantidad por el costo del producto.

### Ajuste de inventario

1. En *Inventario ‣ Operaciones ‣ Inventario físico*, cuente y haga clic en **Aplicar**
   o **Aplicar todo**. Se crea una sola solicitud con las líneas marcadas, su
   diferencia y su valor; si el conteo no tiene diferencias, se aplica sin solicitud.
2. Al aprobarse, se aplican todas las líneas.
3. Rechazada o retirada, lo contado vuelve a **Inventario físico**.

El monto suma sobrantes y faltantes sin compensarlos. Mientras espera, esos productos no
se vuelven a contar en esa ubicación. Si las existencias cambiaron desde la solicitud, no
se aplica nada: se avisa, y las líneas que cambiaron se cuentan de nuevo. También pasan por
la ruta **Actualizar cantidad**, la cantidad a mano del producto y el lector de códigos.

*Inventario ‣ Operaciones ‣ Ajustes por aprobar* los reúne.
