Historial de cambios — Planillas Perú - Núcleo (AL)
===================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_hr_pe.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261214.3 — 14/12/2026

- El .jor de la PLAME declara como horas ordinarias solo las laboradas: las horas de los feriados no laborados ya no se suman (los días laborados no cambian).

## 20261214.2 — 14/12/2026

- El «Costo total» de los periodos de nómina suma los ingresos y los aportes del empleador; antes mostraba solo los aportes y salía menor que el neto. Se recalcula también en los meses cerrados.

## 20261214.1 — 14/12/2026

- El importe en letras termina en «UNO» y no en «UN»: OCHOCIENTOS SETENTA Y UNO CON 60/100.

## 20261213.4 — 13/12/2026

- Las exportaciones PLAME (.jor) ya no exigen la pestaña Boleta de los Parámetros principales: si está vacía usan los conceptos y categorías de al_hr_pe, los mismos que la boleta impresa.

## 20261213.3 — 13/12/2026

- El periodo de nómina creado desde el diálogo de Odoo 20 toma solo el periodo PLAME que contiene sus fechas; el diálogo no lo pide y sin él no salían la PLAME ni los beneficios del mes.

## 20261213.2 — 13/12/2026

- El periodo de nómina nuevo propone la estructura BASE. En Odoo 20 se propone la primera estructura del país y, como todas tenían la misma secuencia, podía salir Construcción civil o Adelanto quincenal.

## 20261213.1 — 13/12/2026

- Los periodos de nómina vuelven a mostrar su «Bruto» y su «Neto»: en Odoo 20 salían en S/ 0.00 porque los totales de las boletas cerradas se rellenaron sin recalcular los del lote. Una migración corrige los periodos existentes.

## 20261211.1 — 11/12/2026

- El tipo de estructura «Mensual» es propio del módulo. En Odoo 20 la nómina archiva su tipo «Employee», que se usaba como «Mensual», y con eso desaparecía al crear contratos y la boleta suelta no proponía la estructura BASE. Una migración pasa al tipo nuevo los contratos y las estructuras, y la boleta suelta propone BASE.

## 20261210.1 — 10/12/2026

- La boleta guarda al calcularse la remuneración básica pactada de la versión del contrato.

## 20261205.47 — 05/12/2026

- La cuenta CTS sigue al contacto de trabajo cuando este cambia (por ejemplo, al darle un usuario al trabajador), como Odoo hace con las cuentas de sueldo, y queda pendiente de validar. Una migración pasa al contacto actual las cuentas CTS que quedaron en uno anterior.

## 20261205.46 — 05/12/2026

- El contacto de trabajo del trabajador lleva su tipo y número de documento, y los sigue al cambiarlos. Lo piden el archivo de pagos del banco y el comprobante de pago; antes el contacto solo tenía el nombre. Al actualizar se completan los contactos existentes.

## 20261204.45 — 04/12/2026

- PLAME .jor: declara las horas reales de los días laborados (en la jornada de 45 h el sábado tiene 5 h); antes multiplicaba los días por las horas por día y declaraba de más.

## 20261204.44 — 04/12/2026

- AFPnet: si «R.S. Ingresos afectos AFP» de Parámetros principales está vacío, la remuneración asegurable sale de la base AAFP de la boleta (antes salía en 0).

## 20261203.43 — 03/12/2026

- EsSalud y EPS: la base mínima es proporcional a los días no subsidiados del mes; con el mes completo subsidiado no hay aporte.

## 20261203.42 — 03/12/2026

- Asignación familiar: la parte que ya va dentro de las vacaciones liquidadas se descuenta de la del mes; antes se pagaba dos veces.

## 20261203.41 — 03/12/2026

- Ingreso o cese a mitad de mes: los días fuera de contrato se cuentan por calendario; antes el básico salía con días de más.
- El descanso semanal o feriado dentro de unas vacaciones u otra suspensión cuenta como día de la ausencia y no se paga además como descanso.

## 20261203.40 — 03/12/2026

- Básico, bruto, neto y costo del empleador salen en la lista de recibos, los lotes y los análisis nativos; antes quedaban en cero porque Odoo busca otros códigos de regla. Los recibos ya calculados se completan al actualizar.
- Los días se cuentan por fecha: un sábado de jornada corta vale un día laborado, no medio; media jornada de permiso sigue valiendo medio día.

## 20261203.39 — 03/12/2026

- Parámetros principales: la asignación familiar a una fecha sale de la tabla «RMV»; el valor del parámetro queda solo como respaldo.

## 20261101.45 — 01/11/2026

- Practicantes: la subvención adicional ya no entra en la renta de 5ta. La Ley 28518 (art. 47) prohíbe cualquier retención al beneficiario.

## 20261101.44 — 01/11/2026

- Practicantes: la media subvención de cada 6 meses tiene su propia regla, «Subvención adicional (practicantes)», sin aportes. Antes salía como gratificación (código PLAME 0406).
- PLAME: los practicantes se declaran en el archivo nuevo «PLAME practicantes (.for)», con el monto pagado del mes, y ya no salen en el .rem, .jor, .snl, .toc ni en AFPNet.

## 20261101.43 — 01/11/2026

- Ausencias en días naturales: los sábados y domingos dentro de una maternidad, licencia o descanso médico ya no se pagan como sueldo.
- Básico de una boleta que no cubre el mes entero (aumento o cese a mitad de mes): días × sueldo / 30.
- Enfermedad larga: los primeros 20 días del año se pagan como descanso médico y el resto como subsidio.
- Renta de 5ta: subsidios afectos, indemnización vacacional inafecta y proyección solo con la remuneración ordinaria.

## 20261027.36 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261012.35 — 12/10/2026

- Menús de Nómina con el patrón de la app Perú: las secciones de la localización (Parámetros, Seguridad social, Catálogos SUNAT, Tipos y plantillas) pasan al segundo nivel de Configuración, sin el submenú «Perú» que obligaba a un cuarto nivel; periodos en Parámetros, derechohabientes en Seguridad social, T21 en Catálogos SUNAT y suspensiones de labores en Entradas de trabajo.

## 20261010.34 — 10/10/2026

- Punto de extensión `_l10n_pe_tareaje_distribution` en la boleta: el reparto del costo por centro de costo según el tareaje (lo calcula Asistencia y lo usa el asiento de planilla por lote).

## 20261009.33 — 09/10/2026

- Chatter en la configuración principal de planillas y en los derechohabientes: historial de cambios del RMV, representante legal, regla del neto, vigencia, baja y acreditación del vínculo.
- Etiquetas más cortas en el derechohabiente: «Documento sustentatorio» y «N.º del sustento» (el detalle va en la ayuda).

## 20261008.32 — 08/10/2026

- El periodo de la boleta y del lote se bloquea con el estado, como la estructura y las fechas nativas (boleta validada, pagada o cancelada; lote fuera de «Listo»).

## 20261008.31 — 08/10/2026

- Abrir Ajustes desde otras apps (p. ej. al crear un almacén) sin permisos de planillas ya no falla por la configuración principal.
- Etiquetas en español: los campos sin etiqueta propia (Activo, Nombre, Compañía, contadores…) y los heredados de Odoo (Creado por, Mensajes, Actividades…) ya no se muestran en inglés.

## 20261008.30 — 08/10/2026

- Los años se muestran sin separador de miles (2026, no 2.026) y no se suman al agrupar.

## 20261008.29 — 08/10/2026

- Una boleta generada antes de existir un concepto de días (p. ej. horas nocturnas HTN) ya no falla al calcular: el concepto ausente vale cero (antes KeyError('HTN') en la regla NOCT).

## 20261008.28 — 08/10/2026

- Configuración principal de planillas: una por compañía, creada sola (ya no corta ningún flujo) y editable en Ajustes ▸ Nómina ▸ Perú (SCTR, representante y firma); el menú abre la de la compañía activa.
- Asistentes con _check_company_auto y check_company.

## 20261008.27 — 08/10/2026

- Botones con la convención de Odoo (action_<verbo>): exportadores PLAME/AFPNet/resumen como action_export_*. Migración que renombra los botones en las vistas guardadas para que la actualización no falle.

## 20261008.26 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).
- Multicompañía según la guía de Odoo 19: _check_company_auto y check_company en las relaciones; Odoo impide mezclar registros de compañías distintas.
- La compañía es de solo lectura en los formularios y listas: se toma de la compañía activa.

## 20261008.25 — 08/10/2026

- Nuevo widget «year_selection»: el año se elige de una lista que va del próximo año hacia atrás y avanza sola cada enero (sin catálogo ni cron; el campo sigue siendo entero). Se usa en la UIT (15 años atrás) y en los beneficios.
- Empleado: página «Planilla PE» con pestañas internas (Identificación, T-Registro con E17/E29/E30, Domicilio), en vez de repartir los datos por «Personal» y «Nómina»; los demás módulos de planillas cuelgan sus pestañas de ahí. Nómina: «Planilla PE ▸ Cálculo». Nombres legibles (UIT, RMV, suspensiones, estudios) y títulos en periodos y parámetros.

## 20261007.24 — 07/10/2026

- Tasas AFP automáticas desde la SBS: un proceso diario lee la tabla oficial de comisiones y primas (comisión sobre flujo, prima de seguros, aporte y remuneración máxima asegurable) y actualiza las AFP; también hay un botón «Actualizar tasas desde la SBS» en Afiliaciones. Si la página no responde o la tabla no cuadra, no se toca nada. La remuneración máxima asegurable pasa a S/ 12 732,70 (octubre-diciembre 2026).

## 20261007.23 — 07/10/2026

- Resumen de planilla en Excel desde el lote (menú del lote ▸ Resumen de planilla): una fila por trabajador y una columna por concepto, con totales, y una hoja por concepto con su código SUNAT y categoría para conciliar con contabilidad.

## 20261007.22 — 07/10/2026

- SCTR (D.S. 003-98-SA) en la estructura general: reglas de salud y pensión para quien tiene la cobertura marcada, con tasas y entidad contratada en Parámetros principales ▸ SCTR. El PLAME declara el código de la entidad: salud 0806 (EsSalud) u 0810 (EPS), pensión 0813 (ONP) u 0814 (aseguradora).

## 20261007.21 — 07/10/2026

- Nueva regla «Indemnización vacacional» (INDVAC, PLAME 0504): llega al neto y a la renta extraordinaria de 5ta, sin pagar aportes.
- Corregido: la indemnización genérica (INDEM) se declaraba en el PLAME como CTS (0904); ahora usa 0501, indemnización por despido.

## 20261007.20 — 07/10/2026

- PLAME: el tipo de documento sale con dos dígitos (01 = DNI) en el .rem, el .jor y el .toc; antes salía «1» y el PLAME lo rechazaba.
- PLAME .toc (estructura 26): declara el seguro +Vida de EsSalud (nuevo indicador en el contrato) y la condición de domiciliado de cada trabajador del mes. Antes marcaba como +Vida a quien tenía Seguro Vida Ley, que es otro seguro.
- AFPnet: el correlativo empieza en 1 y no tiene huecos (antes empezaba en 0 y saltaba a los trabajadores de ONP).
- T-Registro: los regímenes pensionarios y de salud traen su código SUNAT (tablas 11 y 32) y la validación avisa si falta; antes la estructura 11 salía sin régimen.
- Las reglas salariales redondean con el criterio SUNAT (2,675 → 2,68), no con el redondeo al par de Python.
- Corregido: la indemnización (input INDEM) aparecía en la boleta pero no llegaba al neto a pagar.
- Devolución de 5ta: si al cese o en diciembre se retuvo de más, la boleta devuelve el exceso; en el PLAME esa retención se declara en 0.

## 20261007.19 — 07/10/2026

- Sobretasa nocturna (nueva regla NOCT y tipo de entrada «Horas trabajo nocturno»): quien trabaja de noche no cobra menos de la RMV + 35 % (D.S. 007-2002-TR, art. 8), en proporción a sus horas nocturnas. Entra en el básico del mes, así que la toman AFP, ONP, EsSalud y 5ta. Microempresa, practicantes y construcción civil quedan fuera.

## 20261007.18 — 07/10/2026

- Remuneración Mínima Vital por fecha de vigencia (nueva tabla «RMV»): cada boleta toma la vigente al cierre de su periodo. Incluye S/ 1 230 desde el 01/10/2026 (D.S. 015-2026-TR); antes era un único valor de S/ 1 130 por compañía. La asignación familiar sale del 10 % de esa RMV.
- Tasas del SPP 2026: prima de seguros 1,37 % (antes 1,70 %) y remuneración máxima asegurable S/ 12 672,65; la SBS la actualiza cada trimestre.
- Corregido: los códigos de excepción y de tipo de trabajo de AFPnet tenían rótulos de jornada; marcar a un trabajador a tiempo parcial con «I» anulaba sus aportes. Ahora siguen la guía de AFPnet y el pensionista por jubilación tampoco aporta.
- La asignación familiar se paga también en un mes completo de vacaciones (la remuneración vacacional es la ordinaria); EsSalud y EPS aplican la base mínima de la RMV también con EPS; «mayor de 65» se mide al cierre del periodo de la boleta.
- El .jor del PLAME ya no resta dos veces vacaciones y subsidios, y declara horas y minutos sin truncar.

## 20260925.16 — 27/09/2026

- AFP y ONP se calculan por el tipo de afiliación y sus tasas, no por el nombre de la entidad: renombrar una AFP ya no deja su aporte en cero.
- El feriado o descanso laborado se paga doble (labor más sobretasa del 100 %, D.Leg. 713), además del sueldo del mes.
- Las horas extra ya no restan días de descanso: antes, cada 8 horas extra rebajaban el básico en un día.
- Los practicantes dejan de cobrar asignación familiar (no les corresponde por la Ley 25129).
- Récord vacacional: un periodo dentro de un mismo mes contaba los días como meses; ahora cuenta días.
- PLAME y AFPNet de un lote semanal (construcción civil) declaran el mes completo, con una sola línea por trabajador; «Sin régimen» ya no declara la comisión AFP (0601); los parámetros salen de la compañía del lote.
- Los archivos del T-Registro y de derechohabientes solo los puede descargar quien los generó: antes cualquier usuario interno podía abrirlos.
- Un usuario de RR. HH. sin permiso de nómina vuelve a poder abrir la ficha del empleado; los derechohabientes quedan para nómina.
- Los datos laborales peruanos de la versión del empleado quedan restringidos a Recursos Humanos.
- Una boleta ya validada o pagada conserva su asignación familiar aunque luego se registre un hijo.
- La situación de los derechohabientes y su derecho a asignación familiar se actualizan solos cada día.
- Importe en letras corregido: del 21 al 29 se escribe «VEINTI…» (antes «VENTI…») y 100 000 sale «CIEN MIL» (antes «CIENMIL»).

## 24/09/2026

- Los datos privados del trabajador (identificación PLAME, domicilio, T-Registro y estudios) se restringen a Recursos Humanos, en la ficha y en la definición de cada campo: sin esa restricción, un usuario interno sin permiso recibía un error de acceso al abrir un empleado y el TPV no llegaba a abrir.

## 20260901.14 — 16/09/2026

- UIT 2026 corregida a S/ 5.500 (D.S. N.° 301-2025-EF); venía con el valor de 2025. Al actualizar se corrige en la base si no se había cambiado a mano.

## 20260901.13 — 01/09/2026

- Instalación corregida en bases de datos nuevas.

## 20260816.11 — 18/08/2026

- Configuración ▸ Perú reorganizada en grupos; los catálogos SUNAT, juntos y con su número de tabla.

## 20260803.10 — 03/08/2026

- Periodos semanales colgados del mes y periodo PLAME en el lote.

## 20260802.9 — 02/08/2026

- Derechohabientes con asignación familiar por edad y exportación para la macro de SUNAT.
- Carga masiva del T-Registro (E04, E05, E11, E17, E29 y E30) con validación previa.

## 20260722.5 — 26/07/2026

- Arreglos hallados en las pruebas funcionales de la planilla.

## 20260722.4 — 25/07/2026

- Primera versión para Odoo 19. Ficha laboral en la versión del empleado, catálogos PLAME, reglas salariales y exportadores PLAME/AFPNet.
