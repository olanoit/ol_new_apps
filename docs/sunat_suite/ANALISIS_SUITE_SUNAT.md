# Análisis: «Suite SUNAT» para Odoo (centro de gestión tributaria)

Fecha: 29/11/2026. Origen: reel de Facebook de la página «ODOO PERÚ»
(autor Javier Ito Ch.), que anuncia una suite comercial compatible con Odoo
Community y Enterprise.

## 1. Qué ofrece la suite anunciada

1. Descarga masiva o individual de XML, CDR y PDF (comprobantes recibidos).
2. Creación automática de facturas de compra desde el XML.
3. Notificaciones de SUNAT (buzón SOL) y SUNAFIL (casilla) dentro de Odoo.
4. Consulta de detracciones, declaraciones y pagos (F. 601, 621, 648, 1662, 1670).
5. Consulta de retenciones y percepciones.
6. Consulta de recibos por honorarios electrónicos.
7. Validación automática del RUC de clientes y proveedores.
8. Centralización de XML, PDF, constancias y documentos tributarios.
9. Varias empresas a la vez.

## 2. Qué ya tenemos (comprobado en el repositorio)

| # | Función | Estado en la suite AL | Dónde |
|---|---|---|---|
| 7 | Validar RUC/DNI | **Hecho** (cascada SUNAT/Decolecta/ApiPerú, padrón reducido, buenos contribuyentes, agentes) | `l10n_pe_vat_sunat` |
| 1/2 (parcial) | Validez del comprobante recibido | **Hecho**: consulta integrada CPE, individual, en lote o al publicar | `al_l10n_pe_cpe_validation` |
| 1 (parcial) | Lista de compras que SUNAT conoce | **Hecho**: propuesta RCE por API SIRE + conciliación con Odoo | `al_l10n_pe_sire` |
| 4 (parcial) | Detracciones | Cálculo, depósito, constancia; no consulta en SUNAT | `al_l10n_pe_detraction` |
| 4 (parcial) | 621 | Cálculo mensual propio; no consulta lo declarado/pagado | `al_l10n_pe_monthly_tax` |
| 5 (parcial) | Retenciones/percepciones | Como agente (emitir, F. 621/697); no consulta de lo que nos retienen en SUNAT | `al_l10n_pe_retention`, `al_l10n_pe_perception` |
| 6 (parcial) | RHE | Retención 4.ª, .4ta PLAME, certificado; no descarga de SUNAT | `al_l10n_pe_fourth_category` |
| 8 | Centralizar documentos | Adjuntos nativos; Documents en EE | nativo |
| 9 | Multiempresa | Nativo (credenciales por compañía en SIRE) | nativo |

**Importación de XML nativa**: `account_edi_ubl_cii` reconoce el XML peruano
(`UBLVersionID` 2.1) y lo lee con el decodificador genérico
`account.edi.xml.ubl_21` (`addons/account_edi_ubl_cii/models/account_move.py:251`).
Ni `l10n_pe_edi` ni `ee19` traen decodificador peruano. Hay que medir con XML
reales qué se pierde; lo esperable: tipo de documento (`InvoiceTypeCode` →
`l10n_latam_document_type_id`), serie-número, códigos de tributo SUNAT
(1000/1016/2000/9995-9998/7152), detracción, percepción, ICBPER, anticipos,
gratuitas y notas de crédito/débito con su documento de referencia.

## 3. Canales técnicos para lo que falta

| Función | Canal oficial con API | Alternativa |
|---|---|---|
| Lista de recibidos | **Sí**: SIRE RCE (ya integrado) | — |
| XML/CDR/PDF de recibidos | **No encontramos API oficial documentada** | (a) correo: el emisor está obligado a entregar el XML al adquirente → alias de correo del diario de compras (nativo); (b) proveedor intermediario (json.pe, IntegraCPE, Perunio…) con clave SOL principal; (c) robot del portal SOL |
| Buzón SOL / casilla SUNAFIL | **No** | Robot del portal SOL; o leer los «Avisos electrónicos» que SUNAT manda al correo (solo avisa, no trae el documento) |
| Declaraciones y pagos (601, 621, 648, 1662, 1670) | **No** | Robot del portal SOL (consulta de declaraciones y pagos) |
| Constancias de detracción | **No** (el BN las publica por SOL) | Robot del portal SOL |
| RHE recibidos | **No** (no están en el RCE) | Robot del portal SOL |
| Retenciones/percepciones recibidas | Por verificar si la consulta integrada acepta tipos 20/40 | Robot del portal SOL |

Conclusión técnica: casi todo lo que la suite anuncia y nosotros no tenemos
depende de automatizar el portal SOL o de un intermediario. Eso implica:

- guardar la **clave SOL principal** (no la secundaria de SIRE) → riesgo alto
  si se filtra; exige cifrado y un usuario secundario con el mínimo de perfiles
  donde se pueda;
- fragilidad: cada cambio de pantalla de SUNAT rompe el robot;
- no se puede pasar captcha ni controles anti-bot: si SUNAT los pone en una
  pantalla, esa función se cae;
- términos de uso de SOL: hay que revisarlos antes de comprometer el producto.

## 4. Propuesta por fases

### Fase A — riesgo bajo, solo canales oficiales (HECHA el 29/11/2026)

Implementada en `OL-INVOICING/al_l10n_pe_edi_purchase_import` (lector,
controles, ZIP/CDR, validación) y el puente auto-instalable
`OL-INVOICING/al_l10n_pe_edi_purchase_import_sire` (botón «Pedir XML a
proveedores» en el periodo del RCE, con una actividad por proveedor). Pruebas
en `test_pe_demo`: 10 + 2. Documentación: `mkdocs/content/applications/finance/
fiscal_localizations/peru/purchase_xml_import.md`. Pendiente: probar con XML
reales de proveedores (cada emisor/OSE arma el XML a su manera).

Diseño original:

1. **Decodificador UBL peruano** que extiende `account.edi.xml.ubl_21` (con
   `super()`), elegido por `CustomizationID` 2.0 + emisor con RUC: tipo de
   documento, serie-número, tributos SUNAT → impuestos de la compañía,
   detracción (código, % y cuenta del catálogo 54 de `al_l10n_pe_detraction`),
   percepción, ICBPER, gratuitas, anticipos, NC/ND con su origen. También el
   ZIP del emisor (XML + CDR) y el CDR adjunto.
2. **Ingreso por correo**: alias del diario de compras (nativo) +
   regla para leer el ZIP/XML y descartar el duplicado (mismo RUC-tipo-serie-número).
3. **Al crear desde XML**: validar en SUNAT con `al_l10n_pe_cpe_validation`
   (ya existe) y crear el proveedor con `l10n_pe_vat_sunat` si no existe.
4. **Cruce con SIRE**: en la propuesta RCE, marcar los comprobantes que SUNAT
   conoce y que no están en Odoo → actividad «pedir XML al proveedor».

Valor: cubre las funciones 1 (por la vía legal del correo), 2, 7 y 8 sin
guardar la clave SOL principal.

### Fase B — descarga del XML desde SUNAT (HECHA, experimental)

Revisión de la competencia (30/11/2026): la descarga del XML de un
comprobante recibido usa la API de SUNAT `consultacpe` en
`api-cpe.sunat.gob.pe`, sin intermediario. Lo confirmado en código abierto:
el token es el OAuth2 del SIRE (`clientessol`, grant `password`) con el scope
`https://api-cpe.sunat.gob.pe`, y la aplicación necesita el recurso
`consultacpe` habilitado. **La ruta exacta no está publicada**: el único
proveedor que la describe la vende.

Implementado en `al_l10n_pe_edi_purchase_import_sire` (20261130.1):

- botón **Descargar XML de SUNAT** en el periodo del RCE (líneas «Solo en
  SIRE», de 10 en 10, con estado por línea) y en la factura de proveedor;
- ruta en el parámetro del sistema
  `al_l10n_pe_edi_purchase_import_sire.consultacpe_url` (por defecto
  `…/consultacpe/comprobantes/{emisor}-{tipo}-{serie}-{numero}-{origen}/02`),
  solo hacia `*.sunat.gob.pe`;
- respuesta binaria o en base64 dentro de un JSON, ZIP (XML + CDR) o XML;
  reintento ante el 500 intermitente;
- probado con SUNAT simulado (7 pruebas).

**Pendiente:** confirmar la ruta, el `origen` y el formato con las
credenciales de una compañía real, con `sondeo_consultacpe.py` (solo
consultas GET). Si difieren, se cambia el parámetro o `_l10n_pe_cpe_files`.

Alternativa si el servicio no se confirma: un intermediario de pago (json.pe,
`POST /sunat/xml`, respuesta `data.xml_base64`) detrás de la misma interfaz.

### Fase C — robot del portal SOL (solo con decisión expresa)

Buzón SOL, casilla SUNAFIL, declaraciones y pagos, constancias de detracción,
RHE recibidos. Requiere decisión de producto (riesgo legal y de
mantenimiento), servicio aparte del Odoo (no dentro del worker HTTP) y prueba
con una empresa real.

## 5. Alternativas descartadas

- Copiar o adaptar la suite anunciada: es comercial y de terceros; aplica el
  criterio de implementación limpia (`tecport-clean-room`).
- Esperar a Odoo: ni la 19 ni la 20 (ee19) traen decodificador peruano ni
  integración con SOL.
- OCA: no hay módulo peruano equivalente en `OL-THIRD-PARTY`.

## 6. Decisiones pendientes

1. ¿Arrancamos con la fase A?
2. ¿Se acepta guardar la clave SOL principal (fases B/C) y con qué proveedor?
3. XML reales de proveedores (factura, boleta, NC, ND, con detracción,
   percepción y anticipo) para las pruebas, sin datos de clientes en el repo.
