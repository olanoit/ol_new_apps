Historial de cambios — PE - Cierre de caja y arqueo (AL)
========================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_cash_closing.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261209.2 — 09/12/2026

- Botón «Asentar pagos» en el aviso: rehace con asiento los pagos de la caja una vez configurada la cuenta de pagos pendientes.
- La cuenta y el responsable del faltante no se pueden crear desde el cierre.

## 20261209.1 — 09/12/2026

- Avisa y no deja cerrar con pagos de la caja sin asiento (método de pago sin cuenta de pagos pendientes).
- Los billetes y monedas del arqueo aparecen al elegir la caja, antes de guardar.

## 20261027.3 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261026.2 — 26/10/2026

- Multicompañía: movimientos y arqueo con control de compañía y compañía de solo lectura en las vistas.

## 20261021.1 — 21/10/2026

- Primera versión: cierre diario por caja con saldo según libros, arqueo por denominación, asiento del faltante o sobrante, bloqueo del día, reapertura y PDF.
