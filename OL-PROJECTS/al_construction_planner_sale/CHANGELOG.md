Historial de cambios — Planificación de obra: valorización e ingresos (AL)
==========================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_sale.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261230.4 — 30/12/2026

- CR-236: en construcción, «Recetas» se llama «Catálogo de APU», con su lista, su búsqueda por insumo y su ficha por grupos

## 20261230.2 — 30/12/2026

- CR-234: el libro se puede leer por hojas, sin abrir las de apoyo

## 20261230.1 — 30/12/2026

- CR-233: el libro acepta «Rendimiento de equipos por día», «APU base» y «Cuadrilla con rendimiento de equipos»

## 20261228.8 — 28/12/2026

- «Homologar partidas» pide la sub-especialidad de las partidas del catálogo que no la tienen

## 20261228.7 — 28/12/2026

- CR-225: «Homologar partidas» muestra el ítem que recibirá la partida nueva

## 20261228.6 — 28/12/2026

- CR-225: una partida nueva de Project entra fuera de la venta y se homologa con la misma ventana de las hojas

## 20261228.5 — 28/12/2026

- Al confirmar la venta, las actividades de Project quedan debajo de su partida, con sus predecesoras.
- El envío de la hoja respeta las fechas del Cronograma y el inicio de las partidas con orden o ya empezadas.

## 20261228.4 — 28/12/2026

- CR-221: la cotización guarda qué partida es cada actividad del cronograma de Project
- La ventana «Homologar partidas» puede mostrar antes un resumen de lo que va a escribir

## 20261228.3 — 28/12/2026

- «Cargar cronograma de Project» ofrece la plantilla de Project de la cotización

## 20261228.2 — 28/12/2026

- CR-226: «Homologar partidas»: cada nombre que el catálogo no reconoce se une a una partida, y queda como alias, o se propone como nueva. El libro no pasa a la cotización con una partida sin resolver.

## 20261228.1 — 28/12/2026

- CR-215: la plantilla del libro se descarga sin elegir antes un archivo; «Revisar» sin archivo lo pide en la misma ventana.
- CR-216: la plantilla trae guías, colores, listas y fórmulas, con las unidades, etapas y partidas aprobadas de la compañía.
- CR-217: la modalidad del libro o de la hoja queda en la línea de la cotización y pasa a la obra; «Revisar» muestra el costo por modalidad.
- CR-219: Ajustes tiene «Categoría de las contratas» y la cotización recuerda la contrata de cada partida.
- CR-220: la revisión pone los avisos con su hoja, fila y columna, la casilla «Revisé los avisos y quiero continuar» arriba y los montos con que quedará la cotización.

## 20261225.10 — 23/12/2026

- La ficha del contrato la abre solo quien ve montos; quien ejecuta la obra sin ver montos ya no la abre ni ve su menú. La leyenda «Costo ejecutado» de la curva abre sus apuntes.

## 20261225.9 — 23/12/2026

- La curva del Cronograma valorizado mantiene plano el cobrado hasta cada devolución del fondo, y las cinco tarjetas quedan en una fila.

## 20261225.8 — 23/12/2026

- La previsión de valorizaciones, la factura y el cobro cierran en la venta sin IGV, con gastos generales, utilidad, descuento y cambios de obra; la ficha y las metas usan la misma cifra.
- El Cronograma valorizado muestra la venta sin IGV, factura lo valorizado menos la amortización, ubica cada devolución del fondo en su semana y avisa de las partidas sin fechas en el plan.

## 20261225.7 — 23/12/2026

- El contrato de obra manda en la previsión: adelanto, amortización, fondo de garantía, su devolución, plazo de cobro y cortes. La pestaña «Calendario e ingresos» los muestra en solo lectura, con el contrato del que salen.
- La frecuencia de valorización del contrato fija los cortes: semanal, cada varias semanas, quincenal, mensual con el día que se pacte o fechas fijas; «Próximos cortes» los muestra antes de activarlo.
- El contrato nuevo nace con el adelanto, el fondo y la frecuencia de la compañía, y con el plazo de cobro de la venta o de la compañía.
- El «Cobro previsto» de cada valorización sale de su contrato; las confirmadas conservan sus fechas.

## 20261225.6 — 23/12/2026

- La curva S de costo usa el mismo costo ejecutado del CPI: el último punto es el «Costo ejecutado» de la ficha, y la leyenda abre sus apuntes.
- El tablero muestra también el avance físico de todas las partidas de la venta, el mismo de la ficha y de la valorización.
- La ficha del contrato la abre quien ve montos y el gerente de operaciones; quien solo consulta el plan, no.

## 20261225.5 — 23/12/2026

- Paquete 27 de CREVAL, CR-207: al registrar o validar un avance, la línea de un cambio dice «Adicional», «Deductivo» o «Cambio» con su número.

## 20261225.4 — 23/12/2026

- Paquete 27 de CREVAL, CR-205 y CR-206: la valorización de una obra por partidas se imprime con resumen por especialidad, adicionales, valorizaciones con IGV y detalle por partida. La ficha tiene el botón «Imprimir» y avisa antes de enviar.
- Paquete 27 de CREVAL, CR-205: «Total del comprobante» resta la amortización con su IGV; {avance} y {avance_acumulado} son lo cerrado antes de amortizar, entre el contrato más los adicionales.
- Paquete 27 de CREVAL, CR-207: un adicional o deductivo avanza por separado del contrato, sin amortizar adelanto ni mover el pie; su precio va en la moneda de la venta.
- Paquete 27 de CREVAL, CR-208: «Atención» en el contrato de obra.
- Paquete 27 de CREVAL, CR-209: la forma y el concepto de la factura se eligen al facturar.

## 20261225.1 — 23/12/2026

- La valorización que recibe el cliente ya no imprime el costo planificado por etapa, los porcentajes manuales ni sus motivos; sus porcentajes corresponden al importe valorizado y el neto dice «Neto sin IGV».

## 20261224.7 — 23/12/2026

- En el texto de la factura, el avance y el avance acumulado se miden sobre las partidas del contrato, sin adicionales ni pie del presupuesto.

## 20261224.6 — 23/12/2026

- Al vaciar el contratista en la hoja y reenviarla, se quita del plan si lo había puesto la hoja; el que se asignó en el plan se conserva, y se avisa.

## 20261224.5 — 23/12/2026

- La ventana de «Importar presupuesto» y la del libro conservan su título después de «Revisar», y al importar se vuelve a la misma cotización.

## 20261224.4 — 23/12/2026

- CR-172: «Importar presupuesto» y el libro de Excel listan cada unidad sin equivalencia una vez; la elegida se guarda para la compañía.
- CR-169: una cotización sin obra avisa de los títulos sin cuenta de catálogo; el error queda para el plan.
- CR-170: al importar un presupuesto, la cotización dice dónde se definen los gastos generales, la utilidad y el descuento.
- «Importar presupuesto» y el libro de APU conservan el ítem del Excel y avisan cuántos traían residuo decimal.

## 20261224.3 — 23/12/2026

- Paquete 22 de CREVAL, CR-174: «Imprimir › Análisis de precios unitarios» en la cotización, con el costo unitario de cada línea y, al final, las partidas sin análisis.

## 20261224.2 — 23/12/2026

- Paquete 22 de CREVAL, CR-173: el texto de la factura de la valorización admite {avance}, {avance_acumulado}, {corte} y {valorizado}.
- Ajustes muestra las nueve variables y un ejemplo del texto; cada contrato de obra puede llevar el suyo.
- La O.S. del cliente se toma también del contrato de obra de las valorizaciones por partidas.

## 20261224.1 — 23/12/2026

- Paquete 22 de CREVAL, CR-203: al cambiar la fecha de una factura de valorización en borrador, el vencimiento del fondo de garantía y sus cuotas se guardan al día.

## 20261223.5 — 23/12/2026

- Una contrata cuya actividad tiene una etapa ajena al perfil de la obra entra al plan con una etapa de la obra, y se puede asignar.

## 20261223.4 — 23/12/2026

- Una partida vendida con costo unitario y sin contrata elegida entra al plan con su costo, y el envío lo avisa.

## 20261223.3 — 23/12/2026

- Partidas fuera de la venta en el plan, con su unidad y su costo, desde el catálogo o escritas a mano.
- Las subpartidas reparten el metrado y el costo de su partida en cada nivel.
- Las fechas y el contratista llegan al plan con su origen y su confirmación.
- El envío del plan mide las partidas con la regla de las tarjetas.

## 20261222.7 — 22/12/2026

- La gerencia abre la obra sin permiso sobre las valorizaciones; Obras conserva la pestaña y los filtros al volver.

## 20261222.6 — 22/12/2026

- Paquete 23 de CREVAL: Obras: la cartera va en una tabla con el total fijo, los pendientes en una franja y las señales de la obra se calculan al leer (CR-175, CR-176 y CR-177).
- Paquete 23 de CREVAL: la cotización, el cambio y la valorización muestran a los responsables de la obra (CR-182).

## 20261222.5 — 22/12/2026

- CR-164: la «Abreviatura» del contacto muestra su etiqueta también con la localización peruana.

## 20261222.4 — 22/12/2026

- Paquete 21 de CREVAL, CR-164: «Código de obra automático» con formato por compañía y «Abreviatura» del cliente.
- CR-166: la valorización y el cambio nuevos llevan el código de su obra.

## 20261222.2 — 22/12/2026

- Paquete 20 de CREVAL, CR-162 y CR-163: la cotización guarda el plazo, el calendario y el cronograma de Project; la obra nace con ellos.

## 20261218.1 — 18/12/2026

- La valorización llama «Contrato de obra» al contrato del que toma las condiciones, para no repetir la etiqueta «Contrato» del de hitos.

## 20261214.4 — 14/12/2026

- Paquete 15 de CREVAL, CR-126: «Gerente de proyecto de la obra» en la cotización que crea una obra; sin él no se confirma y la obra nace con ese usuario.

## 20261214.3 — 14/12/2026

- Paquete 14 de CREVAL, CR-113: el envío del plan lee la predecesora y la deja en la tarea como «Bloqueada por».
- CR-113: subpartidas y tareas debajo de otra subpartida, con sus fechas.

## 20261214.2 — 14/12/2026

- Paquete 14 de CREVAL, CR-121: el cambio de obra admite reglas por niveles («Solicitar aprobación»); con el último nivel entra al plan y a la venta.
- Paquete 14 de CREVAL, CR-124: las reglas de la meta de valorización se pueden crear desde la pantalla; filtros de búsqueda en las metas.
- Paquete 14 de CREVAL, CR-125: «Ve solo sus obras» en contratos, cambios, entregas, hitos, valorizaciones y metas.

## 20261214.1 — 14/12/2026

- Paquete 14 de CREVAL, CR-111: «Plazo de la obra» en la cotización, desde OBRA; al confirmar pasa a la obra, y las fechas de los títulos de PLAN son su marco. Aviso «Fecha fuera del título».
- CR-110: el envío del plan lee las contratas de la pestaña CONTRATAS; sin ella, de INSUMOS.

## 20261212.2 — 12/12/2026

- Accesibilidad: el aviso de datos faltantes del asistente de facturación de valorizaciones se anuncia como estado (sin avisos al cargar las vistas).

## 20261212.1 — 12/12/2026

- Paquete 1.30, M130-01: la venta confirmada aprueba el alcance de la obra.

## 20261211.2 — 11/12/2026

- Paquete 1.28, M128-13: la cartera no recalcula en cada carga los indicadores de una obra que hoy no tiene: los recalcula si cambió su plan o su venta.

## 20261211.1 — 11/12/2026

- Paquete 1.28, M128-13: el planificado por día calcula los días hábiles una vez por tramo de etapa; los indicadores de la cartera se recalculan más rápido, con las mismas cifras.

## 20261201.10 — 01/12/2026

- El aviso nativo de órdenes duplicadas (misma Referencia del cliente) muestra solo las que el vendedor puede leer: antes, un vendedor que solo ve lo suyo no podía abrir su cotización si el código de obra estaba en la venta de otro.

## 20261201.9 — 01/12/2026

- Paquete 11: una venta enlazada a una obra (por «Proyecto» o como orden del contrato) no crea otra obra; la venta que crea obra exige código (Referencia del cliente), nombre de la obra y un código no usado por otra obra activa, al confirmar y al solicitar aprobación.

## 20261201.8 — 01/12/2026

- CR-84, punto 2: la pestaña «Usada en» de la partida del catálogo lista también las líneas de cotización (para Ventas).

## 20261201.7 — 01/12/2026

- La unión y la separación de partidas registran y devuelven las líneas de venta y el reparto del contrato.

## 20261201.6 — 01/12/2026

- CR-84, punto 9: «Importar libro de APU y presupuesto» lista las partidas parecidas para confirmarlas una por una (aceptar y guardar el alias, elegir otra partida o proponerla nueva).

## 20261201.5 — 01/12/2026

- CR-84, punto 11.1: al enviar la hoja de planificación, las partidas de la venta conservan lo vendido y el envío avisa si su nombre se cambió en PLAN.

## 20261201.4 — 01/12/2026

- CR-84, punto 11.5: al enviar la hoja de planificación, la partida de PLAN que no estaba en la venta entra a la obra junto a sus hermanas vendidas con la marca «Fuera de la venta» y la partida del catálogo reconocida por nombre o alias; el contrato la lista y la asignación de la venta la marca.

## 20261201.3 — 01/12/2026

- CR-79: la parte del precio asignado también se da por partida del catálogo (la usa el margen por partida del cierre de ingresos); prueba del cambio cobrable como línea de precio con su origen.

## 20261201.2 — 01/12/2026

- CR-79: la línea de precio del contrato guarda la descripción sin el ítem delante, para que «Sugerir por descripción» encuentre la partida en los presupuestos importados.

## 20261201.1 — 01/12/2026

- Paquete 10, CR-79: con la función «Catálogo de partidas», el contrato de obra toma sus líneas de precio de la orden de venta (y de los cambios cobrables) y la pantalla «Asignación de la venta a las partidas» reparte cada línea por porcentaje, con «Sugerir por descripción» y «Confirmar asignación».

## 20261130.4 — 30/11/2026

- El envío de la hoja de planificación crea las subpartidas de la obra: una tarea por fila debajo de su partida, con su ítem, su metrado y el análisis de precios unitarios de la partida; el costo de la partida sale de sus subpartidas. La revisión avisa si el metrado de las subpartidas no suma el de la partida.

## 20261130.3 — 30/11/2026

- La línea de la cotización muestra la partida del catálogo y su coincidencia (con la función «Catálogo de partidas»).

## 20261130.2 — 30/11/2026

- El ingreso previsto por día del Cronograma valorizado queda en un método propio, que usan el cronograma y los días de venta de «Costos de obra». El sistema puede aprobar el cambio de obra que otra aprobación ya autorizó (el cambio de material de un consumo).

## 20261130.1 — 30/11/2026

- Catálogo de partidas en la cotización (paquete 10, CR-84): la línea guarda la partida del catálogo y su coincidencia; el libro de APU y presupuesto la busca por código, nombre, alias del cliente o parecido, propone las que faltan, usa la variante de la unidad y guarda los alias. La descripción para el cliente va en la línea. El campo «Partida» de mobiliario no cambia.

## 20261117.33 — 17/11/2026

- Paquete 1.22, anexo, D1: la valorización por hitos que lleva una partida a su 100 % toma el total de su línea en la orden de venta menos lo ya valorizado; el último céntimo del descuento ya no queda sin valorizar.
- Paquete 1.22, anexo, D2: cuando un adicional cambia una tipología que ya existía, el hito de cada unidad se parte entre la línea original de la partida y la línea del adicional (en negativo si es un deductivo); las dos líneas avanzan con el mismo avance y ninguna pasa de su precio. Los hitos por unidad muestran su partida.

## 20261112.32 — 16/11/2026

- Seguridad: el estado de la valorización al cliente, de la entrega semanal y del cambio de obra solo cambia con sus acciones; antes quien ejecutaba podía confirmar una entrega, dar por confirmada una valorización o aprobar un cambio con una escritura directa.
- Seguridad: lo confirmado por el cliente ya no se cambia después de la conformidad.
- Las escrituras del sistema sobre un plan aprobado usan la marca del servidor PLAN_FORCE (un contexto enviado por el cliente ya no abre el plan).

## 20261112.31 — 16/11/2026

- Multicompañía: la meta de valorización del mes y lo facturado por partida solo se ven en las compañías del usuario (les faltaba la regla de registro).

## 20261104.21 — 04/11/2026

- M117-25: factura de valorización por partida o con una línea; forma, producto y texto por contrato y compañía; vista previa antes de crearla; anexo con el detalle y registro de lo facturado por partida.

## 20261104.20 — 04/11/2026

- M117-21: la partida en cada línea de la orden.
- M117-21: el factor de descuento del contrato guarda 6 decimales.

## 20261104.19 — 04/11/2026

- M117-09: la venta de la obra en «Por planificar» de Inicio.

## 20261101.18 — 01/11/2026

- CR-23: el envío del libro de APU y presupuesto con «Reemplazar» ya no borra las copias de líneas manuales.
- M116-01 y CR-22 a): una etapa de otro perfil es error de la fila y una actividad archivada se reactiva; la línea del cambio de obra ofrece las etapas del perfil.
- M116-11 e I-12: el libro acepta filas de título y una ruta por código de partida (1.01.01 o 1.0101); el envío crea un nivel por tramo y la cotización conserva sección y subsección.
- M116-05: columnas «Especialidad (catálogo)» y «Sub-especialidad (catálogo)»: llevan la cuenta analítica del nivel; un valor sin cuenta queda avisado en la cotización.
- M116-09: el libro reconoce cada columna también por su clave interna.
- M116-08: los cuadros dinámicos de contratos y del cronograma valorizado parten los nombres largos.

## 20261027.14 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261016.13 — 27/10/2026

- CR-18: el libro de carga y la hoja usan las columnas A a W de PRESUPUESTO (6.6) con «Costo unitario sin APU»; sin APU ni costo, error «Partida ‹ítem›: sin código de APU ni costo unitario» y no se envía (D1).
- CR-18, b: una unidad vale si es una equivalencia o el nombre de una unidad de Odoo en cualquier idioma instalado (Hours, Horas, Units…).
- CR-18, D2: en cada envío se recalculan gastos generales, imprevistos y utilidad sobre el parcial de venta de las partidas, y el descuento sobre partidas más esas líneas; cada monto se redondea una vez y la línea se busca por su rol.
- CR-18, e: la revisión lista cada partida con metrado y precio actuales y nuevos, en rojo las que bajan a 0 o cambian más del ajuste «Cambio que se marca en el envío» (20 %); con costo directo 0 o con errores no se puede enviar, y si al terminar el costo directo de la cotización no es el de la hoja, el envío se revierte.
- CR-18, D3: con la cotización confirmada o bloqueada, «presupuesto» no se envía; «presupuesto y plan» actualiza receta, metrado real y costos sin tocar precio, metrado ofertado ni el pie, y la revisión marca «Va por cambio de obra».
- CR-18, D4: sin obra, el envío guarda las recetas en la cotización (campo «Cotización de origen»), no en la biblioteca; la línea de venta guarda su receta y, al asignar la obra o crear sus niveles, las recetas se copian a la obra una sola vez.

## 20261016.12 — 26/10/2026

- CR-01: por avance, la cantidad de cada línea en la factura es la parte del periodo (monto ÷ precio), sin depender de lo facturado antes con otra cantidad.

## 20261016.11 — 26/10/2026

- CR-01 (re-prueba E14): la factura de la valorización por avance cobra cada línea por porcentaje con la precisión de la cantidad (una línea de 1 «Unidad» al 49.08 % no se podía facturar) y el ajuste de redondeo se mide contra la base sin redondear, para que cuadren base, IGV y total.

## 20261016.10 — 26/10/2026

- CR-01 (re-prueba E14): lo facturado desde la orden del contrato fuera de una valorización (una valorización facturada directo o anterior a la herramienta) cuenta como confirmado antes, y el adelanto descontado en esas facturas como amortizado antes; la valorización siguiente ya no vuelve a cobrarlo y se factura sin error.

## 20261016.9 — 26/10/2026

- CR-01 (preparación de la re-prueba E14): la valorización por avance amortiza el adelanto del contrato vigente de la obra, como el fondo y la detracción; con el adelanto de la obra en 0 %, la amortización salía negativa por la línea del descuento.

## 20261016.8 — 26/10/2026

- CR-01: la partida se reconoce por la línea de venta de su tarea aunque todas las partidas de la cotización compartan producto y no tengan receta (la valorización por avance salía en 0 %). Sirve la cotización de la obra con sus metrados.
- CR-01: el avance de la partida es, por defecto, la cantidad validada al corte ÷ la presupuestada (sin re-trabajos); la obra puede elegir el avance valorizado. «Actualizar» conserva el % escrito con su motivo, autor y fecha.
- CR-01: gastos generales, utilidad y descuento se prorratean sobre toda la venta o sobre las partidas de su sección (ajuste de la obra); adelanto, fondo de garantía y detracción salen del contrato vigente; la valorización muestra IGV, detracción y neto a cobrar.
- CR-01: la factura de la valorización suma lo mismo que la valorización (línea de ajuste de redondeo) y el asistente «Preparar valorización» muestra la base y crea la valorización por avance.

## 20261016.7 — 24/10/2026

- Requerimiento CREVAL v1.0, 6.7: el libro de APU y presupuesto lee también la pestaña PLAN de la hoja de trabajo (modalidad final y fechas de cada partida) en el destino plan.

## 20261016.6 — 24/10/2026

- Requerimiento CREVAL v1.0, 6.5: la línea de la cotización lleva el metrado real, las holguras de metrado y de costo y el margen (en % o monto); la cantidad, el precio y el costo para el margen de ventas salen de esas capas. La cotización tiene tipo de contrato (suma alzada o precios unitarios) y formato de impresión, y muestra el costo real y la reserva por holguras, que también se ve en el plan.
- 6.6 y 6.8: «Importar libro de APU y presupuesto», con las hojas OBRA, INSUMOS, APU, APU_DETALLE, PRESUPUESTO, LISTAS e INSTRUCCIONES y su plantilla descargable: crea o actualiza insumos, recetas y la cotización y, con destino plan, los niveles, la modalidad, el metrado real y el plan (con el plan aprobado, una nueva versión con su motivo). Valida códigos, insumos y APU, unidades con la tabla de LISTAS y fórmulas con error; volver a importar no duplica.

## 20261016.5 — 24/10/2026

- Corrección CR-01 de la prueba CREVAL: la obra puede valorizar al cliente por el «Avance validado de la partida» (una línea por partida de la venta, con el % escrito con motivo de siempre), sin entregas, tipologías ni hitos; la factura sale de la valorización confirmada.
- Corrección CR-12: las líneas de la venta de gastos generales, imprevistos, utilidad y descuento (se proponen por su nombre, campo «Rol en la obra») no se crean como niveles ni entran al plan, y se valorizan en la proporción del costo directo valorizado; el descuento va como línea negativa.
- Corrección CR-13: el anticipo del cliente de una obra (y su deducción) va sin analítica; el ingreso entra con cada valorización.

## 20261016.4 — 23/10/2026

- Requerimiento CREVAL v1.0, 6.4: importación del presupuesto a la cotización con secciones y subsecciones, equivalencias de unidades y aviso de duplicados, y «Crear niveles de la obra» desde la cotización.
- Capítulos 4 y 5: cambios de obra y cobro al cliente en el tablero de obra, «Registrar cambio» en el menú Ejecutar; grupos en dos ejes.

## 20261016.3 — 16/10/2026

- Valorización con porcentaje manual por línea y motivo, marcado en la factura y en el reporte, con el avance por etapa (v1.8).

## 20261013.2 — 15/10/2026

- La partida por defecto de una línea del plan sale del producto de la receta; la de la familia de mueble pasa a `al_construction_planner_sale_furniture`.
- La orden de venta de la valorización se llama «Orden de venta del contrato», distinta del contrato de obra.

## 20261013.1 — 15/10/2026

- Puente nuevo (v1.7, M17-07): la ruta del ingreso y los cambios de obra salen del núcleo.
