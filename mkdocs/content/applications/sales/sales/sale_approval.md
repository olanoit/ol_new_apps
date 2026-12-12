---
modulos: [al_sale_approval]
---

# Aprobación de órdenes de venta

Algunas ventas deben aprobarse antes de confirmarse (por ejemplo, un contrato
de muebles para una obra). Con **Aprobación de órdenes de venta**
(`al_sale_approval`), las órdenes con productos marcados no se confirman sin
una solicitud aprobada en la app **Aprobaciones**.

## Configuración

1. Instale **Aprobación de órdenes de venta** (`al_sale_approval`); instala
   **Aprobaciones** (Odoo Enterprise).
2. En **Ajustes ‣ Ventas ‣ Aprobación de órdenes de venta**, abra **Rutas de
   aprobación** y agregue los tramos del documento **Orden de venta**: desde qué
   monto aplica cada uno y quién aprueba. Ver [Rutas de
   aprobación](../../general/approval_routes.md).
3. En el producto, pestaña **Información general**, active **Requiere
   aprobación de venta**.

## Pedir y dar la aprobación

1. En la cotización, el campo **Aprobación** dice *Por solicitar*. **Solicitar
   aprobación** crea la solicitud con los tramos que apliquen por el total de la
   orden, y la envía.
2. La orden pasa a *En aprobación*. **Por aprobar** muestra el tramo y quién lo
   tiene; el botón **Aprobación** abre la solicitud.
3. Quien aprueba el tramo hace clic en **Aprobar** en la orden o en la solicitud.
   Al aprobarse el último, la orden queda *Aprobada* y **Confirmar** deja pasar la
   venta.
4. **Rechazar** pide el motivo. La orden queda *Rechazada*, con el motivo en su
   historial, y se puede volver a solicitar.

Quien envía la solicitud no la aprueba, aunque esté en la ruta. Cancelar la
cotización cancela su solicitud.

## Casos especiales

| Situación | Qué pasa | Qué hacer |
|---|---|---|
| «La orden … necesita una solicitud aprobada» | La orden tiene un producto que requiere aprobación y no está aprobada | **Solicitar aprobación** y esperar al aprobador |
| «No hay rutas de aprobación para las órdenes de venta» | La tabla no tiene tramos de **Orden de venta** | Agregar uno en **Rutas de aprobación** |
| El monto no llega a ningún tramo | La orden se confirma sin aprobación | Agregar un tramo desde 0 si todas deben aprobarse |
| El monto sube después de aprobarse | Si pide un tramo que no se aprobó, vuelve a *Por solicitar* | **Solicitar aprobación** de nuevo |
| Órdenes cargadas de otro sistema | Ya estaban aprobadas fuera de Odoo | Gerencia de ventas marca **Sin aprobación (carga histórica)** |
| Solicitudes anteriores al módulo | No están enlazadas a la orden | Valen si su referencia es el número de la orden |

!!! info "Ver también"
    - [Aprobaciones en Odoo 19](https://www.odoo.com/documentation/19.0/es/applications/productivity/approvals.html)
