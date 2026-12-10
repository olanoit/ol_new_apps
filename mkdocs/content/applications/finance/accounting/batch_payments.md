---
modulos: [al_l10n_pe_batch_payment]
---

# Pagos masivos a proveedores

Un lote de pagos genera el archivo TXT que el banco pide para pagar a varios
proveedores a la vez: BCP (Telecrédito), BBVA (net cash), Interbank, Scotiabank o
Banco de la Nación. Cada proveedor se paga a su cuenta en el mismo banco o, si es de
otro banco, a su CCI. Lo usan tesorería y cuentas por pagar.

Al registrar un pago desde un diario de banco con formato, Odoo propone la cuenta del
proveedor **en ese mismo banco** (la corriente antes que la de ahorros), aunque la
factura traiga la de otro banco: el abono llega directo y sin comisión interbancaria.
Solo se proponen cuentas marcadas como de confianza.

![Lote de pagos con su archivo, número de registros y total](batch_payments/01-lote.png)

## Configuración

1. Instale **Pagos masivos a proveedores** (`al_l10n_pe_batch_payment`). Requiere
   Odoo Enterprise (lotes de pago).
2. Vaya a **Contabilidad ‣ Configuración ‣ Bancos**, abra el banco de la empresa y
   elija su **Formato de pago masivo (proveedores)**.
3. Vaya a **Contabilidad ‣ Configuración ‣ Diarios**, abra el diario del banco y
   revise:
    - **Número de cuenta bancaria**: la cuenta de cargo.
    - **Código del servicio**: el que asigna el banco al afiliar el pago a
      proveedores (Interbank: servicio, 04; Scotiabank: forma de pago, 1).
    - **Código de la empresa** (Interbank) y **Proceso** (BBVA: inmediato o en la
      fecha del lote).
    - En BCP: **Cuenta de cargo maestra** (si la cuenta del diario es maestra y no
      corriente), **Exonerado del ITF** (solo si el banco registró la exoneración de
      la cuenta de cargo), **Validar documento del beneficiario** (el banco
      rechaza el abono si el RUC no es el titular de la cuenta) y **Detalle de
      comprobantes**.
    - En **Pagos salientes**, el método **Pago masivo (TXT de banco peruano)**.
4. En cada proveedor, registre su cuenta en **Facturación ‣ Cuentas bancarias**:
   banco, número, **Tipo de cuenta (proveedores)** y **CCI** de 20 dígitos. Márquela como de
   confianza para poder pagarle.

![Cuenta bancaria del proveedor con su CCI](batch_payments/02-cuenta-cci.png)

!!! warning "Importante"
    Los bancos entregan la especificación de sus archivos a cada empresa afiliada.
    Antes del primer pago real, envíe un archivo de prueba al banco y confirme que
    lo acepta; si su afiliación usa otro subtipo o código, cámbielo en el diario.

## Pagar con un lote

1. Registre los pagos a proveedores con el diario del banco y el método **Pago
   masivo (TXT de banco peruano)**. El importe es el neto que recibe el proveedor:
   las retenciones del IGV y las detracciones ya se descontaron.
2. Vaya a **Contabilidad ‣ Proveedores ‣ Pagos por lote** y cree un lote saliente
   con ese diario y ese método, o seleccione los pagos y use **Crear lote**.
3. Haga clic en **Validar**. Si algo impide el archivo, el lote lo lista; si no,
   se genera el archivo, se adjunta al lote y quedan el **Registros del archivo** y
   el **Total del archivo** para cuadrar con el banco.
4. Descargue el archivo y súbalo en la banca por internet de la empresa.
5. Para el visto bueno, **Imprimir** saca el lote en PDF con el formato de los
   demás documentos: banco y cuenta de cargo, cada proveedor con su cuenta o CCI
   y sus comprobantes, el total y las firmas.

### Qué controla el lote

| Control | Por qué |
|---|---|
| El banco del diario tiene formato y el diario tiene cuenta de cargo | Sin ellos no hay archivo |
| Cada pago tiene la cuenta del proveedor | El banco necesita dónde abonar |
| Proveedor de otro banco con CCI de 20 dígitos | Las transferencias interbancarias van al CCI |
| Moneda de la cuenta del proveedor igual a la del lote | Soles y dólares se pagan en lotes distintos |
| Proveedor con RUC o documento | El banco lo informa y lo valida |
| BCP: cuenta corriente de 13 dígitos y de ahorros de 14 (también la de cargo, de 13) | La macro del banco rechaza otras longitudes |
| Ningún depósito de detracción | La detracción se deposita en el Banco de la Nación con su propio archivo |

### BCP: un abono por proveedor y sus comprobantes

El archivo de Telecrédito para proveedores tiene tres tipos de registro, con la
misma estructura que genera la macro del banco (plantilla «Archivo Excel
Proveedores Input»): cabecera de 113 posiciones, abono de 196 y comprobante de
34.

| Registro | Contenido |
|---|---|
| 1 · Cabecera | Número de abonos, fecha, cuenta de cargo, total, referencia del lote, marca de exoneración del ITF y suma de control de las cuentas |
| 2 · Abono | Tipo y número de cuenta (o CCI), modalidad (abono en cuenta), documento y nombre del proveedor, importe y marca de validación del documento |
| 3 · Comprobante | Debajo de cada abono, cada factura (F) o nota de débito (C) que se paga, con su número y el importe que el pago salda; la boleta y el recibo por honorarios van como otros (D) |

Los pagos al mismo proveedor y a la misma cuenta van en **un solo abono** con la
suma; sus comprobantes se listan debajo y el proveedor los ve en su estado de
cuenta. El detalle solo se envía cuando los comprobantes suman exactamente el
abono: si el pago incluye notas de crédito o algún pago no está vinculado a
facturas, ese abono va sin detalle.

### Nombre del archivo

`BANCO_MONEDA_DIARIO_LOTE.txt`, por ejemplo `BCP_PEN_DBCP_BATCH-OUT-2026-0001.txt`.
Si hay que corregir un pago, use **Volver a generar el archivo de exportación**.

![Diario del banco con el formato y el código del servicio](batch_payments/03-diario.png)

## Casos especiales

| Situación | Qué pasa | Qué hacer |
|---|---|---|
| El banco rechaza el archivo | La especificación de su afiliación es distinta | Pida al banco el formato, ajuste el código del servicio o comuníquelo para adaptar el exportador |
| Proveedor sin CCI en otro banco | El lote no se valida | Registre el CCI en su cuenta |
| Pagos en soles y en dólares | Un lote solo tiene una moneda | Use un diario y un lote por moneda |

## Datos de demostración

Una base creada **con datos de demostración** carga, al instalar el módulo, un
ejemplo completo en la compañía **PE Company** (la compañía peruana de la demo
de Odoo, con el plan contable de Perú). Las fechas se calculan respecto del día de la instalación. En una base
sin datos de demostración no se carga nada.

- Bancos Banco de Crédito del Perú, BBVA Perú y Interbank con su formato de archivo.
- Diario **BCP soles** (DBCP) con la cuenta de la compañía y el método de
  pago masivo.
- Un lote validado con tres pagos (S/ 4 820,00, S/ 1 350,75 y S/ 690,00) a
  proveedores de los tres bancos, listo para **Exportar archivo**.

!!! info "Ver también"
    - [Lotes de pago en Odoo](https://www.odoo.com/documentation/19.0/es_419/applications/finance/accounting/payments/batch.html)
    - [Detracciones (SPOT)](../fiscal_localizations/peru/detractions.md)
    - [Retenciones del IGV](../fiscal_localizations/peru/withholdings.md)
