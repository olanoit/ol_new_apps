Historial de cambios — Hoja de trabajo del planificador: mobiliario (AL)
========================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_spreadsheet_furniture.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261230.4 — 30/12/2026

- CR-236: una compañía sin perfil conserva «Recetas»

## 20261224.1 — 23/12/2026

- La hoja de mobiliario que se vuelve a armar no recibe cambios de sesiones anteriores.

## 20261222.1 — 22/12/2026

- Con el código de obra automático, la hoja de venta muestra el «Código de obra» de la venta en lugar de la «Referencia del cliente»

## 20261208.3 — 08/12/2026

- «Actualizar a la plantilla vigente» conserva también la tipología elegida en FICHA.

## 20261208.2 — 08/12/2026

- «Actualizar a la plantilla vigente» conserva todas las pestañas de datos: ACABADOS DE OBRA, VENDIDO, la matriz de actividades, PARAMETROS, las entradas de PROGRAMA y los ceros escritos.

## 20261208.1 — 08/12/2026

- «Actualizar a la plantilla vigente», «Ampliar filas» y «Restaurar versión»: la pestaña que tenía la hoja abierta ya no vuelve a guardar la hoja anterior al salir.

## 20261207.29 — 08/12/2026

- Hoja de venta › Validar: una fila de EDIFICIO sin Agrupador, pisos ni posición toma los pisos de la fila de arriba, como la hoja; ya no da «no tiene pisos».

## 20261207.28 — 07/12/2026

- M123-06: el costo de materiales de INICIO, TIPOLOGIAS y FICHA suma los tableros de PIEZAS (m² ÷ m² útiles por plancha × costo); sin m² útiles la celda avisa y el paso queda en «Falta». FICHA muestra el costo por sub etapa con materiales, mano de obra y tableros, y el margen sobre ese total.
- M123-09: OBRA › Proyecto viene del «Nombre de la obra» y vuelve a él; «Código de obra» es la Referencia del cliente y se avisa si falta; ubicación sin partes vacías; INICIO dice «Venta confirmada».
- M123-10: la cotización impresa muestra la fecha dd/mm/aaaa, cada tipología con su encabezado arriba y su total, las líneas con solo el código del acabado y los ductos por piso.
- M123-11: BOM y PIEZAS inmovilizan 2 columnas con Producto ajustado; PROGRAMA solo la columna de pisos; ninguna pestaña inmoviliza más del 40 % de la pantalla; cifras con formato.
- M123-12: tarifario compara números, total de la orden de hoy en Pasar el resumen, Copiar tipología con ambiente y posición, «Antes de ampliar filas», botones de la cotización según el perfil, Proponer alta desde PRECIOS y METRADO, menú agrupado por paso y CONTROL sin datos con su indicación.
- M123-14: sin administración, Archivo no muestra el historial de versiones nativo, «Guardar como plantilla» ni «Mover a la papelera» en las hojas de mobiliario.

## 20261207.27 — 07/12/2026

- M123-04: pegado por bloques que ofrece ampliar la hoja antes de pegar, guarda una versión y dice las filas calculadas; «Ampliar filas…» en la hoja de planificación; pestañas sin filas sin fórmulas.
- M123-03: Validar de la hoja de venta marca números y fechas en texto, porcentajes fuera de rango, negativos, pisos invertidos o vacíos y fin antes del inicio; el envío llega con «Crear los productos que no existen» desmarcada.
- M123-05: producto, tablero y categoría reconocidos por código, nombre o último nivel y reescritos con el formato de la lista; tablero propuesto en ACABADOS DE OBRA; «Reemplazar un material» desde la celda seleccionada.
- M123-07: restaurar una versión lee y escribe solo las columnas con clave de la plantilla.

## 20261207.26 — 07/12/2026

- M123-01: «Configuración regional de las hojas» por compañía (o el idioma de su contacto): las hojas de venta y de planificación leen fechas y números con esa configuración, y el sistema escribe sus fechas como fecha.
- M123-02: «Qué falta» de INICIO sin #NAME?, pestañas vacías en «Falta», «Validar y enviar» que se vence al cambiar la hoja, y Validar con lo que INICIO marca, por pestaña, fila y columna.

## 20261104.13 — 04/11/2026

- M117-08: cuadro de avance con pestaña, filas y total, y «Cancelar» que vuelve a la versión guardada, en importar, «Traer de Odoo», «Traer la venta», «Traer tarifario», «Aplicar propuestas» y al ampliar la hoja.
- M117-24: la hoja lee el catálogo de tipos: listas, «Clase (calc.)» y «A armar».

## 20261104.12 — 04/11/2026

- M117-15: «Parámetros de las hojas de trabajo» por compañía y pestaña PARAMETROS en las dos hojas; PROGRAMA y CONTROL leen sus valores por clave.
- M117-16 a M117-20: hoja de venta, que nace con la cotización y no necesita obra, con sus fases, EDIFICIO, ACABADOS, TARIFARIO, PRECIOS y METRADO, «Traer tarifario» y «Copiar tipología».
- M117-19: catálogo «Tarifario de venta de mobiliario» con vigencias y clientes con convenio.
- M117-21: RESUMEN VENTA, «Pasar el resumen a la cotización», «Nueva versión» y PDF de la cotización como adjunto del correo.
- M117-22: «Traer la venta» con vista previa, pestañas ACABADOS DE OBRA y VENDIDO, comparación en CONTROL, aviso de precio distinto, propuestas de tablero y actividad al adjudicar.

## 20261104.10 — 04/11/2026

- M117-01 y M117-23: tabla nativa con filtros, relleno por tipo de columna en todas las filas, anchos, formatos, columnas fijas, encabezado de tres líneas, color y orden de pestañas, también en las filas ampliadas y con «Actualizar a la plantilla vigente».
- M117-02: BOM y PIEZAS con Tipología, Módulo, Grupo, Categoría y Producto juntos a la izquierda; la lista de Módulo muestra solo los de la tipología de la fila; unidad y costo en gris si el producto existe; «Etapa usada (calc.)».
- M117-05: las marcas de código desconocido y costo 0 llegan a todas las filas.
- M117-07: «Traer de Odoo» no escribe líneas sin módulo por el redondeo y muestra una vista previa antes de escribir.
- Anexo A: listas nuevas de tipología, actividad, mueble, contrato, plantilla de hitos, tipo de pieza, tipo de unidad y tipo de variante.

## 20261104.9 — 04/11/2026

- M117-03: «Importar Excel a la hoja» ya no escribe en las pestañas que arma la plantilla ni en las de la hoja de venta, y la revisión previa dice qué hace con cada una; MATERIALES OBRA importa solo el material; las columnas calculadas no se pisan.
- M117-03: «Restaurar versión» vuelve a una versión guardada con vista previa por pestaña, sin perder el vínculo con la obra; la importación termina con un resumen y un vínculo a ERRORES.
- M117-04: las listas fijas sobreviven a la importación y rechazan el valor inválido.
- M117-06: abrir la hoja después de un envío ya no da error y CONTROL se compara solo.

## 20261101.8 — 01/11/2026

- M113-01 a M113-03 y M116-09: «Validar» y «Enviar al planificador» en el menú «Planificación de obra»; con errores el envío lleva a ERRORES; se leen solo las pestañas del maestro; amarillo para el dato y gris para la fórmula.
- M113-04 y M113-05: «Importar Excel a la hoja» con revisión por pestaña, versión previa, productos nuevos y ampliación de la hoja; «Filas de la hoja de trabajo» en la ficha de la obra (0 = automático).
- M113-06: listas «Grupo de categoría», «Categoría» y «Producto», con los materiales de la obra primero; unidad y costo calculados, marcas rojo y ámbar y ajuste «Categoría raíz de materiales de la hoja».
- M113-07, M113-09 a M113-11: pestañas INICIO, FICHA, PROGRAMA y CONTROL; «Traer de Odoo» escribe en la hoja la obra del planificador.
- M113-08: panel «Planificación» y clic derecho para copiar un piso, asignar tipología, numerar ambientes, crear una variante, reemplazar un material y ver la ficha; ARBOL agrupado por piso. «Actualizar a la plantilla vigente…» lleva una hoja ya creada a la plantilla nueva.
- Rendimiento: TIPOLOGIAS lleva fórmulas en 500 filas y ACTIVIDADES en 2 000, así una hoja grande abre y se edita más rápido.

## 20261027.2 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261024.1 — 24/10/2026

- Primera versión: el maestro de mobiliario de la hoja de trabajo (v1.5, M15-15 y v1.8, M18-22), separado del módulo genérico (requerimiento CREVAL v1.0, 6.7).
