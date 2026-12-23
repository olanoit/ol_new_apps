# Paquete 24 de CREVAL: hojas, tarjetas y carga de Excel

Requerimiento: «Planificación paquete 24» (22-dic-2026), CR-184 a CR-190. La rama
`19.0-paquete-24` nace de la del paquete 23, versión 2.

## Entregas

| CR | Qué se hizo | Dónde |
|---|---|---|
| CR-184 | Cinco tarjetas con lo que falta en cada parte, la lista de la elegida, filtro por especialidad, «Ir a la celda» y «Confirmar las fechas». La matriz anterior queda en «Ver por especialidad» | `al_construction_planner/static/src/planning_parts` |
| CR-185 | Una regla de «completo» (`_construction_content_evaluate`) para tarjetas, «Validar», envío y solicitud de aprobación. Ajuste «Partes que detienen el envío del plan». Ventanas del envío. El plan muestra lo de fuera de la venta y los tramos | `models/construction_planning_content.py`; `al_construction_planner_sale/wizards/budget_book_content.py`; `al_construction_planner_spreadsheet/models/content_sheet.py` y `static/src/plan_send.js` |
| CR-186 | Insertar y eliminar filas en CRONOGRAMA por un solo camino, con su código; el menú nativo pasa por él | `al_construction_planner_spreadsheet/static/src/schedule_rows.js` |
| CR-187 | Las subpartidas reparten metrado y costo de su partida en cada nivel | `al_construction_planner_sale/wizards/budget_book_wizard.py` |
| CR-188 | Partidas fuera de la venta: catálogo o a mano, con unidad y costo; tres totales en CONTROL | `al_construction_planner_sale/wizards/budget_book_outside.py`; `models/budget_sheet.py`; `static/src/sheet_rows.js` |
| CR-189 | Fechas y contratista entre presupuesto, hoja y plan, con origen y confirmación | `budget_book_contractors.py`; `plan_to_sheet.py`; `static/src/confirm_dates.js` |
| CR-190 | Descargar la hoja, llenarla en Excel y cargarla con vista previa | `al_construction_planner_spreadsheet/models/excel_sheet.py` y `excel_cells.py`; `static/src/excel_load.js` |

## Decisiones de diseño

- La regla recibe filas ya leídas y no consulta la base. Hay dos lectores: el plan
  (`_construction_content_rows`) y el libro de la hoja (`_content_rows`). Así las dos
  cuentas no pueden separarse.
- Rige donde la plantilla de niveles tiene «Mide la planificación por su contenido»
  (`planning_by_content`), no por vertical. La migración la enciende en las plantillas
  que no reparten la obra en unidades: hay bases con plantillas creadas a mano, sin
  identificador.
- La unidad de cuenta es la partida. Con subpartidas, vale lo que la peor de ellas.
- `construction_date_source` y `construction_dates_confirmed` van en la tarea. Las
  etapas del cronograma los escriben: al generar el plan, «puestas por el sistema»; al
  escribir o mover una fecha, «de quien planifica». La hoja escribe los suyos con el
  contexto `construction_keep_date_source`.
- «Completo» no cambia lo que decide si la obra opera (`construction_planning_parts`).
- Un plan aprobado o por aprobar no se vuelve a medir para detenerlo: la regla se aplica
  al enviar.
- El Excel no es otro camino al plan: solo escribe en la hoja. Una hoja oculta guarda de
  qué hoja salió y qué decía. Cada celda se compara en tres vías (archivo, descarga, hoja
  de hoy); lo que cambió en los dos lados llega sin marcar.
- El servidor lee y compara; el navegador escribe todo en una acción (un «Deshacer»),
  después de guardar la versión anterior.

## Diferencias frente al requerimiento

Tarjetas y envío (CR-184 y CR-185):

- Después de la ventana del envío sigue abriéndose la revisión del libro, con lo que cambia
  por partida: son dos ventanas seguidas.
- Enviar el plan de una obra cuya cotización no está confirmada la confirma, como antes. Si
  la compañía pide aprobar la cotización, el envío espera esa aprobación.
- Una partida fuera de la venta escrita a mano, con costo unitario y sin APU, avisa que no
  tiene mano de obra ni cuadrilla.
- Una partida vendida por contrata, con costo unitario y sin servicio en CONTRATAS, entra al
  plan como servicio, con su costo y un aviso. Antes no llegaba y el plan sumaba menos que la
  hoja.
- Quien solo consulta el plan, o planifica sin ejecutar, no veía la pestaña Planificación. Ahora
  ve una versión con las tarjetas, el árbol y el cronograma, sin márgenes ni ajustes.
- La línea de contrata tomaba la etapa de su actividad aunque no fuera del perfil de la obra, y
  «Asignar contrata» no la ofrecía. Ahora toma la de la receta o la de defecto del perfil. Los
  planes ya enviados se corrigen al reenviar la hoja en una nueva versión.
- «Asignar contrata» con «Toda la obra» deja fuera, con un aviso, las líneas que el plan ya da a
  otra contrata. Marcadas en «Selección» se pueden reasignar, como en CR-33 (decisión de Vicente,
  23-dic).
- «Ir a la celda» necesita una hoja de la plantilla 7. En una anterior abre la hoja y pide
  actualizarla.
- INICIO cambia en las hojas nuevas y en las que se actualizan a la plantilla vigente.

Hojas (CR-186 a CR-189):

- Lo que dependía de CR-170 y CR-171 quedó resuelto con el paquete 22: «cambió después del
  último envío» usa una sola función para las dos hojas y ya no pierde las ediciones que Odoo
  archiva, y el contratista elegido en un título llega a sus subpartidas de último nivel.
- «Insertar dentro» mueve a la primera subpartida el contratista, las fechas, su
  confirmación y su origen. Con varias filas elegidas se inserta una.
- Dos personas que insertan a la vez en la misma fila pueden dejar una fila en blanco.
- Las fechas escritas en una hoja anterior a la plantilla 7 quedan confirmadas como
  «Planificador» al actualizarla.
- Las fechas que cambian en el presupuesto después de crear la hoja de planificación no
  se traen solas. La confirmación hecha en las tarjetas se marca al abrir la hoja.
- «Estado» no dice «Falta mano de obra o cuadrilla»: la hoja no conoce las cuadrillas de
  Odoo. Lo dice «Validar».
- Quien planifica, también el residente, crea actividades de contrata (decisión del
  23-dic-2026); no las edita ni las borra. Como no da de alta productos, la actividad que
  crea desde un código de CONTRATAS sin servicio usa el servicio genérico de las partidas.
- Vaciar el contratista en la hoja y reenviarla lo quita del plan solo si lo puso la hoja
  (`sheet_partner_id`); el que se asignó en el plan se conserva y se avisa (decisión del
  23-dic-2026). Una línea con orden emitida no cambia. Los contratistas que el plan tenía
  antes de esta versión no llevan la marca: se conservan hasta que la hoja los cambie.

Carga de Excel (CR-190):

- En el presupuesto «Precio unitario» es calculado: se cargan costo unitario, márgenes y
  holguras. El costo unitario no se carga si la partida tiene APU.
- Solo se carga el archivo que se descargó de esa misma hoja, en .xlsx sin macros, hasta
  5 MB y 600 filas. Una hoja de plantilla anterior a la 7 se actualiza primero.
- La validación posterior a la carga avisa cuántos errores hay y no reescribe ERRORES;
  si la escribiera, el primer «Deshacer» revertiría la lista y no la carga.
- Una fila que no está en el archivo se conserva y se avisa; cargar no elimina.
- «1,234» escrito como texto se lee como 1234 (coma de miles); «360,5», como decimal.
- Una celda con fórmula toma el resultado que guardó Excel; sin resultado, no se aplica.
