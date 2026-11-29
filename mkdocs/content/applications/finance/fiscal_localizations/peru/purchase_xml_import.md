---
modulos: [al_l10n_pe_edi_purchase_import, al_l10n_pe_edi_purchase_import_sire]
---

# Compras desde el XML del proveedor

El emisor electrónico está obligado a entregar el XML del comprobante a quien
le compra. Odoo lee ese XML y crea la factura, boleta o nota de proveedor con
todos sus datos: tipo de documento, serie y número, proveedor, líneas,
impuestos, detracción y comprobante que modifica. Así no se digita nada y lo
registrado coincide con lo que el proveedor declaró a SUNAT.

## Configuración

1. Instale el módulo **PE - Importación de comprobantes de proveedor desde el
   XML** (`al_l10n_pe_edi_purchase_import`).
2. Para recibir los XML por correo, vaya a **Contabilidad ‣ Configuración ‣
   Diarios**, abra el diario de compras y, en **Configuración avanzada**,
   escriba el **Alias de correo electrónico** (por ejemplo,
   `compras-xml@suempresa.com`). Pida a sus proveedores que envíen ahí el XML,
   el ZIP o el PDF del comprobante.
3. Para que cada comprobante importado se valide en SUNAT, configure las
   credenciales de [Consulta de validez de comprobantes](cpe_validation.md).

!!! note "Nota"
    Si el SIRE está instalado, se instala también el puente
    `al_l10n_pe_edi_purchase_import_sire`, que permite pedir el XML de los
    comprobantes que SUNAT conoce y aún no están en Odoo.

## Importar un comprobante

Hay dos formas:

- **Por correo**: cada mensaje que llega al alias del diario de compras crea
  un comprobante en borrador con el XML, el ZIP o el PDF adjunto.
- **A mano**: en **Contabilidad ‣ Proveedores ‣ Facturas**, use **Subir** y
  elija el XML o el ZIP del proveedor.

Odoo crea el comprobante en borrador. Revíselo y publíquelo como cualquier
otra compra.

### Qué toma del XML

| Dato del XML | En el comprobante |
|---|---|
| Tipo (01, 03, 07, 08) y serie-número | Tipo de documento y número |
| RUC y razón social del emisor | Proveedor; si no existe, se crea con su RUC y se completa con la [consulta RUC](ruc_dni_lookup.md) |
| Código de tributo de cada línea (1000, 9995, 9996, 9997, 9998) | Impuesto de compra con ese código: gravado, exportación, gratuito, exonerado o inafecto |
| Línea gratuita | Línea a valor cero con el impuesto de gratuitas |
| ISC, ICBPER y otros tributos | Línea de gasto, si la compañía no tiene un impuesto de compra con ese código |
| Descuento o anticipo global | Línea negativa con el impuesto que le corresponde |
| Detracción (código, porcentaje) | Tipo y porcentaje de detracción, si está instalado [Detracciones](detractions.md) |
| Comprobante que modifica | Factura de origen de la nota de crédito o de débito |
| Percepción | Aviso en el historial (no es una línea) |

Si el producto del proveedor ya está en Odoo con un impuesto de compra del
mismo código (por ejemplo, IGV no gravado), se usa ese impuesto.

### Controles

Odoo no importa el comprobante, y lo explica en el historial del borrador,
cuando:

- está emitido a otro RUC y no al de la compañía;
- ya está registrado (mismo RUC del proveedor y misma serie-número, sin
  importar los ceros del número).

Si el total importado no coincide con el del XML, el comprobante se crea y
queda un aviso en el historial para revisar los impuestos de las líneas.

!!! tip "Consejo"
    El CDR (constancia de recepción) que acompaña al XML se ignora: no crea un
    comprobante vacío. El ZIP del proveedor se abre y se usa el XML que
    contiene.

## Pedir el XML de lo que falta

Después de [comparar el periodo del RCE en el SIRE](sire.md), los comprobantes
que SUNAT tiene y Odoo no aparecen como **Solo en SIRE**. En el periodo, el
botón **Pedir XML a proveedores** deja en cada proveedor una actividad con la
lista de esos comprobantes y el correo del diario de compras al que debe
enviar el XML. Los RUC que aún no están en Odoo se muestran en el aviso.
