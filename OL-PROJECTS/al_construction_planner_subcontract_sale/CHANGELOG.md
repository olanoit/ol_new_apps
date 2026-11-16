Historial de cambios — Planificación de obra: contratas y ventas (AL)
=====================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`N.AAAAMMDD`).

Generado desde `docs/fichas/al_construction_planner_subcontract_sale.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 4.20261112 — 16/11/2026

- Las escrituras del sistema sobre un plan aprobado usan la marca del servidor PLAN_FORCE (un contexto enviado por el cliente ya no abre el plan).

## 3.20261102 — 02/11/2026

- Multicompañía: lo que se enlaza en sus registros y asistentes (obras, documentos, empleados, diarios…) se valida en el servidor contra la compañía del registro, el campo Compañía queda de solo lectura en sus vistas y sus ajustes por compañía llevan el ícono de Odoo «valores por compañía».

## 2.20261027 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 1.20261023 — 23/10/2026

- Puente nuevo (requerimiento CREVAL v1.0, 3.9): «Agregar a la orden de contrata» desde el cambio de obra aprobado, con la ampliación por aprobar cuando la orden pasa su monto aprobado.
