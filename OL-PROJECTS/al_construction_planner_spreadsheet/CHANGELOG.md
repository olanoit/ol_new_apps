Historial de cambios — Hoja de trabajo del planificador de obra (AL)
====================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_spreadsheet.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261230.6 — 30/12/2026

- CONTROL dice «Menos de lo vendido» cuando lo planificado queda por debajo de lo vendido

## 20261230.5 — 30/12/2026

- CR-233: el precio de la hoja sale del costo de la partida en céntimos, y su total es el de la cotización
- CR-233: «Rend. equipos» se muestra como número cuando toma el de mano de obra
- CR-234: al cargar el libro, la cotización queda «Con cambios sin pasar» hasta usar «Pasar a la cotización»

## 20261230.4 — 30/12/2026

- CR-236: «Guardar APU en el catálogo…» crea un APU nuevo con la ficha donde está el cursor
- CR-236: quien presupuesta abre el catálogo desde Ventas › Productos › Catálogo de APU
- CR-236: quien presupuesta no ve los APU de las cotizaciones a las que no tiene acceso

## 20261230.3 — 30/12/2026

- CR-235: las opciones de las hojas de construcción se reparten en «Planificación de obra», «Partidas» y «APU»
- CR-235: «Insertar subpartida» se activa en la fila donde se puede usar
- CR-235: «Actualizar insumos» está también en la hoja de planificación

## 20261230.2 — 30/12/2026

- CR-234: «Importar libro de APU y presupuesto» carga el libro a la hoja de presupuesto, con vista previa por pestaña; la cotización no cambia hasta «Pasar a la cotización»
- CR-234: «Cargar Excel a la hoja…» acepta también el libro completo, en la hoja de presupuesto y en la de planificación
- CR-234: quien presupuesta también ve el botón del libro en la cotización
- CR-234: antes de cargar se guarda una versión de la hoja; lo que el libro no trae se conserva

## 20261230.1 — 30/12/2026

- CR-233: ARMAR APU es una ficha por partida con rendimiento de mano de obra y de equipos, igual en la hoja de presupuesto y en la de planificación
- CR-233: simulador en la ficha: valores simulados, diferencia de costo y «Usar los valores simulados»
- CR-233: el rendimiento de equipos se conserva al pasar de la venta a la obra
- CR-233: el costo vendido de una partida no cambia al editar su ficha en la hoja de la obra

## 20261228.11 — 28/12/2026

- Los títulos entran a PRESUPUESTO en el orden del cronograma
- Al pasar a PRESUPUESTO se elige la sub-especialidad que falta y queda en el catálogo
- La hoja que deja de guardar lo reintenta sola, lo avisa a los 15 segundos y pregunta antes de salir con cambios sin guardar

## 20261228.10 — 28/12/2026

- CR-225: las filas de Project entran a la hoja en una sola escritura: ya no se congela con muchas filas

## 20261228.9 — 28/12/2026

- CR-225: las filas de una carga deshecha salen de la hoja aunque la nueva use su código

## 20261228.8 — 28/12/2026

- CR-222: en CRONOGRAMA, las fechas de un título son las de sus partidas y no las que traía la venta

## 20261228.7 — 28/12/2026

- CR-222: al abrir la hoja, «Inicio de la obra» y «Fin de la obra» de OBRA se ponen al día con la obra
- CR-225: «Ir a la celda» encuentra la fila que acaba de entrar desde Project

## 20261228.6 — 28/12/2026

- CR-225: las subpartidas y partidas nuevas de Project entran a CRONOGRAMA al abrir la hoja, con su código, metrado y fechas

## 20261228.5 — 28/12/2026

- En la obra con un solo cronograma, la hoja muestra en gris las fechas de Odoo y las pone al día al abrirse.

## 20261228.4 — 28/12/2026

- CR-221: «CRONOGRAMA DE PROJECT» va después de OBRA y se revisa ahí mismo: qué es cada fila, su partida y si está confirmada
- CR-221: «Pasar a PRESUPUESTO» lleva a las filas que faltan y, con todo revisado, escribe títulos, partidas, unidad, metrado y fechas en una sola acción de «Deshacer»
- CR-221: la lista de «Partida» abre con las cinco más parecidas a la fila, con su unidad y su sub-especialidad, y busca por todas las palabras escritas
- CR-221: «Estado» va junto a la descripción en PRESUPUESTO y en CRONOGRAMA
- CR-221: con la plantilla anterior, la hoja se actualiza antes de cargar el cronograma. El aviso dice cuántas fechas no coinciden con el calendario de la compañía

## 20261228.3 — 28/12/2026

- El Excel descargado de la hoja, cargado como cronograma, dice dónde se carga

## 20261228.2 — 28/12/2026

- CR-226: «Homologar partidas» en el menú y al validar, en las hojas de presupuesto y de planificación. Una partida por aprobar dice «En aprobación» y «Validar» muestra a quién le toca, con «Ir» y «Recordar a quien aprueba».

## 20261228.1 — 28/12/2026

- CR-217: la hoja abre con la modalidad que guardó la cotización.
- CR-218: en una celda con fórmula y lista, la flecha, el doble clic, Enter y F2 abren la lista completa.
- CR-219: «Asignar contrata…» da un servicio a las filas elegidas o a la especialidad, con sugerencia; la lista respeta la categoría de las contratas.
- CR-220: el total de la hoja es el de la cotización, los avisos tienen «Ir» y el pegado ya no muestra el aviso de panel inmovilizado.

## 20261224.1 — 23/12/2026

- CR-171: la modalidad o el contratista de un título pasa a sus partidas vacías, y CONTRATAS muestra y cambia el contratista.
- CR-172: al validar la hoja, «Elegir unidades» resuelve las que no tienen equivalencia.
- CR-169: «Elegir cuentas» abre la ventana con la cuenta de catálogo de cada título, también en la hoja de planificación.
- CR-170: la cotización muestra si su hoja de presupuesto tiene cambios sin pasar; al solicitar la aprobación o confirmar, avisa o se detiene según el ajuste de la compañía.
- CR-170: en la hoja de planificación, los porcentajes del pie de OBRA son de consulta.
- Una sesión que quedó abierta desde antes de rearmar la hoja ya no puede escribir su copia encima; «Volver a armar la hoja» repone las pestañas que falten sin perder lo planificado.
- La columna «Nivel» cuenta bien los ítems compactos (2.0201, 2.10, 2.1001) y sus subpartidas.
- La hoja de planificación recién creada abre en CRONOGRAMA.

## 20261223.7 — 23/12/2026

- «Ir a la celda» deja la celda a la vista; antes podía quedar tapada por las filas y columnas fijas.

## 20261223.6 — 23/12/2026

- «Ir a la celda» avisa si la hoja usa una plantilla anterior o si la partida no está en ella.

## 20261223.5 — 23/12/2026

- Descargar la hoja, llenarla en Excel y cargarla con vista previa.
- CRONOGRAMA inserta y elimina filas con su código, y agrega partidas fuera de la venta.
- «Confirmada» marca las fechas de presupuestos ya revisadas.
- Ventanas del envío del plan: lo que lo detiene y lo que solo avisa, con «Ir a la celda».
- «Validar» no toma la leyenda de CRONOGRAMA como una fila sin código, e INICIO cuenta las partidas como las tarjetas.

## 20261222.3 — 22/12/2026

- Paquete 21 de CREVAL, CR-164: el dato «Obra» de la hoja de presupuesto toma el código automático de la venta.

## 20261222.2 — 22/12/2026

- Paquete 20 de CREVAL, CR-162 y CR-163: plazo y calendario en OBRA, y pestaña «CRONOGRAMA DE PROJECT».

## 20261214.6 — 14/12/2026

- CRONOGRAMA: la lista de contratistas muestra todos los proveedores de la compañía; antes se cortaba en 300.

## 20261214.5 — 14/12/2026

- Hojas de construcción: el APU que calcula la hoja ya no lleva marca roja, y todas las filas del presupuesto se sangran según su nivel, también las insertadas.

## 20261214.4 — 14/12/2026

- Hojas de construcción: las celdas con lista vacía ya no llevan marca roja; anchos de columna, y la actualización de una hoja quita la pestaña CONTROL anterior.

## 20261214.3 — 14/12/2026

- Paquete 14 de CREVAL, CR-112: hoja de presupuesto por niveles, con la ruta en INICIO, la partida del catálogo, ARMAR APU en una sola pestaña, INSUMOS DEL PROYECTO, CONTRATAS y la biblioteca de la compañía. Aviso de doble recargo.
- Paquete 14 de CREVAL, CR-113: hoja de planificación con CRONOGRAMA (días hábiles, inicio fijo, predecesora y barras por semana); PRESUPUESTO queda de consulta.
- Una fila insertada hereda las fórmulas y una celda calculada que se borra las recupera.
- «Traer de Odoo», «Traer la venta» y «Actualizar a la plantilla vigente» para la plantilla nueva; las hojas anteriores siguen igual hasta actualizarlas.
- Guardar una versión ya no exige acceso al plan a quien solo presupuesta.

## 20261214.2 — 14/12/2026

- Paquete 14 de CREVAL, CR-110: aviso de espera mientras se arma la hoja de planificación; los títulos no muestran unidad ni metrado en 0.

## 20261214.1 — 14/12/2026

- Paquete 14 de CREVAL, CR-110: la hoja de planificación nace como copia de la hoja de presupuesto de la venta, con todas sus pestañas, fechas y porcentajes tal como se escribieron; INICIO es el del planificador.
- CR-110: «Traer la venta» compara también OBRA y PRESUPUESTO y escribe cada dato en su columna, sin tocar las que agregó el usuario.
- CR-111: PLAN avisa «Fecha fuera del título» y sus títulos no llevan montos en CONTROL.

## 20261207.6 — 07/12/2026

- M123-12: «Ver filas» de Traer muestra el valor anterior y el nuevo; «Ir» de ERRORES lleva a la celda del error con un clic.

## 20261207.5 — 07/12/2026

- M123-04: gancho de pegado por hoja (pasteHooks) para las verticales; con gancho no aparece el error de panel inmovilizado. Sin gancho, el pegado no cambia.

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

## 20261111.28 — 16/11/2026

- Seguridad: «Pasar a la cotización» del presupuestador comprueba que pueda ver la cotización antes de escribirla; antes podía pasar un presupuesto a una cotización de otro vendedor.

## 20261104.17 — 04/11/2026

- M117-08: un lote grande recalcula el libro una sola vez, y agregar reglas de validación sin solape deja de copiar todas las reglas de la pestaña. Una ampliación de 1,700 filas pasa de más de 6 min a unos 40 s.

## 20261104.16 — 04/11/2026

- M117-16: el menú de la hoja se llama «Hoja de venta» en una hoja de venta; la validación avisa a los ganchos si fue silenciosa.

## 20261104.15 — 04/11/2026

- M117-09: botón «Hoja de trabajo» en la sección Controlar de la ficha del planificador, con versión y estado, y estado de la hoja en «Por planificar» de Inicio.

## 20261104.14 — 04/11/2026

- M117-04: vaciar una pestaña ya no quita sus listas desplegables, y las listas fijas rechazan al escribir un valor que no está en la lista.
- M117-03: cada versión guarda la acción que la originó.

## 20261101.13 — 01/11/2026

- M116-09: el perfil de la obra define el tipo de hoja (presupuesto o maestro de mobiliario); un solo menú «Planificación de obra» con las opciones de cada hoja; las columnas se reconocen por su clave aunque se renombre el encabezado.
- M113-03 y M116-09: pestaña ERRORES común con hoja, fila, columna, mensaje, tipo e «Ir», y fila de estado de la última validación.
- CR-22 b, c, e y f: sin la función `N()`, columna «Costo unitario sin APU», rendimiento y horas de la receta en APU, amarillo para el dato y gris para la fórmula; una migración adapta las hojas ya creadas.
- CR-22 g: INSUMOS y APU llevan el código al final y una columna «Para elegir»; APU_DETALLE elige insumo y receta por nombre con una lista que filtra al escribir, y una banda de color marca cada receta.
- M113-11 y M113-12: la hoja guarda su estado, versión y último envío; la ficha de la obra tiene el botón con la versión y el estado y el bloque «Hoja de trabajo».
- Corrección: la hoja de Odoo 19 no tiene `REPT`; esas fórmulas pasan a `TEXTBEFORE` y `TEXTAFTER`, y una migración repara las hojas ya creadas, también las anteriores al paquete 1.16.

## 20261027.6 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261016.5 — 27/10/2026

- CR-18, a: todas las celdas se guardan como texto (la hoja con números no abría: «content.startsWith is not a function»); migración que convierte las hojas de trabajo existentes sin perder sus revisiones.
- CR-18, c y d: PRESUPUESTO con las columnas A a W del libro 6.6 y sus fórmulas (metrado y costo ofertado, precio unitario, costo real, parcial de venta y reserva); «Traer de Odoo» reescribe esa pestaña completa, llena «Costo unitario sin APU» de las partidas sin receta con su costo o su precio (D1) y los % de gastos generales, imprevistos, utilidad y descuento de OBRA desde la cotización, con 6 decimales.
- CR-18, D3 y D4: «Enviar al planificador: presupuesto» queda deshabilitado con la cotización confirmada; la hoja de una cotización sin obra trae la biblioteca de recetas y sus insumos.

## 20261016.4 — 24/10/2026

- Requerimiento CREVAL v1.0, 6.7: la hoja de trabajo es genérica, sin dependencia de mobiliario: presupuesto, APU y plan con las hojas del libro de carga (6.6), menú Planificación de obra (validar, enviar con destino presupuesto o plan, actualizar insumos, traer de Odoo, nueva versión) y copias numeradas. El maestro de mobiliario pasa al puente al_construction_planner_spreadsheet_furniture.

## 20261016.3 — 23/10/2026

- Requerimiento CREVAL v1.0, capítulo 5: accesos, menús y botones con los grupos en dos ejes (Plan: consulta, planificador, aprueba; Ejecución: reporta avance, ejecuta, valida, aprueba).

## 20261016.2 — 16/10/2026

- Hoja de trabajo de la oficina técnica (v1.8, M18-22): resúmenes con tablas dinámicas, listas dependientes, referencias de productos y categorías; el envío al planificador crea los productos nuevos.

## 20261013.1 — 13/10/2026

- Hoja de trabajo de la obra en Documentos con una pestaña por hoja del maestro y la pestaña REFERENCIAS con listas de Odoo de actividades y tipologías.
- Menú Archivo ▸ Enviar al planificador: abre «Importar maestro y ETO» con la vista previa, las advertencias y los errores por fila.
