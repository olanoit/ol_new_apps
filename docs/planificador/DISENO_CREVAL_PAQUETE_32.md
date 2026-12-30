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
