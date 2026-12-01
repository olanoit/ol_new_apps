Historial de cambios — Hoja de trabajo del planificador de obra (AL)
====================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_spreadsheet.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261201.4 — 01/12/2026

- CR-84, punto 8.2: al elegir la partida, la hoja propone su análisis base (columna «APU base» de LISTAS) si está en la pestaña APU.

## 20261201.3 — 01/12/2026

- Permiso del presupuestador para confirmar las partidas parecidas al importar (CR-84, punto 9).

## 20261201.2 — 01/12/2026

- CR-84, puntos 8 y 11.1: clic derecho › «Insertar fila de partida» en PRESUPUESTO (fórmulas, lista y colores); la partida propuesta en violeta, su especialidad, sub-especialidad y unidad en amarillo (gris si vienen del catálogo) y la descripción para el cliente en amarillo; «Traer de Odoo» actualiza las filas propuestas con el código definitivo o la partida a la que se unieron; en PLAN, el ítem y la partida que bajan de la venta van en gris.

## 20261201.1 — 01/12/2026

- CR-84, punto 14: con la función «Catálogo de partidas» apagada, las columnas del catálogo de PRESUPUESTO quedan ocultas y sin lista.

## 20261130.2 — 30/11/2026

- Hoja de planificación de obra (paquete 10, CR-84): «Insertar subpartida» con clic derecho y en el menú «Planificación de obra» deja debajo de la partida una fila con su ítem («02.01.01») y sus fórmulas; PLAN muestra la partida madre, el origen de cada fila (Venta, Obra o Fuera de la venta) y la partida del catálogo; CONTROL avisa cuando el metrado de las subpartidas no suma el de la partida.

## 20261130.1 — 30/11/2026

- Hoja de presupuesto, plantilla 5 (paquete 10, CR-84): columnas «Partida (catálogo): escriba el nombre», «Descripción para el cliente», «Código (catálogo)» y «Guardar como alias», con la lista de partidas y alias del catálogo en LISTAS que renueva «Traer de Odoo»; al elegir, la hoja llena especialidad, sub-especialidad y unidad. «Traer la venta» espera a que se resuelvan las partidas propuestas.
- {'version': '20261111.28', 'fecha': '16/11/2026', 'cambios': ['Seguridad: «Pasar a la cotización» del presupuestador comprueba que pueda ver la cotización antes de escribirla; antes podía pasar un presupuesto a una cotización de otro vendedor.']}
- {'version': '20261104.17', 'fecha': '04/11/2026', 'cambios': ['M117-08: un lote grande recalcula el libro una sola vez, y agregar reglas de validación sin solape deja de copiar todas las reglas de la pestaña. Una ampliación de 1,700 filas pasa de más de 6 min a unos 40 s.']}
- {'version': '20261104.16', 'fecha': '04/11/2026', 'cambios': ['M117-16: el menú de la hoja se llama «Hoja de venta» en una hoja de venta; la validación avisa a los ganchos si fue silenciosa.']}
- {'version': '20261104.15', 'fecha': '04/11/2026', 'cambios': ['M117-09: botón «Hoja de trabajo» en la sección Controlar de la ficha del planificador, con versión y estado, y estado de la hoja en «Por planificar» de Inicio.']}
- {'version': '20261104.14', 'fecha': '04/11/2026', 'cambios': ['M117-04: vaciar una pestaña ya no quita sus listas desplegables, y las listas fijas rechazan al escribir un valor que no está en la lista.', 'M117-03: cada versión guarda la acción que la originó.']}
- {'version': '20261102.14', 'fecha': '02/11/2026', 'cambios': ['Multicompañía: lo que se enlaza en sus registros y asistentes (obras, documentos, empleados, diarios…) se valida en el servidor contra la compañía del registro, el campo Compañía queda de solo lectura en sus vistas y sus ajustes por compañía llevan el ícono de Odoo «valores por compañía».']}
- {'version': '20261101.13', 'fecha': '01/11/2026', 'cambios': ['M116-09: el perfil de la obra define el tipo de hoja (presupuesto o maestro de mobiliario); un solo menú «Planificación de obra» con las opciones de cada hoja; las columnas se reconocen por su clave aunque se renombre el encabezado.', 'M113-03 y M116-09: pestaña ERRORES común con hoja, fila, columna, mensaje, tipo e «Ir», y fila de estado de la última validación.', 'CR-22 b, c, e y f: sin la función `N()`, columna «Costo unitario sin APU», rendimiento y horas de la receta en APU, amarillo para el dato y gris para la fórmula; una migración adapta las hojas ya creadas.', 'CR-22 g: INSUMOS y APU llevan el código al final y una columna «Para elegir»; APU_DETALLE elige insumo y receta por nombre con una lista que filtra al escribir, y una banda de color marca cada receta.', 'M113-11 y M113-12: la hoja guarda su estado, versión y último envío; la ficha de la obra tiene el botón con la versión y el estado y el bloque «Hoja de trabajo».', 'Corrección: la hoja de Odoo 19 no tiene `REPT`; esas fórmulas pasan a `TEXTBEFORE` y `TEXTAFTER`, y una migración repara las hojas ya creadas, también las anteriores al paquete 1.16.']}
- {'version': '20261027.6', 'fecha': '27/10/2026', 'cambios': ['Ícono nuevo: el isotipo de ALTA.']}
- {'version': '20261016.5', 'fecha': '27/10/2026', 'cambios': ['CR-18, a: todas las celdas se guardan como texto (la hoja con números no abría: «content.startsWith is not a function»); migración que convierte las hojas de trabajo existentes sin perder sus revisiones.', 'CR-18, c y d: PRESUPUESTO con las columnas A a W del libro 6.6 y sus fórmulas (metrado y costo ofertado, precio unitario, costo real, parcial de venta y reserva); «Traer de Odoo» reescribe esa pestaña completa, llena «Costo unitario sin APU» de las partidas sin receta con su costo o su precio (D1) y los % de gastos generales, imprevistos, utilidad y descuento de OBRA desde la cotización, con 6 decimales.', 'CR-18, D3 y D4: «Enviar al planificador: presupuesto» queda deshabilitado con la cotización confirmada; la hoja de una cotización sin obra trae la biblioteca de recetas y sus insumos.']}
- {'version': '20261016.4', 'fecha': '24/10/2026', 'cambios': ['Requerimiento CREVAL v1.0, 6.7: la hoja de trabajo es genérica, sin dependencia de mobiliario: presupuesto, APU y plan con las hojas del libro de carga (6.6), menú Planificación de obra (validar, enviar con destino presupuesto o plan, actualizar insumos, traer de Odoo, nueva versión) y copias numeradas. El maestro de mobiliario pasa al puente al_construction_planner_spreadsheet_furniture.']}
- {'version': '20261016.3', 'fecha': '23/10/2026', 'cambios': ['Requerimiento CREVAL v1.0, capítulo 5: accesos, menús y botones con los grupos en dos ejes (Plan: consulta, planificador, aprueba; Ejecución: reporta avance, ejecuta, valida, aprueba).']}
- {'version': '20261016.2', 'fecha': '16/10/2026', 'cambios': ['Hoja de trabajo de la oficina técnica (v1.8, M18-22): resúmenes con tablas dinámicas, listas dependientes, referencias de productos y categorías; el envío al planificador crea los productos nuevos.']}
- {'version': '20261013.1', 'fecha': '13/10/2026', 'cambios': ['Hoja de trabajo de la obra en Documentos con una pestaña por hoja del maestro y la pestaña REFERENCIAS con listas de Odoo de actividades y tipologías.', 'Menú Archivo ▸ Enviar al planificador: abre «Importar maestro y ETO» con la vista previa, las advertencias y los errores por fila.']}
