Historial de cambios — PE - Detracciones SPOT (AL)
==================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_detraction.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261218.1 — 18/12/2026

- La factura de anticipo de un pedido (línea sin producto) toma la detracción de los productos del pedido: el XML lleva el bloque de detracción y el PDF su recuadro.
- Si una línea sin producto tiene el tipo de detracción elegido a mano, el XML también lleva el bloque de detracción.
- No se publica una factura con tipo de operación 1001-1004 sin detracción: avisa que se elija el tipo. Si el importe se rebajó bajo el mínimo, el tipo de operación vuelve a 0101.
- La pestaña «Detracción» se ve en borrador cuando el tipo de operación es 1001-1004, para elegir el tipo.

## 20261212.1 — 12/12/2026

- Diario de la cuenta de detracciones y banco para depósitos de compras en Ajustes: el depósito propone el diario según sea venta o compra y no acepta la cuenta de detracciones propia para pagar la de un proveedor.

## 20261209.2 — 09/12/2026

- El tipo de detracción se encuentra escribiendo su código (p. ej. 022), además del nombre.

## 20261209.1 — 09/12/2026

- Depósito masivo: si ningún comprobante puede incluirse, el mensaje lista cada uno con su motivo (antes pedía revisar un detalle que no llegaba a mostrarse).

## 20261208.2 — 08/12/2026

- El botón «Registrar depósito» solo aparece si la factura está sujeta a detracción, y el asistente rechaza el depósito de una factura bajo el mínimo.

## 20261208.1 — 08/12/2026

- La nota de crédito ya no hereda el tipo ni el porcentaje de detracción de la factura que revierte: mostraba la pestaña Detracción con el código de la factura. Una migración limpia las notas existentes.

## 20261027.26 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261018.25 — 18/10/2026

- Los datos de demostración llevan nombres reales (Servicio de asesoría empresarial, Consultores Asociados del Sur S.A.C., Ventas y Compras con detracción) en lugar del prefijo DEMO; las bases que ya los tienen se renombran al actualizar.

## 20261012.24 — 12/10/2026

- Menús en Perú ▸ Clientes y Proveedores ▸ Detracciones, retenciones y percepciones; productos en Configuración ▸ Tributos SUNAT; análisis en Informes ▸ Análisis.

## 20261012.23 — 12/10/2026

- Datos de demostración en «PE Company» (solo en bases con datos de demostración): servicio sujeto al SPOT (037, 12 %), una venta con su detracción y una compra con el depósito y la constancia.

## 20261011.22 — 11/10/2026

- Importación de constancias de depósito desde el archivo de SUNAT (Excel o CSV) con vista previa: llena número y fecha de la constancia en compras y ventas y, opcionalmente, registra el depósito.

## 20261008.21 — 08/10/2026

- Etiquetas en español: campos propios sin texto (Compañía, Moneda, Nombre del archivo…) y campos heredados (creado por, seguidores, actividades) traducidos con su i18n/es.po.

## 20261008.20 — 08/10/2026

- Menú Perú ▸ Detracciones con facturas de venta y de proveedor, depósitos, depósito masivo, productos y análisis (tabla dinámica y gráfico).
- Cada depósito registrado queda enlazado a su comprobante; los anteriores se enlazan al actualizar.

## 20261008.19 — 08/10/2026

- Las etiquetas de las vistas ya no muestran «SPOT»: Tipo de detracción, bloque Detracción, menú y Ajustes Detracciones, Tipo de operación de la detracción.
- La detracción del producto (tipo, código del catálogo 54 y porcentaje) pasa a la pestaña Contabilidad, en un bloque propio; código y porcentaje quedan de solo lectura cuando hay tipo.
- Un producto con solo el código del catálogo 54 (sin tipo) ya da a la factura su tipo de detracción; antes la factura calculaba el porcentaje pero quedaba sin tipo y el TXT sin código. La migración asigna el tipo a esos productos.

## 20261008.18 — 08/10/2026

- Depósito masivo desde una sucursal: cabecera, titular (modo proveedor) y correlativo del lote son los del RUC, compartido por todas sus sucursales.

## 20261008.17 — 08/10/2026

- Los asistentes validan en el servidor que lo que reciben sea de su compañía (_check_company_auto y check_company).

## 20261008.16 — 08/10/2026

- Ajustes por compañía con el ícono de Odoo «valores por compañía» (company_dependent).

## 20261008.15 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).
- La compañía es de solo lectura en los formularios y listas: se toma de la compañía activa.

## 20261007.14 — 07/10/2026

- La detracción pasa a la pestaña interna «Facturación PE ▸ Detracción». La constancia que l10n_pe_reports mostraba aparte en la factura de proveedor ya no sale duplicada.

## 20261007.13 — 07/10/2026

- Corregido: en facturas en moneda extranjera la detracción se calculaba sobre el total en soles de la factura, que depende del T.C. elegido (compra o editado a mano). Ahora se convierte siempre al T.C. venta oficial de la fecha de emisión, como manda la R.S. 183-2004/SUNAT, y coincide con el monto que va en el XML. Ejemplo: US$ 1 180 con venta 3.80 y factura a compra 3.70 daba S/ 524 en vez de S/ 538.

## 20260827.12 — 27/09/2026

- Con la detracción separada en el asiento, las cuotas de la factura electrónica a crédito ya no incluyen la detracción ni la restan dos veces.
- El depósito masivo del Banco de la Nación deja fuera los comprobantes que ya tienen constancia, y valida también los elegidos a mano (publicados, de la compañía y de la modalidad).
- No se puede registrar dos veces el depósito de una misma detracción.
- El tipo de operación se fija según el código: 1002 recursos hidrobiológicos, 1003 transporte de pasajeros, 1004 transporte de carga; los demás, 1001.
- Corregir a mano el tipo o el porcentaje de detracción recalcula el monto y ya no se pierde; el XML usa esos mismos valores.
- Al registrar el pago de una factura con reparto se propone solo el neto: la detracción se registra con «Registrar depósito».
- Si la cuota mayor no alcanza para separar la detracción, la factura avisa al publicarse en vez de quedar sin separar.
- El número de lote del depósito masivo propone el siguiente correlativo del año.

## 16/09/2026

- Aplicar un contraste antiguo ya no falla con «El código del catálogo 54 debe ser único»: los códigos que ya existen se vinculan y los porcentajes que ya coinciden no se tocan.
- Seis códigos nuevos en el catálogo, tomados del contraste con SUNAT: 007 caña de azúcar (Anexo 1), 011 bienes gravados por renuncia a la exoneración, 016 aceite de pescado, 023 leche, 032 páprika y 041 plomo.
- Contraste del catálogo con la página de SUNAT: botón en el catálogo, historial de contrastes, aplicación manual de las diferencias y acción planificada mensual con actividad cuando cambian.
- Mínimo del Anexo 1 (códigos 001 y 003) actualizado a S/ 2.750, media UIT de 2026.

## 20260827.6 — 14/09/2026

- La app Perú agrupa las detracciones en su propio menú: **Perú ▸ Detracciones**; el catálogo pasa a **Configuración ▸ Tributos SUNAT**.

## 20260827.5 — 27/08/2026

- Con el reparto activo, registrar el depósito ya no da por pagada la deuda con el proveedor.

## 20260815.4 — 18/08/2026

- Depósito masivo de detracciones para el Banco de la Nación, cuenta de detracciones en el contacto y tipo de operación SPOT en la factura.

## 20260719.3 — 19/07/2026

- Bloque propio **Detracciones (SPOT)** en los Ajustes de Perú.

## 20260719.2 — 19/07/2026

- Reparto opcional de la detracción dentro del asiento de la factura.
- Constancia de detracción en el PLE 8.3.

## 20260719.1 — 19/07/2026

- Primera versión: catálogo 54, cálculo en facturas, tipo de operación 1001 y registro del depósito con constancia.
