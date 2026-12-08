# Diseño del paquete 1.23 · Correcciones de la hoja de venta y de la hoja de planificación

Requerimiento: `docs/md/ALTA_Planificacion_Paquete_1.23_Correcciones_Hojas_Venta_Planificacion.pdf`
(versión 3, revisada el 07-dic-2026). Se programa en las tres entregas que propone.

Todo es de la vertical de mobiliario. Lo que toca código común se activa solo en las
hojas de mobiliario; las hojas de construcción, el puente de Ventas y sus pruebas no
cambian.

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M123-08, M123-01 y M123-02 | Desplegada en newallcenter_dev_1 y _2 (07-dic) |
| 2 | M123-04, M123-03, M123-05 y M123-07 | Desplegada en newallcenter_dev_1 y _2 (07-dic) |
| 3 | M123-06 y M123-09 a M123-14 | Desplegada en newallcenter_dev_1 y _2 (07-dic) |

## 1. Entrega 1

### M123-08 · Envío de la hoja por Oficina Técnica

`al_construction_planner_furniture/wizards/master_import_v18.py`.

- `_apply_rates`: crea o actualiza la lista de tarifas de la obra del envío con
  `sudo`, solo para ese registro. Quien llega ahí ya pasó el acceso al asistente
  (grupos de planificador). El menú de las listas de tarifas sigue siendo de
  administración.
- `_apply_contracts`: la prueba con Oficina Técnica encontró un segundo bloqueo,
  la plantilla de hitos de cobro (catálogo de toda la base, solo administración).
  Quien envía sin «administración» crea la plantilla que falta (`sudo`, ese
  registro) y usa la que ya existe sin cambiarla; el envío avisa que sus hitos
  los edita administración.

### M123-01 · Configuración regional de las dos hojas

`al_construction_planner_spreadsheet_furniture`.

- Parámetro de la compañía `construction_sheet_lang_id` («Configuración regional
  de las hojas») en Ajustes › Planificación de obra › Hoja de trabajo de
  mobiliario. `res.company._construction_sheet_locale()` devuelve la del
  parámetro; vacío, la del idioma del contacto de la compañía; sin ninguno, la
  del usuario, como antes.
- La hoja de venta (`sale_sheet.py`) y la de planificación
  (`project_project._construction_spreadsheet_data`) guardan
  `settings.locale`. «Actualizar a la plantilla vigente» rehace las dos con el
  mismo armado, así que corrige las hojas que ya existen.
- Fechas escritas por el sistema como número de fecha
  (`labor_budget_sheet.date_to_serial`): «Fecha de cotización», «Venta traída
  el» y las fechas de PROGRAMA que pasan a OBRA (`planning.js`). OBRA de la
  hoja de planificación y RESUMEN VENTA › Fecha tienen formato dd/mm/aaaa.

### M123-02 · Ruta de INICIO y Validar con un mismo criterio

- «Qué falta» toma los tres primeros nombres con `CHOOSEROWS(FILTER(…),1..3)`; `TAKE` no existe en la
  hoja de Odoo y `ARRAY_CONSTRAIN` se registra allí como `ARRAY.CONSTRAIN` (`planning_sheets.py`). Con eso el aviso de envío con
  pasos pendientes nombra el paso y lo que falta.
- Una pestaña vacía deja su paso en «Falta»: ACABADOS DE OBRA en la hoja de
  planificación y ACABADOS, PRECIOS y METRADO en la de venta.
- «Validar y enviar» vuelve a «Falta» si la hoja cambia después de validar:
  `watchValidation` (`planning.js`) escucha los comandos que cambian una
  pestaña de datos y, al cerrar el comando, reescribe ERRORES!A1 («Cambios
  después de la última validación…»). La fórmula del paso no cambia. Las
  escrituras del sistema (estado, parámetros, CONTROL, ERRORES) no cuentan.
- Validar suma las condiciones de INICIO que el análisis del importador no
  revisaba (`_construction_route_issues`): acabado sin tablero, TIPOLOGIAS, BOM
  o TARIFAS vacías, tipología en la obra sin módulos, sin materiales o sin
  precio, y tipología del ARBOL que no está en TIPOLOGIAS, con pestaña, fila y
  columna; no se repiten si el importador ya los informó. Acabado sin tablero,
  tipología sin módulos y tipología del ARBOL que falta son errores; pestaña
  vacía, sin materiales y sin precio son avisos.
- El panel muestra la cifra de la última validación de toda la hoja y, aparte,
  la de la pestaña activa.

### Pruebas de la entrega 1

- `test_worksheet_v18.test_technical_office_sends_without_admin`: envío con un
  usuario de Oficina Técnica sin administración.
- `test_package_123_e1.TestPackage123Sheets`: configuración regional de las dos
  hojas, fechas como número, ruta sin `TAKE`, pestañas vacías y Validar.
- `test_package_123_e1.TestPackage123Tour` (`package_123_e1_tour.js`), con
  Oficina Técnica: INICIO sin errores evaluado por la hoja, 25/10/2026 = 46 320 y
  01/02/2027 = 46 419, y la validación que vence al cambiar una celda.

## 2. Entrega 2

### M123-04 · Capacidad de filas y pegado por bloques

- Plugin común (`al_construction_planner_spreadsheet/static/src/paste_blocks.js`):
  exporta `pasteHooks`, un gancho por hoja abierta (clave: los `getters` del
  modelo). Sin gancho todo sigue igual; las hojas de construcción no lo
  registran. Con gancho, el `ClipboardPlugin` de la hoja no comprueba los
  paneles inmovilizados en el pegado que escribe el plugin (`patch` de su
  `allowDispatch`), así que no aparece el error falso.
- Mobiliario (`paste_rows.js`), registrado al abrir las dos hojas:
  - si el bloque no cabe en las filas con fórmulas, la hoja de planificación
    pregunta «El bloque tiene N filas y la pestaña admite M más. ¿Ampliar a X y
    pegar?»; al aceptar guarda la versión «Antes de pegar N filas en BOM»,
    amplía con `ensureCapacity` y pega; sin aceptar no pega nada;
  - un pegado de más de 50 filas guarda antes una versión;
  - el aviso dice «Pegado: N filas en A–I · K calculadas».
- «Planificación de obra › Ampliar filas…» en la hoja de planificación (300
  filas más, con versión antes).
- Las pestañas de datos nacen con tantas filas como fórmulas (`rowNumber` =
  filas + 1, también al ampliar). Si alguien agrega filas al pie, la
  planificación las amplía con sus fórmulas (con versión antes).

### M123-03 · Validar completo

- Hoja de venta (`_construction_sale_value_issues`): números y fechas escritos
  como texto, porcentajes fuera de 0 a 100, descuentos y cantidades negativos,
  rangos de piso invertidos, tipología sin pisos y fin anterior al inicio. Un
  error por celda, con lo que hay que escribir. Una fila sin Agrupador, pisos ni
  posición hereda los pisos de la de arriba, como «Piso desde usado (calc.)».
- BOM: un producto que no existe ni está en PRODUCTOS NUEVOS es error
  (`master_import_v18._analyze`), como en PIEZAS.
- La casilla «Crear los productos que no existen» viene desmarcada al enviar
  desde la hoja. Lo que el libro declara en PRODUCTOS NUEVOS se crea igual
  (`_construction_declared_codes`). Marcada, la vista previa lista los
  productos que se crearán.

### M123-05 · Producto y categoría con un solo formato

`product_pick.js`, al cerrar cada comando de la hoja de planificación:

- Producto (BOM, PIEZAS) y Tablero (ACABADOS DE OBRA) reconocen el código, el
  nombre exacto, «[código] nombre» o el texto de la lista, y la celda se
  reescribe «nombre · unidad · código». Un nombre repetido en el maestro no se
  reconoce (queda para Validar).
- Categoría acepta el último nivel si es único (en el grupo de la fila, si lo
  tiene) y se reescribe con la ruta corta.
- ACABADOS DE OBRA propone como Tablero el «Material de referencia» si la celda
  está vacía: al abrir (cuando cargan las listas) y cuando la venta escribe las
  columnas A a D.
- «Reemplazar un material»: «Material actual» sigue a la celda seleccionada
  mientras no se escriba; los dos materiales se reconocen igual que en la hoja;
  sin filas, avisa «No se encontró X en la tipología Y».

### M123-07 · Restaurar versión de la hoja de venta

`sheet_restore.js` (mobiliario): con `_CLAVES`, solo se leen y escriben las
columnas con clave de la plantilla; nunca las «(calc.)» ni el bloque de
resumen. La comparación usa las mismas claves. `columnsOf` (común) no cambia:
«Traer» y restaurar de construcción siguen igual.

### Pruebas de la entrega 2

- `test_package_123_e2.TestPackage123SaleValidate`: los casos negativos de la
  hoja de venta (Oficina Técnica).
- `TestPackage123BomProducts`: BOM sin producto, casilla desmarcada y vista
  previa.
- `TestPackage123PasteTour`: Ctrl+V en VARIANTES A2 sin diálogo y un bloque de
  30 filas en una pestaña de 20 (amplía a 35, todas con fórmula, versión
  guardada).
- `TestPackage123PickTour`: producto por nombre, categoría por último nivel,
  tablero propuesto y «Material actual» desde la celda.
- `TestPackage123RestoreTour`: restaurar deja METRADO igual celda por celda
  (falla sin la corrección).

## 3. Entrega 3

### M123-06 · Costo de materiales con los tableros

- REFERENCIAS trae «m² útiles por unidad» del producto (columna Y,
  `construction_board_m2`).
- PIEZAS calcula «Planchas» (m² ÷ m² útiles), «Costo de tableros» (planchas ×
  costo del maestro) y «Costo en la obra». Sin m² útiles la celda dice «sin m²
  útiles».
- TIPOLOGIAS › Costo de materiales = BOM + tableros; INICIO › Costo de
  materiales = BOM y tableros en la obra; el paso 4 queda en «Falta» con piezas
  sin m² útiles.
- FICHA › Costo por sub etapa: materiales (BOM por la etapa usada), mano de
  obra (matriz de actividades × tarifa, por la sub etapa de cada columna),
  tableros, el total por unidad y el margen sobre ese total. «Margen por
  unidad» de la columna B usa el total.

### M123-09 · Datos de la obra desde la venta

- OBRA › Proyecto = «Nombre de la obra» de la cotización; Pasar el resumen lo
  escribe de vuelta allí y no toca la Referencia del cliente.
- OBRA › «Código de obra» (fila nueva al final) = la Referencia del cliente;
  la vista previa de Pasar el resumen avisa si falta.
- Al abrir, Proyecto y Solicitante escritos en la hoja se conservan cuando la
  cotización los trae vacíos; un cambio en la cotización sigue mandando
  (M117-16).
- Ubicación sin partes vacías.
- La fase «Adjudicada» se llama «Venta confirmada» y INICIO › Fase de la hoja
  la muestra al abrir aunque la hoja esté en solo lectura
  (`_get_spreadsheet_serialized_snapshot`).

### M123-10 · Informe «Cotización de mobiliario»

`sale.order._construction_report_date` y `_construction_report_typologies`:
fecha dd/mm/aaaa, encabezado de la tipología arriba de su tabla (ductos y
áreas comunes por piso), líneas con solo los códigos del acabado y el total
«N ambientes × precio = total». El acabado muestra descripción y material una
vez. Funciona con los resúmenes ya pasados.

### M123-11 · Paneles y cifras

- BOM y PIEZAS inmovilizan Tipología y Módulo; Producto 280 px con texto
  ajustado. ARBOL, VARIANTES y ETO con Ambiente de 120 px (435 px
  inmovilizados).
- Hoja de venta: PRECIOS y METRADO inmovilizan 2 columnas; ACABADOS más angosta.
- PROGRAMA inmoviliza solo la columna de pisos.
- FICHA › Familia y Variante de no muestran 0; Pasar el resumen muestra las
  cifras con el formato de la moneda.

### M123-12 · Diálogos y menús

1. Traer tarifario compara números como números (`norm` del común).
2. «Ver filas» (común): «Cliente: «antes» → «después»».
3. Pasar el resumen: total de la orden hoy, después de pasar y de la hoja.
4. Copiar tipología copia Ambiente y pide la posición nueva.
5. Ampliar filas guarda «Antes de ampliar filas» y reemplaza la acción
   abierta (sin miga ni URL duplicadas). La pestaña reemplazada sale de la
   sesión con una instantánea de la hoja anterior: `_snapshot_spreadsheet` la
   ignora si su revisión ya no existe (validación en navegador, 08-dic).
   En la misma validación, «Actualizar a la plantilla vigente» perdía las
   pestañas enviadas sin volcado propio: el navegador manda ahora todas por
   celda y `_construction_upgrade_tables` las copia por cabecera (PROGRAMA, por
   etiqueta); un 0 escrito ya no se descarta.
6. «Ir» de ERRORES (común): enlace `construction-cell://` a la celda.
7. Cotización de mobiliario: «Hoja de venta» y sin «Importar presupuesto» ni
   «Importar libro de APU y presupuesto» (campo `construction_quote_sheet_kind`
   del perfil). Construcción sin cambios.
8. Proponer alta incluye los ítems de PRECIOS y METRADO fuera del tarifario.
9. Menú de la hoja de planificación en submenús: 1 · Traer y cargar,
   2 · Tipologías y programa, 3 · Revisar, 4 · Enviar, Versiones y filas
   (`menu_groups.js`; la hoja de venta y la de construcción no cambian).
10. CONTROL sin datos: «Envíe la hoja al planificador para comparar», con la
    explicación en su propia fila.

### M123-13 · «Confirmar» solo con la venta aprobada

`al_sale_approval`: «Mostrar Confirmar solo con la venta aprobada» por
compañía (apagado). Prendido, los dos «Confirmar» de la cabecera se ocultan
mientras la orden que necesita aprobación no está aprobada. El bloqueo de
`action_confirm` no cambia. Se prende en Allcenter desde Ajustes › Ventas.

### M123-14 · Menú Archivo

`file_menu.js`: en las hojas de venta y de planificación de mobiliario, sin
«Planificación de obra: administración», Archivo no muestra el historial de
versiones nativo, «Guardar como plantilla» ni «Mover a la papelera». La hoja
dice si quien la abre es administración (`construction_planner_admin`).

### Pruebas de la entrega 3

`test_package_123_e3` (Oficina Técnica y administración): costo con tableros
en el navegador (0,5 planchas, 100 de costo, «sin m² útiles»), menú Archivo y
menú agrupado, datos de la obra, fase, informe, paneles, diálogos y botones.
`al_sale_approval/tests`: parámetro prendido y apagado, y la cabecera con un
vendedor.

## 4. Diferencias frente al requerimiento

| Código | Diferencia | Motivo |
|---|---|---|
| M123-08 | También la plantilla de hitos de cobro: la que falta se crea; la que existe no se cambia sin administración | El envío con Oficina Técnica se detenía ahí después de corregir las tarifas. Es un catálogo de toda la base |
| M123-01 | Sin parámetro, la hoja toma el idioma del contacto de la compañía | Es la «configuración regional de la compañía» sin configurar nada; sin idioma, queda como antes |
| M123-02 | «Validar y enviar» se vence con una marca en ERRORES!A1 que escribe el navegador | La hoja de Odoo no sabe en una fórmula cuándo cambió por última vez; la marca no recalcula el libro |
| M123-02 | Las pestañas vacías y la tipología sin materiales o sin precio entran en ERRORES como aviso, no como error; su paso de INICIO sigue en «Falta» | Un libro a medias o sin venta debe poder importarse y quedar validado (pruebas 1.16); el aviso de envío nombra los pasos pendientes |
| M123-04 | En la hoja de venta, un bloque que no cabe no amplía solo: avisa que use «Ampliar filas…» y no pega | La hoja de venta se amplía rehaciéndola (recarga la hoja); el pegado se perdería |
| M123-04 | Las filas agregadas al pie en la hoja de venta se avisan, no se quitan | Los procesos de la hoja también agregan filas; quitarlas borraría datos |
| M123-05 | REFERENCIAS conserva «[código] nombre» en su columna del maestro | Es el nombre de Odoo que trae la lista; las celdas de datos y el panel usan el formato de la lista |
| M123-06 | La mano de obra de la FICHA es la matriz × tarifa por sub etapa; el personal propio entra a la tarifa de la matriz, no por el presupuesto de MO (_MO) | El presupuesto de MO es por piso y semana, no por tipología; la matriz es la que tiene la tipología |
| M123-09 | Proyecto y Solicitante escritos se conservan solo si la cotización los trae vacíos | M117-16 pide que un cambio en la cotización actualice OBRA; el caso del requerimiento (borra lo escrito) era la cotización vacía |
| M123-09 | «Código de obra» va al final de OBRA | Una fila en medio movería las filas de las hojas ya creadas |
| M123-11 | PROGRAMA no inmoviliza la fila de semanas: solo la columna de pisos | La hoja inmoviliza filas solo desde arriba; la fila de semanas es la 15, con los datos del programa encima |
| M123-11 | ACABADOS de la venta sigue con sus dos tablas lado a lado, más angosta | Debajo, las filas de partidas se leerían como acabados en Validar, restaurar y enviar; queda más cerca sin mover datos de las hojas creadas |
| M123-11, M123-12 | Paneles, anchos, menú y FICHA nuevos llegan a una hoja ya creada con «Actualizar a la plantilla vigente» | La hoja creada guarda su diseño |
