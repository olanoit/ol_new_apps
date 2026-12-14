Historial de cambios — Planillas Perú - Documentos y bancos (AL)
================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_hr_pe_reports.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261214.6 — 14/12/2026

- Las horas ordinarias de la boleta impresa ya no incluyen las de los feriados no laborados, igual que el .jor de la PLAME.

## 20261214.5 — 14/12/2026

- Liquidación de CTS en PDF para cada trabajador (art. 29 del D.S. 001-97-TR): periodo, remuneración computable, cálculo, banco y cuenta, con la firma del empleador y el cargo del trabajador. Se imprime desde el depósito de CTS exportado.
- El pago masivo de CTS guarda el número de operación del banco, que sale en la liquidación.

## 20261214.4 — 14/12/2026

- Al generar el TXT de CTS con una cuenta sin moneda, el aviso dice qué cuenta hay que completar; antes decía que estaba en otra moneda.

## 20261214.3 — 14/12/2026

- El pago masivo de gratificación y CTS toma la fecha de pago del beneficio si aún no pasó; antes ponía siempre la de hoy.

## 20261214.2 — 14/12/2026

- El botón «Pagos bancarios» aparece al generar el pago aunque algún trabajador quede excluido.

## 20261214.1 — 14/12/2026

- La referencia de los abonos de haberes en el TXT del banco es «Haberes noviembre 2026» (o el rango de días en semanas y quincenas); el nombre de la boleta se cortaba a 40 posiciones y perdía el mes.

## 20261213.1 — 13/12/2026

- La boleta toma sus conceptos y categorías por defecto de los Parámetros principales, igual que la PLAME.

## 20261212.1 — 12/12/2026

- La boleta del personal de sueldo mensual muestra 30 días menos faltas, subsidios y vacaciones (con ingreso o cese en el mes, los días calendario).

## 20261210.8 — 10/12/2026

- «Generar TXT banco» desde la vista de lotes agrupada por estado ya no falla: el pago masivo se crea siempre en borrador.

## 20261210.7 — 10/12/2026

- Los campos del banco y de la cuenta se llaman «Formato de TXT (planillas)» y «Tipo de cuenta (planillas)», para no confundirlos con los de pago a proveedores.

## 20261210.6 — 10/12/2026

- El TXT bancario no se genera sin abonos: antes salía un archivo con solo la cabecera, que el banco rechaza.

## 20261210.5 — 10/12/2026

- BCP: las cuentas registradas con guiones («194-9887183-0-33») salen solo con sus dígitos en los TXT de haberes y CTS; antes la validación las rechazaba.

## 20261210.4 — 10/12/2026

- Trabajadores con CCI en un banco sin diario de pago masivo: se pagan desde el diario elegido en Ajustes ▸ Nómina ▸ «CCI de otros bancos», como permiten los archivos del BCP y de Scotiabank. Sin ese diario siguen fuera del TXT con aviso.

## 20261210.3 — 10/12/2026

- Scotiabank: el TXT de sueldos sale igual al de la macro del banco. La forma de pago se toma de la cuenta de cada trabajador (corriente, ahorros o interbancaria), el concepto de la glosa y el régimen laboral se elige en el pago masivo.
- BCP: la cuenta de cargo del archivo de haberes puede ser corriente o maestra.

## 20261210.2 — 10/12/2026

- Los certificados de trabajo, de 5.ª categoría y la carta de CTS concuerdan con el sexo del trabajador («identificada», «la interesada»).
- El certificado de 5.ª muestra el puesto de trabajo, como la boleta y el certificado de trabajo.

## 20261210.1 — 10/12/2026

- La boleta impresa muestra la remuneración básica con que se calculó, aunque después se edite la ficha del trabajador.

## 20261204.26 — 04/12/2026

- Certificado de trabajo y carta de retiro de CTS: al cambiar de trabajador en el asistente se cargan sus fechas de ingreso y cese y su tratamiento; antes se quedaban las del trabajador anterior.

## 20261204.25 — 04/12/2026

- Boleta: «No laborados» muestra solo faltas y permisos sin goce; las vacaciones y los subsidios ya tienen su columna y antes se contaban también aquí.

## 20261027.24 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261012.23 — 12/10/2026

- Pagos masivos bancarios pasa a Recibos de nómina ▸ Pagos y contabilidad; plantillas de contrato en Configuración ▸ Tipos y plantillas.

## 20261011.22 — 11/10/2026

- Boleta de pago, certificado de trabajo, carta de retiro CTS, certificado de rentas de 5.ª categoría y contrato de trabajo con el formato del comprobante A4 de la suite (al_report_base): encabezado con logo, datos de la compañía y recuadro del documento, tablas en blanco y negro con cabecera gris y pie con la compañía y «Página X de Y».
- La boleta conserva todos sus datos (trabajador, días y horas, suspensiones, ingresos y descuentos enfrentados, neto en letras, aportes del empleador, firmas y nota del D.S. 001-98-TR); el neto va en un recuadro destacado y el periodo en el recuadro del documento.
- Las tablas del cuerpo del contrato (p. ej. la de firmas) ya no salen con bordes fantasma.

## 20261009.21 — 09/10/2026

- Chatter en el pago masivo bancario (TXT): historial de diario, fecha de pago y estado.
- El contador de pagos masivos del lote se llama «N.º de pagos masivos» (ya no repite la etiqueta de la lista).

## 20261008.20 — 08/10/2026

- Pago masivo finalizado: nombre, cuenta de cargo y configuración del banco de solo lectura, como el diario, la fecha y la glosa.

## 20261008.19 — 08/10/2026

- Etiquetas en español: los campos sin etiqueta propia (Activo, Nombre, Compañía, contadores…) y los heredados de Odoo (Creado por, Mensajes, Actividades…) ya no se muestran en inglés.

## 20261008.18 — 08/10/2026

- Los años se muestran sin separador de miles (2026, no 2.026) y no se suman al agrupar.

## 20261008.17 — 08/10/2026

- Cifrado de la boleta y diarios de pago masivo en Ajustes ▸ Nómina ▸ Perú.
- Los asistentes validan en el servidor que lo que reciben sea de su compañía (_check_company_auto y check_company).

## 20261008.16 — 08/10/2026

- Métodos de botón con la convención de Odoo (action_print_certificate, action_print_letter, action_generate_multipayment, action_open_multipayments).

## 20261008.15 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).
- Multicompañía según la guía de Odoo 19: _check_company_auto y check_company en las relaciones; Odoo impide mezclar registros de compañías distintas.
- La compañía es de solo lectura en los formularios y listas: se toma de la compañía activa.

## 20261008.14 — 08/10/2026

- Certificado de quinta: el año se elige de una lista.
- La plantilla de contrato del trabajador pasa a «Planilla PE ▸ Contrato de trabajo»; título en la plantilla; nombre legible en las líneas de pago masivo; estados con insignia.

## 20261007.13 — 07/10/2026

- Opción para cifrar la boleta enviada por correo con el número de documento del trabajador (Parámetros principales ▸ Envío de boletas), como en v18. La impresión no cambia.

## 20261007.12 — 07/10/2026

- El enlace de confirmación de la boleta caduca a los 90 días del envío; reenviar la boleta lo renueva.

## 20261007.11 — 07/10/2026

- Certificado de 5ta: el impuesto a la renta se calcula con la escala progresiva sobre la renta imponible (antes copiaba la retención) y el saldo por regularizar muestra la diferencia real, también con retenciones de otros empleadores.

## 20261007.10 — 07/10/2026

- TXT bancarios: Interbank en dólares ya no multiplica el total de cabecera; los haberes con cuenta de cargo en otra moneda se convierten a la fecha de pago; BBVA CTS usa el tipo de proceso configurado; el checksum de BCP CTS cuenta solo las cuentas del archivo; Scotiabank limpia los nombres antes de ajustarlos, usa el mismo tipo de documento en CTS y valida cuentas de 10 dígitos sin guiones.
- Una boleta con neto negativo (adelanto o préstamo mayor que el ingreso) ya se puede imprimir y enviar.

## 20260925.9 — 27/09/2026

- El TXT bancario solo paga boletas validadas o pagadas, no se puede generar con el lote aún abierto y deja fuera las cuentas en una moneda distinta a la de la cuenta de cargo.
- La cabecera del TXT cuenta solo a los trabajadores que se pagan, así el banco no rechaza el archivo cuando alguien tiene neto cero; generar de nuevo reemplaza el archivo anterior.
- El aviso tras generar los pagos lista también a quienes tienen banco sin diario de pago masivo.
- Generar el TXT, recargar líneas y finalizar quedan para el responsable de nómina.
- El enlace del correo abre una página con el botón «Confirmar recepción»: la boleta ya no se da por recibida solo porque el correo o su antivirus abrieran el enlace.
- Las plantillas de contrato se limpian de código peligroso al guardarlas; los campos {{...}} y los estilos se mantienen. El contrato se imprime solo desde el botón de la ficha.
- El envío masivo de boletas sigue con las demás si una falla.
- Los certificados y la carta de CTS salen con la compañía del trabajador; el certificado de 5ta no muestra renta imponible negativa ni suma boletas en borrador.

## 24/09/2026

- El bloque de contrato de la ficha del trabajador se restringe al personal de nómina.

## 20260827.7 — 27/08/2026

- El TXT de Interbank vuelve a salir con el formato completo de 380 caracteres por línea.

## 20260816.6 — 18/08/2026

- Nueva boleta de pago rediseñada.
- Plantillas de contrato en Configuración ▸ Perú ▸ Documentos y Pagos masivos bancarios al final del menú de Nómina.

## 20260802.4 — 03/08/2026

- Un solo botón de impresión para la boleta en todos los caminos.
- Neto y sobretiempo correctos en regímenes con estructura propia.

## 20260722.3 — 26/07/2026

- TXT bancario desde el lote: neto de la regla configurada y sin error por el número de boleta.

## 20260722.2 — 25/07/2026

- Primera versión en Odoo 19: boleta, certificados, contratos y pago masivo bancario.
