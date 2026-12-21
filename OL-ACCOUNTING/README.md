OL-ACCOUNTING
=============

**Contabilidad y tributación peruana.**

Para qué es esta carpeta
------------------------

Localización contable y tributaria de Perú sobre Odoo 19: la app **Perú**, plan de cuentas y destinos, numeración de asientos, medios de pago SUNAT, letras, tipo de cambio de compra y venta, detracciones (SPOT), retenciones de IGV, cierre y revaluación por diferencia de cambio, estados financieros, libros electrónicos (PLE) y registros SIRE.

Qué va aquí
-----------

- La app **Perú** (`al_account_base`) y lo que cuelga de ella: configuración contable, catálogos y menús fiscales.
- Obligaciones tributarias: detracciones, retenciones, PLE, SIRE y padrón SUNAT de contactos.
- Tipo de cambio, cierre de diferencia de cambio, revaluación multimoneda y reportes financieros.

Qué no va aquí
--------------

- Representación impresa y documentos electrónicos (factura, boleta, guía) → `OL-INVOICING/`.
- Planillas, aunque generen asientos contables → `OL-PAYROLL/`.
- Comprobantes emitidos desde el TPV → `OL-POS/`.

Módulos disponibles
-------------------

Tabla generada desde los manifiestos con `python3 scripts/gen_addons_table.py`
(no editar a mano).

[//]: # (addons)
módulo | versión | licencia | resumen
--- | --- | --- | ---
[al_account_base](al_account_base/) | 20261217.1 | OPL-1 | Personalizaciones genéricas de la localización contable peruana: glosa en asientos/líneas, menú "Perú" y utilidades compartidas.
[al_account_destinations](al_account_destinations/) | 20261103.14 | OPL-1 | Genera automáticamente el asiento de destino (clase 6 a 9 o viceversa) según los porcentajes configurados por cuenta.
[al_account_move_name_sequence](al_account_move_name_sequence/) | 20261027.14 | OPL-1 | Secuencia ir.sequence OPCIONAL por diario para controlar la numeración (serie-correlativo SUNAT) de los comprobantes.
[al_account_payments](al_account_payments/) | 20261027.11 | OPL-1 | Medio de pago SUNAT (catálogo 1) y número de operación bancaria en pagos y en el asistente de registro de pagos.
[al_l10n_pe_account_letter](al_l10n_pe_account_letter/) | 20261209.7 | OPL-1 | Canje, refinanciación y gestión de letras de cambio para clientes y proveedores (Perú).
[al_l10n_pe_bank_collection](al_l10n_pe_bank_collection/) | 20261027.8 | OPL-1 | Recaudación por ventanilla, agentes y banca por internet: archivo de deudores para el banco, importación de la respuesta, pagos y conciliación automática. Formatos BCP (CREP), BBVA y Scotiabank incluidos y configurables.
[al_l10n_pe_bank_guarantee](al_l10n_pe_bank_guarantee/) | 20261208.1 | OPL-1 | Cartas fianza emitidas por el banco a pedido de la empresa y recibidas de terceros: vigencia, renovación, liberación y ejecución, comisión, línea de crédito, cuentas de orden y avisos (plazo del art. 1898 del Código Civil).
[al_l10n_pe_bank_loan](al_l10n_pe_bank_loan/) | 20261027.2 | OPL-1 | Préstamos y pagarés con cronograma francés, alemán o al vencimiento (TEA, gracia, desgravamen y comisiones): desembolso, devengo mensual, pago de cuotas, prepago, TCEA, porción corriente y uso de la línea de crédito.
[al_l10n_pe_bank_statement_import](al_l10n_pe_bank_statement_import/) | 20261027.2 | OPL-1 | Importa los extractos que descargan los bancos peruanos (Excel, Excel en HTML, CSV o TXT) sin mapear columnas: reconoce la tabla por sus encabezados.
[al_l10n_pe_batch_payment](al_l10n_pe_batch_payment/) | 20261210.5 | OPL-1 | Lotes de pago a proveedores con el archivo TXT de BCP, BBVA, Interbank, Scotiabank y Banco de la Nación: cuenta o CCI del proveedor, controles y totales del archivo.
[al_l10n_pe_cash_closing](al_l10n_pe_cash_closing/) | 20261209.2 | OPL-1 | Cierre diario de cada caja: saldo según libros, cobros y pagos por medio de pago, arqueo por denominación, asiento del faltante o sobrante y bloqueo del día cerrado.
[al_l10n_pe_cash_forecast](al_l10n_pe_cash_forecast/) | 20261208.1 | OPL-1 | Proyección de cobros y pagos por semana o mes desde los saldos de bancos, las cuentas por cobrar y por pagar, cheques, depósitos a plazo y partidas manuales, con escenario editable y comparación con lo real.
[al_l10n_pe_cash_fund](al_l10n_pe_cash_fund/) | 20261212.1 | OPL-1 | Entregas a rendir y cajas chicas a cargo de un responsable: aprobación, entrega, rendición con comprobantes y planilla de movilidad, devolución, reembolso o reposición, con sus asientos.
[al_l10n_pe_cash_fund_expense](al_l10n_pe_cash_fund_expense/) | 20261027.2 | OPL-1 | Gastos pagados con una caja chica o entrega a rendir: cada gasto es la factura de su proveedor con su tipo y número de comprobante, y la rendición del fondo la paga.
[al_l10n_pe_check](al_l10n_pe_check/) | 20261209.4 | OPL-1 | Cartera de cheques de terceros y cheques propios sobre el módulo nativo de Odoo: diarios y cuentas del PCGE, emisor con RUC o DNI y plazo de presentación de la Ley de Títulos Valores.
[al_l10n_pe_check_printing](al_l10n_pe_check_printing/) | 20261027.2 | OPL-1 | Imprime los cheques propios sobre la hoja de la chequera del banco, con un formato calibrable por diario: fecha, beneficiario e importe en números y en letras.
[al_l10n_pe_collection](al_l10n_pe_collection/) | 20261221.15 | OPL-1 | Gestión de cobranza: cartera por gestor, gestiones, compromisos de pago, reclamos, cobranza judicial, calificación de riesgo, bloqueo de crédito, intereses, provisión de cobranza dudosa, centrales de riesgo, proyección, metas y estado de cuenta.
[al_l10n_pe_collection_sale](al_l10n_pe_collection_sale/) | 20261027.2 | OPL-1 | No deja confirmar pedidos de venta de clientes con bloqueo de crédito por mora y lo advierte en el pedido.
[al_l10n_pe_cpe_validation](al_l10n_pe_cpe_validation/) | 20261212.1 | OPL-1 | Consulta integrada de comprobantes de pago de SUNAT para las facturas de proveedor: de una en una, en lote o al publicar, con aviso o bloqueo.
[al_l10n_pe_currency](al_l10n_pe_currency/) | 20261027.16 | OPL-1 | Tipo de cambio SUNAT (compra/venta) para USD/PEN desde cuatro fuentes —SUNAT, BCRP, Decolecta y apis.net.pe—, con actualización diaria, registro manual coherente y visualización del T.C. aplicado en facturas en moneda extranjera.
[al_l10n_pe_dashboard](al_l10n_pe_dashboard/) | 20261208.1 | OPL-1 | Tablero de la app Perú: ventas, compras e IGV, comprobantes electrónicos, detracciones, retenciones, percepciones, tesorería y declaraciones.
[al_l10n_pe_detraction](al_l10n_pe_detraction/) | 20261218.1 | OPL-1 | Detracciones SUNAT (SPOT): catálogo 54 administrable con porcentajes y montos mínimos, cálculo automático en facturas, depósito/constancia y enlace con el PLE 8.1.
[al_l10n_pe_exchange_closure](al_l10n_pe_exchange_closure/) | 20261210.1 | OPL-1 | Ajuste mensual por diferencia de cambio de las partidas monetarias en moneda extranjera: T.C. compra para activos y T.C. venta para pasivos (art. 61 LIR / art. 34 Reglamento).
[al_l10n_pe_factoring](al_l10n_pe_factoring/) | 20261209.1 | OPL-1 | Cesión de facturas a un factor con y sin recurso: asientos de cesión, desembolso, devengo de intereses, cobro del factor y recompra, con cuentas del PCGE configurables.
[al_l10n_pe_financial_reports](al_l10n_pe_financial_reports/) | 20261212.1 | OPL-1 | Estados financieros peruanos sobre el motor de informes de Odoo: 3.19, hoja de trabajo (formatos 1 y 2), cierre del ejercicio con la cascada de la clase 8 y EEFF por centro de costo.
[al_l10n_pe_financing](al_l10n_pe_financing/) | 20261221.4 | OPL-1 | Ventas a plazos con interés compensatorio: planes de cuotas, cronograma, TCEA, hoja resumen, notas de débito de intereses y cobro con pago anticipado.
[al_l10n_pe_fourth_category](al_l10n_pe_fourth_category/) | 20261212.1 | OPL-1 | Recibos por honorarios: retención del 8 % sobre el tope, suspensión (Formulario 1609), reporte y archivo .4ta para la PLAME y certificado anual.
[al_l10n_pe_import_dua](al_l10n_pe_import_dua/) | 20261209.3 | OPL-1 | La DUA (tipo 50) como documento de compra: IGV e IPM con crédito fiscal, derechos aduaneros, percepción aduanera y costos en destino del producto.
[al_l10n_pe_itf](al_l10n_pe_itf/) | 20261208.1 | OPL-1 | Impuesto a las Transacciones Financieras (0,005 %) registrado al confirmar los pagos y cobros de los diarios bancarios afectos.
[al_l10n_pe_lease](al_l10n_pe_lease/) | 20261210.1 | OPL-1 | Contratos de alquiler como arrendatario según NIIF 16: pasivo a valor presente, derecho de uso con su depreciación, cuotas del arrendador, remedición, terminación anticipada, contratos en dólares e impuesto diferido.
[al_l10n_pe_monthly_tax](al_l10n_pe_monthly_tax/) | 20261208.1 | OPL-1 | Régimen tributario, pago a cuenta del impuesto a la renta y resumen del Formulario Virtual 621 con saldo a favor, percepciones y retenciones.
[al_l10n_pe_multicurrency_revaluation](al_l10n_pe_multicurrency_revaluation/) | 20261027.7 | OPL-1 | Revalúa cada cuenta con el tipo de cambio SUNAT de compra o de venta en el informe de ganancias/pérdidas de moneda no realizadas, y muestra el T.C. aplicado en cada línea.
[al_l10n_pe_payment_application](al_l10n_pe_payment_application/) | 20261027.3 | OPL-1 | Anticipos de clientes (122) y a proveedores (422) como pagos, su aplicación a facturas, compensaciones entre cuentas por cobrar y por pagar y control de anticipos pendientes.
[al_l10n_pe_payment_multi](al_l10n_pe_payment_multi/) | 20261027.3 | OPL-1 | Un solo pago o cobro bancario que cancela documentos de varios socios, entrega anticipos y registra otros pagos sin comprobante.
[al_l10n_pe_payment_receipt](al_l10n_pe_payment_receipt/) | 20261210.1 | OPL-1 | Recibo de ingreso y comprobante de egreso numerados con serie propia por diario, con el detalle de lo pagado, el monto en letras y las firmas.
[al_l10n_pe_payment_term_currency](al_l10n_pe_payment_term_currency/) | 20261027.2 | OPL-1 | Plazos de pago con cuotas de importe fijo en soles que se convierten al tipo de cambio de la factura cuando esta es en dólares u otra moneda.
[al_l10n_pe_perception](al_l10n_pe_perception/) | 20261212.1 | OPL-1 | Régimen de percepciones del IGV: comprobante de percepción electrónico (tipo 40) como agente, percepciones que nos cobran para el F.V. 621 y resumen del F.V. 697.
[al_l10n_pe_ple](al_l10n_pe_ple/) | 20261212.3 | OPL-1 | Completa los libros electrónicos PLE de SUNAT no cubiertos por la localización oficial: Libro 7 (Activos Fijos), 4.1 (Retenciones LIR), 9.1/9.2 (Consignaciones), complementos del Libro 3 (3.8/3.9/3.19/3.23), Libro 10 (Costos) y formatos simplificados (5.2/5.4, 8.3, 14.2). Corrige además el RCE 8.4 y 8.5 del SIRE.
[al_l10n_pe_report_preview](al_l10n_pe_report_preview/) | 20261126.1 | OPL-1 | Muestra en Ajustes ▸ Perú la opción de abrir los reportes PDF en el navegador, además de en Ajustes generales.
[al_l10n_pe_retention](al_l10n_pe_retention/) | 20261212.1 | OPL-1 | Régimen de Retenciones del IGV (R.S. 037-2002/SUNAT): agente de retención, aplicabilidad con excepciones y retención del 3% en el pago sobre el marco nativo.
[al_l10n_pe_sire](al_l10n_pe_sire/) | 20261212.2 | OPL-1 | Conciliación con el Sistema Integrado de Registros Electrónicos de SUNAT
[al_l10n_pe_term_deposit](al_l10n_pe_term_deposit/) | 20261209.1 | OPL-1 | Depósitos a plazo, fondos en garantía y depósitos en garantía entregados: apertura, devengo mensual de intereses (TEA), vencimiento, cancelación, renovación y liberación con sus asientos.
[al_l10n_pe_treasury](al_l10n_pe_treasury/) | 20261210.1 | OPL-1 | Aplicación de tesorería para Perú: posición diaria de bancos y cajas, programación y aprobación de pagos, transferencias entre cuentas propias, compra y venta de moneda extranjera con T.C. pactado, líneas de crédito y control de bancarización.
[al_l10n_pe_treasury_batch_payment](al_l10n_pe_treasury_batch_payment/) | 20261210.1 | OPL-1 | Al pagar una programación de Tesorería con el método «archivo TXT del banco», sus pagos quedan agrupados en un lote listo para generar el archivo.
[al_payment_culqi](al_payment_culqi/) | 20261027.4 | OPL-1 | Culqi como proveedor de pago de Odoo: tarjetas y Yape con Checkout Custom, autenticación 3DS y devoluciones totales o parciales.
[al_payment_izipay](al_payment_izipay/) | 20261027.4 | OPL-1 | Izipay como proveedor de pago de Odoo: formulario emergente de Izipay con tarjetas y cuotas, confirmación por IPN firmada, anulaciones y devoluciones.
[al_payment_niubiz](al_payment_niubiz/) | 20261027.5 | OPL-1 | Niubiz Checkout All-In-One como proveedor de pago: tarjetas, Yape, Plin, Cuotéalo BCP y PagoEfectivo, con anulación y devoluciones.
[al_payment_pagoefectivo](al_payment_pagoefectivo/) | 20261027.3 | OPL-1 | PagoEfectivo como proveedor de pago de Odoo: código de pago (CIP) para pagar en efectivo en agentes y bodegas o desde la banca, confirmado por notificación firmada.
[l10n_pe_vat_sunat](l10n_pe_vat_sunat/) | 20261212.1 | OPL-1 | Consulta y actualización automática de datos de RUC y DNI desde el portal SUNAT, ApiPerú, Apis.net.pe y JSON-PE. Padrón de buenos contribuyentes y agentes de retención con caché diaria.
[//]: # (end addons)
