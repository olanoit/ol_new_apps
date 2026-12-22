Historial de cambios — Requerimiento de materiales de obra (AL)
===============================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_material_request.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261222.3 — 22/12/2026

- Al cambiar la opción «sin regla» o actualizar, la condición que el cliente puso en la regla se conserva.

## 20261222.2 — 22/12/2026

- Paquete 23 de CREVAL: el requerimiento muestra al residente, al coordinador y al gerente de operaciones de su obra, con filtros.

## 20261222.1 — 22/12/2026

- Paquete 21 de CREVAL, CR-166: el requerimiento de obra nuevo se numera «‹obra›-RQO-0001»; el interno sigue con su secuencia.
- Paquete 1.33, M133-09: la regla del jefe de quien pide pasa a un método del usuario que comparten los requerimientos; su resultado no cambia.

## 20261214.4 — 14/12/2026

- CR-128: en «Crear solicitud de presupuesto» el producto se lee completo, la columna «Proveedor» tiene ancho propio y el asistente entra en 1280 × 720 con cinco líneas.

## 20261214.3 — 14/12/2026

- Paquete 15 de CREVAL, CR-128: «Crear solicitud de presupuesto» muestra lo pedido, lo ya ordenado y lo que falta, con el proveedor en cada línea, y crea una solicitud por proveedor.
- CR-128: la lista de líneas muestra proveedor y órdenes de compra con su estado, y el filtro «Por ordenar».

## 20261214.2 — 14/12/2026

- Paquete 14 de CREVAL, CR-124: el filtro de los requerimientos por aprobar se llama «Por revisar», como en los demás documentos.

## 20261214.1 — 14/12/2026

- Paquete 14 de CREVAL, CR-114: «Por ordenar» se recalcula al bajar, borrar o cancelar la orden; el asistente propone lo que falta y la orden compra lo que dice el asistente.
- CR-117: los botones del requerimiento de compra dicen lo que hacen y se ven según su estado; el requerimiento se cierra solo al quedar todo ordenado y confirmado, y cerrarlo con saldo pide motivo y el permiso «Cierra requerimientos de compra».
- CR-123: «Comprador» y «Obra» en el requerimiento de compra, con los filtros «Por ordenar», «Mis compras» y «Por obra»; logística trabaja todos los requerimientos sin aprobarlos.

## 20261120.39 — 20/11/2026

- Cabecera completa (paquete 1.24): «Almacén por defecto», «Distribución analítica», «Jefe de proyecto» e «Indicaciones para logística» suben a la cabecera; la pestaña «Otra información» se quita y «Materiales» titula la tabla. Los permisos de edición no cambian.

## 20261112.38 — 16/11/2026

- Seguridad: fuera del borrador, los materiales del requerimiento (producto, cantidad, unidad, partida, origen y destino) solo los cambia Logística; antes una llamada directa podía cambiar lo ya aprobado.
- Seguridad: el estado solo cambia por el flujo. Procesar, terminar y cancelar un requerimiento aprobado es de Logística; el solicitante descarta su borrador o su rechazado, y para corregir uno en aprobación lo vuelve a borrador.

## 20261104.35 — 07/11/2026

- Paquete 6, CR-50: la regla de los requerimientos de obra sin otra regla toma su revisor de un gancho de la compañía (_construction_site_fallback_field), que el portal de obra amplía con el residente de la obra; Aprobaciones usa el mismo revisor.

## 20261104.34 — 04/11/2026

- M117-11: la devolución desde la obra se descuenta de lo entregado, avisa con una actividad y puede cerrarse la línea con «Cerrar con lo recibido».
- M117-12: la solicitud de presupuesto toma el precio del proveedor en vez del costo interno, y avisa si el proveedor no tiene precio.
- M117-14: los vales y el requerimiento imprimen la ruta completa del nivel cuando el plan la conoce.

## 20261103.33 — 03/11/2026

- El consumo interno conserva su analítica aunque otro módulo cambie la cuenta de gasto.

## 20261101.32 — 01/11/2026

- I-01: el traslado de una línea del requerimiento a la ubicación de la obra crea su apunte analítico con la distribución del requerimiento (obra, etapa, tipo de costo y niveles), no solo con la obra. Ahora depende de `project_stock_account`.

## 20261027.31 — 27/10/2026

- Recupera su ícono original; el isotipo de ALTA queda solo para los módulos que no tenían ícono.

## 20261027.30 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261024.29 — 27/10/2026

- CR-16 (D5): ajuste «Sububicación de lo dañado» (por defecto «Dañados»): cada obra nueva nace con esa sububicación dentro de su ubicación; lo dañado se queda en la obra y en su costo hasta que Logística decida.
- CR-16, criterio 8: la compra que nace de un requerimiento lleva la partida (`construction_task_id`) en cada línea y, si atiende una sola obra con su analítica, la obra en «Proyecto» (nativo, project_purchase) sin cambiar la analítica de las líneas (la de gastos generales en un requerimiento interno). Una línea de compra por partida.

## 20261024.28 — 26/10/2026

- 7.3: el requerimiento interno puede llevar la obra (EPP y útiles pedidos desde el portal): se carga a su área y aparece en la obra. 7.4: ajuste «Requerimiento de obra sin regla»: pasa al jefe de la obra o se aprueba al enviarlo (las compañías existentes siguen aprobando al enviar).
- CR-16: ajuste «Analítica en la compra para el almacén»: la línea de compra de un requerimiento abastecido desde el almacén central puede llevar la analítica de la obra o del área (apagado por defecto: la compra masiva sigue sin analítica). La línea de compra muestra las partidas de sus requerimientos.

## 20261024.27 — 25/10/2026

- Paquete 1.11, M111-22: el movimiento de una línea indivisible guarda la necesidad (el despacho, la parte que cubre; la entrega pendiente de compra, el resto) y muestra el redondeo. Sin productos indivisibles no cambia nada.
- Paquete 1.11, M111-22: el tipo del despacho y la cantidad que un movimiento entrega a su línea pasan por métodos que los puentes amplían.
- Verificación del 24-oct: «Pedir al almacén» de la línea muestra el almacén (elegir otro lleva la línea a su stock) y la ubicación queda como «Ubicación de origen»; la nota «Salió de…» usa el idioma de quien pide para la unidad y el producto.

## 20261024.26 — 24/10/2026

- Paquete 1.11, M111-20 C: el faltante de una línea que sale de otro almacén se compra con la recepción de ese almacén (un requerimiento de compra por almacén), para que lo recibido reserve la salida a obra en espera.
- Paquete 1.11, M111-20 C: los textos «En central» y «Disponible en central» pasan a «En origen» y «Disponible en origen».
- Paquete 1.11, M111-20 A: el «Solicitante interno» lee, escribe y crea requerimientos, pero no los borra.

## 20261024.25 — 24/10/2026

- Paquete 1.11, M111-19 B: el vale de despacho tiene firmas configurables (obra e interno), «Despachado por» en blanco antes de validar si se elige, y la columna «Despachado antes» opcional.
- Paquete 1.11, M111-19 C y M111-18: el requerimiento interno de quien no tiene jefe lo aprueba un grupo configurable (por defecto, Logística); vacío, se aprueba al solicitarlo.
- Paquete 1.11, M111-20 A: grupo «Solicitante interno» (por defecto, todos los usuarios internos): pide solo requerimientos internos y ve solo los suyos.
- Paquete 1.11, M111-20 C: cada línea toma su almacén de origen de la ruta nativa que abastece su destino; se despacha una transferencia por almacén con el tipo de despacho del almacén. La cabecera resume «Pedir al almacén» y el origen de siempre pasa a ser «Almacén por defecto».
- Paquete 1.11, M111-20 E: el valor estimado solo lo ve el grupo «Ve montos» (Administrador y gerencia de operaciones); el material extra pasa a la columna derecha.
- Paquete 1.11, M111-20 F: el historial dice «Reservado para despacho desde …» al procesar y agrega una nota al validar cada despacho con lo que salió y lo pendiente.

## 20261023.24 — 23/10/2026

- Corrección: procesar un requerimiento en una compañía sin plan analítico «Área» daba error de acceso a Logística. El plan de las áreas se propone solo desde «Completar configuración» de Ajustes.

## 20261023.23 — 23/10/2026

- Paquete 1.11, M111-08: menú Inventario ▸ Operaciones ▸ Traslados ▸ «Productos por despachar» para Inventario: Usuario: los productos de los despachos de requerimientos sin validar, agrupados por requerimiento y transferencia; la fila abre la transferencia y desde las filas marcadas se imprime el vale de despacho.
- Paquete 1.11, M111-10: requerimiento interno de las áreas (Administración, Comercial…): sin obra, con «Área» del plan analítico de las áreas, sale a la ubicación «Consumo interno» del almacén con el tipo «Consumo interno» (CI); el gasto y la compra del faltante llevan la analítica del área. Regla de aprobación del jefe del departamento del solicitante y menú «Requerimientos internos».
- Paquete 1.11, M111-11: la transferencia guarda «Validado por»; el vale de despacho firma con quien la validó o, si aún no se valida, con quien imprime.
- Paquete 1.11, M111-12: los tableros indivisibles se reparten en planchas enteras: se despachan solo planchas enteras libres, se compra el resto del entero y la línea muestra el «Redondeo a plancha entera». La orden de compra manual de un tablero con fracción avisa con la cantidad sugerida.

## 20261021.22 — 21/10/2026

- Paquete 1.11, M111-07: «Vale de despacho» para pegar en el bulto, desde la transferencia con requerimiento (Imprimir) o desde el requerimiento: todo el requerimiento con pedido, despachado antes, en este bulto, pendiente y situación (en compra, OC y fecha de llegada), sin precios ni stock interno.

## 20261018.21 — 18/10/2026

- Los datos de demostración usan nombres sin el prefijo «[DEMO]»; en las bases que ya los tienen se renombran al actualizar.

## 20261016.20 — 16/10/2026

- El despacho lleva un movimiento por línea: el mismo producto pedido para dos niveles ya no se junta y lo validado llega a cada línea (antes caía entero en la primera y el requerimiento no pasaba a Hecho).
- La línea muestra «Por despachar» hasta que el almacén valida la transferencia.

## 20261016.19 — 16/10/2026

- Destino por línea: el despacho y la transferencia en espera de la compra salen en una transferencia por destino (base del material de producción a la preproducción de la planta).

## 20261013.17 — 15/10/2026

- El despacho a obra de un requerimiento lo valida solo el almacén (grupo Logística), aunque quien lo pidió tenga acceso a Inventario (v1.6, M16-10).

## 20261013.16 — 15/10/2026

- Material extra (v1.6, M16-05): casilla «Material extra» con su motivo (merma, error de medida, cambio del cliente o reposición), obligatorio para enviar el requerimiento, y filtro «Material extra» en la lista.

## 20261013.15 — 14/10/2026

- Compra masiva consolidada (v1.6, M16-01): nueva pantalla Compras ▸ Pedidos ▸ Compra masiva con las líneas aprobadas de todas las obras por producto; la orden suma exacto (corrige el asistente de OCA, que dejaba fuera la última solicitud), cada solicitud y su requerimiento muestran como comprado solo su parte, y el origen nombra todas las solicitudes con su obra.
- La compra consolidada entra a stock general, sin analítica de las obras; la entrega directa en obra conserva su destino.

## 20261013.14 — 13/10/2026

- Ícono propio de la app «Requerimientos de obra» con el estilo de Odoo 19: icon.svg de 50×50 con formas planas y la paleta de Odoo, e icon.png de 100×100 sin fondo.

## 20261013.13 — 13/10/2026

- Código de obra en la obra: nombra su ubicación y es el código de su cuenta analítica. Con «El nombre del proyecto empieza con el código de obra» (Ajustes) se toma de la primera palabra del nombre.
- Alta de obra: al crear o marcar una obra se crea su cuenta analítica (plan de proyectos) con el código y el nombre de la obra, y se reutiliza la ubicación de la obra si ya existe bajo la ubicación padre.

## 20261012.12 — 12/10/2026

- Menú «Requerimientos» con Requerimientos y Materiales pedidos, como Compras ▸ Pedidos, en vez de dos acciones sueltas en el primer nivel.

## 20261012.11 — 12/10/2026

- Los datos de demostración (existencias de cemento y fierro) ya no impiden actualizar el módulo en una base con demo: se cargan una sola vez y no se reescriben en cada actualización.

## 20261011.10 — 11/10/2026

- El vale de requerimiento de obra usa el formato común de los documentos de la suite (el del comprobante A4, módulo al_report_base): recuadro R.U.C./tipo/número con el estado, tablas con borde redondeado, materiales con el valor estimado al pie, aprobaciones, firmas y pie con la numeración de páginas.

## 20261009.9 — 09/10/2026

- Ícono propio en el menú principal (casco de obra sobre una lista de verificación), con el estilo del de la app Perú (fondo de color y trazo blanco), para no confundirlo con la app oficial de Compras; en Aplicaciones sigue el ícono nativo.

## 20261008.8 — 08/10/2026

- El requerimiento de obra de la transferencia pasa a su grupo en la página Logística PE.

## 20261008.7 — 08/10/2026

- Etiquetas en español: los campos sin etiqueta propia (Activo, Nombre, Compañía, contadores…) y los heredados de Odoo (Creado por, Mensajes, Actividades…) ya no se muestran en inglés.

## 20261008.6 — 08/10/2026

- Ajustes por compañía con el ícono de Odoo «valores por compañía» (company_dependent).

## 20261008.5 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).
- Multicompañía según la guía de Odoo 19: _check_company_auto y check_company en las relaciones; Odoo impide mezclar registros de compañías distintas.
- La compañía es de solo lectura en los formularios y listas: se toma de la compañía activa.

## 01/10/2026

- El reparto entre stock y compra sigue el algoritmo de la regla nativa «tomar de stock; si no hay, activar otra regla»: cálculo en la unidad del producto y el resto en la unidad de la línea, de modo que lo despachado más lo comprado siempre da lo pedido.
- Lo recibido en obra se calcula como en Compras: conversión con redondeo al medio y las devoluciones de la obra al almacén restan.
- Las transferencias del requerimiento comparten una referencia de inventario, como las de una orden de compra.

## 20261001.3 — 01/10/2026

- Corregido el error al agregar un material en un requerimiento nuevo (Expected singleton: uom.uom()).

## 20260930.2 — 30/09/2026

- Primera versión: requerimiento de obra, aprobación por niveles, división stock o compra por línea, compra vía almacén central o directo a obra, y cierre y cancelación automáticos.
- Ajustes propios de la app y menú de reglas de aprobación.
- Materiales como tarjetas en el celular; calendario por fecha requerida y vista de actividades.
- Mensajes del chatter legibles, también los del requerimiento de compra al confirmar la orden de compra.
- Vale de requerimiento de obra en PDF (botón «Imprimir vale»).
- Interfaz completamente en español, incluidos los campos de actividades, seguidores y aprobación.
