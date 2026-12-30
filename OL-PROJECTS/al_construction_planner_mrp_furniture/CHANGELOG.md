Historial de cambios — Planificación de obra: fabricación en bloque (mobiliario)
================================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_mrp_furniture.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261230.4 — 30/12/2026

- M136-05: la ruta del requerimiento derivado sigue a la planta nueva: sin traslado cuando se corta donde se arma y sin el nombre de la planta anterior.
- M136-01: la medida y los cantos de las piezas se leen completos, y las piezas quedan en el orden del despiece.

## 20261230.3 — 30/12/2026

- M136-02: el tablero, la lista y la cabecera marcan «Reposición», con filtro y agrupación por Tipo.
- M136-01: las piezas de la reposición se eligen del despiece del mueble o se escriben a mano.
- M136-07: el packing sin despiece guarda los bultos y las piezas escritos seguidos; el cierre del corte de una obra sin plan ya no menciona el plan.
- M136-05: «Derivar el corte a otra planta» antes de pedir el material. Si ahí mismo se arma, las piezas no viajan. Permiso «Deriva el corte a otra planta».

## 20261230.1 — 30/12/2026

- Paquete 1.36, M136-03: el pedido complementario para corte elige la planta que lo corta y el motivo de fabricación, y lo acepta o rechaza el encargado de esa planta desde la franja «Por aceptar».
- M136-03: el complementario ya no espera a la jefatura de proyectos. Si se corta en la planta que arma, no viaja.
- Tipos de operación: casilla «Corta piezas». Motivos de fabricación: «Se propone para».

## 20261229.3 — 29/12/2026

- M135-04: a 1280 px la lista muestra la fecha con su año y el nombre completo de la etapa; antes se cortaban.

## 20261229.2 — 29/12/2026

- M135-05: después de pedir el corte se sigue viendo la fecha que tenía el plan; antes se perdía, porque pedir mueve la etapa del cronograma. Lo ya pedido la recupera al actualizar cuando el historial del plan lo permite.

## 20261229.1 — 29/12/2026

- M135-01: al fusionar con varios candidatos no viene ninguno marcado; se elige cuál y se cancela ese.
- M135-02: el requerimiento cancelado abre en lectura, con qué pasó, sus muebles y un botón al que quedó; su tarjeta lleva una sola etiqueta.
- M135-03: si la búsqueda no encuentra abiertos, dice cuántos cerrados hay y los muestra con «Ver también cerrados».
- M135-04: la lista entra a 1280 px con el número completo, y su plan y real son los de la vista de trabajo.
- M135-05: el tablero ordena por prioridad y fecha; la tarjeta y la cabecera muestran la fecha confirmada y la del plan si son distintas, y el año si no es el actual.

## 20261222.17 — 22/12/2026

- El aviso «Falta recibir en obra» termina solo cuando llega lo que faltaba.

## 20261222.16 — 22/12/2026

- Al recibir todo en obra, el requerimiento pasa a Instalación si la obra tiene etapas programadas; antes se cerraba.
- La etapa de obra avanza con los módulos instalados y entregados.

## 20261222.15 — 22/12/2026

- El botón principal abre la pantalla de la etapa en que está el requerimiento: packing, recepción, armado o despacho

## 20261222.14 — 22/12/2026

- El buscador de material no pierde letras al teclear rápido o usar un lector de códigos

## 20261222.13 — 22/12/2026

- Una etapa de obra agregada al perfil aparece de inmediato como columna del tablero

## 20261222.12 — 22/12/2026

- La unidad del material se lee completa en la pantalla de trabajo

## 20261222.11 — 22/12/2026

- «Fusionar con otro» muestra todos los requerimientos que se pueden elegir
- El filtro «Excede el plan» carga más rápido y la lista muestra el número completo

## 20261222.10 — 22/12/2026

- El número del requerimiento se lee en una línea en el tablero

## 20261222.9 — 22/12/2026

- Las columnas Plan y Diferencia de la pantalla de trabajo se leen completas
- Las etiquetas de bulto se imprimen sin pedir el diseño de documento

## 20261222.8 — 22/12/2026

- Las etiquetas de bulto, la hoja de la contrata y la lista de preparación ya no salen duplicadas

## 20261222.7 — 22/12/2026

- Etapas del requerimiento configurables: packing, traslado, despacho y etapas de obra en el tablero, los pasos y el inicio (M134-06)
- Packing de piezas contra el despiece, por tipo de pieza, mueble o departamento, con paquetes y etiquetas (M134-01, M134-02)
- Recepción por bulto con el mueble que espera cada pieza (M134-03)
- Armar con una pieza pendiente: se empieza, y se cierra al recibirla (M134-07)
- Embalar, dar conformidad y despachar a obra por departamento (M134-04, M134-05)

## 20261222.6 — 22/12/2026

- Paquete 1.33, M133-07: la comparación con el plan lee solo lo pedido por otros documentos; el tablero con 26 requerimientos pasa de 36 a menos de 3 segundos. Con el real registrado, el desvío en soles vuelve a contar las planchas enteras.

## 20261222.1 — 22/12/2026

- Paquete 1.33, M133-08: la vista de trabajo del requerimiento es una sola tabla por parte, con plan, a pedir, diferencia y con qué se cubre; «Aprobar y pedir» es un paso y, si excede el plan, el pedido sale solo al aprobarse.
- Paquete 1.33, M133-02 y M133-03: el buscador muestra existencias y primero lo que hay en la planta; las familias indican en qué parte se usan y admiten consumibles.
- Paquete 1.33, M133-04 y M133-05: el material que falta se trae de la otra planta o se compra al pedir, la entrega sale con lo disponible y los accesorios se preparan en la misma pantalla que el material de corte.
- Paquete 1.33, M133-09: partir un requerimiento, fusionar dos y avisar a quien pidió y a su jefe.
- Paquete 1.33, M133-01, M133-06 y M133-07: tarjeta del tablero con número, planta, estado del plan y de la aprobación; prioridad con estrellas; menú «Requerimientos», y el tablero lee el plan una sola vez.

## 20261212.15 — 12/12/2026

- Paquete 1.31, M131-01: «Hace» incluye las urgencias y las reposiciones de la planta, y la línea de la parte de otro encargado solo la ven los encargados.

## 20261212.14 — 12/12/2026

- Paquete 1.31, M131-01: un encargado de producción por planta, en Manufactura › Configuración › «Plantas de producción». Cada parte del requerimiento (corte y armado) avisa a su encargado y solo la opera él; el otro la ve en lectura. Sin encargados, todo sigue con el jefe de producción de la compañía.

## 20261212.13 — 12/12/2026

- Paquete 1.31, M131-02: el versus compara también los accesorios de armado, en un bloque propio, y una sola aprobación cubre las dos partes. Si los accesorios cambian después, «Pedir material para armado» los envía a aprobación y el pedido sale al aprobarse; las órdenes de armado heredan lo aprobado.

## 20261212.12 — 12/12/2026

- Paquete 1.31, M131-03: los accesorios se reparten entre los muebles por armar en unidades enteras, con el resto de a uno, y la pantalla muestra el reparto de cada material.
- Paquete 1.31, M131-04: el origen del material de corte se dice igual en toda la pantalla, el mueble de solo corte que llegó figura «Por recibir en almacén» y una contrata no se repite en la ventana de armado.

## 20261212.10 — 12/12/2026

- Paquete 1.29, M129-07: «Operaciones» de la transferencia vuelve a ser la estándar (sin columnas por mueble ni filas de grupo) y la pestaña «Detalle RQF» lista piso, departamento, ambiente y mueble de cada mueble que atiende.
- Paquete 1.30, M130-03: sin plan de recursos, «Pedir material para corte» ya no muestra «Desvío aprobado».

## 20261212.8 — 12/12/2026

- Paquete 1.30, M130-03: el requerimiento sin plan analiza con «Sin presupuesto: solo alerta», muestra el plan en «—» y avisa que las cantidades son las registradas a mano.

## 20261212.7 — 12/12/2026

- Paquete 1.30, M130-04: el pedido para corte no se detiene con «Pedirlos a mano» aunque ningún mueble traiga lista, ni en una obra que opera sin Materiales.

## 20261212.6 — 12/12/2026

- Paquete 1.29, M129-04: pedido el corte, la marca «A mano» sigue junto al estado de avance de cada mueble.

## 20261212.5 — 12/12/2026

- Paquete 1.29, M129-04: ajuste «Muebles sin lista de fabricación por etapa» («Detener el pedido» o «Pedirlos a mano»). Con «Pedirlos a mano» no detienen el pedido para corte: se piden con la orden global y su material agregado a mano, quedan marcados «A mano» en el árbol y la vista de trabajo avisa cuántos son con «Ver los N muebles».

## 20261212.4 — 12/12/2026

- Paquete 1.29, M129-02: en «Atiende», las agrupaciones del piso que no son departamentos (ductos) se nombran por su tipo («y ductos del piso»).

## 20261212.3 — 12/12/2026

- Paquete 1.29, M129-02: en «Atiende» las familias van en el orden del catálogo (cocinas, closets, baños…).

## 20261212.2 — 12/12/2026

- Paquete 1.29, M129-01 y M129-02: las transferencias de un requerimiento de fabricación llevan el requerimiento en «Documento origen» (las que ya existen se corrigen con nota en el historial) y dicen qué atienden: franja «Atiende» en el formulario y en el comprobante impreso, columna en la lista, columnas Departamento, Ambiente y Mueble en Operaciones con las líneas agrupadas por piso y departamento, y «Atiende» con «Ver muebles» en «Preparar material».

## 20261212.1 — 12/12/2026

- Paquete 1.29, M129-03: las pantallas del requerimiento de fabricación abren con usuarios limitados a un almacén; del otro almacén solo se muestra el nombre.

## 20261211.7 — 11/12/2026

- Paquete 1.28, M128-03: la orden de corte con el desvío ya aprobado en el análisis no avisa al confirmarse que espera una aprobación.

## 20261211.6 — 11/12/2026

- Paquete 1.28, M128-02: la pestaña Material, sin real, mide lo pedido en planchas enteras como el versus; ya no marca en rojo un tablero que sale justo.
- Paquete 1.28, M128-09: en el inicio del jefe de planta, después del corte la columna sigue la etapa del tablero; piezas por recibir con un armado empezado salen en «Despacho de piezas» en las dos pantallas.

## 20261211.5 — 11/12/2026

- Paquete 1.28, M128-02: sin real cargado, lo pedido del tablero se mide en planchas enteras como su plan; ya no sale un desvío negativo por el redondeo.

## 20261211.4 — 11/12/2026

- Paquete 1.28, M128-10: «Plan» se lee «Plan» en la grilla y el pie (traducción propia del módulo).
- M128-11: en el árbol de recursos, los ambientes que ya están en una orden de fabricación llevan «En OF» y el resumen de la selección dice cuántos.
- M128-12: «Atrasado N días» junto a la fecha de necesidad; el tipo con un solo ambiente no se repite en el árbol; línea «Solo lectura» para quien no es jefe de planta; Manufactura abre el tablero del 1.27 a quien no es jefe de planta; el formulario muestra el estado del análisis.

## 20261211.3 — 11/12/2026

- Paquete 1.28, M128-04: «Cargar despiece» y «Registrar a mano» como dos botones con texto; durante el registro, «Terminar registro» va en el pie y los totales se recalculan con cada cantidad.
- M128-05: la ventana se titula igual que su botón, muestra la regla en una línea y los materiales sobre la tolerancia en una tabla; mientras espera, la vista dice dónde y quién aprueba (en Aprobaciones, el tramo y «Ver solicitud»).
- M128-08: el pie muestra la acción del paso en curso («Ver entrega», «Ver corte»…) o ninguna; los eventos del avance van en una línea con día, hora y puesto, y «ver detalle» despliega los materiales de ese momento.
- M128-09: el inicio del jefe de planta usa las etapas del tablero; la tarjeta del tablero lleva el desvío en su propia línea y las pantallas entran en 1041 px sin desplazamiento horizontal.

## 20261211.2 — 11/12/2026

- Paquete 1.28, M128-02: con planchas enteras, el desvío de los tableros se mide contra el plan en planchas (9.76 del plan = 10 planchas); el versus muestra «N en planchas» y la diferencia en planchas («igual», «+1 plancha»). El total en soles sigue contra el plan exacto.
- M128-07: la ventana «Pedir material para corte» muestra el stock del almacén (N de M materiales completos y lo que falta); en «Preparar material» cada fila dice lo disponible, la casilla no se marca sin stock suficiente y «Falta» propone lo que hay. Ninguna entrega deja stock negativo desde esa pantalla.

## 20261211.1 — 11/12/2026

- Paquete 1.28, M128-01: la entrega de material para corte se programa para el día de «¿Para cuándo?», y «Preparar material» e «Iniciar corte» vencen ese día.
- M128-03: con el desvío aprobado en el análisis, la ventana «Pedir material para corte» muestra una línea verde (quién, cuándo, dónde y cuántos materiales) y avisa solo lo que subió después; la aprobación aparece en la línea de tiempo.
- M128-06: la ventana propone la fecha de necesidad si no pasó y, si pasó, el día hábil siguiente; avisa en ámbar cuando el requerimiento ya va atrasado y el pie dice para qué día recibe el almacén «Preparar material».

## 20261207.7 — 07/12/2026

- Tablero: los filtros rápidos (Abiertos, Excede el plan, Por aprobar desvío, Mis obras) se combinan entre sí en lugar de sumarse.

## 20261207.6 — 07/12/2026

- Tablero: la franja «Producción» del Inicio pasa a ámbar con un desvío sobre la tolerancia aunque no se haya informado; «Obra · Piso» en dos líneas y columnas sin cortar el título; el análisis dice de dónde sale lo real.

## 20261207.5 — 07/12/2026

- Desvío del requerimiento sin plan para su material: todo lo real cuenta como desvío (100 %), igual que en cada fila del versus.

## 20261207.4 — 07/12/2026

- M127-06: tablero de requerimientos en Planificación de obra: seis columnas por etapa (análisis, corte, despacho de piezas, armado, almacén e instalación) que salen de los documentos, tarjeta con plan, real, desvío, avance y siguiente paso, lista con las mismas reglas, «Soles · Cantidad» y franja «Producción» en el Inicio.

## 20261207.3 — 07/12/2026

- M127-03: «Registrar a mano» el material real desde la orden impresa de OptiPlanning, con la orden adjunta y la versión anterior en el historial; manda el último registro (despiece o manual).
- M127-04: el despiece que no calza mueble a mueble se carga igual; las piezas sin mueble cuentan en el real del requerimiento y su costo se reparte en proporción al plan.

## 20261207.2 — 07/12/2026

- M127-01: paso «Analizar y aprobar» antes de pedir para corte: el requerimiento nace «En análisis», la barra tiene siete pasos y «Pedir material para corte» aparece al aprobar; «Volver a analizar» antes del pedido. Lo ya pedido queda «Aprobado».
- M127-02: segmento «Versus» con plan, real, diferencia y desvío por material, en soles o en cantidad (sin «Ve montos», solo cantidad), del requerimiento o de un nivel.
- M127-05: el desvío se mide al aprobar con la política de la obra: «Solo alerta» aprueba y avisa a la jefatura (actividad y mensaje en la obra), «Aprobación adicional» pide aprobación y «Bloquear» no deja aprobar; todo queda en «Excesos autorizados» y el pedido para corte no lo vuelve a pedir.

## 20261207.1 — 07/12/2026

- Módulo nuevo (paquete 1.27, M127-08): recibe del puente de Fabricación la orden de corte global, el despiece, las piezas y el costo por mueble del paquete 1.26. Interruptor «Fabricación en bloque» por compañía con «Analizar y aprobar antes del corte» y «Tablero por etapa en Planificación de obra»; apagado, sus menús no aparecen y Manufactura trabaja como el estándar. El perfil «Mobiliario» lo prende.
- M127-07: la vista de trabajo agrupa los ambientes del mismo tipo dentro del departamento («Closets · 2 modelos»), con «Ver por» › «Tipo de ambiente» («Cocinas · en 3 departamentos»); el requerimiento pedido con filtro de tipo se titula «… · Piso 2 · Cocinas».
