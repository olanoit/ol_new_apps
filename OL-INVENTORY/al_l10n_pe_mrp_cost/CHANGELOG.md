Historial de cambios — PE - Costeo de órdenes de fabricación
============================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_mrp_cost.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261207.1 — 07/12/2026

- El cierre de costos traslada el cargo de un intermedio ya consumido a la orden que lo consumió, en cascada: el ajuste de mano de obra y el CIF llegan al producto terminado.

## 20261029.1 — 29/10/2026

- Primera versión: costo hora desde la planilla, importar tareo, cierre de costos del mes (ajuste de mano de obra y bolsas de CIF) y costo por elemento.
