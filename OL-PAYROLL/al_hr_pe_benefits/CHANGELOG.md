Historial de cambios — Planillas Perú - Beneficios sociales (AL)
================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_hr_pe_benefits.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261214.2 — 14/12/2026

- La liquidación de cese creada por código o importación recibe el nombre de su lote, como la gratificación y la CTS.

## 20261214.1 — 14/12/2026

- Gratificación y CTS encuentran a los trabajadores y proponen el lote del mes aunque existan periodos semanales; antes se tomaba la última semana y «Procesar» dejaba la lista vacía.
- Los formularios de vacaciones y de importación de subsidios se actualizan al terminar cada proceso, también cuando el aviso es de advertencia.

## 20261213.1 — 13/12/2026

- Después de «Generar», «Calcular» o «Exportar» en quinta, gratificación, CTS, liquidaciones y demás beneficios, el formulario se actualiza: en Odoo 20 seguía en «Borrador», sin las líneas creadas, y un segundo clic daba «Operación no válida».

## 20261211.1 — 11/12/2026

- Subsidios: una segunda importación al mismo periodo suma lo ya importado en lugar de pisarlo, y avisa si la boleta tiene menos días SENF/SMAR que los subsidiados.
- Subsidios: un subsidio cargado a mano, sin su suspensión, toma como inicio de la contingencia el de las suspensiones contiguas que cubren su fecha.
- Quincena: el adelanto y el préstamo de quincena solo se importan a boletas en borrador, como las demás importaciones.

## 20261205.31 — 05/12/2026

- Provisiones: en diciembre ya no se provisiona gratificación cuando la de Navidad ya se pagó (el 15/12): su asiento cubre el semestre completo y la provisión duplicaba el gasto y dejaba un saldo por pagar que nadie paga.

## 20261204.30 — 04/12/2026

- Provisiones: si no se elige la gratificación, la provisión propone la última pagada hasta el fin del lote, para que el sexto de la gratificación entre en la CTS (antes valía 0 sin aviso).

## 20261204.29 — 04/12/2026

- Liquidación de cese: propone las vacaciones devengadas de los años completos no gozados (descuenta lo gozado y lo vendido, del año más antiguo primero) y la indemnización del art. 23 cuando ya venció el plazo para gozarlas. Solo cuenta los años con boletas en el sistema; los anteriores se siguen capturando a mano.

## 20261203.28 — 03/12/2026

- Subsidios: los 20 días del empleador suman los descansos anteriores del mismo mes (códigos 20 y 21).
- Subsidios: el promedio es el de los 12 meses previos al inicio real del descanso, aunque cruce de mes.
- Subsidios: importar por segunda vez ya no pisa el primer importe, y avisa si la boleta no tiene los días subsidiados.
- Subsidios: la regla de otros ingresos es opcional.
- Quincena: el porcentaje se prorratea si el trabajador ingresa o cesa dentro de la quincena.

## 20261203.27 — 03/12/2026

- Vacaciones: al exportar, la boleta recibe la parte de asignación familiar incluida en el goce, para no pagarla dos veces.
- Vacaciones truncas: meses y días de fecha a fecha, menos los días sin cómputo; antes se sumaban los días de cada mes y febrero o los meses de 31 días daban de menos o de más.
- Vacaciones truncas: la asignación familiar es la que corresponde al mes, aunque la línea de la boleta salga reducida.

## 20261203.26 — 03/12/2026

- CTS, gratificaciones, vacaciones, utilidades, quincena, quinta, liquidación, adelantos, préstamos y subsidios solo se vuelcan a boletas en borrador. Antes cambiaban el importe de una boleta validada sin recalcularla y quedaban como exportados.

## 20261203.25 — 03/12/2026

- CTS, gratificaciones, provisiones, récord vacacional y tope de utilidades calculan la asignación familiar con la RMV vigente en la fecha (tabla «RMV»), como la boleta; antes usaban la de los parámetros y recalcular un periodo anterior al aumento aplicaba la RMV nueva.

## 20261102.29 — 02/11/2026

- Multicompañía: lo que se enlaza en sus registros y asistentes (obras, documentos, empleados, diarios…) se valida en el servidor contra la compañía del registro, el campo Compañía queda de solo lectura en sus vistas y sus ajustes por compañía llevan el ícono de Odoo «valores por compañía».

## 20261101.28 — 01/11/2026

- Renta de 5ta: los practicantes ya no tienen línea ni retención (Ley 28518, art. 47).
- Liquidación de cese: las vacaciones gozadas por adelantado se compensan con las truncas, y si las superan, el exceso ya no se descuenta (D.Leg. 1405 y D.S. 002-2019-TR).
- Liquidación de cese: el practicante que termina su convenio con el descanso de 15 días ganado y no gozado cobra la subvención íntegra de ese descanso (D.S. 007-2005-TR, art. 32).
- Saldo inicial de vacaciones: se reparte por años de servicio contados desde el ingreso, cada uno con su plazo de goce. La indemnización vacacional vence en su fecha legal y no un año después del corte.

## 20261101.27 — 01/11/2026

- Accidente de trabajo: las ausencias por descanso médico o enfermedad tienen la marca «Accidente de trabajo o enfermedad profesional», que pasa a sus suspensiones. En las utilidades, esos días cuentan como laborados (D.S. 009-98-TR).

## 20261101.26 — 01/11/2026

- Gratificación: la media subvención de los practicantes se exporta a la boleta por la regla «Subvención adicional (practicantes)» y ya no por la de gratificación.

## 20261101.25 — 01/11/2026

- CTS y gratificación: asignación familiar con la RMV vigente a la fecha, gratificación con la remuneración vigente al pago, bonificación de la Ley 30334 aunque la versión no tenga seguro, boletas anuladas fuera de los promedios, sin descontar faltas de meses que no cuentan; comisión como remuneración principal promediada sin la regla de 3 de 6 meses; un solo promedio de variables para todas las truncas.
- Tipos de día por defecto (vacaciones, licencia con goce, paternidad y maternidad cuentan como laborados); provisiones con días reales del mes de ingreso, faltas y sexto de CTS sin elegir la gratificación.
- Vacaciones: el goce descuenta el saldo, sin asignación familiar duplicada, mes completo = 30 días, venta hasta 15 días (7 en MYPE) y control de fraccionamiento; practicantes con 15 días de descanso y media subvención semestral (Ley 28518).
- Liquidación de cese: CTS de mayo a octubre no depositada, vacaciones devengadas, indemnización vacacional y adelantadas; mínimo de un mes para truncas; meses calendario y días; indemnización por despido arbitrario calculada; descuento de adelantos y préstamos de beneficios.
- Subsidios: 20 días del empleador por año calendario en días naturales, base afecta a EsSalud, enfermedad larga partida en código 20 y 21, y subsidios de construcción civil.
- Utilidades, quincena y préstamos: avisos de cesados o trabajadores sin boleta (ya no se omiten en silencio), faltas no restadas dos veces, maternidad como días laborados, quincena prorrateada, cuotas pendientes al cese y sin retención de 5ta negativa a mitad de año.

## 20261101.24 — 01/11/2026

- El asistente que recalcula los saldos se llama ahora «Calcular saldos de vacaciones», para no confundirlo con el «Récord vacacional anual».
- Récord vacacional (D.Leg. 713, art. 10 y 12): cada año de servicios, contado desde el aniversario de ingreso, se evalúa con las boletas cerradas (260 días efectivos con jornada de seis días, 210 con cinco, máximo 10 faltas con menos de cinco; descanso médico efectivo hasta 60 días). El año que no cumple no genera los 30 días en los saldos de vacaciones; sin boletas queda «sin datos» y no bloquea. Ajuste manual con motivo e historial, botón en la ficha del trabajador y tarea diaria.

## 20261027.24 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261012.23 — 12/10/2026

- Beneficios sociales en secciones: Beneficios, Vacaciones, Adelantos y préstamos (con los adelantos quincenales) y Renta y provisiones; tipos de adelanto y de préstamo en Configuración ▸ Tipos y plantillas.

## 20261008.22 — 08/10/2026

- Formularios de cada beneficio ordenados como en Odoo: recuadro con la base legal (LIR, D.Leg. 650, Ley 27735/30334, D.Leg. 713, Ley 26790, D.Leg. 892), grupos con título en el orden del cálculo y pestañas por tema.
- Etiquetas claras y ayuda (?) con la fórmula en los importes: «Promedio de comisiones», «Importe por mes completo», «Descuento por faltas», «Renta bruta anual», «Retención del mes», «Utilidades a pagar»…; se quitan abreviaturas y signos (+)/(−).
- Listas con el trabajador primero, columnas en el orden del cálculo, totales en los importes y columnas secundarias opcionales.
- Línea de renta de quinta con chatter (historial de los datos ingresados a mano: ajuste manual, gratificaciones, otros empleadores, renta extraordinaria) y etiquetas cortas: «Rem. proyectada», «Grat. julio», «Deducción 7 UIT», «Impuesto por retener»…
- Chatter en todos los lotes y sus líneas (CTS, gratificación, quinta, liquidación, vacaciones, provisiones, subsidios, utilidades, saldos de vacaciones): historial del estado, el periodo y los datos editados a mano; las líneas calculadas en bloque no generan nota de creación.
- Etiquetas más cortas: «Grat. por meses completos», «Vac. por meses completos», «AFP: comisión por flujo», «Por remuneraciones», «Exceso del tope», «Últimos 12 meses»…; el detalle va en la ayuda (?).

## 20261008.21 — 08/10/2026

- Campos editables según el estado: cabeceras y líneas solo en borrador (la quinta, también «En proceso»); el formulario de cada línea queda de solo lectura con su documento cerrado y oculta «Calcular».
- Botones de las listas solo con datos: «Detalle histórico» si el trabajador tiene boletas en los 6 meses previos; conceptos adicionales en borrador o si ya hay conceptos.

## 20261008.20 — 08/10/2026

- Etiquetas en español: los campos sin etiqueta propia (Activo, Nombre, Compañía, contadores…) y los heredados de Odoo (Creado por, Mensajes, Actividades…) ya no se muestran en inglés.

## 20261008.19 — 08/10/2026

- Gratificaciones, CTS y vacaciones creadas fuera del formulario (código, importación) reciben el nombre que propone el formulario; antes quedaban sin título.
- Los años se muestran sin separador de miles (2026, no 2.026) y no se suman al agrupar.

## 20261008.18 — 08/10/2026

- Quincena, asignación familiar en vacaciones y encargado de la liquidación en Ajustes ▸ Nómina ▸ Perú.
- Los asistentes de récord vacacional y de excluidos de quinta validan la compañía de lo que reciben.

## 20261008.17 — 08/10/2026

- Métodos de botón con la convención de Odoo en todos los beneficios (action_process, action_recompute, action_export_to_payslips, action_draft, action_close, action_show_details, action_open_lines…). Íconos como en Odoo: detalle con fa-list (no el ojo), revertir pago con fa-undo, documentos con fa-file-text-o.

## 20261008.16 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).
- Multicompañía según la guía de Odoo 19: _check_company_auto y check_company en las relaciones; Odoo impide mezclar registros de compañías distintas.
- La compañía es de solo lectura en los formularios y listas: se toma de la compañía activa.

## 20261008.15 — 08/10/2026

- Fichas de quinta (afectos y excluidos), utilidades y saldo de vacaciones con el trabajador como título y bloques rotulados (proyección anual / impuesto y retenciones, trabajador / cálculo, saldo / días y montos).

## 20261008.14 — 08/10/2026

- Formularios de CTS, gratificación, vacaciones, liquidación, utilidades y quincena con bloques rotulados («Periodo» a la izquierda; depósito, cálculo o factores a la derecha) y el año como lista desplegable.
- Vistas reordenadas: título en CTS, gratificación, vacaciones, liquidación, utilidades, quinta, adelantos y préstamos; las líneas de CTS, gratificación y vacaciones van con el trabajador como título y su cálculo en pestañas (remuneración computable, cálculo, depósito o aportes); subsidios y préstamos con sus tablas en pestañas; estados con insignia de color; años sin separador de miles. Nombre legible en todas las líneas (ya no «hr.cts.line,5»). «Devengue de vacaciones» pasa a «Planilla PE» de la nómina.
- El nombre de los lotes de CTS, gratificación, vacaciones, liquidación, utilidades y quinta (el que propone el sistema) ya no se puede editar a mano. El botón de detalle de las líneas de CTS, gratificación y vacaciones pasa al final de la fila, como en el resto de listas, y en la quincena «Volver a borrador» va al final de la barra, junto a «Reabrir quincena».

## 20261007.13 — 07/10/2026

- Adelanto quincenal con estructura propia («Adelanto quincenal»): adelanta el porcentaje configurado del sueldo o los días trabajados, más la asignación familiar si se pide, menos los adelantos y préstamos de quincena. Antes la quincena usaba la estructura general y calculaba EsSalud, AFP y 5ta de medio mes que la boleta mensual volvía a calcular. Los aportes van en el mes; solo se descuentan AFP/ONP a cuenta si la compañía lo activó.

## 20261007.12 — 07/10/2026

- Corregido: «Vacaciones pagadas» no recibía su código T21 23 en las bases nuevas de Odoo 19 (el tipo cambió de identificador).

## 20261007.11 — 07/10/2026

- Sin doble registro de ausencias: el tipo de ausencia lleva su código de suspensión PLAME (T21) y, al aprobarse, la ausencia crea sola sus suspensiones, una por mes. De ellas leen la liquidación vacacional, los subsidios y el .snl. Si se rechaza o cancela, desaparecen. Las vacaciones pagadas vienen configuradas con el código 23.

## 20261007.10 — 07/10/2026

- La indemnización vacacional de la liquidación va a la boleta por su propio concepto (INDVAC, PLAME 0504) y tributa como renta de 5ta extraordinaria.

## 20261007.9 — 07/10/2026

- Liquidación: indemnización vacacional (D.Leg. 713, art. 23) por vacaciones vencidas no gozadas; suma al neto sin pagar aportes y va a la boleta como indemnización.
- Cese en mayo antes del depósito: la liquidación paga la CTS de noviembre a abril, que antes no pagaba nadie. Si ya se depositó, no se duplica.
- 5ta: al cese o en diciembre, la retención en exceso se devuelve en la boleta en vez de perderse en «excluidos».
- Adelantos y préstamos: importarlos dos veces suma todo lo del periodo; antes la segunda importación pisaba la primera, que quedaba marcada como pagada sin descontarse.
- Corregido: «Recalcular» una línea de vacaciones de la liquidación cambiaba el importe (los días se guardaban sin decimales).

## 20261007.8 — 07/10/2026

- Renta de 5ta: ya no suma una gratificación de julio que el trabajador no cobra; las gratificaciones se proyectan en proporción a los meses completos desde el ingreso.
- Renta de 5ta en el mes del cese: sin proyección de meses futuros ni gratificaciones, con divisor 1 (como la regularización de diciembre).
- Liquidación: las vacaciones adelantadas se descuentan en la boleta (antes solo se restaban en el total de la línea).

## 20260816.7 — 27/09/2026

- CTS y gratificación: una falta ya no hace perder el mes entero; se descuenta una sola vez.
- El descanso médico cuenta como tiempo trabajado: en la gratificación completo y en la CTS hasta 60 días por año, sin volver a abonar en noviembre los días ya pagados en mayo.
- Recalcular una línea de CTS da el mismo importe que el cálculo: incluye el saldo del semestre anterior y el exceso de descanso médico.
- La asignación familiar de CTS, gratificación y vacaciones sigue a los derechohabientes, como la boleta.
- El promedio de variables exige el concepto en 3 meses distintos, no en 3 boletas.
- Liquidación de cese: las vacaciones truncas se cuentan desde el último aniversario; un cese en julio antes del día 15 cobra la gratificación de enero a junio.
- Récord vacacional: un cesado no recibe un año que no completó, y la pequeña y la microempresa acumulan 15 días al año.
- El recálculo de la liquidación vacacional ya no parte la tarifa a la mitad en la pequeña empresa.
- El bono extraordinario de la gratificación viene marcado por defecto; las faltas admiten medios días.
- Lo ya exportado no se puede recalcular ni exportar otra vez sin volver antes a borrador.
- El detalle histórico de las líneas de la liquidación de cese ya se abre sin error.
- La 5ta retiene con los divisores legales del Art. 40 (enero a marzo /12, abril /9, mayo a julio /8, agosto /5, setiembre a noviembre /4, diciembre /1) y cuenta ya las retenciones de abril y agosto.
- La retención por ingresos extraordinarios (utilidades, bonos) se calcula sola y se descuenta en la boleta.
- Utilidades: tope de 18 sueldos por trabajador (el exceso se muestra aparte, para FONDOEMPLEO); no toman borradores ni quincenas, y la línea marcada «no recalcular» ya no se duplica.
- Subsidios de un solo mes: se pagan los días correctos; el histórico de 12 meses solo usa boletas cerradas.
- Provisión de vacaciones: acumula desde el último aniversario; la asignación familiar sigue a los derechohabientes y la gratificación se provisiona también a quien trabaja menos de 4 horas.
- Préstamos: la última cuota cuadra al céntimo, y los adelantos sin concepto de boleta ya no se marcan como pagados.

## 16/09/2026

- Los tramos de 5ta generados con la UIT 2026 errónea (S/ 5.350) se recalculan con S/ 5.500 al actualizar; una tabla personalizada no se toca.

## 20260816.5 — 18/08/2026

- El menú Beneficios sociales se sitúa detrás de Recibos de nómina, en el orden del trabajo.

## 20260722.4 — 26/07/2026

- Parámetros de quincena (modo de cálculo, tasa, asignación familiar y aportes) que usan las reglas de adelanto quincenal.

## 20260722.3 — 25/07/2026

- Primera versión en Odoo 19: CTS, gratificaciones, renta de 5ta, liquidación de cese, provisiones, subsidios, utilidades, vacaciones, préstamos y quincena.
