# Paquete 3 de nómina · Días del tareaje sin redondeo en el recibo

Diseño y entrega del requerimiento RD-01 del 29-dic-2026, en
`al_hr_pe_attendance` 20261229.1.

## Diseño

- `_get_payslip_totals` entrega los conceptos en días (`dlab`, `dlabn`, `dom`, `fer`,
  `fal`) con 4 decimales, la precisión con que el tareaje reparte cada día. Los
  conceptos en horas siguen con 2. Las claves de días están en `TAREAJE_DAY_KEYS`.
- `_l10n_pe_tareaje_assignments` suma «Día laborado» y «Día nocturno» y redondea la
  suma a 4 decimales, solo para quitar restos de coma flotante.
- `number_of_days` guarda ese valor sin otro redondeo. Las fórmulas de las reglas no
  cambian.
- No necesita configuración ni migración. Los recibos en borrador se actualizan con
  «Recalcular la hoja entera»; los validados y pagados no se tocan.

## Diferencias frente al requerimiento

1. **Boleta impresa:** muestra los días sin recortar (5.6875). Antes recibía el valor
   ya redondeado (5.69). La plantilla no se tocó.
2. **Resumen por trabajador del tareaje:** sus totales siguen con 2 decimales. El
   recibo no los usa: suma el detalle diario.
3. **Recibo sin tareaje aplicado:** los días por entradas de trabajo siguen con 2
   decimales, como pide «Lo que no debe cambiar».
4. **Movilidad con días exactos, caso A:** 48.91 (5.6875 × 8.60); antes, 48.93.

## Pruebas

- `al_hr_pe_attendance/tests/test_payroll_package_3.py`: totales de los casos A y B,
  repartos sin fracción exacta, precisión por concepto y días enteros.
- `al_hr_pe_construction/tests/test_payroll_package_3.py`: recibo completo con los
  importes de la tabla de aceptación, semana entera, movilidad con días exactos y
  usuario de nómina sin permisos de administrador, con «Recalcular la hoja entera».
- Suites: asistencia y construcción civil, 266 pruebas; beneficios, reportes y
  contabilidad de planillas, 213. 0 fallos.
