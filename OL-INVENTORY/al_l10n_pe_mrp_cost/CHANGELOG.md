Historial de cambios — PE - Costeo de órdenes de fabricación
============================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_mrp_cost.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261208.2 — 08/12/2026

- El cierre contabiliza también la parte de lo que ya salió del almacén (Odoo 19 solo asienta lo que queda): asiento de lo ya vendido contra la cuenta de costo de ventas de Ajustes, y botón para los cierres ya validados.

## 20261208.1 — 08/12/2026

- El cierre ajusta las horas de un operario que no está en el costo hora del mes con el costo hora promedio de la planilla (costo total entre horas) y lo avisa; antes las dejaba sin ajustar.

## 20261207.1 — 07/12/2026

- El cierre de costos traslada el cargo de un intermedio ya consumido a la orden que lo consumió, en cascada: el ajuste de mano de obra y el CIF llegan al producto terminado.

## 20261029.1 — 29/10/2026

- Primera versión: costo hora desde la planilla, importar tareo, cierre de costos del mes (ajuste de mano de obra y bolsas de CIF) y costo por elemento.
