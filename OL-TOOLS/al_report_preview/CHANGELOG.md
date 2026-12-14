Historial de cambios — Reportes PDF en el navegador (AL)
========================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_report_preview.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261214.1 — 14/12/2026

- El módulo vuelve a instalarse en Odoo 20 y consulta el motor de PDF por la ruta nueva del núcleo.
- Se retira el filtro «Reportes PDF»: Odoo 20 ya trae el suyo en la lista de reportes.

## 20261126.1 — 26/11/2026

- Los reportes PDF se abren en una pestaña del navegador en vez de descargarse.
- Ajuste general (todos los reportes o solo los elegidos) y opción por reporte (según el ajuste general, abrir en el navegador o descargar).
