Historial de cambios — Portal de obra (AL)
==========================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_portal.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261228.1 — 28/12/2026

- «Empieza …» nombra una sola vez la partida con actividades en el cronograma.

## 20261225.3 — 23/12/2026

- El resumen de la obra distingue el avance físico del avance de contratas y personal propio.

## 20261225.2 — 23/12/2026

- Al actualizar, crea la actividad «Validar avances» de lo que ya estaba por validar.

## 20261225.1 — 23/12/2026

- Cada partida y cada avance muestran la contrata y su orden, o «Personal propio».
- Las cifras se actualizan apenas se envía el avance; sin señal se ve lo que está por enviar.
- El residente ve sus propios avances con el nombre de quien los valida, sin botones para validarlos.
- Las horas se muestran en la zona de la obra y el metrado o porcentaje equivalente aparece mientras se escribe.
- Corregido: «Guardar avance» podía no responder al primer toque.

## 20261224.1 — 23/12/2026

- El resumen de valorizaciones de contratas imprime como residente al aprobador por defecto del portal de la obra.

## 20261222.5 — 22/12/2026

- El coordinador y el residente del documento siguen la forma de trabajo de la obra.

## 20261222.4 — 22/12/2026

- La migración de los responsables de la obra funciona aunque sus módulos dependientes aún no estén cargados.

## 20261222.3 — 22/12/2026

- Paquete 23 de CREVAL: el residente del portal es el residente de la obra (CR-182).

## 20261222.2 — 22/12/2026

- El mensaje de envío concuerda con lo registrado («Recepción enviada»).

## 20261222.1 — 22/12/2026

- La recepción en obra dice qué roles la registran

## 20261214.2 — 14/12/2026

- Paquete 14 de CREVAL, CR-125: el personal del portal con usuario es el equipo de la obra en «Ve solo sus obras».

## 20261112.21 — 18/11/2026

- Recepción: un puente puede titular sus entregas en la lista (el despacho de módulos de mobiliario).

## 20261112.20 — 17/11/2026

- Paquete 1.22: el portal sigue el perfil de vertical de la obra. El inicio, la barra y los servicios muestran solo las funciones activas (Avance, Parte diario y tareo, Deductivos y fondo de garantía); una función apagada responde con un mensaje claro.
- Los textos usan los nombres de los niveles de la plantilla de la obra (Módulo, Ambiente, Mueble o Partida) y la ayuda del tareo habla del jornal de cada persona.
- «Avance» se abre agrupado por los niveles superiores de la obra (Piso › Departamento o Especialidad › Sub-especialidad), con contadores, filtros «Con saldo» y «Atrasadas» y búsqueda.
- El motivo del re-trabajo se elige del catálogo de la compañía; el menú pasa a «Motivos del portal».
- Ficha de la obra: botón «Portal de obra» con el ingreso, el QR y el personal del portal.

## 20261112.19 — 16/11/2026

- Tareo: los jornales del tareo se rehacen solo para las personas de la marcación (acompaña el cambio de la asistencia de obra).

## 20261112.18 — 16/11/2026

- La contrata recibe en su parte diario solo su empresa y sus avances del día, no los de las demás contratas de la obra.
- Rendimiento: la sincronización del portal y la bandeja «Por validar» consultan lo reportado de todas las partidas de una vez, no partida por partida.
- Fotos: el portal solo guarda imágenes JPG, PNG o WebP (el tipo se lee del contenido) y hasta 10 por registro.
- Un registro con un dato mal formado se rechaza con su motivo en vez de quedar reintentándose en «Por enviar».

## 20261112.17 — 15/11/2026

- Seguridad: asignar el PIN y desbloquear el ingreso por QR piden permiso para modificar al personal del portal (antes cualquier usuario con sesión podía cambiar el PIN de otra persona).
- Seguridad: el ingreso con usuario y clave no da acceso a un usuario con verificación en dos pasos; esa persona entra con el QR de la obra y su PIN.
- Recepción: la obra confirma hasta lo enviado en cada entrega; lo que llegó de más lo regulariza el almacén.

## 20261027.13 — 07/11/2026

- Pestaña Obra: la curva de avance y el Gantt llegan hasta hoy aunque el plan haya terminado antes (encontrado en la prueba del paquete 6 en creval-dev).

## 20261027.12 — 07/11/2026

- Paquete 6, CR-57: avisos al celular con la aplicación cerrada (envío web nativo de Odoo): pedido urgente por aprobar, entrega en camino a la obra (acción programada cada 15 minutos), avance reportado fuera del radio de la obra y avance validado o rechazado a quien lo reportó. Qué aviso recibe cada papel se configura en «Avisos al celular»; la persona los activa en la aplicación. Tocar el aviso abre la pantalla del registro.
- Paquete 6, CR-55: acceso «Gasto con mi fondo» en «Mi día» cuando está instalado el puente con la caja chica (al_construction_portal_cash_fund).

## 20261027.11 — 07/11/2026

- Paquete 6, CR-58: pestaña «Obra» del residente. Resumen con el avance físico real (el mismo del tablero de obra del escritorio) frente al programado a hoy, partidas atrasadas, avances por validar, pedidos abiertos y personal de hoy, curva de avance y avance por especialidad; montos solo si la compañía lo permite (Ajustes). Semana: partidas que inician y terminan esta semana y las que inician la siguiente, con aviso de las que inician sin contrata ni cuadrilla y de las que terminan en riesgo (umbral en Ajustes). Tareas: partidas en columnas que calcula Odoo (solo lectura); tocar una abre el registro de su avance.
- Paquete 6, CR-54: Gantt liviano para celular y tablet, de solo lectura, con el avance validado como relleno, las partidas atrasadas, los hitos y la línea de hoy; zoom de semana y mes. Las cuatro vistas funcionan sin señal con los datos de la última sincronización.

## 20261027.10 — 07/11/2026

- Paquete 6, CR-56: un parte diario por persona y día (también lo envía la contrata). El residente ve los partes del día y quién no envió, y con «Cerrar el día» arma el parte diario de obra (personal, avances, restricciones, ocurrencias, fotos y su comentario) y lo envía en PDF al «Contacto del cliente en obra»; sin contacto, queda en la obra. Los partes quedan «Revisado por el residente».
- Paquete 6, CR-51: deductivo de contrata con foto desde el portal (por monto o por cantidad al precio de la partida en la orden); queda «Pendiente» y entra en la siguiente valorización.
- Paquete 6, CR-52: solicitud de contrata o de cuadrilla adicional como actividad en la partida para el jefe de la obra, con su estado (Pedida, Asignada, Cancelada).
- Accesos a un toque en «Mi día» (cambio del cliente, deductivo, pedir cuadrilla o contrata).

## 20261027.9 — 07/11/2026

- Paquete 6, CR-48: rol «Residente de obra» en el portal, sin usuario interno (puede ser un locador sin ficha de empleado). Ve lo del capataz y la oficina técnica, más «Mi día» (contadores y agenda de hoy por urgencia) y su barra Inicio, Bandejas, Obra y Por enviar. Con el QR y el PIN no tiene el rol Residente. «Aprobador por defecto de la obra» en el personal del portal.
- Paquete 6, CR-49: bandeja «Por validar» con orden por corte de valorización, avisos (saldo, exceso que espera a la jefatura, GPS, semana valorizada), fotos ampliables y la última validada; validar corrigiendo a la baja, rechazar y re-trabajo con motivos configurables; validar en lote solo lo que no tiene aviso. Quien reportó recibe el aviso.
- Paquete 6, CR-50: bandeja «Por aprobar» con saldo del plan y exceso por línea; aprobar lo pedido, el saldo u otra cantidad menor, o rechazar con motivo; con validación por niveles y con Aprobaciones. Revisor por campo «Residente de la obra» y opción «Pasar al residente de la obra» para los requerimientos sin regla.
- Paquete 6, regla «Sin señal»: validar, rechazar y aprobar entran a la cola; Odoo vuelve a comprobar el registro al recibirlos y rechaza la decisión con el motivo si cambió.
- Tablet: lista y detalle lado a lado en las bandejas.

## 20261027.8 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261025.7 — 27/10/2026

- CR-16, criterio 5: «En buen estado» crea la devolución nativa del despacho recibido (stock.return.picking, con el movimiento de origen, el requerimiento y la partida), lista para que el almacén la valide; al validarse baja «Despachado».
- CR-16, criterio 6 (D5): «Dañado» ya no desecha: crea el traslado de la obra a su sububicación «Dañados», con la foto y el motivo (obligatorio), listo para validar; «Despachado» no cambia. Se retira el ajuste «Devolución de lo dañado» (Bajas).
- Lo que está en «Dañados» ya no aparece para devolver; después de una recepción o una devolución, la pantalla Devolución se actualiza sola (sin «Actualizar»).

## 20261025.6 — 26/10/2026

- CR-16, criterio 5: ajuste «Devolución de lo dañado»: lo que la obra devuelve como dañado vuelve en su propia transferencia a esa ubicación (Bajas del almacén); vacío, se desecha en la obra como antes.

## 20261025.5 — 26/10/2026

- CR-17: el rol no repite el tipo cuando la actividad ya lo dice («Drywall (contrata)»).

## 20261025.4 — 26/10/2026

- CR-17: Avance, Requerimientos y Cuadrilla y tareo muestran el código y el nombre de la partida, con su nivel superior y el rol; ya no la ruta interna. El servicio agrega task_code, task_name, parent_label y role_label sin quitar los campos anteriores; lo guardado sin señal se envía igual.
- CR-17: el catálogo de Requerimientos busca por producto y por código o nombre de la partida.
- 7.1: el parte diario lista los avances reportados y validados del día con su estado. 7.2: el tareo dice partida y rol en cada columna y agrupa por partida. 7.3: el requerimiento interno pedido desde el portal queda en la obra.
- Tareo: la marcación de la cuadrilla registra las horas del tareo completas; la salida se corre lo que dura el almuerzo del horario del empleado (Odoo lo descuenta de las horas trabajadas).

## 20261025.3 — 25/10/2026

- Avance sobre el saldo más la tolerancia según la política del plan, como en el prototipo: con aprobación adicional se envía como exceso y lo aprueba la jefatura; con solo alerta se envía con aviso; con bloqueo no se guarda.

## 20261024.2 — 24/10/2026

- Pantallas según el prototipo «Portal de obra CREVAL»: ingreso con la marca de la empresa, mostrar la clave y «Mantener la sesión en este celular»; QR leído con la cámara; inicio con la semana de la obra y los contadores de avances por validar, pedidos en aprobación y entregas de hoy.
- Avance: el exceso sobre el saldo más la tolerancia del plan se avisa y no se guarda (Odoo no lo acepta); GPS dentro o fuera del radio de la obra; pantalla «Avance guardado» con los registros de hoy.
- Parte diario ya llenado con el personal propio que marcó hoy, cada contrata de la obra y los avances del día; cuadrilla en dos columnas en la tablet con Presente/Falta y total de 8 horas.
- Requerimientos con los materiales de las recetas de la cuadrilla; recepción con el estado de cada producto (completo, faltan, llegó de más); devolución eligiendo cada producto.
- Contrata: tarjeta de la orden (contratado, valorizado, fondo y deductivos), detalle con las partidas de más avance, el re-trabajo no pagado, el neto que descuenta el adelanto, los pagos y el PDF del valorizado y de la factura.

## 20261024.1 — 24/10/2026

- Primera versión: aplicación de obra instalable y sin señal con servicios JSON, ingreso por QR y PIN, parte diario, tareo por partida, catálogos con kits, recepción y devolución (requerimiento CREVAL v1.0, 4.11).
