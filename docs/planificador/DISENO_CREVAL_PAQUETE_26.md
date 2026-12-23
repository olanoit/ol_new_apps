# Paquete 26 de CREVAL: avance del residente en el portal de obra

Requerimiento: «Planificación paquete 26» (22-dic-2026), CR-196 a CR-202. La rama
`19.0-paquete-26` nace de la del paquete 25.

## Entregas

| Entrega | CR | Qué se hizo | Dónde |
|---|---|---|---|
| 1 | CR-196 | Contrata y orden, o «Personal propio», en la tarjeta, el registro, «Por enviar» y la bandeja | `construction_progress_line.py` (núcleo), `purchase_order.py` (puente de contratas), portal |
| 1 | CR-197 | Las cifras se actualizan al enviar; sin señal, «‹n› por enviar» | `static/app/app.js` del portal |
| 1 | CR-201 | Valida una persona distinta de quien registró; una actividad por obra | `construction_progress_validation.py`, función del perfil, portal |
| 2 | CR-198 | Fechas y horas en la zona de la obra | `project.tz` del servicio y `app.js` |
| 2 | CR-199 | Textos y avisos que corresponden al papel de la persona y al estado | `app.js`, ayuda de «Avances por validar» |
| 2 | CR-200 | Equivalencia en metrado y porcentaje mientras se escribe | `app.js` |
| 2 | CR-202 | «Línea del plan» cuando la partida tiene más de una | `construction_progress_line.py`, vista del avance |

## Decisiones de diseño

- El rótulo sale de un único método por línea del plan,
  `construction.resource.plan.line._construction_executor_parts(partner=None)`, que
  devuelve `{'name': …, 'details': […]}`. En 360 px el nombre se corta y los detalles
  quedan a la vista. `_construction_executor_label` los une en un texto. Un puente que
  agregue un dato (por ejemplo, el número de un adicional) extiende
  `_construction_executor_parts` con `super()` y suma a `details`.
- La función `feature_progress_other_validator` es del perfil. En un perfil nuevo nace
  apagada; los de construcción que trae el módulo la llevan encendida y la migración la
  enciende en los perfiles existentes cuya plantilla de niveles tiene partidas y no
  tiene unidades ni muebles. No hay códigos de vertical en Python.
- La actividad vive en la obra, no en el avance: una por persona, con la cantidad por
  validar. Se vuelve a calcular al registrar, validar, rechazar, borrar, cambiar los
  responsables, la forma de trabajo o el perfil.

## Diferencias frente al requerimiento

1. «Quien registró» incluye a la persona que figura como reportante y a la que creó el
   registro: cambiar «Reportado por» no salta la regla. El usuario del sistema no cuenta
   como persona.
2. La regla cubre validar, rechazar y marcar re-trabajo. Volver un avance a «Reportado»
   no valida nada y solo pide el permiso de siempre.
3. Si el coordinador también registra, su avance va al gerente de operaciones: puede
   haber dos actividades en la obra, una por persona.
4. La pestaña «Por validar» de Bandejas cuenta también los propios, porque los lista. El
   contador de Inicio no: los muestra aparte, «‹n› registrado por usted, en validación».
5. Una línea de contrata sin contratista dice «Contrata por asignar».
6. La etiqueta de «Por enviar» va siempre en metrado, también si se escribió en
   porcentaje.
7. La exigencia de indicar la línea está también en el servidor, no solo en el
   formulario. El asistente «Registrar avance» y los portales ya la envían.
8. Si la partida no tiene ninguna línea vigente, «Línea del plan» queda visible y vacía.

## Respuesta a las consultas

1. **«Guardar avance» respondía al segundo clic.** Era un defecto del portal, no de la
   herramienta de prueba. Al salir del campo de cantidad la pantalla se dibujaba de
   nuevo y reemplazaba el botón entre que se apretaba y se soltaba: ese clic se perdía.
   Se reprodujo con la versión anterior, con ratón y con toque, en 360 × 800: tras un
   toque seguía en el formulario y no había nada en la cola. Con la versión nueva, el
   mismo toque guarda una vez. Dos toques seguidos también registran una sola vez.
2. **Más de una orden de la misma contrata.** Se muestra la primera asignación vigente
   de la línea, la misma que fija la validación. Si no queda ninguna vigente, «sin
   orden».

## Pruebas

- `al_construction_planner_suite/tests/test_creval_package_26.py`: aplicación.
- `al_construction_portal/tests/test_creval_package_26.py`: servicio con residente y
  capataz del portal, sin permisos de administrador, y recorrido de pantalla en
  360 × 800 (sin señal, con señal, bandeja y validación).

## Comprobado en la base de desarrollo

En `creval_dev_1`, con la obra ZZ-FMT y a 360 × 800:

- Residente: contrata y orden en la tarjeta, equivalencia del porcentaje, un solo toque en «Guardar
  avance», contadores al día y nota en lugar de los botones en su propio avance.
- Capataz: solo ve «Personal propio».
- Coordinador: recibe la actividad, valida, el avance toma su orden y la actividad se cierra.
- Formulario del avance: «Línea del plan» con las dos opciones.

La comprobación encontró dos fallos, corregidos:

- La migración no reconocía los perfiles cuyas plantillas de niveles se crearon a mano, y la regla
  quedaba apagada en ellos.
- En un avance nuevo de la aplicación, la lista de actividades salía vacía porque el avance aún no
  tenía compañía. El fallo era anterior a este paquete.

**Antes de instalar:** el coordinador y el gerente de operaciones de cada obra necesitan el permiso
«Ejecución: Valida». Sin él reciben la actividad y no ven el botón «Validar».
