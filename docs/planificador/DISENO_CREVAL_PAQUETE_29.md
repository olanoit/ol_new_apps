# Paquete 29 de CREVAL: cronograma valorizado, cobranza prevista y curva S

Requerimiento: «Planificación paquete 29» (22-dic-2026), CR-210 a CR-214. La rama
`19.0-paquete-29` nace de `19.0-paquete-27`, que contiene el 26.

## Entregas

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-213 | La curva S usa el costo del CPI en cada fecha; la leyenda abre sus apuntes | `al_construction_planner_sale/models/construction_accounting.py`, `construction_indicators.py`; regla contable en `al_construction_planner_account/models/accrual_cost_period.py` |
| CR-214 | Los dos avances, con su nombre, en el tablero y en el portal | `construction_board.py` del núcleo; `construction_valuation_progress.py`; `al_construction_portal*` |
| CR-210 | El contrato manda en la previsión; un solo método entrega las condiciones | `al_construction_planner_sale/models/construction_contract_terms.py` |
| CR-211 | Cinco frecuencias de corte y «Próximos cortes» | el mismo archivo; `migrations/20261225.7` |
| CR-212 | La previsión, el Cronograma, la ficha y las metas cierran en la venta | `models/construction_forecast_prices.py`, `project_income.py`, `construction_schedule_report.py` |

Además, la ficha del contrato la abre quien ve montos y el gerente de operaciones (lectura de
`construction.contract.account.line`); quien solo consulta el plan o ejecuta la obra sin ver montos, no.
El menú «Contratos de obra» sigue la misma regla.

## Decisiones de diseño

- Las condiciones se leen del contrato en el momento. La pestaña usa campos calculados que no se
  guardan; los de la obra quedan como estaban y vuelven a verse sin contrato.
- Quien ve la obra ve las condiciones aunque no lea contratos: se leen con `sudo` y el enlace se
  muestra solo si la persona puede abrir la ficha.
- El pie se reparte entre las partidas del contrato según su precio, con el mismo alcance de la
  valorización (toda la venta o la especialidad). Por eso previsión y valorización coinciden.
- La última valorización amortiza lo que falte del adelanto y así cierra al céntimo.
- La venta en otra moneda se convierte toda al cambio de hoy, en la previsión y en la ficha.
- La fila «al cierre» del Cronograma queda para las obras sin días de devolución en el contrato.
- Los puntos de la curva leen los apuntes una vez y los acumulan.

## Respuestas a las consultas

1. **Datos de la obra.** Se leen del contrato al momento, sin copia.
2. **Contratos en «Semanal».** Sí. El campo guarda historial: si alguien lo pasó a «Semanal», la
   actualización lo respeta. Al crear un contrato no queda registro; uno creado ya en «Semanal» se
   toma como valor por defecto y recibe la frecuencia de su obra.
3. **Corte a mitad de semana con entregas semanales.** Confirmado con una prueba: con corte mensual,
   el 31/10 toma la entrega del 22/10 al 28/10 y deja la del 29/10 al 04/11 para el siguiente.
4. **Base del fondo.** La opción «Con IGV» no tiene efecto en ningún cálculo. Se recomienda
   ocultarla en otro paquete, salvo que un cliente la pacte.

## Diferencias frente al requerimiento

- **CR-210.** Un contrato en borrador y otro vigente de la misma venta: manda el vigente, sin aviso.
- **CR-211.** «Quincenal» con dos días que caen en el último día del mes (30 y 31 en febrero) da un
  solo corte.
- **CR-212.** El aviso nombra solo los conceptos del pie que tiene la venta. Si no hay pie, no lleva
  el segundo importe.
- **CR-212.** La curva se dibuja por fecha: entre el último cobro y la devolución del fondo conserva
  la distancia aunque la tabla omita esas semanas.
- **CR-212.** El adicional se prevé en la valorización de la fecha de su línea en el plan.
