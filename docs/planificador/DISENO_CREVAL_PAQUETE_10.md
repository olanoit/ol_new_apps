# Paquete 10 de CREVAL · Correcciones del costo devengado y catálogo de partidas

Estado: **entregas 1 (CR-91) y 2 (CR-84 y CR-73) hechas y desplegadas en
`creval_dev_1`; entrega 3 (CR-92, CR-93, CR-94, CR-96 y CR-97) hecha en el
repositorio**. Entregas 4 y 5 por hacer, en el orden del requerimiento:

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | CR-91 (bloqueante) | Hecha (ver la tabla final) |
| 2 | CR-84 y CR-73: catálogo, alias, importación y paso al catálogo | Hecha y desplegada (sección 8) |
| 3 | CR-92, CR-93, CR-94, CR-96 y CR-97 | Hecha (sección 9) |
| 4 | CR-95 | Hecha (sección 13) |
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

## 8. Entrega 2 · CR-84 y CR-73 · Catálogo de partidas y paso al catálogo

### Ubicación

| Pieza | Módulo |
|---|---|
| Catálogo, alias, sub-especialidades, propuestas, importación, función del perfil, paso al catálogo | `al_construction_planner` (núcleo) |
| Columna «Administra el catálogo de partidas» de «Alcance por puesto» | `al_construction_planner_account` (el núcleo no depende de Empleados) |
| Partida del catálogo en la línea de venta, libro de APU y presupuesto, «Usada en» de cotizaciones | `al_construction_planner_sale` |
| Columnas de PRESUPUESTO, lista en LISTAS, complemento que llena la fila, bloqueo de «Traer la venta» | `al_construction_planner_spreadsheet` |

### Configuración (no código)

- Función «Catálogo de partidas» del perfil (nace apagada, vale para toda la base).
- Prefijo del catálogo (tres letras) en la cuenta analítica de cada especialidad.
- «Nivel del catálogo» en cada nivel de la plantilla: especialidad, sub-especialidad o partida. Su plan analítico recibe las cuentas que crea el catálogo.
- «Aprobar partidas nuevas» (encendido por defecto) y «Similitud para Parecida» (85 %) en la compañía.
- «pto» = «und»: la unidad «pto» con «und» de referencia y factor 1 (configuración de unidades).

### Modelo

- `construction.partida`: código, nombre, unidad, especialidad principal (solo da el prefijo), sub-especialidad, partida base (variante), análisis base (receta), estado (propuesta, aprobada, archivada), quién la propuso y desde qué documento, unida a, motivo del rechazo, cuenta analítica, alias, «Se usa en» y «Usada en».
- Código: `ARQ-0001` (correlativo por prefijo y compañía), variante `ARQ-0001-UND`, sub-especialidad `ARQ-S01`, propuesta `PROP-0001` (secuencia). El código no cambia al mover la partida.
- `construction.partida.alias`: nombre, cliente (vacío = todos), código del cliente y origen (manual, importación, hoja, unión, paso al catálogo). «Separar como partida» deshace una unión.
- Búsqueda (`_construction_match`): exacta por nombre normalizado (sin ítem, tildes, mayúsculas ni espacios dobles), por alias del cliente o parecida (similitud ≥ umbral). La sección del cliente solo desempata. Con otra unidad, la variante.
- Tarea: `construction_partida_id`, `construction_partida_group_id` e `construction_item`. Con la función encendida y el nivel en «Catálogo» o «Mixto», la cuenta del nivel es la del catálogo; sin partida del catálogo, «Mixto» crea la cuenta por obra como hoy.

### Propuestas

Desde la hoja o la importación (`_construction_propose`): con «Aprobar partidas nuevas» nace propuesta con código provisional y actividad para cada usuario del grupo «Administra el catálogo de partidas»; sin él entra aprobada y el aviso pide revisar si repite otra. Un reenvío del mismo documento, nombre y unidad reutiliza la propuesta. «Aprobar» da el correlativo y la cuenta; «Unir» deja la propuesta como alias de la elegida (en la variante de su unidad) y mueve tareas y líneas de venta; «Rechazar» archiva con motivo y avisa a quien la propuso. Las propuestas aparecen en «Pendientes de hoy» del Inicio. «Traer la venta» no procede con partidas propuestas y las nombra.

### Paso al catálogo (CR-73)

Asistente de tres pasos desde la plantilla («Pasar al catálogo», solo con la función y para el administrador del planificador). Agrupa las cuentas por obra de los niveles con «Nivel del catálogo» por nombre normalizado y unidad; primero compara con el catálogo y sus alias. Los grupos «Parecido» quedan por revisar («Confirmar», «Separar», «Unir con…»). Al confirmar, en una transacción: crea o reutiliza la partida o la sub-especialidad, pasa las tareas (con su ítem y su nombre), guarda los alias de los parecidos, reescribe `analytic_distribution` de todo modelo y los many2one a cuentas analíticas (salvo la cuenta de tareas fuera del paso), recalcula los planes y archiva las cuentas sin referencias. La vista previa en Excel tiene tres hojas y no escribe nada.

Destino 9/79 de los asientos publicados: la reasignación cambia la cuenta analítica de la línea y Odoo vuelve a crear sus apuntes analíticos; el asiento, su número, su estado y sus importes no cambian. El destino de la localización sale del centro de costo de la línea; si una cuenta de partida de obra se usaba como centro de costo de destinos, hay que revisarlo antes del paso en producción (por verificar en `creval_dev_1`).

### Diferencias frente al requerimiento

| Punto | Diferencia | Motivo |
|---|---|---|
| CR-84, 8 | Las columnas del catálogo van al final de PRESUPUESTO (fuera del grupo plegable, junto a «Especialidad» con el grupo cerrado), no después del ítem | Ponerlas después del ítem mueve las letras de todas las fórmulas de las hojas ya creadas; el rediseño de las hojas es de un paquete posterior |
| CR-84, 8.3 | Resuelto el 01-dic: colores de propuesta (violeta) y de las celdas a completar (amarillo) o del catálogo (gris) por formato condicional | — |
| CR-84, 11 | Resuelto el 30-nov y el 01-dic (subpartidas, CONTROL, «Partida del catálogo», «Origen», «Fuera de la venta» y lo vendido en gris); la hoja no protege celdas: el envío conserva lo vendido y avisa | La hoja de cálculo de Odoo no tiene celdas protegidas |
| CR-84, 10 | Los reportes internos agrupan por la cuenta analítica del catálogo (el plan de Partida), no por un campo nuevo; la variante no suma dentro de su base en el reporte nativo | Las cuentas analíticas de Odoo 19 no tienen jerarquía |
| CR-84, 4 | Una variante de unidad que falta se crea aprobada | Su base ya está aprobada; el código es el de la base con el sufijo |
| CR-73, 3 | La especialidad principal propuesta es la más frecuente entre las cuentas del grupo; el nombre, el más frecuente | Como pide el requerimiento |
| CR-73, «Si se equivoca» | Volver un nivel a «Por obra» con el mismo asistente no se hizo | Pide repartir de nuevo cada apunte por obra; se diseña aparte si se necesita |
| CR-73, 4.3 | No se distinguen automáticamente los nombres que solo agregan color, marca o plano: todo nombre de un grupo «Parecido» confirmado queda como alias, y el administrador los borra | No hay regla confiable para detectarlo |
| Carga inicial | El libro «CREVAL_Catalogo_Partidas_Alias» no llegó con el requerimiento: «Importar catálogo» tiene plantilla propia (Partidas y Alias) | Falta el archivo |

### Pruebas

| Prueba | Criterios |
|---|---|
| `al_construction_planner/tests/test_partida_catalog.py` (9) | CR-84: códigos y cuentas, variantes y «pto» = «und» (12), exacta, alias y parecida (6 y 13), propuesta y aprobación (3, 5 y 8), unión y rechazo (4), sin aprobación (11), cuenta del catálogo en la tarea (CR-73, 7), pendiente del Inicio y función apagada (9), importación |
| `al_construction_planner/tests/test_catalog_migration.py` (2 + 2 de pantalla) | CR-73: 1, 2, 3, 4, 5, 6, 8, 9 y 10; cuenta con referencias que no se archiva; recorrido del catálogo y del asistente |
| `al_construction_planner_suite/tests/test_package10_catalog_sale.py` (2) | CR-84: 2, 3, 4, 6, 12, 13 y 14 con el libro de APU y presupuesto; tarea con partida e ítem |
| `al_construction_planner_account/tests/test_package10_catalog.py` (1) | CR-84, 8: permiso por puesto |

Usuarios: presupuestador, administrador del catálogo y del planificador, ninguno con derechos de administrador.

Regresión (30-nov-2026): núcleo, venta, hoja, suite, mobiliario y los cinco módulos del paquete 9, 942 pruebas; 4 fallas de la hoja que esperaban la plantilla 4 (o el nombre del plan de antes del paquete 1.25) se ajustaron y pasan.

## 9. Entrega 3 · CR-92, CR-93, CR-94, CR-96 y CR-97

### CR-92 · Cambio de material con los niveles del consumo y costo de la ubicación

- El cambio de obra con `construction_consumption_id` no muestra «Aprobar» y su `action_approve` no procede fuera del consumo. Al terminar la validación por niveles del consumo (`_write_approved`), el sistema aprueba sus cambios en borrador (las líneas entran al plan). Con «Consumo de obra: gerencia» archivada, aprueba el coordinador solo; con el dominio `[('change_ids', '!=', False)]` en esa definición, la gerencia aprueba solo los consumos con cambio.
- Devolver el consumo anula sus cambios en borrador y el material vuelve a «sin partida»; al reenviar se arma un cambio nuevo.
- Devuelve un consumo aprobado el grupo de la definición «Consumo de obra: gerencia» (o la jefatura de proyectos). La definición pasa a «Requerimientos de obra: gerencia de operaciones» con una migración y el gancho de instalación, solo si sigue en la jefatura (es `noupdate`).
- Costo: promedio ponderado móvil de la ubicación de la obra y sus hijas (sin «Dañados») hasta el corte. Transferencia interna: el costo del producto en la fecha del movimiento; compra recibida en la obra: su valor entre su cantidad. Sin entradas, el costo de la compañía. La línea muestra el costo y su origen; el cambio de obra toma el mismo costo.
- «Devolver» un consumo aprobado fallaba: el asistente de devolución de Odoo 19 no devuelve movimientos hacia una ubicación de inventario. Ahora es una transferencia inversa de la ubicación de consumo a la obra.

### CR-93 · Días de venta

El cierre de ingresos guarda el ingreso previsto por día (`sale_daily`), los días (`sale_days`) y «Fuera de plazo». El ingreso previsto sale del reparto diario del Cronograma valorizado (`_construction_revenue_by_day`, método nuevo del puente de ventas que también usa el cronograma). La Cuenta del contrato muestra «N días al dd/mm»; el Inicio divide la suma de lo devengado sin facturar entre la suma de los ingresos previstos por día. Los umbrales no cambian.

### CR-94 · Una sola aprobación en pantalla

Tareo y consumo con `_tier_validation_manual_config = True`. Campo «Le toca a» (nivel pendiente y su usuario) en la ficha y en la lista; pestaña «Historial de aprobación» con los niveles de la validación. Tareo: pestaña «Por persona» con una fila por persona, los días en columnas, la persona y los totales (Normales, HE 25 %, HE 35 %, Faltas, Partidas) fijos y desplazamiento de los días; «F» falta y «P» permiso; la tardanza, el descuento, la marcación y la corrección van en el título de la celda. Consumo: avance con un decimal y filtro «Solo con movimiento» por defecto.

### CR-96 · Costo de personal por partida y diferimiento

El reporte «Costo de personal por obra» lee el reparto por partida (`construction.accrual.labor.partida`): filas por obra y partida («Obra sin partida» sin partida), columnas por origen del reparto, horas e importe, y la persona al abrir. La línea por persona y el reparto dicen si las horas son «Aprobadas», «Calculadas por el sistema» o ambas. La asistencia posterior al corte dentro del mes, al costo por hora de cada persona, entra como fila de «Costos posteriores al corte» del cierre de costos y se difiere con el mecanismo del paquete 9 (gastos por devengar al último día del mes, reversión el día 1), contra la cuenta «Gasto de personal posterior al corte» de los parámetros del cierre.

### CR-97 · Pruebas, entregables y «Por especialidad»

- Pestaña «Por especialidad» del cierre de ingresos: costo acumulado y del periodo por la cuenta del primer nivel con plan analítico de la plantilla, «Sin especialidad» para lo demás y, aparte, las reversiones que el costo «a hoy» suma. Ingreso y margen dicen «Sin asignación de la venta» hasta el CR-79.
- Pruebas nuevas: equipos propios y postventa en el cierre de costos; tiempo del Inicio con 50 obras (menos de 2 s).
- Documento del paquete 9 al día: estado, diferencias corregidas y tabla final.

### Hallazgo de la verificación en `creval_dev_1`

El asiento del cierre de ingresos carga la pérdida por contrato oneroso a la
cuenta analítica de la obra. El costo contable la leía como costo: el cálculo
siguiente la habría sumado al costo acumulado y la provisión se habría
alimentado de sí misma (en BOSCH, S/ 4.67 millones). El costo contable de la
obra, el real contable y «Por especialidad» excluyen los asientos del cierre
de ingresos y sus anulaciones.

### Diferencias frente al requerimiento

| Punto | Diferencia | Motivo |
|---|---|---|
| CR-92, 2.2 | El costo de una transferencia interna es el del producto en la fecha del movimiento (historial de costos de Odoo), no `stock.move.standard_price` | En Odoo 19 ese campo es el costo actual del producto, no el de la fecha |
| CR-93, 1 | El plan es el vigente al calcular, no el vigente a la fecha de corte | Los planes reemplazados no guardan su vigencia por fecha |
| CR-94, 4 | La celda del día no abre la corrección: la corrección sigue en la pestaña «Detalle por día» | La tabla «Por persona» es una vista de lectura; una tabla editable necesita un componente propio |
| CR-94, 5 | Las líneas del consumo van ordenadas por partida, no agrupadas | Las listas dentro de una ficha no se agrupan en Odoo |
| CR-96, 3 | La cuenta de gasto que se acredita al diferir la asistencia es «Gasto de personal posterior al corte» de los parámetros del cierre | La planilla del mes llega en un asiento sin la persona |
| CR-97, 3 | Falta el recorrido de pantalla del portal (tareo, consumo del mes y conteo físico) | El portal no es el cliente web de Odoo; queda para la entrega de capturas |
| CR-97, 2 | Las capturas por criterio de los CR-75 a CR-90 se toman al desplegar esta entrega | Necesitan la base de desarrollo |

### Pruebas

| Prueba | Criterios |
|---|---|
| `al_construction_planner_account_stock/tests/test_package10_consumption.py` (5) | CR-92: 1 a 7; CR-94 del consumo |
| `al_construction_planner_account/tests/test_package10_sale_days.py` (2) | CR-93: 1 a 4 |
| `al_construction_planner_account_hr/tests/test_timesheet_labor.py` (2 nuevas) | CR-94 del tareo; CR-96: 2 y 3 |
| `al_construction_planner_account/tests/test_cost_closing.py` (1 nueva) | CR-97: equipos y postventa |
| `al_construction_planner_account/tests/test_package10_income.py` (1 nueva y «Por especialidad») | CR-97: tiempo del Inicio y pestaña por especialidad |

Regresión (30-nov-2026): ventas, suite y los cinco módulos del paquete 9, 718 pruebas, 0 fallos.

## 10. Revisión independiente del 30-nov-2026 y correcciones

Una revisión del código contra el requerimiento, punto por punto, encontró
defectos y faltantes. Corregido en esta versión:

| Hallazgo | Corrección |
|---|---|
| CR-92: el costo de la ubicación fallaba con productos de costo promedio o FIFO (`_get_standard_price_at_date` solo admite costo estándar) | `_accrual_price_at`: último valor del historial de costos hasta la fecha o el costo actual |
| CR-92: la aprobación del cambio de material se habilitaba con una clave de contexto que el cliente puede enviar | Solo aprueba el sistema (`env.su`), desde el consumo |
| CR-96: la cuenta «Gasto de personal posterior al corte» no estaba en Ajustes | Agregada al bloque «Cierre del devengado»; el mensaje dice dónde configurarla |
| CR-73: una partida ya en el catálogo en otra unidad recibía las tareas en la base | El grupo crea la variante (`base_target_id`) |
| CR-73 y CR-84: un número suelto al inicio se tomaba por ítem | `ITEM_PREFIX` exige niveles («1.01») o un separador («3) ») |
| CR-73, 7: con el nivel en «Por obra», la tarea con partida del catálogo quedaba sin cuenta | Solo usa la cuenta del catálogo en «Catálogo» o «Mixto» |
| CR-84, 13: «Importar catálogo» revivía archivadas y aprobaba propuestas | No cambia el estado de lo que ya existe; unidades por la tabla de equivalencias |
| CR-84, 7: tras un rechazo, el reenvío reutilizaba la propuesta archivada | Propone de nuevo |
| CR-94, 5: el avance salía con tres decimales | Un decimal |
| CR-93, 3: el Inicio no decía la fecha de corte ni «Fuera de plazo» | Los muestra; migración que rellena los cierres anteriores |
| CR-84, 10: la partida del catálogo no se veía en la cotización | Columnas en las líneas de la orden |

Diferencias y pendientes que la revisión encontró y siguen abiertos:

| Punto | Pendiente |
|---|---|
| CR-84, 8 | Hecho el 01-dic (análisis base: se propone si está en la pestaña APU): «Insertar fila de partida», colores de propuesta y catálogo, «Traer de Odoo» actualiza las propuestas (sin pruebas automáticas; valida el usuario en `creval_dev_1`) |
| CR-84, 11.1 | Hecho el 01-dic a medias: la hoja de Odoo no protege celdas; lo vendido va en gris en PLAN y el envío conserva lo vendido y avisa si se cambió el nombre. 11.5 hecho (sección 14) |
| CR-84, 9 | Hecho el 01-dic: lista «Partidas parecidas» en la revisión del asistente (aceptar, otra partida o proponer) |
| CR-84, 14 | Hecho el 01-dic: con la función apagada, las columnas del catálogo quedan ocultas y sin lista (misma plantilla 5) |
| CR-84, 7 | Hecho el 01-dic: la unión mueve la analítica y guarda lo que movió; «Separar como partida» lo devuelve |
| CR-84, 2 | Hecho el 01-dic: «Usada en» lista las tareas y las líneas de cotización |
| CR-73, 6 | Hecho el 01-dic: la plantilla de niveles tiene historial (cambios de analítica de sus niveles y el mensaje del paso al catálogo) |
| CR-73 | Volver a «Por obra» después del paso al catálogo no tiene asistente: se hace restaurando el respaldo tomado antes del paso (paso 2 del despliegue). Rendimiento del agrupado con miles de cuentas sin medir. La regresión de mobiliario con el «Rubro» y el catálogo encendido se hizo el 01-dic |
| CR-94, 3 | Hecho el 01-dic: «Devuelto por» y «Devuelto el» junto al motivo, en el tareo y el consumo |
| CR-92, 1.2 | Hecho el 01-dic: cambio neto inverso aprobado por el sistema al devolver un consumo aprobado |
| CR-92, 1.6 | Hecho el 01-dic: ayuda «Aprobación del consumo de obra» en «Parámetros del cierre», con enlace a la validación por niveles |
| CR-96 | Hecho el 01-dic: prueba con RR. HH., asiento de diferimiento (30/11 y reversión 01/12) y paso a «Aprobadas». La prueba encontró horas dobles cuando el tareo aprobado pasa la fecha de corte; corregido |
| CR-84, 7 | Hecho el 01-dic: no se quita el permiso a quien lo tiene por su puesto en otra compañía |
| Entregables | Recorridos de pantalla del tareo, el consumo, el reporte de personal, las hojas y el portal; prueba del PDF con alias; capturas junto a la maqueta y las del paquete 9 |

## 11. Tabla final por código (al 30-nov-2026)

| Código | Commits | Estado | Pruebas |
|---|---|---|---|
| CR-91 | `06290314`, `56eaca3f`, `0023d376` | Completo | `test_package10_income` |
| CR-84 | `cc69ba59`, `7e5ac4e0` y correcciones de la revisión | Servidor y hoja de presupuesto; faltan la hoja de planificación y lo de la sección 10 | `test_partida_catalog`, `test_package10_catalog_sale`, `test_package10_catalog` |
| CR-73 | `cc69ba59` y correcciones de la revisión | Asistente completo; falta volver a «Por obra» y la regresión de mobiliario | `test_catalog_migration` |
| CR-92 | `671d447c` y correcciones de la revisión | Completo salvo lo de la sección 10 | `test_package10_consumption` |
| CR-93 | `671d447c` y correcciones de la revisión | Completo | `test_package10_sale_days` |
| CR-94 | `671d447c`, `b2edf872` | Hecho con las diferencias declaradas; falta el recorrido de pantalla | `test_timesheet_labor`, `test_package10_consumption` |
| CR-96 | `671d447c` y correcciones de la revisión | Hecho; faltan pruebas de la sección 10 | `test_timesheet_labor` |
| CR-97 | `671d447c` | Faltan capturas del paquete 9 y recorrido del portal | `test_cost_closing`, `test_package10_income` |
| CR-95 | (entrega 4, 01-dic-2026) | Hecho, con las diferencias de la sección 13 | `test_package10_income` (`test_cr95_cards_report_and_status`), recorrido del Inicio y del periodo |
| CR-79 | — | Por hacer (entrega 5) | — |

## 12. Subpartidas de la obra en la hoja de planificación (CR-84, punto 11)

- **Hoja**: «Insertar subpartida» (clic derecho en la celda o en la fila, y
  Planificación de obra › Insertar subpartida) inserta debajo de la partida
  una fila con el ítem siguiente («02.01.01», «02.01.02»…) y las fórmulas de
  la fila, y la fila correspondiente en CONTROL. PLAN suma tres columnas
  calculadas: «Partida madre», «Origen» (Venta, Obra o Fuera de la venta) y
  «Partida del catálogo» (la de la partida o la de su madre). El ítem se
  escribe como texto, para que «01.01.01» no se lea como fecha.
- **CONTROL**: la fila de una subpartida dice «Subpartida»; la de su partida
  avisa «Las subpartidas suman 300.00 de 340.00 m2» cuando no cuadran (el
  metrado de la partida es el de obra o, si está vacío, el vendido).
- **Envío** (`_apply_subpartidas`): cada fila de PLAN que no está en
  PRESUPUESTO y cuelga de una partida vendida crea (o actualiza, por su ítem)
  una tarea hija en el nivel siguiente de la plantilla, con el metrado, la
  modalidad y las fechas de la fila y el análisis de precios unitarios de la
  partida. La partida deja de generar líneas propias y pierde su receta en la
  tarea (la línea de venta conserva el análisis vendido): su costo es el de
  sus subpartidas. La subpartida no está en el catálogo: en «Mixto» tiene su
  cuenta por obra en su nivel y, por la ruta, la de su partida.
- La partida madre se calcula con `SUBSTITUTE` y `FIND`: `TEXTAFTER` con
  índice negativo no devuelve el último tramo de un ítem con ceros («01»).
- Pruebas: `test_package10_subpartidas` (servidor, criterio 7) y el recorrido
  `al_construction_plan_subpartida` (navegador: insertar dos subpartidas,
  filas de CONTROL, aviso con 60 + 30 de 100 y sin aviso con 60 + 40).

## 13. Entrega 4 · CR-95 · Usabilidad

| # | Pantalla | Cómo queda |
|---|---|---|
| a | Inicio, «Por hacer (míos)» | El contador no se encoge ni se corta; se corta el texto del pendiente |
| b | Inicio, «Devengado, facturado y cobrado» | Tres líneas acumuladas por periodo (SVG dentro del Inicio, sin dependencias) con su leyenda y el último valor |
| c | Periodo, «Pasos del cierre» | Un botón por texto de `button_label` (Calcular, Generar, Cerrar, Abrir); la columna se llama «Calculado» |
| d | Periodo, «Estado por obra» | Cada estado como etiqueta de color con su texto y un botón al lado que abre ese paso de la obra (`_accrual_status_action`, que cada puente completa con `super()`) |
| e | Avance al corte | Un decimal; el avance no se suma en la fila agrupada (`aggregator=None`) |
| f | Tarjetas de las listas | Las de importe se calculan con la búsqueda activa (`search_domain`); las de conteo, como antes |
| g | Cierre de costos | Obra con salto de línea y 220 px mínimos; «Total» y «Calculado por el sistema» fijos a la derecha |
| h | Reporte «Devengado, facturado y cobrado» | Modelo de lectura `construction.accrual.income.billing` (una fila por cierre y concepto): el gráfico de líneas muestra las tres series |
| i | Parámetros del cierre | Abre los Ajustes con el ancla del bloque «Cierre del devengado» |
| j | Porcentaje fijo por obra | Mensaje de ayuda cuando no hay filas |

Diferencias: en (d) la celda no es el enlace; lo es el botón pegado a ella
(una lista dentro de una ficha no admite celdas con acción propia). En (e) la
fila agrupada queda vacía, que es la segunda opción del requerimiento.

Tres pruebas del paquete 9 suponían que el 01/12/2026 era una fecha futura
(la reversión del devengado quedaba programada). Ahora fijan la fecha del
sistema y no dependen del día en que se corren.

Hallazgo al verificar en `creval_dev_1`: quien no tiene acceso a Contabilidad
(por ejemplo, el administrador del planificador) no podía abrir el cierre de
costos del mes, el costo de personal ni el devengo de contratas, porque la
ficha leía sus asientos. La pestaña «Asientos» de las tres fichas es ahora de
quien tiene Contabilidad.

## 14. Entrega 5 · CR-79: contrato desde la venta y asignación a las partidas

Vive en el puente de ventas (`al_construction_planner_sale`,
`models/construction_contract_sale_price.py`) y se enciende con la función
«Catálogo de partidas» del perfil, sin condiciones por vertical.

- **Modelos nuevos.** `construction.contract.sale.price` (una línea de precio
  por línea de la orden: ítem, producto, partida del catálogo, cantidad, precio,
  importe y origen) y `construction.contract.sale.allocation` (reparto por
  porcentaje a partidas del catálogo, con su especialidad). Las líneas por
  tipología (`construction.contract.price`) y los hitos no se tocan.
- **Cuándo se llenan.** Al nacer el contrato en borrador con la confirmación de
  la venta, al agregar un cambio cobrable su línea a la orden (origen = el
  cambio) y con «Actualizar desde la venta» en el contrato (para los contratos
  que ya existían). La actualización no pierde el reparto hecho.
- **Reparto.** Línea con partida del catálogo: 100 % directo. Sin partida: fila
  vacía en ámbar; «Sugerir por descripción» usa la misma búsqueda del catálogo
  (nombre, alias del cliente y unidad) y solo propone partidas aprobadas.
  «Confirmar asignación» exige 100 % por línea y nombra las que no cumplen.
  Cambiar el reparto después lo devuelve a «Por confirmar».
- **Quién.** Reparten Ventas (presupuestos), el planificador del plan, ingresos
  y la administración del planificador; no necesitan escribir en el contrato.
- **Uso.** El cierre de ingresos reparte el ingreso acumulado de la obra por
  especialidad en la proporción del precio asignado y confirmado, y muestra el
  margen contra el costo devengado. El ingreso NIIF de la obra no depende del
  reparto.

- **Margen por partida.** Pestaña «Por partida» del cierre de ingresos: el
  ingreso acumulado en la proporción del precio asignado a cada partida, el
  costo devengado acumulado de los apuntes con la cuenta de la partida (plan
  del nivel «Partida» de la plantilla de la compañía) y el margen. Sin ese plan,
  el costo dice «Sin plan de partida».

- **Validación.** Por pedido del usuario (01-dic), los cambios de esta tarde
  (hojas, parecidas, unión con analítica, reversión del consumo aprobado) se
  desplegaron en `creval_dev_1` sin regresión automática: los valida el usuario.
- **Fuera de la venta (CR-84, punto 11.5).** Al enviar la hoja de
  planificación, cada fila de PLAN que no está en PRESUPUESTO, no cuelga de una
  partida vendida y no es un título entra a la obra como tarea con la marca
  «Fuera de la venta» (`construction_out_of_sale`), en el mismo título y nivel
  que sus hermanas vendidas, con su metrado y la partida del catálogo que se
  reconoce por nombre o alias exacto (si no, el envío lo avisa). Sin una
  hermana vendida con el mismo título no se agrega y se avisa. El contrato las
  lista bajo sus líneas de precio y la asignación marca la partida elegida que
  es de fuera de la venta. No llevan línea de venta ni receta: sus recursos los
  agrega el planificador.
