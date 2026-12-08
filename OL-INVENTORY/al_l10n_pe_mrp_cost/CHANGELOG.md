Historial de cambios — PE - Costeo de órdenes de fabricación
============================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_mrp_cost.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261208.4 — 08/12/2026

- Botón «Corregir parte en existencias» para los cierres validados con la regla anterior: un asiento con la fecha del cierre lleva de la cuenta de lo ya vendido a existencias lo que seguía en el almacén al cierre del mes.

## 20261208.3 — 08/12/2026

- La parte del cierre que va a existencias es la que seguía en el almacén al último día del mes, no la del día en que se valida: un cierre validado días después ya no manda a costo de ventas lo que salió después del mes. Es la misma regla del kardex, así cuadran el kardex y las cuentas 21/23.

## 20261208.2 — 08/12/2026

- El cierre contabiliza también la parte de lo que ya salió del almacén (Odoo 19 solo asienta lo que queda): asiento de lo ya vendido contra la cuenta de costo de ventas de Ajustes, y botón para los cierres ya validados.

## 20261208.1 — 08/12/2026

- El cierre ajusta las horas de un operario que no está en el costo hora del mes con el costo hora promedio de la planilla (costo total entre horas) y lo avisa; antes las dejaba sin ajustar.

## 20261207.1 — 07/12/2026

- El cierre de costos traslada el cargo de un intermedio ya consumido a la orden que lo consumió, en cascada: el ajuste de mano de obra y el CIF llegan al producto terminado.

## 20261029.1 — 29/10/2026

- Primera versión: costo hora desde la planilla, importar tareo, cierre de costos del mes (ajuste de mano de obra y bolsas de CIF) y costo por elemento.
- {'version': '20261102.2', 'fecha': '02/11/2026', 'cambios': ['Multicompañía: lo que se enlaza en sus registros y asistentes (obras, documentos, empleados, diarios…) se valida en el servidor contra la compañía del registro, el campo Compañía queda de solo lectura en sus vistas y sus ajustes por compañía llevan el ícono de Odoo «valores por compañía».']}
- {'version': '20261029.1', 'fecha': '29/10/2026', 'cambios': ['Primera versión: costo hora desde la planilla, importar tareo, cierre de costos del mes (ajuste de mano de obra y bolsas de CIF) y costo por elemento.']}
