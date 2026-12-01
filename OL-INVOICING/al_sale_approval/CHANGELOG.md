Historial de cambios — Aprobación de órdenes de venta (AL)
==========================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_sale_approval.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261201.1 — 01/12/2026

- Gancho _sale_approval_check_request antes de crear la solicitud de aprobación (lo usa el planificador de obra para validar el código de obra).
- {'version': '20261027.3', 'fecha': '27/10/2026', 'cambios': ['Ícono nuevo: el isotipo de ALTA.']}
- {'version': '20261013.2', 'fecha': '13/10/2026', 'cambios': ['Marcar «Sin aprobación (carga histórica)» en una orden ya creada actualiza su estado de aprobación.']}
- {'version': '20261013.1', 'fecha': '13/10/2026', 'cambios': ['Módulo nuevo: aprobación de órdenes de venta por producto con la app de Aprobaciones, botón «Solicitar aprobación», estado en la orden y marca de carga histórica (reemplaza la automatización manual de New Allcenter).']}
