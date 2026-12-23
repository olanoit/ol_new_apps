Historial de cambios — Planificación de obra: costos e ingreso devengado (AL)
=============================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_account.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261225.12 — 23/12/2026

- El costo devengado del cierre se conserva en la curva S y en el costo ejecutado hasta el cierre del mes siguiente, sin la caída del primer día del mes.

## 20261225.11 — 23/12/2026

- Paquete 27 de CREVAL, CR-207: el devengado mide el adicional por su lado y el deductivo con la partida que reduce.

## 20261214.2 — 14/12/2026

- Paquete 14 de CREVAL, CR-125: «Ve solo sus obras» en las líneas del cierre de costos.

## 20261212.1 — 12/12/2026

- Etiquetas sin repetir en filtros, agrupaciones y exportaciones: «Corte de avance» (registro del avance que usa el ingreso devengado). En los formularios y listas se ve igual que antes.

## 20261201.3 — 01/12/2026

- CR-84, punto 7: «Administra el catálogo de partidas» no se le quita a quien lo tiene por su puesto en otra compañía.

## 20261201.2 — 01/12/2026

- CR-79: pestaña «Por partida» del cierre de ingresos con ingreso, costo devengado acumulado y margen por partida del catálogo cuando la venta está asignada y confirmada.

## 20261201.1 — 01/12/2026

- Paquete 10, CR-79: «Por especialidad» del cierre de ingresos muestra ingreso y margen cuando la venta está asignada a partidas y confirmada.

## 20261130.11 — 01/12/2026

- En el cierre de costos, la columna de la obra mide 220 px y «Total» y «Calculado» quedan fijos sin solaparse; recorrido de pantalla de «Parámetros del cierre».

## 20261130.10 — 01/12/2026

- En el cierre de costos, la pestaña «Asientos» solo la ve quien tiene Contabilidad: sin ella, la ficha ya no da error de acceso a quien no la tiene.

## 20261130.9 — 01/12/2026

- «Estado por obra» con textos cortos y la columna «Ingresos»; el estilo de las listas del cierre de costos y del estado por obra ya se aplica dentro de la ficha.

## 20261130.8 — 01/12/2026

- Usabilidad (paquete 10, CR-95): en el Inicio, los contadores de «Por hacer» se ven completos y «Devengado, facturado y cobrado» va en líneas acumuladas por periodo.
- En el periodo, cada paso dice lo que hace su botón (Calcular, Abrir, Generar, Cerrar) y «Estado por obra» muestra cada celda con color y un botón que abre ese paso de la obra.
- «Avance al corte» con un decimal y sin sumar porcentajes de obras distintas; en el cierre de costos, la obra con salto de línea y «Total» y «Calculado» fijos a la derecha.
- El reporte «Devengado, facturado y cobrado» abre con las tres series; las tarjetas de importe de las listas siguen la búsqueda activa; «Parámetros del cierre» abre directo en su bloque.

## 20261130.7 — 30/11/2026

- Cuenta «Gasto de personal posterior al corte» en Ajustes › Cierre del devengado (sin ella no se podía diferir la asistencia posterior al corte).
- El Inicio muestra los días de venta con su fecha de corte y cuántas obras están fuera de plazo; los cierres de ingresos anteriores reciben sus días de venta al actualizar.

## 20261130.6 — 30/11/2026

- La pérdida por contrato oneroso que contabiliza el cierre de ingresos (y su anulación) ya no cuenta como costo de la obra: ni en el costo acumulado del cierre siguiente, ni en el real contable, ni en «Por especialidad».

## 20261130.5 — 30/11/2026

- Días de venta con el ritmo programado del Cronograma valorizado (paquete 10, CR-93): lo devengado sin facturar entre el ingreso previsto por día de los 30 días siguientes al corte; sin programa, el ritmo de lo que falta hasta la fecha fin; con la fecha vencida, «Fuera de plazo». Se guardan en el cierre de ingresos y se muestran con su corte («12 días al 30/11»); el Inicio pondera por importe.
- Pestaña «Por especialidad» en el cierre de ingresos (CR-97): costo devengado acumulado y del periodo por especialidad.
- El costo de equipos propios y de postventa en el cierre de costos tiene sus pruebas, y el Inicio, una prueba de tiempo con 50 obras.

## 20261130.4 — 30/11/2026

- Columna «Administra el catálogo de partidas» en «Alcance por puesto»: da y quita el permiso del catálogo a los usuarios del puesto (paquete 10, CR-84).

## 20261130.3 — 30/11/2026

- El «Costo meta del avance» (valor ganado) del cierre de ingresos ya no sale en cero: se guarda con los indicadores de la obra.

## 20261130.2 — 30/11/2026

- Quien revisa el cierre de ingresos sin acceso a Contabilidad abre el periodo de cierre: el número de asientos se cuenta sin leerlos y el botón «Asientos» solo lo ve quien tiene Contabilidad.

## 20261130.1 — 30/11/2026

- El cierre de ingresos toma el costo contable de la obra a la fecha de corte, con los asientos del cierre de costos del mes: «Pasar al cierre de ingresos» guarda los indicadores de cada obra con ese costo, «Calcular el periodo» lo lee en el momento (con el cierre de costos abierto es vista previa) y «Marcar como revisado» recalcula antes de revisar. El Inicio, la Cuenta del contrato y los reportes muestran la misma cifra.
- Columna «Revisa el cierre de ingresos» en «Alcance por puesto»: quien la tiene marca como revisado sin necesitar «Hace el cierre».
- Actividades de paso entre roles: calcular, revisar y contabilizar los cierres de ingresos del periodo; cada una se cierra sola al terminar su paso.
- «Volver a borrador» del cierre de costos no procede con cierres de ingresos contabilizados, devuelve a borrador los revisados y pide confirmación con la lista de lo que se anula.
- El real contable repartido entre varias líneas del plan suma el costo contable al céntimo.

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
