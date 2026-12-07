# Diseño del paquete 1.23 · Correcciones de la hoja de venta y de la hoja de planificación

Requerimiento: `docs/md/ALTA_Planificacion_Paquete_1.23_Correcciones_Hojas_Venta_Planificacion.pdf`
(versión 3, revisada el 07-dic-2026). Se programa en las tres entregas que propone.

Todo es de la vertical de mobiliario. Lo que toca código común se activa solo en las
hojas de mobiliario; las hojas de construcción, el puente de Ventas y sus pruebas no
cambian.

| Entrega | Requerimientos | Estado |
|---|---|---|
| 1 | M123-08, M123-01 y M123-02 | Desplegada en newallcenter_dev_1 y _2 (07-dic) |
| 2 | M123-04, M123-03, M123-05 y M123-07 | Pendiente |
| 3 | M123-06 y M123-09 a M123-14 | Pendiente |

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

## 2. Diferencias frente al requerimiento

| Código | Diferencia | Motivo |
|---|---|---|
| M123-08 | También la plantilla de hitos de cobro: la que falta se crea; la que existe no se cambia sin administración | El envío con Oficina Técnica se detenía ahí después de corregir las tarifas. Es un catálogo de toda la base |
| M123-01 | Sin parámetro, la hoja toma el idioma del contacto de la compañía | Es la «configuración regional de la compañía» sin configurar nada; sin idioma, queda como antes |
| M123-02 | «Validar y enviar» se vence con una marca en ERRORES!A1 que escribe el navegador | La hoja de Odoo no sabe en una fórmula cuándo cambió por última vez; la marca no recalcula el libro |
| M123-02 | Las pestañas vacías y la tipología sin materiales o sin precio entran en ERRORES como aviso, no como error; su paso de INICIO sigue en «Falta» | Un libro a medias o sin venta debe poder importarse y quedar validado (pruebas 1.16); el aviso de envío nombra los pasos pendientes |
