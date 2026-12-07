Historial de cambios — Planificación de obra: fabricación en bloque (mobiliario)
================================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_mrp_furniture.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261207.1 — 07/12/2026

- Módulo nuevo (paquete 1.27, M127-08): recibe del puente de Fabricación la orden de corte global, el despiece, las piezas y el costo por mueble del paquete 1.26. Interruptor «Fabricación en bloque» por compañía con «Analizar y aprobar antes del corte» y «Tablero por etapa en Planificación de obra»; apagado, sus menús no aparecen y Manufactura trabaja como el estándar. El perfil «Mobiliario» lo prende.
- M127-07: la vista de trabajo agrupa los ambientes del mismo tipo dentro del departamento («Closets · 2 modelos»), con «Ver por» › «Tipo de ambiente» («Cocinas · en 3 departamentos»); el requerimiento pedido con filtro de tipo se titula «… · Piso 2 · Cocinas».
