Historial de cambios — Planificación de obra: fabricación en bloque con Aprobaciones (AL)
=========================================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_mrp_furniture_approvals.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261230.1 — 30/12/2026

- Paquete 1.36, M136-03: el pedido complementario no genera solicitud de aprobación; los que esperaban quedan libres al actualizar.

## 20261222.2 — 22/12/2026

- La solicitud en Aprobaciones ya no repite el tramo y deja ver quién la tiene

## 20261222.1 — 22/12/2026

- Paquete 1.33, M133-08: al rechazar la solicitud se retira el pedido de corte que esperaba la aprobación.

## 20261212.1 — 12/12/2026

- Paquete 1.31, M131-02: la solicitud del desvío lleva los materiales de corte y de armado, o solo los de armado si cambiaron después, y cada orden de armado queda con el monto aprobado, quién y cuándo.

## 20261211.3 — 11/12/2026

- Paquete 1.28, M128-03: la solicitud de Aprobaciones del desvío lleva el monto y el porcentaje contra el plan exacto de todo el requerimiento, los mismos de la ventana de envío y de la orden de corte; las cantidades siguen en planchas enteras.

## 20261211.2 — 11/12/2026

- Paquete 1.28, M128-05: mientras el desvío espera, la vista de trabajo dice en qué tramo de Aprobaciones está, quién lo tiene y cuándo se envió, con «Ver solicitud».

## 20261211.1 — 11/12/2026

- Paquete 1.28, M128-03: la orden de corte pedida con el desvío ya aprobado lleva «aprobado por», «fecha» y «monto aprobado»; al terminar el corte sigue aprobada y no vuelve a pedir «Aprobar exceso».

## 20261207.1 — 07/12/2026

- Módulo nuevo (paquete 1.27, M127-05): con «Aprobación adicional», «Enviar a aprobación» crea la solicitud en Aprobaciones con la ruta de «Orden de fabricación».
