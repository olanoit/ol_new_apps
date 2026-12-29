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

1. **Boleta impresa (agregado, aprobado el 29-dic-2026):** en construcción civil,
   «Días laborados» muestra los días asistidos (DLAB y FER) con hasta 4 decimales. Antes
   salía 30 en una boleta semanal, porque los obreros tienen tipo de salario mensual. Va
   en `al_hr_pe_construction` 20261229.1. El régimen general conserva los 30 días.
2. **Resumen por trabajador del tareaje:** sus totales siguen con 2 decimales. El
   recibo no los usa: suma el detalle diario.
3. **Recibo sin tareaje aplicado:** los días por entradas de trabajo siguen con 2
   decimales, como pide «Lo que no debe cambiar».
4. **Movilidad con días exactos, caso A:** 48.91 (5.6875 × 8.60); antes, 48.93.

## Correcciones agregadas (29-dic-2026)

- **Periodo del recibo** (`al_hr_pe` 20261229.1): se vuelve a elegir al cambiar las
  fechas de un recibo en borrador. Se conserva si el recibo ya no está en borrador o si
  ningún periodo contiene las fechas; el elegido a mano dura mientras no cambien.
- **Bonificación nocturna** (`al_hr_pe_construction` 20261229.2): BNOC es regla propia de
  la base y no tenía código. La migración le pone 0309 si está vacío. Sin código, la
  boleta lo mostraba en blanco y el `.rem` de la PLAME omitía el importe.

## Pruebas

- `al_hr_pe_attendance/tests/test_payroll_package_3.py`: totales de los casos A y B,
  repartos sin fracción exacta, precisión por concepto y días enteros.
- `al_hr_pe_construction/tests/test_payroll_package_3.py`: recibo completo con los
  importes de la tabla de aceptación, semana entera, movilidad con días exactos y
  usuario de nómina sin permisos de administrador, con «Recalcular la hoja entera».
- Suites: asistencia y construcción civil, 266 pruebas; beneficios, reportes y
  contabilidad de planillas, 213. 0 fallos.

## Verificación en la base de desarrollo (29-dic-2026)

Los mismos casos antes y después de actualizar el módulo, con tareaje aplicado y sin
editar el recibo. «Recalcular la hoja entera» conserva los valores.

| Concepto | A · antes | A · después | B · antes | B · después |
|---|---:|---:|---:|---:|
| Número de días | 5.69 | 5.6875 | 6.01 | 6 |
| Horas | 45.5 | 45.5 | 48 | 48 |
| Jornal básico | 396.88 | 396.70 | 377.43 | 376.80 |
| Bonificación por movilidad | 51.60 | 51.60 | 60.20 | 51.60 |
| Total ingresos | 867.49 | 867.14 | 841.99 | 832.11 |
| Total descuentos | 90.09 | 90.06 | 76.71 | 76.58 |
| Neto a pagar | 777.40 | 777.08 | 765.28 | 755.53 |

Una semana de 6 días diurnos da el mismo recibo en todas sus líneas (neto 750.31).

Recorrido en el navegador el mismo día: aplicar el tareaje, crear el recibo, «Calcular
hoja», «Recalcular la hoja entera» y boleta. Los dos casos dan los importes de la tabla.
