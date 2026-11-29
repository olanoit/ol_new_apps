Historial de cambios — Planificación de obra: costos e ingreso devengado (AL)
=============================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_account.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261129.12 — 29/11/2026

- Las cifras de las tarjetas no se filtran por los filtros de las propias tarjetas: si la lista abre con «Por aprobar: yo», las demás tarjetas muestran lo suyo.

## 20261129.11 — 29/11/2026

- Tarjetas sobre las listas «Cierre de ingresos por obra» (obras en curso, ingreso del periodo, activo, pasivo y pérdida esperada) y «Avance al corte», con el patrón del tablero de Compras: cifras sobre el filtro activo de la lista, la tarjeta agrega su filtro sin borrar los demás, «—» sin datos e importes solo si el puesto los ve.

## 20261129.10 — 29/11/2026

- «Real del plan y real contable» solo lo ven los planificadores; la acción programada del real contable solo toca las obras con la función encendida; la ficha de costos de la obra lleva el nombre de la obra.

## 20261129.9 — 29/11/2026

- Entrega 3: cierre de ingresos por obra (NIIF 15) con posición del contrato, contrato oneroso, ajustes y exclusión con motivo; el periodo se cierra con cada obra contabilizada o excluida. Cuenta del contrato y ficha de costos de la obra, indicador «Devengado por facturar» en la obra, real contable en las líneas del plan, indicadores y gráficas del Inicio con alertas, y reportes «Resultado por obra», «Aprobado frente a calculado» y «Devengado, facturado y cobrado».

## 20261129.8 — 29/11/2026

- «Avance al corte» abre desde el menú con usuarios que solo leen (la acción de servidor lleva el grupo «Usuario interno»).

## 20261129.7 — 29/11/2026

- «Generar asientos» del cierre de costos funciona para un contador sin acceso al planificador; «Por hacer» dice «Cierre de costos del mes por terminar».

## 20261129.6 — 29/11/2026

- Entrega 2, CR-87: cierre de costos del mes por obra y fuente (aprobado y calculado), otros costos y reclasificaciones del contador, costos posteriores al corte, asientos con reversión y reporte «Costo devengado por obra y partida»; el costo «a hoy» de la obra no baja por las reversiones mientras el cierre siguiente no se genere.

## 20261129.5 — 29/11/2026

- Entrega 2: diario del cierre del devengado, asientos con su periodo y origen, reversión automática el primer día del mes siguiente y sección «Aprobaciones de obra» del menú.

## 20261129.4 — 29/11/2026

- Inicio: «Por hacer (míos)» muestra solo los pendientes que la persona puede abrir (el contador ya no ve los avances por validar).

## 20261129.3 — 29/11/2026

- Inicio: el avance y el margen se muestran en porcentaje con el formato de Odoo 19; antes la pantalla fallaba en cuanto había una obra en el cierre.

## 20261129.2 — 29/11/2026

- Entran al cierre las obras sin compañía, con la compañía de su orden de venta del contrato (la compañía del proyecto es opcional en Odoo 19). El Inicio dice cuándo no hay obras para el cierre.

## 20261129.1 — 29/11/2026

- Módulo nuevo (paquete 9 de CREVAL, entrega 1): aplicación «Costos de obra» con su icono y la carpeta «Costos» en Planificación de obra, función «Cierre del devengado» del perfil, alcance por puesto, periodo de cierre con sus pasos y el estado por obra, avance al corte por partida e Inicio con el periodo, los pendientes y el estado de las obras.
