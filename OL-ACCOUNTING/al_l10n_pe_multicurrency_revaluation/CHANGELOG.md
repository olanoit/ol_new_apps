Historial de cambios — PE - T.C. compra/venta en ganancias y pérdidas no realizadas
===================================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_multicurrency_revaluation.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261212.1 — 12/12/2026

- El nombre de la moneda con su tipo de cambio en soles se escribe en la línea del informe como pide Odoo 20, sin avisos en el registro del servidor.

## 20261027.7 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261012.6 — 12/10/2026

- Menú en Perú ▸ Contabilidad ▸ Cierre del mes.

## 20261009.5 — 09/10/2026

- Etiqueta más corta en la cuenta: «T.C. de revaluación» (el detalle pasa a la ayuda).

## 20261008.4 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).

## 20261007.3 — 07/10/2026

- Corregido: las cuentas con T.C. compra o venta se revaluaban con el que SUNAT muestra con fecha del informe, que es el cierre del día hábil anterior. Ahora usan el cierre de operaciones de la fecha del informe (art. 34 del Reglamento de la LIR), que SUNAT publica con fecha del día siguiente.

## 20260916.2 — 27/09/2026

- Si se escribe a mano un tipo de cambio en el filtro del informe, ese valor se usa también en las cuentas marcadas con T.C. compra o venta.
- El tipo de T.C. de la cuenta deja de ser obligatorio al editar la cuenta: sin elegirlo se usa el genérico del informe.

## 16/09/2026

- Primera versión para Odoo 19: T.C. compra o venta por cuenta, columna T.C., cabecera en soles por unidad y etiqueta del asiento de ajuste.
