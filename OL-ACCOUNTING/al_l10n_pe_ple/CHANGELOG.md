Historial de cambios — PE - Libros Electrónicos PLE (AL)
========================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_ple.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261212.3 — 12/12/2026

- DAM y DSI (tipos 50-54): los otros derechos ya forman parte de la base del IGV (art. 20 de la ley) y no se repiten como adquisición no gravada; el total es base + IGV.

## 20261212.2 — 12/12/2026

- El año del asistente de exportación se muestra sin separador de miles (2026 y no 2,026).

## 20261212.1 — 12/12/2026

- Tipo de plan de cuentas del PLE por defecto 1 (Plan Contable General Empresarial): el 5.3 ya no sale con plan «00».

## 20261208.6 — 08/12/2026

- PLE 7.1: el estado del activo (tabla 19) es por defecto 9 «resto de activos». Antes salía 1 «en desuso» para todos; la actualización pasa a 9 los activos que tenían 1. El campo es ahora una lista con los tres valores.

## 20261208.5 — 08/12/2026

- Las listas del libro 10 muestran el ejercicio sin separador de miles.

## 20261208.4 — 08/12/2026

- El código de agrupamiento del 10.3 se elige de la tabla 21 de SUNAT (proceso productivo, línea de producción, producto, proyecto, otros) y el asistente propone «proceso productivo».

## 20261208.3 — 08/12/2026

- El año se muestra sin separador de miles (2026, no 2,026): la opción de Odoo 19 es enable_formatting.

## 20261208.2 — 08/12/2026

- El asistente muestra el ejercicio sin separador de miles y la lista del 3.19 invita a proponerlo desde la contabilidad.

## 20261208.1 — 08/12/2026

- Proponer desde la contabilidad: el 10.1, el 10.2 y el 10.3 se calculan con los saldos contables según prefijos de cuenta configurables en Ajustes (gana el más largo), y el 3.19 arma los rubros 4D01 y 4D02 con las cuentas 50 a 59 y el resultado del ejercicio. Los valores quedan editables antes de exportar.

## 20261027.27 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261012.26 — 12/10/2026

- Menús en Perú ▸ SUNAT ▸ Libros PLE (con los formatos 10.1 a 10.4 en la misma sección) y Libros PLE nativos.

## 20261012.25 — 12/10/2026

- Las notas cuyo original no está en Odoo toman los datos escritos en «Comprobante modificado» (8.4 y 14.4) y ya no bloquean el TXT.
- Los informes PLE de Odoo reciben el comprobante con CDR rechazado como anulado (importe cero, nota 4 del anexo 2 de la R.S. 112-2021/SUNAT) en lugar de marcarlo como error.
- DAM y DSI (tipos 50-54) numeradas aduana-año-régimen-número: el 8.4 lleva la aduana en el campo 8, el año de la DAM (del número) en el 9 y el número en el 10; el total es base + IGV + otros derechos, sin la cuenta puente del valor en aduana (el campo 21 ya no sale negativo).

## 20261011.24 — 11/10/2026

- RCE 8.1/8.4: las retenciones de la liquidación de compra (IGV y renta, al_l10n_pe_edi_purchase_settlement) no reducen el importe total del comprobante, como ya pasaba con la retención del IGV.

## 20261009.23 — 09/10/2026

- Etiqueta más corta en el activo: «Doc. de autorización» del cambio de método de depreciación.

## 20261008.22 — 08/10/2026

- Tipo de operación (tabla 12) y consignación de la transferencia en el grupo Libros electrónicos (PLE) de la página Logística PE.

## 20261008.21 — 08/10/2026

- Etiquetas en español: campos propios sin texto (Compañía, Moneda, Nombre del archivo…) y campos heredados (creado por, seguidores, actividades) traducidos con su i18n/es.po.

## 20261008.20 — 08/10/2026

- Los años se muestran sin separador de miles (2026, no 2.026) y no se suman al agrupar.

## 20261008.19 — 08/10/2026

- Los libros son del RUC: desde una sucursal el nombre del archivo y la cabecera llevan el RUC de la raíz, y retenciones 4.1, consignaciones, costos, inversiones 3.8, activos 3.9/7.1 y patrimonio 3.19 recogen lo de toda la compañía (raíz y sucursales), como ya hacían el diario y los registros de compras y ventas.

## 20261008.18 — 08/10/2026

- Los asistentes validan en el servidor que lo que reciben sea de su compañía (_check_company_auto y check_company).

## 20261008.17 — 08/10/2026

- Libros simplificados del RUC: las sucursales usan el valor de su raíz.
- Ajustes por compañía con el ícono de Odoo «valores por compañía» (company_dependent).

## 20261008.16 — 08/10/2026

- Botones XLSX 12.1/13.1 del asistente de inventario con la convención de Odoo (action_export_xlsx_12_1 / _13_1).

## 20261008.15 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).
- Multicompañía según la guía de Odoo 19: _check_company_auto y check_company en las relaciones; Odoo impide mezclar registros de compañías distintas.
- La compañía es de solo lectura en los formularios y listas: se toma de la compañía activa.

## 20261007.14 — 07/10/2026

- Los datos del RCE (clasificación y estado), la importación y no domiciliados de l10n_pe_reports y el tipo de transacción de los asientos pasan a «Contabilidad PE ▸ Registros electrónicos».

## 20261007.13 — 07/10/2026

- RVIE 14.4: una nota de crédito o débito de venta sin el comprobante que modifica (campos 29-32) bloquea el TXT con la lista de notas a corregir, como ya hacía el RCE 8.4 con las de compra; las anuladas no bloquean (van en cero).

## 20261007.12 — 07/10/2026

- RVIE 14.4: un comprobante con CDR rechazado por SUNAT (códigos 2000-3999) se anota en cero, como los anulados (nota 4 del anexo 2 de la RS 112-2021). En Odoo 19 sigue publicado y «por enviar», así que antes iba con sus importes; las excepciones 0100-1999 (no recibido, se reenvía) no cuentan como rechazo.

## 20261007.11 — 07/10/2026

- Corregido: el registro de compras (8.4 y 8.5) y el de ventas (14.4) informaban los comprobantes en dólares con los importes en dólares. Ahora van en soles, con la moneda y el tipo de cambio aparte, como los declara la contabilidad real (13 223,10 USD se informan como 46 214,73 con T.C. 3,495).

## 20261007.10 — 07/10/2026

- Libros del asistente (retenciones, consignaciones, simplificados, activos, costos y libro 3): cada línea del TXT cierra con «|», como los archivos del PLE; antes el validador podía rechazarlos.
- Registro de compras 8.4: ya no incluye comprobantes anulados (la norma lo prohíbe); el ISC de un ítem gravado va en la base imponible; IVAP, exportación y líneas sin impuesto se informan, y los campos 15-24 suman el total. 8.5: valor de la adquisición completo y convenio con dos dígitos.
- Ventas 14.4: una línea gratuita ya no infla la base gravada y la retención del 3 % ya no reduce el total. Compras y ventas con el RUC de la compañía principal también desde una sucursal.
- Simplificados y consignaciones: sucursales incluidas; proveedor con tipo «VAT» genérico informado como RUC o DNI y con el nombre de la empresa; estado 0 sin crédito fiscal; vencimiento solo en recibos de servicios públicos; prefijo A/C en apertura y cierre; consignaciones con hora de Perú y saldos iniciales sin movimientos. Plan de cuentas 5.4 con la tabla 17 configurada.
- Activos y libro 3: los activos cerrados y archivados ya no desaparecen del 7.1 ni del 3.9; código de cuenta correcto aunque la compañía activa sea otra; depreciación importada y fecha de inicio de uso corregidas; porcentaje máximo 100; 7.3 y 7.4 validan catálogo, cuotas y monto; no se repiten filas del 10.3 ni del 3.19.
- Excel de revisión: importes como número, archivos de los libros nativos con extensión .xlsx y encabezados con el nombre real del campo.
- El TXT del 8.4 se bloquea si hay notas de crédito o débito sin enlazar al comprobante que modifican (SUNAT las rechazaría) y lista cuáles son; el Excel de revisión se sigue generando para encontrarlas.

## 20261007.9 — 07/10/2026

- Corregido: el TXT del RCE 8.4 salía con 41 campos y el anexo 8 pide 37 (los campos 38 a 41 no van en el archivo); el Excel de revisión los sigue mostrando.
- Tipo de cambio de compras y ventas desde la tasa de la factura y, en notas de crédito y débito, el del documento modificado (antes se calculaba dividiendo totales).
- Las sucursales se incluyen en los libros de la compañía y sus importes por grupo de impuestos ya no salen en cero.
- La base imponible ya no incluye el ISC; el 8.3 y el 14.2 separan gravado, exonerado e inafecto; el 14.2 informa los anulados (estado 2) y lleva T.C. 1.000 en soles; el 8.3 marca estado 6 o 7 para comprobantes de periodos anteriores.
- Las notas de débito informan el documento que modifican en el 8.3/14.2, el 5.4 ya no mezcla cuentas de otras compañías y el campo 31 del 8.4 lleva la aduana del documento modificado.

## 20260828.8 — 27/09/2026

- El RCE 8.4 ya no incluye los comprobantes del 8.5 (tipo 00) ni los recibos por honorarios (02).
- El RCE toma el periodo por la fecha contable: una factura recibida tarde va al mes en que se anota.
- Los borradores cancelados que nunca se emitieron no aparecen en el RCE ni en el RVIE; solo cuentan los diarios que usan documentos.
- La línea de título de los informes RCE 8.4, 8.5 y RVIE 14.4 ya no muestra los importes de una factura.
- Compras y ventas simplificados (8.3 y 14.2): los importes de facturas en moneda extranjera salen en soles, como el resto del libro.
- El Diario Simplificado (5.2) no genera filas por las subsecciones de la factura.
- La clasificación RCE solo se propone en facturas de proveedor en borrador: cambiar la del producto ya no reescribe lo publicado.
- Cada compañía ve únicamente sus registros de captura (4.1, 3.8, 3.19 y Libro 10).
- El Excel del RCE/RVIE se descarga con extensión .xlsx.
- Consignaciones (9.1/9.2) y Compras Simplificado (8.3): la serie y el número del comprobante salen del número de documento, no del nombre interno ni de la referencia libre.

## 17/09/2026

- Excel de revisión en todos los libros PLE: botones XLSX junto a los TXT de la localización oficial (1.1, 1.2, 5.1, 5.3, 6.1, Libro 3 y 12.1 / 13.1), con el formato del resto del módulo.
- Encabezados tomados del Anexo 2 oficial de SUNAT, que acompaña al módulo junto con la nomenclatura de los archivos.
- La fila de encabezados del Excel crece cuando el nombre del campo es largo.

## 20260828.6 — 14/09/2026

- Registro de Activos Fijos (PLE 7.1) en pantalla, con botones TXT 7.1, XLSX 7.1, TXT 7.3 y TXT 7.4.
- La depreciación del 7.1 ya no suma los asientos de baja o venta; los activos dados de baja salen del registro.

## 20260828.5 — 28/08/2026

- La ficha del producto vuelve a abrirse con el campo Clasificación RCE.

## 20260815.4 — 18/08/2026

- RCE 8.4 y 8.5 y RVIE 14.4 con la estructura oficial, extraídos sin el error de base de datos.
- Clasificación y estado RCE en productos y facturas de proveedor.
- Botón XLSX en los informes del RCE y del RVIE.

## 20260719.3 — 19/07/2026

- Excel de revisión por formato y sección propia en Ajustes ▸ Perú.

## 20260718.1 — 19/07/2026

- Libros 7, 4.1, 9, 3.8/3.9/3.19/3.23, 10 y simplificados en la app Perú, con guía funcional y datos de demostración.
