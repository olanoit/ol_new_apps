Historial de cambios — PE - Declaración mensual IGV y renta (621) (AL)
======================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_monthly_tax.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261208.1 — 08/12/2026

- El año se muestra sin separador de miles (2026, no 2,026): la opción de Odoo 19 es enable_formatting.

## 20261205.6 — 05/12/2026

- El pago a cuenta de renta ya no suma como ingresos la variación de la producción almacenada (71), la producción de activo inmovilizado (72), las cargas cubiertas por provisiones (78) ni las cargas imputables a costos (79): en una empresa que produce, la base salía duplicada.

## 20261108.6 — 08/11/2026

- Régimen agrario (Ley 32434): empresas agrarias de cultivo o crianza pagan a cuenta 0,8 % (art. 12.2), comparado con el coeficiente como en el Régimen General; desde 2036, como el General.

## 20261027.5 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261021.4 — 21/10/2026

- El auditor (contabilidad de solo lectura) puede consultar las declaraciones y los regímenes.

## 20261012.3 — 12/10/2026

- Menú en Perú ▸ SUNAT ▸ Declaraciones.

## 20261012.2 — 12/10/2026

- Datos de demostración en «PE Company» (solo en bases con datos de demostración): régimen general desde el 1 de enero, coeficientes de ejemplo y el PDT 621 de los dos últimos meses calculado.

## 20261012.1 — 12/10/2026

- Resumen mensual del Formulario Virtual 621: IGV de ventas y compras, saldo a favor, percepciones y retenciones con arrastre y pago a cuenta del impuesto a la renta según el régimen.
- Régimen tributario de la compañía con fecha de inicio, coeficientes y suspensión de pagos a cuenta; asiento opcional del pago a cuenta.
