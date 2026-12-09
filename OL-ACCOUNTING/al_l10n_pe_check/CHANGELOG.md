Historial de cambios — PE - Cheques recibidos y girados (AL)
============================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_check.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261209.4 — 09/12/2026

- Un cheque depositado que el banco rechaza se transfiere del banco a Cheques rechazados (antes daba «Defina una línea de método de pago»); la salida del banco se concilia con el cargo del extracto.

## 20261209.3 — 09/12/2026

- Los filtros «Por cobrar esta semana» y «Plazo de presentación vencido» solo muestran los cheques en cartera, no los ya depositados, y se suman al filtro «A la mano».

## 20261209.2 — 09/12/2026

- Al cobrar con cheque desde la factura, el asistente avisa si ya hay un cheque con el mismo número, banco y emisor (Odoo solo lo decía en el pago ya publicado).

## 20261209.1 — 09/12/2026

- El documento del emisor del cheque se llama «RUC/DNI del emisor» (el nativo decía «CUIT del Emisor»).

## 20261027.3 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261018.2 — 18/10/2026

- Los datos de demostración llevan nombres reales en lugar del prefijo DEMO; las bases que ya los tienen se renombran al actualizar.

## 20261012.1 — 12/10/2026

- Diarios «Cheques de terceros» y «Cheques rechazados» y método «Cheques propios» en los bancos, con las cuentas 1033001, 1689001 y 1049001 del PCGE, al cargar el plan peruano o al instalar el módulo.
- Documento del emisor del cheque con RUC (dígito verificador), DNI o carné de extranjería.
- Fecha límite de presentación al cobro (Ley 27287), filtros de cheques vencidos y por cobrar en la semana, y aviso al depositar un cheque diferido o vencido.
- Atajos en la app Perú: Clientes ▸ Cobros ▸ Cheques de terceros y Proveedores ▸ Pagos ▸ Cheques propios.
- Datos de demostración en «PE Company» (solo en bases con datos de demostración): cuatro cheques de terceros y un cheque propio diferido.
