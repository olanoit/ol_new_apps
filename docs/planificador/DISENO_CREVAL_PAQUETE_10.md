# Paquete 10 de CREVAL · Correcciones del costo devengado y catálogo de partidas

Estado: **entrega 1 (CR-91) hecha**. Entregas 2 a 5 por hacer, en el orden del
requerimiento:

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | CR-91 (bloqueante) | Hecha (ver la tabla final) |
| 2 | CR-84 y CR-73: catálogo, alias, importación y paso al catálogo | Por diseñar |
| 3 | CR-92, CR-93, CR-94, CR-96 y CR-97 | Por diseñar |
| 4 | CR-95 | Por diseñar |
| 5 | CR-79 | Por diseñar |

Manda sobre lo común [`ARQUITECTURA_COMUN.md`](ARQUITECTURA_COMUN.md). El
diseño del paquete 9 sigue en [`DISENO_CREVAL_PAQUETE_9.md`](DISENO_CREVAL_PAQUETE_9.md).

## 1. Revisión de configuración (entrega 1)

| Requerimiento | Qué se revisó | Resultado |
|---|---|---|
| CR-91 | `accrual_income.py` (`_accrual_amounts`, `action_compute`, `action_review`), `accrual_cost.py` (`action_draft`, `action_to_income`), `construction_accounting.py` | Es un defecto del código: el cierre de ingresos leía `progress.indicators`, guardados en el paso 1 antes de que el cierre de costos contabilice. No hay configuración que cambie de dónde lee el costo |

## 2. Ubicación

Todo en el puente `al_construction_planner_account` (sección 4 de
ARQUITECTURA_COMUN). No se toca el núcleo ni ningún módulo compartido.

## 3. Entrega 1 · CR-91 · Costo del mes en el cierre de ingresos

### Una sola cifra de costo

- `construction.accrual.income._accrual_cost_indicators(progress)` vuelve a
  calcular los indicadores de la obra a la fecha de corte
  (`_construction_portfolio_values`, la misma fórmula de
  `_construction_indicators`: AC contable, EV, CPI = EV ÷ AC y
  EAC = AC + (BAC − EV) ÷ CPI) y los **guarda en el avance al corte**. Así el
  Inicio, la Cuenta del contrato y los reportes, que leen lo guardado («una
  sola fuente por cifra»), muestran el mismo costo que el cierre de ingresos.
- El costo contable es `_construction_accounting_amounts(date_to=corte)`:
  incluye los asientos del cierre de costos, también los calculados por el
  sistema que se revierten el día 1 (la sobrescritura del paquete 9 los suma
  mientras el cierre siguiente esté en borrador). Es la cifra del «Real
  contable» (CR-82).
- `construction.accrual.progress._accrual_refresh_indicators()` guarda los
  indicadores de los avances que no están fijos. Lo fijo (avance de un cierre
  contabilizado) no cambia.

### Cuándo se lee el costo

| Botón | Qué hace |
|---|---|
| «Pasar al cierre de ingresos» (cierre de costos) | Deja el cierre en «Cerrado», recalcula y guarda los indicadores de cada obra del periodo y crea la actividad de calcular |
| «Calcular el periodo» / «Recalcular» (contador, «Hace el cierre») | Lee el costo en ese momento. Con el cierre de costos abierto calcula como vista previa: el control queda «Falta algo» con «El cierre de costos del mes no está cerrado» |
| «Marcar como revisado» (puesto con «Revisa el cierre de ingresos») | Recalcula con permisos del sistema y luego revisa los controles: lo revisado tiene siempre el costo final |

La pestaña «Respaldo del cálculo» muestra las cifras de entrada: fecha de la
lectura, AC, EV, BAC, CPI, costo estimado, precio y provisión.

### Quién revisa

Casilla nueva `review_income` («Revisa el cierre de ingresos») en «Alcance
por puesto». `action_review` exige esa casilla (antes, el grupo «jefatura de
proyectos»). El botón de la ficha se ve con el campo calculado `can_review`;
el de la cabecera de la lista, con la clave de contexto `accrual_can_review`
que pone el paso 7. Quien tiene la casilla ve el menú «Cierre» y abre el paso
7 aunque no haga el cierre.

### Volver a borrador el cierre de costos

- Con cierres de ingresos del periodo contabilizados no procede: «Vuelva a
  borrador primero los cierres de ingresos contabilizados: ‹obras›».
- Antes de anular abre el diálogo `construction.accrual.confirm.wizard`, con
  los asientos del cierre de costos que se anulan y los cierres de ingresos
  revisados que vuelven a borrador.
- Al confirmar, los revisados vuelven a borrador con un mensaje en su
  historial y se cierran las actividades de paso del periodo.

### Actividades de paso entre roles

El periodo suma `mail.activity.mixin`. `_accrual_handoff(clave)` crea una
actividad «Por hacer» para cada usuario de los empleados cuyo puesto tiene la
casilla del paso, sin repetirla; `_accrual_handoff_done(clave)` la marca hecha.

| Momento | Actividad | Para |
|---|---|---|
| «Pasar al cierre de ingresos» | Calcular los cierres de ingresos de ‹periodo› | «Hace el cierre» |
| «Calcular el periodo», con el cierre de costos cerrado | Revisar los cierres de ingresos de ‹periodo› | «Revisa el cierre de ingresos» |
| Se revisa la última obra en borrador | Contabilizar los cierres de ingresos de ‹periodo› | «Hace el cierre» |
| Se contabiliza la última obra | (se cierra la de contabilizar) | — |

### Los S/ 0.01 de Rutina integral (criterio 4)

En `creval_dev_1` el costo de Rutina integral es S/ 1,120.00 en una sola
clave analítica (obra, especialidad, partida), que el real contable reparte
entre cuatro líneas del plan por su costo planificado. Cada parte se
redondeaba por separado: 164.80 + 329.59 + 198.37 + 427.25 = 1,120.01. Ahora
la última línea de cada clave lleva el residuo del redondeo y el real
contable suma el costo contable al céntimo.

### Hallazgos de la verificación en `creval_dev_1`

- El jefe de la línea, sin acceso a Contabilidad, no podía abrir el periodo:
  la ficha contaba los asientos leyéndolos. Ahora se cuentan con permisos del
  sistema y el botón «Asientos» solo lo ve quien tiene Contabilidad.
- El «Costo meta del avance» (valor ganado, EV) salía siempre en 0 desde el
  paquete 9: los indicadores guardados de la cartera no traen el EV. El
  puente lo deriva de CPI = EV ÷ AC al guardar los indicadores.
- Con el costo del mes, el costo estimado (AC + (BAC − EV) ÷ CPI) de las
  obras con poco avance es muy alto: BOSCH, con 0.22 % de avance, CPI 0.09
  y BAC S/ 485,419, da un costo estimado de S/ 5.2 millones y una provisión
  por contrato oneroso de S/ 4.67 millones. Es la fórmula pedida (punto 5);
  antes no se veía porque el CPI salía en 0. Queda para la decisión de la
  contadora si con poco avance la provisión debe usar otra estimación (por
  ejemplo, el BAC hasta un avance mínimo).

### Lo que no cambia

El ingreso del periodo y su asiento, los asientos del cierre de costos, la
lectura del Inicio desde lo guardado y las obras sin la función.

## 4. Diferencias frente al requerimiento

| Código | Diferencia | Motivo |
|---|---|---|
| CR-91, punto 7 | «Calcular el periodo» con el cierre de costos abierto (vista previa) no crea la actividad de revisar | En vista previa no se puede revisar; la actividad llega cuando se calcula con el cierre de costos cerrado |
| CR-91, punto 7 | Un administrador sin puesto con la casilla no recibe actividades | Las actividades siguen a «Alcance por puesto», como pide el requerimiento |

## 5. Pruebas

`al_construction_planner_account/tests/test_package10_income.py`, con un
contador y un jefe de la línea sin derechos de administrador:

| Prueba | Criterios |
|---|---|
| `test_cr91_cost_of_the_month_and_handoffs` | 1, 3, 5, 7 y 8 (prueba de regresión: el avance se calcula antes del asiento de S/ 1,000; con el código del commit `751712c` el costo del cierre de ingresos sale en 0) |
| `test_cr91_cost_closing_back_to_draft` | 6 |
| `test_cr91_reviewer_scope` | 8 (jefatura de proyectos sin la columna) |
| `test_cr91_accounting_actual_rounding` | 4 (S/ 100 entre tres líneas iguales daba 99.99) |
| `TestPackage10IncomeTour.test_tour_contract_account_cost` | Prueba de pantalla de la Cuenta del contrato con el costo del mes |

Las pruebas de la entrega 3 del paquete 9 se ajustaron: el jefe de la línea
revisa con su fila de alcance y la prueba del contrato oneroso fija los
indicadores con `_accrual_cost_indicators`.

## 6. Tabla final por código

| Código | Commit | Versión | Pruebas | Diferencias |
|---|---|---|---|---|
| CR-91 | `06290314`, `56eaca3f` y `0023d376` | `al_construction_planner_account` 20261130.3 | 5 nuevas; suite de los cinco módulos del paquete 9: 0 fallos de 43 (30-nov-2026) | Sección 4 |

## 7. Verificación en `creval_dev_1` (30-nov-2026)

Desplegado 20261130.3. Noviembre se recalculó con la versión corregida
(volver a borrador, calcular, revisar con el jefe de la línea de prueba y
contabilizar). Puesto de prueba «Jefe de la línea (PRUEBA ALTA)» con «Revisa
el cierre de ingresos»: CREVAL debe indicar el puesto real.

| Obra | Costo del cierre de ingresos | Real contable | Antes |
|---|---|---|---|
| BOSCH exacto | S/ 5,476.97 (CPI 0.09) | S/ 5,476.97 | S/ 0.00 (CPI 0.00) |
| Capacitación presupuestos | S/ 4,585.19 | S/ 4,585.19 | S/ 3,748.14 |
| Rutina integral | S/ 1,120.00 | S/ 1,120.00 | S/ 1,120.00 frente a 1,120.01 |

Capacitación: el requerimiento esperaba S/ 4,585.20, que era el real
contable con el céntimo de redondeo del reparto; el costo contable es
S/ 4,585.19 y las dos cifras ahora coinciden.
