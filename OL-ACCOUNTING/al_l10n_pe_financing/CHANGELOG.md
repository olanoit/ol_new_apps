Historial de cambios — PE - Ventas financiadas (AL)
===================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_financing.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261221.5 — 21/12/2026

- «Imprimir cronograma» está en la pestaña Financiamiento.

## 20261221.4 — 21/12/2026

- Si la cuenta 7722 del plan está archivada, los intereses usan la primera 7722 activa de la empresa.

## 20261221.3 — 21/12/2026

- «Cobrar cuota» registra el pago desde el botón de la factura (daba un error).

## 20261221.2 — 21/12/2026

- Al cobrar solo la cuota inicial no se agregan intereses: los del saldo financiado se cobran con la primera cuota.
- Una factura duplicada toma las condiciones de su plan de financiamiento.

## 20261221.1 — 21/12/2026

- Primera versión: planes con cuotas mensuales o semanales, cronograma con TCEA, notas de débito de intereses compensatorios, cobro con pago anticipado y hoja resumen en PDF.
