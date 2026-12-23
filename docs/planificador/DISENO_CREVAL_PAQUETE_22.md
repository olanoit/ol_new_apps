# Paquete 22 de CREVAL: hojas de presupuesto y planificación, y carga del presupuesto

Requerimiento: «Planificación paquete 22» (22-dic-2026), CR-167 a CR-174 y CR-203. La rama
`19.0-paquete-22` nace de `19.0-paquete-24`.

## Entregas

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-167 | La sesión que arma la hoja de planificación ya no escribe encima de lo armado; una hoja incompleta lo dice y se puede «Volver a armar la hoja» | `al_construction_planner_spreadsheet/models/sheet_session.py` y `static/src/sheet_session.js` |
| CR-168 | Un ítem numérico de Excel se lee como se ve en el archivo; «Nivel» cuenta todos los tramos. Plantilla 8 | `budget_item_texts` en `al_construction_planner/models/common.py`; `LEVEL` en `budget_sheet.py` |
| CR-169 | «Cuentas de catálogo de los títulos»: elegir, sugerir y recordar la cuenta de cada título, en la venta y en la planificación | `construction_level_account_alias.py` (núcleo); `models/title_accounts.py` y `static/src/title_accounts.js` (hojas) |
| CR-170 | La cotización dice si su hoja tiene cambios sin pasar; al solicitar la aprobación o confirmar, avisa o se detiene | `al_construction_planner_spreadsheet/models/sheet_pending.py` |
| CR-171 | Modalidad y contratista por título; «Contratista» en CONTRATAS | `static/src/sheet_rows.js` (`titleAssigned`, `partnerWritten`); `CONTRATAS_PLAN` en `budget_sheet.py` |
| CR-172 | «Unidades sin equivalencia» al importar, en el libro y al validar la hoja | `construction.uom.alias` (núcleo); `wizards/uom_match.py` (Ventas); `models/unknown_uoms.py` y `static/src/unknown_uoms.js` (hojas) |
| CR-173 | Avance, corte y valorizado en el texto de la factura | `al_construction_planner_sale/models/construction_invoice_text.py` |
| CR-174 | Análisis de precios unitarios en PDF | `report/construction_apu_report.xml` y `wizards/apu_print_wizard.py` (núcleo y Ventas) |
| CR-203 | El vencimiento del fondo sigue a la fecha del borrador | `al_construction_planner_sale/models/account_move.py` |

## Decisiones de diseño

- «Cambios sin pasar» se calcula de las revisiones de la hoja: solo las que cambian un dato
  en las pestañas del presupuesto, posteriores al último envío y no deshechas. Cuentan
  también las que Odoo archiva al guardar la copia de la hoja. Es la misma función para la
  hoja de presupuesto y la de planificación (`_construction_last_edit`).
- Rehacer la hoja borra sus revisiones. `construction_unsent_date` conserva la fecha de lo
  que faltaba pasar.
- Los porcentajes del pie se definen en un solo lugar, OBRA de la hoja de presupuesto. En la
  de planificación son de consulta.
- El estado de la hoja se lee con `sudo`: quien aprueba lo ve sin tener acceso a Documentos.
- La cuenta de catálogo de un título y la equivalencia de una unidad se recuerdan por
  compañía. Quien cotiza las guarda desde la ventana, sin administrar la configuración: solo
  agrega y no cambia las que hay.
- Una unidad se compara igual y, si no hay, sin los puntos y barras de los extremos. La
  sugerencia exige las mismas cifras: «m2» no propone «m3».
- La asignación por título corre donde se escribe la celda. Por eso sirve también al pegar y
  se deshace de una vez.
- `Collector` (`models/common.py`) es la lista que un método llena desde el contexto. Odoo
  reutiliza el entorno de dos contextos iguales y dos listas vacías lo son.

## Diferencias frente al requerimiento

Hojas:

- **CR-167.** PRESUPUESTO no tiene columnas de días ni de predecesora: esos datos están en
  CRONOGRAMA. La hoja se rearma con lo que conserva y toma de la venta lo que falte.
- **CR-169.** El libro de Excel con destino «Presupuesto» y obra ahora avisa de los títulos
  sin cuenta en lugar de dar error. El error queda para el plan.
- **CR-169.** Una cuenta elegida en la hoja de planificación llega a la obra y no cambia la
  cotización vendida.
- **CR-169.** Un nivel en modo «Mixto» crea la cuenta que falta y no pide elegirla. En
  `creval_dev_1` la sub-especialidad es «Mixto»: con ZZ-TIENDA la ventana lista un título (1)
  y no los tres del ejemplo, que se comprueban en la prueba con los dos niveles en «Catálogo».
- **CR-170.** «Traer de Odoo» y «Actualizar insumos» cuentan como cambios: escriben datos que
  la cotización no tiene.
- **CR-170.** Deshacer algo que ya se había pasado también es un cambio.
- **CR-170.** El ajuste nace en «Avisar». Con «Avisar», el detalle queda en el historial de la
  cotización.
- **CR-171.** Si el título ya tiene contratista y se le elige la modalidad, las partidas que
  la toman reciben también el contratista. Así el orden de las dos elecciones no importa.
- **CR-171.** Vaciar la celda del título no cambia sus partidas.
- **CR-171.** Las partidas con orden se leen al abrir la hoja. Una orden emitida con la hoja
  abierta se respeta desde la siguiente vez que se abre.
- **CR-171.** «Código del APU» se muestra u oculta al entrar a la pestaña CONTRATAS.
- **CR-172.** En el libro de Excel el botón es «Guardar unidades y revisar»: con la unidad
  elegida el libro se vuelve a leer antes de «Enviar».
- **CR-172.** Una partida de PRESUPUESTO con una unidad desconocida quedaba en Unidades sin
  aviso al pasar la hoja. Ahora es un error, con su botón «Elegir unidades».

Factura y APU:

- **CR-173.** `{avance}` y `{avance_acumulado}`: lo confirmado de las partidas del contrato
  entre el precio total de esas partidas. No cuentan los cambios de obra (adicionales y
  deductivos) ni el pie del presupuesto, ni arriba ni abajo de la división (decisión del
  23-dic-2026). La definición final del texto llega con el paquete 27.
- **CR-173.** El acumulado suma las valorizaciones confirmadas o facturadas con corte
  anterior. Reimprimir una antigua no incluye las posteriores.
- **CR-173.** `{os}` se toma también del contrato de obra de las valorizaciones por partidas.
- **CR-174.** El costo impreso es el «Costo del APU» de la línea, sin holguras. Si no coincide
  con la suma de la receta, el asistente avisa antes de imprimir.
- **CR-174.** Los parciales van con dos decimales y el subtotal redondea la suma una vez: puede
  verse un céntimo de diferencia.
- **CR-174.** Los recursos en «% del costo directo de un grupo» salen como nota: solo tienen
  monto en el plan.
- **CR-203.** Al cambiar la fecha se toma también el plazo de cobro vigente del contrato, como
  ya hacía la publicación. Solo rige en facturas de valorización en borrador.

## Pruebas

| CR | Pruebas |
|---|---|
| CR-167 a CR-172 | `al_construction_planner_spreadsheet/tests/test_creval_package22.py` y `static/tests/sheet/{tienda,title_accounts,contractors}.test.js` |
| CR-168, CR-172 | `al_construction_planner_sale/tests/test_creval_package22_import.py` |
| CR-173, CR-203 | `al_construction_planner_suite/tests/test_creval_package_22_sale.py` |
| CR-174 | `al_construction_planner_suite/tests/test_creval_package_22_apu.py` |

Las personas de las pruebas no tienen derechos de administrador. Los datos (ZZ-TIENDA y
ZZ-SEDE) son ficticios.
