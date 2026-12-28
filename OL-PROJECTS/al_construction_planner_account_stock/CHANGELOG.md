Historial de cambios — Costos de obra: consumo de materiales (AL)
=================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_account_stock.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261228.1 — 28/12/2026

- El consumo reportado cuenta como inicio de la partida al cambiar sus fechas.

## 20261222.2 — 22/12/2026

- El coordinador y el residente del documento siguen la forma de trabajo de la obra.

## 20261222.1 — 22/12/2026

- Paquete 23 de CREVAL: el consumo muestra a los responsables de la obra; la regla dice «Coordinador de obra» (CR-182).

## 20261214.2 — 14/12/2026

- Paquete 14 de CREVAL, CR-124 y CR-125: actividad para el revisor del reporte de consumo, filtro «Por revisar» y «Ve solo sus obras».

## 20261212.1 — 12/12/2026

- Etiquetas sin repetir en filtros, agrupaciones y exportaciones: «N.º de cambios de material». En los formularios y listas se ve igual que antes.

## 20261201.3 — 01/12/2026

- CR-94, punto 3: el consumo guarda quién lo devolvió y cuándo, junto al motivo.

## 20261201.2 — 01/12/2026

- CR-92, punto 1.2: al devolver un consumo aprobado, su cambio de material se registra al revés con un cambio neto aprobado por el sistema y el material vuelve a «sin partida»; al reenviar, nace un cambio nuevo.

## 20261201.1 — 01/12/2026

- CR-92, punto 1.6: «Parámetros del cierre» explica cómo dejar una sola etapa en la aprobación del consumo (archivar la gerencia o darle el dominio de los consumos con cambio) y abre la validación por niveles.

## 20261130.5 — 01/12/2026

- «Estado por obra»: «Calculado al 30/11».

## 20261130.4 — 01/12/2026

- Texto corto en «Estado por obra»: «Calculado · …» en lugar de «Calculado por el sistema · …».

## 20261130.3 — 01/12/2026

- «Estado por obra» abre el consumo de la obra del periodo (paquete 10, CR-95).

## 20261130.2 — 30/11/2026

- El costo de la ubicación de la obra ya no falla con productos de costo promedio o FIFO.
- El cambio de material de un consumo solo lo aprueba el sistema al terminar los niveles del consumo: un contexto enviado desde el navegador ya no lo habilita.
- El avance de las líneas del consumo se muestra con un decimal.

## 20261130.1 — 30/11/2026

- El cambio de material que nace del consumo se aprueba con los niveles del consumo (coordinador y gerencia); el nivel de gerencia pasa a «Requerimientos de obra: gerencia de operaciones», que también puede devolver un consumo aprobado (paquete 10, CR-92).
- El consumo calculado se valoriza al costo promedio ponderado móvil de la ubicación de la obra, con su origen en la línea («Ubicación de la obra» o «Costo de la compañía»).
- Devolver un consumo aprobado devuelve el material a la obra con una transferencia inversa (antes fallaba).
- Una sola aprobación en pantalla, con «Le toca a», historial, avance con un decimal y filtro «Solo con movimiento» (CR-94).

## 20261129.6 — 29/11/2026

- Tarjetas sobre la lista «Consumos de obra» (por aprobar: yo, con el residente, sobre la tolerancia, conteo pendiente, con cambios de material e importe reportado); la columna de estado dice quién aprueba ahora y hay filtros por tolerancia, conteo y cambios de material.

## 20261129.5 — 29/11/2026

- Reportes «Consumo: planificado y ejecutado» y «Cambios de material».

## 20261129.4 — 29/11/2026

- «Consumos de obra» abre desde el menú con usuarios que solo leen.

## 20261129.3 — 29/11/2026

- El devengo del consumo calculado toma la cuenta de valoración con los valores por defecto de Odoo (productos sin categoría).

## 20261129.2 — 29/11/2026

- Los materiales llegan al cierre de costos del mes; el consumo calculado de los reportes sin aprobar se devenga con reversión.

## 20261129.1 — 29/11/2026

- Puente nuevo (paquete 9, entrega 2, CR-76): reporte de consumo de obra con calculado, reportado, conteo físico, material sin partida, cambio de material y movimientos a la ubicación de consumo.
