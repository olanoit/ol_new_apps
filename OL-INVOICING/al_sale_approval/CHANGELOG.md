Historial de cambios — Aprobación de órdenes de venta (AL)
==========================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_sale_approval.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261222.1 — 22/12/2026

- Paquete 23 de CREVAL: la escalera de la cotización evalúa la condición «Aplica a» de cada tramo.

## 20261212.2 — 12/12/2026

- Paquete 1.32, M132-07: su tarjeta va junto a las demás con rutas en el tablero.

## 20261212.1 — 12/12/2026

- Paquete 1.32, M132-04: las órdenes de venta se aprueban con la tabla de rutas, con tramos por monto y botones «Aprobar» y «Rechazar» en la orden. La categoría de ventas pasa sola a una ruta.

## 20261207.2 — 07/12/2026

- M123-13: parámetro por compañía «Mostrar Confirmar solo con la venta aprobada» (apagado): prendido, «Confirmar» aparece recién con la solicitud aprobada. El bloqueo al confirmar no cambia.

## 20261201.1 — 01/12/2026

- Gancho _sale_approval_check_request antes de crear la solicitud de aprobación (lo usa el planificador de obra para validar el código de obra).

## 20261027.3 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261013.2 — 13/10/2026

- Marcar «Sin aprobación (carga histórica)» en una orden ya creada actualiza su estado de aprobación.

## 20261013.1 — 13/10/2026

- Módulo nuevo: aprobación de órdenes de venta por producto con la app de Aprobaciones, botón «Solicitar aprobación», estado en la orden y marca de carga histórica (reemplaza la automatización manual de New Allcenter).
