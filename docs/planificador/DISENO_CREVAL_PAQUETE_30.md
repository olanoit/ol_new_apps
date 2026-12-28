# Paquete 30 de CREVAL: del presupuesto a la obra

Requerimiento: «Planificación paquete 30», versión 3 (24-dic-2026), CR-215 a CR-226. La rama
`19.0-paquete-30` nace de `19.0-paquete-29`. Son tres entregas, en días distintos.

## Entregas

| Entrega | CR | Qué se hizo | Dónde |
|---|---|---|---|
| 1.ª | CR-215 | La plantilla se descarga sin elegir un archivo | `budget_book_wizard`, `opening_import_wizard` |
| 1.ª | CR-216 | Plantilla del libro con guías, listas y fórmulas | `data/budget_book_template.xlsx`, `_template_workbook` |
| 1.ª | CR-217 | La modalidad se guarda en la cotización y llega a la hoja y a la obra | `budget_import_wizard.py`, `project_project.py` del puente de hojas |
| 1.ª | CR-218 | Lista en celdas con fórmula | `static/src/list_cells.js` |
| 1.ª | CR-219 | Categoría de las contratas, sugerencia y «Asignar contrata…» | `res_company.py`, `contract_assign.py`, `contract_assign.js` |
| 1.ª | CR-220 | Mismo total que la cotización, avisos con «Ir», pegado | `budget_sheet.py`, `warning_links.js`, `paste_blocks.js` |
| 2.ª | CR-226 | Homologar partidas y aprobarlas en dos tramos | `construction_partida_homologation.py`, `budget_book_homologation.py`, `homologation.py`, `homologation.js`; en Aprobaciones, `construction_partida.py` |
| 2.ª | CR-224 | Plantilla de Project y carga del cronograma en XML | `al_project_gantt_base/tools/project_xml.py`, `construction_schedule_xml.py`, `project_schedule_wizard` |
| 2.ª | CR-221 | El presupuesto se arma desde el cronograma de Project | `project_rows.py`, `project_schedule_sheet.py`, `project_passage.py`, `project_passage.js`, `partida_suggest.js`; en el núcleo, `construction_partida_equivalence.py` y `uom_uom.py` |
| 2.ª | CR-222 | La obra tiene un solo cronograma y se cuida el inicio de lo comprometido | `construction_single_schedule.py`, `construction_start_guard.py`, `plan_reschedule_guard.py`, `single_schedule.js`; en Ventas, `sale_project_schedule.py` y `budget_book_dates.py`; en la hoja, `schedule_dates.js` |
| 3.ª | CR-223 | Descarga del cronograma para planificar en Project o para el cliente | `al_project_gantt_base` (`gantt_project_file.py`, `project_xlsx.py`, `al.gantt.project.download`); en el núcleo, `construction_project_file.py` |
| 3.ª | CR-225 | «Cargar desde Project»: compara, aplica y deshace; con el plan aprobado, al aprobarse la versión | `construction_project_compare.py`, `construction_project_load.py`, `project_load.js`; en Ventas, `construction_project_load.py`; en la hoja, `project_load_rows.py` y `project_load_rows.js` |

## Decisiones de diseño

- **CR-216.** El libro modelo es el archivo base; el código escribe las listas de la compañía y
  ajusta los rangos. El archivo no lleva partidas ni unidades de ninguna base.
- **CR-217.** En la hoja de presupuesto manda la modalidad de la línea; en la de planificación, la de
  la partida de la obra, que la jefatura pudo cambiar.
- **CR-218.** El editor recibe un cuadro vacío solo si la celda tiene fórmula y lista. Salir sin elegir
  no escribe, porque el texto no cambió. La barra muestra el valor.
- **CR-219.** La contrata elegida se guarda en la línea de la cotización. Antes vivía solo en la hoja y
  no había de dónde sugerir. También se mira la contrata de los planes. Se lee con `sudo` y solo sale
  el nombre del servicio.
- **CR-220.** La diferencia venía de tres redondeos: costo unitario, precio y parcial. La hoja aplica
  los tres; la columna «Costo unitario» conserva sus decimales.
- **CR-226.** Una sola ventana (`HomologationDialog`, del puente de Ventas) sirve al libro y a las dos
  hojas. El núcleo solo sugiere y guarda; quién aprueba lo dice `_construction_resolvers`: sin la
  aplicación Aprobaciones, quien administra el catálogo. Una compañía sin partidas aprobadas no
  homologa: mobiliario sigue igual.
- **CR-226.** Las sugerencias comparan palabras, no letras: pesa más la primera y menos la que usan
  muchas partidas. Con ZZ-TALLER aciertan 31 de 37 a la primera y 35 de 37 entre las cinco.
- **CR-224.** El XML y el Excel terminan en el mismo resultado: la revisión, la carga y la hoja no
  preguntan de qué archivo vino. La partida se reconoce por su identificador, después por su código y
  al final por su nombre.
- **CR-221.** El servidor decide (`project_rows.py`, Python puro) y la hoja escribe: qué fila es
  partida, cuáles se juntan, qué código toma y dónde entra. La hoja solo calcula «Qué es» y «Estado»
  con fórmulas, para que cambien sin recargar.
- **CR-221.** Todo el paso es un lote: un «Deshacer» lo revierte y otra persona lo recibe completo. Si
  alguien cambió la hoja mientras la ventana estaba abierta, no se escribe y se pide repetir.
- **CR-221.** «Qué partida es cada actividad» se guarda en la cotización con el instante de la carga:
  si después se carga otro cronograma y no se pasa, la relación deja de valer.
- **CR-222.** Las actividades son tareas sin nivel debajo de su partida (`construction_schedule_row`):
  solo tiempo. La partida toma sus fechas de ellas y la etapa única, de la partida. Todo cambio pasa por
  el motor de «Encadenar», así que un «Deshacer» lo revierte completo.
- **CR-222.** La regla del inicio está en un solo lugar, `project.task._construction_check_dates`. Cada
  puente responde qué orden está emitida (`_construction_issued_orders`) y qué días hay registros
  (`_construction_record_days`: avance, equipo, jornales, horas y consumo).
- **CR-222.** Una obra tiene un solo cronograma si nació de un presupuesto pasado desde Project. Las
  demás siguen como estaban, con sus fechas en la hoja.
- **CR-222.** Al abrir la hoja de una obra con un solo cronograma se ponen al día el plazo de OBRA y las
  fechas de los títulos. El marco de fechas que ponía la venta en cada título deja de valer.
- **CR-222.** La cabecera del plan nace con el inicio y el fin de la obra y los sigue mientras el plan
  esté en preparación o vigente, con registro en su historial. Si alguien le puso otra fecha, se queda.
  Un plan cerrado, reemplazado o cancelado no cambia.
- **CR-223.** Al descargar para planificar se guarda una foto de cada fila
  (`construction.project.download`). Sin ella no se sabría si un cambio lo hizo Project u Odoo. La fila
  raíz lleva el número de la descarga y cada fila, su clave.
- **CR-223.** El archivo del cliente lleva una marca en «Categoría»: no se puede cargar de regreso.
- **CR-225.** `Comparison` compara el archivo, la foto y la obra de hoy sin escribir nada. La misma
  comparación sirve a la ventana, a «Aplicar», al bloque «Cambios de Project» y a la aprobación.
- **CR-225.** La carga guarda lo leído y las respuestas (`construction.project.load`), no el resultado:
  por eso «Guardar y seguir después» y la aprobación comparan con la obra de ese momento.
- **CR-225.** Al aplicar, la foto de las filas aplicadas pasa a lo que quedó. Así el mismo archivo da
  «Sin cambios» y las filas creadas se reconocen por su identificador de Project.
- **CR-225.** La versión se aplica en `_construction_after_approve`: ya es la vigente y su línea base de
  etapas aún no se guarda. La del Cronograma no cambia.
- **CR-225.** La foto guarda también lo que el archivo pedía y no quedó así (`given`): la fila ubicada a
  mano y la que conservó su inicio no se preguntan otra vez.
- **CR-225.** Lo que la hoja crea mientras la versión espera lleva `construction_waiting_plan_id` y no
  se ve en el Cronograma. Al aprobarse, la carga usa esa misma tarea.

## Diferencias frente al requerimiento

- **CR-215.** En la apertura de contratas el botón es «Cargar», no «Revisar»: el mensaje sale al
  pulsarlo.
- **CR-216.** La plantilla no reutiliza el generador de CR-190: vive en un módulo que depende de
  Enterprise y el libro es del puente de Ventas. El estilo sale del archivo modelo. INSTRUCCIONES
  cita el texto nuevo de la casilla y RESUMEN dice «Costo directo (a costo)», como CR-220.
- **CR-219.** «Asignar contrata…» no incluye las partidas que la obra agregó fuera de la venta: su
  contrata no se guarda en PRESUPUESTO.
- **CR-220.** Con el libro de Excel los avisos dicen hoja, fila y columna, sin «Ir»: la celda está en
  el archivo de quien carga.
- **CR-226.** Las propuestas anteriores a esta versión no tienen solicitud: las sigue resolviendo quien
  administra el catálogo.
- **CR-226.** La propuesta también se retira si su fila se borró, no solo si cambió de nombre o unidad.
- **CR-226.** Si quien aprueba corrige la unidad, «Validar» pide a quien cotiza cambiar la unidad y el
  metrado: el metrado no se convierte solo.
- **CR-226.** Al unir a una partida de otra unidad se usa su variante en la unidad de la fila, como
  desde el paquete 10.
- **CR-226.** Desde el libro de Excel la unidad de una partida nueva es la de su fila: se corrige en el
  archivo.
- **CR-221.** «Confirmar la selección», «Confirmar todas» y «Repartir en otra partida» salen en el menú
  desde que la hoja tiene la pestaña y se activan al abrirla.
- **CR-221.** Qué unidad es global se marca en la unidad de medida (se propone por su nombre), no en
  cada partida.
- **CR-221.** Una actividad que en el mismo cronograma va en dos partidas no se recuerda: la próxima
  vez se vuelve a elegir.
- **CR-221.** Con la plantilla llena, una partida que no está en el catálogo llega «Nueva», nunca con
  una sugerencia.
- **CR-222.** Cuidar el inicio es una casilla de la plantilla de niveles, «Cuidar el inicio de lo pedido y lo empezado», encendida en construcción por partidas. Mobiliario la tiene apagada y no cambia.
- **CR-222.** En «Etapas», la etapa única de una partida con actividades no se arrastra: sus fechas salen
  de las actividades y el mensaje lo dice.
- **CR-222.** La ventana dice que el costo y la valorización previstos se reparten otra vez, sin el
  importe por mes.
- **CR-222.** Las horas del tareo de obra se reparten por periodo, no por día: cuenta como registro el
  último día que la persona trabajó en el periodo.
- **CR-223.** «Solo partidas» omite también hitos, controles y subpartidas.
- **CR-223.** El Excel para planificar no lleva línea base y no guarda foto: no vuelve a Odoo.
- **CR-225.** El nombre, la unidad y el metrado de una subpartida o de una partida fuera de la venta que
  ya está en la obra no se aplican: se cambian en la hoja de planificación, que los volvería a enviar.
- **CR-225.** Una subpartida nueva necesita un nivel debajo de la partida en la plantilla de niveles. Si
  la obra no lo tiene, la fila no se aplica y dice por qué.
- **CR-225.** Una fila por ubicar o por homologar se puede dejar fuera; así «Aplicar» no queda detenido
  por una fila que no interesa.
- **CR-225.** Si las predecesoras del archivo y las de Odoo forman un círculo, no se aplica nada.
- **CR-225.** Una versión cancelada cancela su carga. Si se vuelve a borrador, hay que cargar el archivo
  otra vez.
- **CR-225.** «Deshacer la carga» tampoco se ofrece si hay una carga posterior.
- **CR-225.** La ida y vuelta se probó con el lector y con archivos editados como los guarda Project.
  **No se probó en Microsoft Project de escritorio.**
- **CR-224.** La plantilla se probó con el lector y con las muestras del paquete. **No se abrió en
  Microsoft Project de escritorio**: falta comprobar ahí la lista de partidas y el calendario.

## Comprobaciones

- Con el libro ZZ-TALLER: 38 partidas, 6 análisis de precios unitarios, 9 insumos y 47,616.33 de costo
  directo; personal propio con análisis 6 por 10,205.80, sin él 15 por 10,272.74 y contrata 17 por
  27,137.79; partidas con margen 59,520.45. La hoja abre con 21 y 17.
- Los tours de las hojas no corren en bases locales (suscripción de Enterprise vencida): esas
  pantallas se comprueban en la base de desarrollo.
- «Instalaciones eléctricas» del libro ZZ-TALLER tiene 11 partidas por contrata, no las 10 del
  criterio 3 de CR-219: la ventana ofrece las 11.
- La lista de contratas vive en la hoja. Si la categoría se define después de crear la hoja, «Traer de
  Odoo» la renueva; «Asignar contrata…» la aplica de inmediato.
- «Actualizar insumos» trae el costo del maestro, como antes: un insumo con costo 0 queda «Sin precio».

## Correcciones del 28/12/2026

| N.° | Corrección | Dónde | Prueba |
|---|---|---|---|
| 1 | La unidad no se repite | `construction_schedule_xml.py` | `test_c1_unit_once` |
| 2 | Partida sin sub-especialidad | `construction_partida*.py`, `approval_request.py`, `project_passage.py`, `homologation.js` | `test_c2_first_step`, `test_c2_complete_from_the_sheet`, `test_c2_without_section`, `sheet_sync.test.js` |
| 3 | Orden de los títulos | `project_rows.py` | `test_c3_order_of_titles` |
| 4 | Carga semanal | `gantt_data.py` | `test_c4_weekly_load`, `project_download.test.js` |
| 5 | Cambios de Project arriba | `construction_project_load*.py/.xml` | `test_c5_changes_on_top`, `test_c5_more_than_four` |
| 6 | Unidad de las filas que entran | `construction_project_load.py`, migración 20261228.13 | `test_c6_units` |
| 7 | «Se usa en» | `construction_partida.py` | `test_c7_usage` |
| 8 | Descarga para Project | `project_download.js`, `gantt_menus.xml` | `test_c8_download`, `project_download.test.js` |
| 9 | La hoja que deja de guardar | `sheet_sync.js`, `sheet_session.py` | `sheet_sync.test.js` |

### Causa de la corrección 9

La hoja envía un cambio cuando el servidor confirma el anterior. Si esa confirmación no llega (red
cortada, respuesta perdida, error del servidor), la cola espera para siempre y lo escrito después no
sale. La prueba lo reproduce: sin `SheetSync.recover` la cola se traba en el primer envío cortado; con
él, 20 vueltas de escritura grande y cambio inmediato quedan guardadas. Además, una descarga dispara
`beforeunload`: Odoo deja la sesión de la hoja y la página se queda abierta sin guardar. `SheetSync`
vuelve a entrar.

### Diferencias de las correcciones

- **1.** Un archivo sin clave ni código de partida se reconoce por el nombre: ahí «(global)» y «(glb)»
  no se igualan. Con clave o código, sí.
- **2.** Las propuestas sin sub-especialidad no se preguntan al pasar: las completa quien las resuelve,
  que puede corregirla en cualquier tramo. Tampoco se pregunta si la especialidad no tiene
  sub-especialidades.
- **2.** El número de títulos nuevos de la ventana no cuenta los que nacen de lo que se elige ahí.
- **4.** Los días hábiles son los del calendario de la obra, con sus feriados: el reparto por semana
  puede diferir del que supone lunes a viernes.
- **9.** Al ir a otra pantalla de Odoo la hoja espera hasta 10 segundos a guardar y, si no puede,
  pregunta. El requerimiento solo pedía la pregunta del navegador.
- **9.** Los 15 segundos del aviso se cuentan desde que el primer cambio de la cola deja de avanzar.
