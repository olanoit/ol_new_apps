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
  un comprobante en borrador con el XML, el ZIP o el PDF adjunto. Si el correo
  trae el PDF y el ZIP del mismo comprobante, se crea uno solo con los dos.
- **A mano**: en **Contabilidad ‣ Proveedores ‣ Facturas**, use **Subir** y
  elija el XML o el ZIP del proveedor.

Odoo crea el comprobante en borrador. Revíselo y publíquelo como cualquier
otra compra.

### Qué toma del XML

| Dato del XML | En el comprobante |
|---|---|
| Tipo (01, 03, 07, 08) y serie-número | Tipo de documento y número |
| Fecha de vencimiento | La del XML (o la de la primera cuota); al contado o sin fecha, la de emisión |
| RUC y razón social del emisor | Proveedor; si no existe, se crea con su RUC y se completa con la [consulta RUC](ruc_dni_lookup.md) |
| Código de tributo de cada línea (1000, 9995, 9996, 9997, 9998) | Impuesto de compra con ese código: gravado, exportación, gratuito, exonerado o inafecto |
| Línea gratuita | Línea a valor cero con el impuesto de gratuitas |
| ISC, ICBPER y otros tributos | Línea de gasto, si la compañía no tiene un impuesto de compra con ese código |
| Descuento o anticipo global | Línea negativa con el impuesto que le corresponde |
| Detracción (código, porcentaje) | Tipo y porcentaje de detracción, si está instalado [Detracciones](detractions.md) |
| Comprobante que modifica | Factura de origen de la nota de crédito o de débito |
| Percepción | Aviso en el historial (no es una línea) |

### Productos

Odoo busca el producto de cada línea por el **código que el proveedor le da**
en el XML, guardado en los precios de proveedor del producto (pestaña
**Compra** del producto). Si no lo encuentra, lo busca por el código de barras
o por el nombre exacto. El código del proveedor nunca se compara con la
referencia interna de sus productos: un proveedor puede llamar «001» a algo
que en su empresa es otro producto.

La primera vez, elija el producto en las líneas que no lo traen. Al
**Confirmar** la compra, Odoo guarda el código del proveedor en los precios de
proveedor del producto elegido, y el siguiente XML de ese proveedor ya trae el
producto. Si el código ya estaba asociado a otro producto, no se cambia y
queda un aviso en el historial. El código del XML se ve en la columna
opcional **Código del proveedor** de las líneas.

Si el producto ya tiene un impuesto de compra del mismo código de tributo
(por ejemplo, IGV no gravado), se usa ese impuesto.

### Controles

Odoo no importa el comprobante, y lo explica en el historial del borrador,
cuando:

- está emitido a otro RUC y no al de la compañía;
- ya está registrado: mismo RUC del proveedor, mismo tipo de documento y
  misma serie-número, sin importar los ceros del número, en la compañía o en
  cualquiera de sus sucursales. Una nota de crédito puede repetir la
  serie-número de una factura, porque la serie es propia de cada tipo.

Si el total o el IGV importados no coinciden con los del XML, el comprobante
se crea y queda un aviso en el historial para revisar los impuestos de las
líneas. Odoo solo ajusta el IGV por diferencias de redondeo (un céntimo por
línea, con un mínimo de cinco); una diferencia mayor no se esconde.

Con las credenciales de la consulta de validez, cada comprobante importado se
consulta en SUNAT. Si no es válido, o si la consulta falla, queda en el
historial; la importación no se deshace.

!!! tip "Consejo"
    El CDR (constancia de recepción) que acompaña al XML se ignora: no crea un
    comprobante vacío. El ZIP del proveedor se abre y se usa el XML que
    contiene (hasta 20 archivos, 10 MB por archivo y 30 MB en total). Un ZIP
    dañado se ignora sin detener la importación ni el correo.

## Pedir el XML de lo que falta

Después de [comparar el periodo del RCE en el SIRE](sire.md), los comprobantes
que SUNAT tiene y Odoo no aparecen como **Solo en SIRE**. En el periodo, el
botón **Pedir XML a proveedores** deja en cada proveedor una actividad con la
lista de esos comprobantes y el correo del diario de compras al que debe
enviar el XML. Solo cuenta facturas, boletas y notas de crédito y de débito
no anuladas. Si el proveedor ya tiene la actividad de ese periodo, no se crea
otra. Los RUC que aún no están en Odoo se muestran en el aviso.

## Descargar el XML de SUNAT

!!! warning "Experimental"
    SUNAT no publica este servicio. La descarga está probada con respuestas
    simuladas y falta confirmarla con las credenciales de una compañía real.

Con las credenciales de la API en los Ajustes del [SIRE](sire.md) y el
recurso **consultacpe** habilitado en la aplicación de la API de SUNAT, Odoo
puede descargar el XML en lugar de pedirlo al proveedor:

- **Desde el periodo del RCE**: el botón **Descargar XML de SUNAT** descarga
  el XML de los comprobantes **Solo en SIRE** y crea cada compra, hasta 10 por
  pulsación. En la pestaña **Diferencias**, cada línea muestra si se importó,
  la compra creada o el motivo del error. Las importadas no se vuelven a
  descargar.
- **Desde la factura de proveedor**: con el proveedor, el tipo de documento y
  la serie-número, el botón **Descargar XML de SUNAT** adjunta el XML y, si la
  factura es un borrador sin líneas, la llena.

Si SUNAT responde **401**, a la aplicación de la API le falta el recurso
**consultacpe**. La ruta del servicio es el parámetro del sistema
`al_l10n_pe_edi_purchase_import_sire.consultacpe_url`: si SUNAT la cambia, se
ajusta ahí sin actualizar el módulo.
