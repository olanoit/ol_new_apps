# Paquete 32 de CREVAL: APU en la hoja, carga del libro y catálogo

Requerimiento: «Planificación paquete 32», CR-233 a CR-236. La rama `19.0-paquete-32` nace de
`19.0-paquete-30`.

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-233 | Ficha de APU con dos rendimientos y simulador, igual en las dos hojas | Hojas: `apu_card.py`, `budget_sheet.py`, `sheet_cards.js`. Núcleo: `_construction_recipe_rates`, `construction_base_id` |
| CR-234 | El libro se carga a la hoja; la cotización no cambia hasta «Pasar a la cotización» | Hojas: `book_rows.py`, `book_load.py`, `static/lib/book/book_load.js` |
| CR-235 | Menús «Planificación de obra», «Partidas» y «APU» | Hojas: `sheet_menus.js` |
| CR-236 | Catálogo de APU y «Guardar APU en el catálogo…» | Núcleo y Ventas: `construction_apu_catalog.py`. Hojas: `apu_catalog.py`, `apu_catalog.js`, `apu_catalog_rules.xml` |

## Decisiones de diseño

- **CR-233.** La fila de la ficha dice qué es en una columna oculta y su fórmula está en una fila
  plantilla. Así una fila insertada nace completa y no hay fórmulas escritas en JavaScript.
- **CR-233.** El rendimiento de equipos viaja en la línea de la receta, que ya admitía uno por línea.
  Una línea con otro rendimiento ajusta su cuadrilla y conserva su cantidad y su costo.
- **CR-234.** La vista previa y la carga usan la misma mezcla (`BookMerge`), que no escribe. Lo que se
  ve es lo que se carga.
- **CR-234.** La hoja se rehace en el servidor, como al actualizar la plantilla, después de guardar una
  versión. Escribir celda por celda un libro de treinta fichas bloquea el navegador.
- **CR-235.** La barra de Odoo dibuja todo menú registrado. Los dos nuevos se filtran donde la barra
  arma su lista.
- **CR-236.** «Catálogo de APU» o «Recetas» sale de la hoja de trabajo del perfil de la compañía
  (`_construction_apu_catalog`). Las pantallas son otras: las de «Recetas» no se tocan.
- **CR-236.** El menú se decide en `load_web_menus`, porque `load_menus` guarda su resultado por
  usuario y no por compañía.
- **CR-236.** La vista previa de «Guardar» crea el APU dentro de un punto de retorno y lo deshace. Dice
  el mismo costo que se va a guardar.
- **CR-236.** La partida del APU se puede elegir. Una partida tiene un solo APU base y guardar uno
  nuevo no lo cambia: sin ese dato, el APU nuevo quedaría en «Sin partida».

## Diferencias frente al requerimiento

| CR | Pedido | Quedó | Motivo |
|---|---|---|---|
| CR-233 | — | El precio propio de una línea del catálogo se respeta en la ficha | Cambiarlo movería el costo de los APU que lo tienen |
| CR-233 | — | La base del % de herramientas es mano de obra más subcontrato | Es la que ya usa la receta |
| CR-233 | — | Elegir otra vez el mismo APU base no lo restaura; elegir otro, sí | La hoja no distingue escribir el mismo valor |
| CR-233 | — | La hoja de la obra recibe el simulador en uso | El costo vendido es el simulado |
| CR-234 | — | Las fórmulas propias en pestañas de la plantilla pasan a valor y no hay «Deshacer» | La hoja se rehace; se vuelve con la versión guardada |
| CR-234 | — | Una hoja de plantilla anterior pide actualizarse antes | Sus fichas no tienen los dos rendimientos |
| CR-234 | Total del libro | Igual en la hoja y en la cotización | El margen se aplica al costo de la partida ya en céntimos, como en el libro |
| CR-234 | — | Tope de 60 MB | El libro real no entraba en los 5 MB de la carga anterior |
| CR-235 | — | «Actualizar insumos» está también en la hoja de planificación | Así lo pide la tabla de menús; antes solo estaba en la de presupuesto |
| CR-235 | — | Las opciones de la plantilla anterior siguen al final de «Planificación de obra» | Una hoja sin actualizar las necesita |
| CR-236 | Los APU de una cotización ajena no se muestran | Se aplica al Presupuestador. Quien planifica los sigue viendo | El plan y la copia a la obra leen esas recetas con su usuario |
| CR-236 | Precio vacío | Un recurso sin costo en Odoo conserva el precio de la ficha | Vacío, el APU valdría de menos |
| CR-236 | Columnas de la ficha | Se agrega «Tipo de recurso» | El tipo decide el grupo de la línea |
| CR-236 | — | Una compañía de mobiliario sin perfil conserva «Recetas» | Sus obras tampoco abren la hoja de presupuesto |

## Pruebas

`test_creval_package32.py`, `test_creval_package32_book.py` y `test_creval_package32_catalog.py`, con
los usuarios Presupuestador y Planificador, sin derechos de administrador. Las de pantalla abren la hoja
en el navegador: `cards_budget`, `cards_plan`, `book_budget`, `book_plan`, `menus` y `apu_catalog`.

## Validación en creval_dev_1

Estado al 02-ene-2027, 10:00 (hora de Perú): **validación sin cerrar**. Faltan las pantallas marcadas
como «Pendiente». Las capturas y las cifras del libro no están en el repositorio; los números son los de
`capturas_paquete_32/en_curso/p32_NN.jpg` y las láminas junto a la maqueta están en
`Paquete_32_Capturas_por_criterio.pdf`. Se trabajó con Administrator: no hay sesión de Presupuestador
ni de Planificador. Staging y producción no se tocaron.

### Qué se hizo

| Fecha y hora (Perú) | Acción |
|---|---|
| 30-dic, 13:09 | Se cargan APU-001 a APU-007 en el catálogo, con autorización |
| 30-dic, 13:11 a 13:52 | Primera parte de la validación: fichas, carga del libro, menús, treinta fichas, hoja de plantilla 9 y hoja de la obra |
| 30-dic, 17:24 | Se instala `eee26c6d`, con copia previa de la base |
| 02-ene, 09:39 | Se crean S00085 y S00086 con sus libros de prueba |
| 02-ene, 09:40 a 09:43 | S00085: carga, total sin y con «Sí», partida agregada y segunda carga con un metrado cambiado |
| 02-ene, 09:43 | S00086: carga del libro anterior |
| 02-ene, 09:45 a 09:46 | Obra SO81-26-ZZT: «Actualizar a la plantilla vigente…», CONTROL y «Traer la venta…» (cancelada) |
| 02-ene, 09:48 | Se envía el plan de SO81-26-ZZT, con una fecha puesta a la partida 03.01.01 |
| 02-ene, 09:50 | Se pierde la conexión con el navegador autorizado; el resto se comprueba por consola, sin guardar |

### Registros creados

No se ha eliminado ninguno; su borrado espera confirmación.

| Fecha | Registros |
|---|---|
| 30-dic | Cotizaciones S00081 (confirmada), S00082 y S00084; obra SO81-26-ZZT (id 76); documentos 452 a 464; adjuntos 3455 y 3465; APU `ZZ-APU-008` (id 2425); recetas ZZ-F01 a ZZ-F30 de S00082; archivos `zz_libro_p32.xlsx`, `zz30.xlsx` y `zz30b.xlsx` en el servidor de desarrollo |
| 02-ene | Cotizaciones S00085 (id 95) y S00086 (id 96); documentos 465 a 471; adjuntos 3479 a 3481; plan SO81-26-ZZT-PL-v1 (id 49) |

APU-001 a APU-007 no son de prueba y se quedan.

### Resultado por criterio

| CR | Criterio | Resultado | Evidencia |
|---|---|---|---|
| CR-233 | 1. Costo de la sobrelosa y costo simulado | Cumple | 27, 66 |
| CR-233 | 2. Total sin y con «Sí» | Cumple | 65, 67 |
| CR-233 | 3. Un rendimiento para la mezcladora y otro para el operario | Cumple | 27, 66 |
| CR-233 | 4. APU-007 llena la ficha | Cumple | 30-dic, en la hoja de S00081; sin captura propia |
| CR-233 | 5. Otro rendimiento y un insumo agregado | Cumple | 30, 33 |
| CR-233 | 6. El APU-007 no cambia | Cumple | Consola |
| CR-233 | 7. La cotización guarda los dos rendimientos | Cumple | Consola, receta de S00081 |
| CR-233 | 8. Treinta fichas | Cumple | 42 a 46 |
| CR-233 | 9. Hoja de plantilla 9 actualizada | Cumple en presupuesto. Planificación: pendiente | 48, 49. En planificación solo se rehízo una hoja de la plantilla 10, que conservó el costo |
| CR-233 | 10. Ficha en planificación | Cumple | 51 |
| CR-233 | 11. CONTROL baja lo planificado y no lo vendido | Cumple, con la corrección `eee26c6d` | 53, 81, 82: «Menos de lo vendido» |
| CR-233 | 12. El plan guarda los rendimientos en uso | Cumple | 87, 88 y consola: la obra guarda el simulado; la cotización, el suyo |
| CR-233 | 13. «Traer la venta…» sin diferencias | **No cumple** | 83, 85: marca 38 partidas, incluida la sobrelosa (margen y descripción). Queda para otro paquete |
| CR-234 | 1. Vista previa: todo nuevo | Cumple | 64 |
| CR-234 | 2. Costo directo y total del libro | Cumple | 65 |
| CR-234 | 3. La cotización, sin líneas hasta pasarla | Cumple | 37 a 39 y consola |
| CR-234 | 4. Ficha de la sobrelosa | Cumple | 66 |
| CR-234 | 5. Segunda carga: 0 y 0 | Cumple | 40 |
| CR-234 | 6. Un metrado cambiado: 1 cambia | Cumple | 73, 75 |
| CR-234 | 7. La partida propia se conserva | Cumple | 74 |
| CR-234 | 8. Versión antes de cada carga | Cumple en la segunda carga; la primera no tiene hoja anterior | Documento 467 |
| CR-234 | 9. Carga en planificación, sin plan nuevo | Cumple | 59 |
| CR-234 | 10. Con la cotización confirmada se detiene | Cumple | Consola, con un usuario de Ventas |
| CR-234 | 11. Libro anterior, el mismo costo | Cumple | 76, 77 |
| CR-234 | 12. El Presupuestador completa 1 a 3 | Pendiente: falta usuario | Consola y prueba automatizada `test_cr234_book_in_both_sheets` |
| CR-235 | 1. Opciones de cada menú, sin repetir | Cumple | 24 a 26, 54 a 56 |
| CR-235 | 2. Ninguna opción desaparece | Pendiente de pantalla | `test_cr235_menus` |
| CR-235 | 3. Hoja común y de mobiliario | Pendiente de pantalla | `test_cr235_menus` |
| CR-235 | 4. Cada opción hace lo mismo | Pendiente de pantalla en las opciones que no se usaron en esta validación | Pruebas de los paquetes anteriores |
| CR-236 | 1. Las dos rutas | Pendiente: falta usuario | `test_cr236_two_routes` |
| CR-236 | 2. Función «Recetas» apagada | Sin pantalla: cambia la configuración | `test_cr236_two_routes` |
| CR-236 | 3. Solo los de la compañía; «De cotizaciones» | Cumple en los datos. Pantalla: pendiente | Consola: los de cotizaciones salen con su número |
| CR-236 | 4. Buscar «ladrillo» | Cumple en los datos. Pantalla: pendiente | Consola: encuentra APU-007. También R01, que ya existía, y el APU ZZ |
| CR-236 | 5. Guardar crea un APU y no toca el base | Cumple | 31 y consola |
| CR-236 | 6. El Presupuestador no actualiza ni archiva | Pendiente: falta usuario | `test_cr236_permissions` |
| CR-236 | 7. El costo de un insumo | Cumple | Consola, deshecho al final: sube el catálogo; la cotización no cambia |
| CR-236 | 8. Compañía de mobiliario | Sin pantalla: cambia la configuración | `test_cr236_furniture_keeps_recipes` |

### Tabla final

Versión instalada de las hojas: `20261230.6`. Últimas pruebas automatizadas, del 30-dic: 32 de las hojas
y 13 de mobiliario, sin fallos.

| CR | Commits | Diferencias |
|---|---|---|
| CR-233 | `eb0b4dc8`, `4e481559`, `766ef66d`, `eee26c6d` | El criterio 13 no cumple. Las hojas creadas antes de `eee26c6d` toman el CONTROL corregido con «Actualizar a la plantilla vigente…» |
| CR-234 | `388625f2`, `766ef66d` | Las de la tabla de diferencias |
| CR-235 | `2c85ebc3`, `af028a0f` | Las de la tabla de diferencias |
| CR-236 | `06f4c3da` | Las de la tabla de diferencias |

`ebb3cd97` une la nómina 3 para que `creval_dev_1` no retroceda de versión.
