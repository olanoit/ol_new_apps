# Diseño del paquete 1.35 · Correcciones del requerimiento de fabricación

Requerimiento: paquete 1.35, versión 2 (29-dic-2026). El PDF no se sube al
repositorio porque trae datos del cliente.

Los cinco requerimientos (M135-01 a M135-05) están en
`al_construction_planner_mrp_furniture`. El núcleo, los puentes comunes y la
vertical de construcción no cambian, así que `ARQUITECTURA_COMUN.md` tampoco.

## 1. Fusionar (M135-01)

`static/src/request_work/panels.js`. Con más de un candidato no se marca ninguno;
con uno, viene marcado. «Fusionar» se activa con un elegido y el motivo. Se
cancela el elegido, los demás no cambian.

La causa de que cada opción mostrara los datos de la primera (el bucle se llamaba
como un getter del componente) se corrigió antes, en `b310eca8`. Una prueba
revisa que ninguna plantilla del módulo repita ese caso.

## 2. Requerimiento cancelado (M135-02)

- `models/request_cancelled.py`: `get_work_data` de un cancelado devuelve solo
  `cancelled` (aviso, muebles, plantas, hechos y a dónde pasó). Las acciones no
  cambian: el servidor las sigue rechazando. Además rechaza cambiar la prioridad.
- `_merge_target` sigue la cadena de fusiones hasta el último vigente. La tarjeta,
  el aviso y el botón dicen el mismo número.
- La cancelación sin fusión deja un hecho en «Avance». El día, la hora y quién
  salen del seguimiento del estado, que vale también para lo cancelado antes.
- `static/src/request_work/cancelled.*`: pantalla de lectura, aparte de la vista
  de trabajo.

## 3. Búsqueda sin resultados (M135-03)

`BoardNoContent` reemplaza la ayuda vacía del tablero y de la lista. Arma la misma
búsqueda sin «Abiertos» y pregunta a `get_board_closed` cuántos cerrados hay. «Ver
también cerrados» quita ese filtro y despliega la columna «Cerrado», que nace
plegada.

## 4. Lista (M135-04)

- `_work_quantities` es el único cálculo de «a pedir» y «plan» por material: lo
  usan la vista de trabajo y la lista, así que dicen lo mismo.
- En cantidad se suman los tableros del corte y del armado; en soles, todo el
  material, con el precio del plan o el costo.
- La unidad va en el encabezado, que cambia con «Soles · Cantidad».

## 5. Orden y fechas (M135-05)

`date_needed` es un campo guardado: la fecha confirmada de corte o, sin ella, la
del plan. Se recalcula al mover el cronograma, confirmar el corte, partir y
fusionar. La vista ordena por prioridad, `date_needed` y número. Al actualizar el
módulo, Odoo llena la columna de lo que ya existe; no hace falta migración.

Pedir el corte mueve la etapa del cronograma a la fecha confirmada, así que el plan
pierde la suya. `date_cut_plan` guarda la que tenía antes. Si después alguien mueve
el plan a otra fecha, se muestra esa. Para lo pedido antes de esta versión,
`_recover_cut_plan_date` la calcula al actualizar con los días que el historial del
plan dice que se movió; si las etapas se movieron distinto, queda vacía.

`_board_dates` da las dos fechas y si están vencidas a la tarjeta y a la cabecera.

## Diferencias frente al requerimiento

| Código | Diferencia | Motivo |
|---|---|---|
| M135-02 | Si el que quedó se fusionó después, el aviso, la tarjeta y el botón muestran el último vigente. El hecho en «Avance» conserva el número original | El aviso y el botón no deben decir números distintos |
| M135-03 | Sin texto y solo con filtros, el título dice «con estos filtros». Sin «Abiertos», no dice «abierto» | El requerimiento solo cubre la búsqueda por texto |
| M135-04 | «Desvío» en soles es el porcentaje de todo el material; en planchas, solo el de los tableros. Con exceso solo de accesorios, el desvío en planchas es 0 y «Excede el plan» dice cuáles al pasar el cursor | Los accesorios no se miden en planchas |
| M135-04 | Lo pedido antes de la regla de planchas enteras (paquete 1.33) muestra su real con decimales, por ejemplo 42.14 | Es la cantidad que se pidió, y la vista de trabajo dice lo mismo |
| M135-05 | En lo ya pedido, la fecha del plan se recupera del historial del plan. Si sus etapas se movieron en días distintos, no se muestra | No hay otro dato de la fecha que tenía |
| M135-05 | Al fusionar dos requerimientos sin fecha confirmada, el que queda sigue la fecha del plan. Antes se guardaba como confirmada | Si se guarda, mover el plan ya no movería la tarjeta |

## Pruebas

- `al_construction_planner_suite/tests/test_package_135.py`: encargado de corte,
  encargado de armado y jefatura, sin permisos de administrador.
- `al_construction_planner_mrp_furniture/static/tests/*.test.js`: los clics de cada
  pantalla a 1280 × 720. Sus datos salen del servidor y una prueba comprueba que
  sigan teniendo la misma forma.
