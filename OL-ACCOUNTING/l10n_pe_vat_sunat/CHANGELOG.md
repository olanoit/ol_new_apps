Historial de cambios — Búsqueda RUC/DNI desde SUNAT
===================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/l10n_pe_vat_sunat.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261212.1 — 12/12/2026

- El tipo de documento del representante legal se llama así en filtros, agrupaciones y exportaciones; antes se confundía con el tipo de documento del contacto. En la ficha no cambia.

## 20261203.28 — 03/12/2026

- La validación de RUC y DNI se activa sola al crear una compañía peruana o al pasarla a Perú; antes quedaba apagada. Las compañías existentes no cambian.
- «Actualizar desde API» completa la ficha RUC con el «Endpoint ficha RUC» de la conexión (Decolecta «ruc/full»), aunque esa conexión ya haya dado los datos básicos; si el plan no lo incluye, quedan los datos básicos.
- ApiInti llena condición, ubigeo y distrito; apiperu.dev y Factiliza, agente de retención y buen contribuyente; el nombre por DNI lleva siempre los apellidos delante.

## 20261129.27 — 29/11/2026

- Contacto: «Buen contribuyente» y «Agente de retención» pasan a la pestaña SUNAT, con su etiqueta, en la sección «Regímenes del IGV»; junto al RUC se veían como casillas sueltas sin nombre.
- Pestaña SUNAT ordenada en secciones: Ficha RUC, Regímenes del IGV, Comprobantes de pago, Libros y consulta, Actividades económicas, Locales anexos y Padrones.

## 20261128.26 — 28/11/2026

- El padrón reducido se guarda en una tabla sin registro (UNLOGGED): no va a los respaldos (ops.sh los vuelca sin sus datos). Si la tabla queda vacía, por una base restaurada o una caída del servidor, la conexión deja de consultarse y el padrón se vuelve a descargar solo.

## 20261128.25 — 28/11/2026

- La consulta en cascada viene activa (también en las compañías ya creadas): si una conexión no está disponible (caída, tiempo de espera, error 5xx o 429, plan vencido, token rechazado) se consulta la siguiente. Si una responde que el documento no existe, no se pregunta a las demás.
- Una conexión que no responde tres veces seguidas queda diez minutos en pausa: las consultas van directo a la siguiente. La lista y el formulario muestran la última respuesta, los fallos seguidos y el último error; el botón «Quitar la pausa» la reanuda.
- La cascada tiene un tiempo máximo: 8 s al escribir el número y 40 s con el botón «Actualizar».
- El contacto guarda qué conexión respondió y cuándo (pestaña SUNAT). Si respondió una de respaldo, el botón lo avisa con el error de las que fallaron.
- Nueva conexión «Padrón SUNAT (local)», la última de la cascada: el padrón reducido del RUC que SUNAT publica cada día, guardado en la base. Responde el RUC (nombre, estado, condición, dirección y ubigeo) aunque todas las API y el portal de SUNAT estén caídos. Se descarga solo cada madrugada; en Ajustes se elige si guarda solo empresas o también personas con RUC 10 (con estas, también responde el DNI de quien tiene RUC).
- Nuevas conexiones ApiInti y Factiliza, con plan gratuito de 100 consultas al mes: quedan deshabilitadas hasta poner su token.
- Se reconocen los estados SUNAT «BAJA NO ACTIV. SISEV» y «BAJA PROV. POR OFICIO» cuando llega cortado a 20 caracteres.

## 20261102.24 — 02/11/2026

- Cada conexión enlaza la documentación oficial de su proveedor (campo «Documentación», en el formulario y en la lista): apiperu.dev, json.pe, Decolecta (también para apis.net.pe, que migró a ella) y el portal de consulta RUC de SUNAT. Las conexiones ya creadas lo reciben al actualizar.

## 20261027.23 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261012.22 — 16/10/2026

- Sin token no se habilita la consulta: el contacto oculta «Actualizar desde API» y avisa qué falta y dónde se configura; los Ajustes dicen si la consulta de RUC o de DNI no podrá funcionar y qué conexiones no tienen token.
- Cada conexión trae el enlace de registro del proveedor («Registro del token») y avisa en su formulario y en la lista cuando le falta el token.

## 20261012.21 — 14/10/2026

- Consulta de RUC o DNI sin crear el contacto (nombre, dirección y ubigeo): la usan la tienda en línea peruana y la creación de clientes desde el TPV.

## 20261012.20 — 12/10/2026

- La unicidad de ciudades (nombre y departamento) solo se valida en Perú: ya no impide instalar módulos oficiales con ciudades homónimas de otros países, como la nómina de EE. UU. que se instala sola en bases con demo.

## 20261011.19 — 11/10/2026

- «Actualizar desde API» completa la ficha RUC con las demás conexiones cuando la primera que responde solo trae los datos básicos, y avisa con el motivo si ninguna la trae (por ejemplo, el portal SUNAT responde 403 fuera del Perú).
- Pestaña SUNAT en el contacto con la ficha RUC completa: tipo de contribuyente, fechas de inscripción, inicio y baja, sistemas de emisión y contabilidad, comercio exterior, comprobantes físicos y electrónicos, emisor electrónico, PLE y padrones.
- Actividades económicas (principal y secundarias) con el catálogo CIIU Rev. 4 oficial; las que SUNAT publique y no estén se agregan solas.
- Representantes legales con tipo y número de documento y fecha desde; locales anexos con código de establecimiento, tipo y actividad; sin duplicarse al reconsultar.
- El parser del portal SUNAT lee cada dato por su etiqueta; Decolecta (endpoint ruc/full) y el mapeo admiten fechas.
- Contacto nuevo con RUC por defecto en compañías peruanas; DNI lo pasa a persona y RUC a empresa.

## 20261010.18 — 10/10/2026

- El método de la conexión se muestra como «Método HTTP» (antes salía «Http Method»); ficha con las etiquetas en español.

## 20261009.17 — 09/10/2026

- Conexiones RUC/DNI con chatter: historial de nombre, prioridad, habilitación, motor, tipo de documento y URL (nunca de tokens ni credenciales).
- Etiqueta más corta: «Importar representantes».

## 20261008.16 — 08/10/2026

- Etiquetas en español: campos propios sin texto (Compañía, Moneda, Nombre del archivo…) y campos heredados (creado por, seguidores, actividades) traducidos con su i18n/es.po.

## 20261008.15 — 08/10/2026

- Una sucursal sin conexiones RUC/DNI propias consulta con las de su RUC (el token se contrata una vez); la regla de registro deja ver las de las compañías superiores y la siembra ya no crea conexiones en sucursales.

## 20261008.14 — 08/10/2026

- Ajustes por compañía con el ícono de Odoo «valores por compañía» (company_dependent).

## 20261008.13 — 08/10/2026

- El botón de consulta del documento del contacto llama a action_update_document (convención de Odoo).

## 20261008.12 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).
- La compañía es de solo lectura en los formularios y listas: se toma de la compañía activa.

## 20261007.11 — 07/10/2026

- Corregido: la actualización diaria del padrón desmarcaba cada noche «agente de retención» o «buen contribuyente» puestos a mano; ahora una corrección que contradice al padrón queda como manual y se respeta.
- La consulta automática al escribir el RUC es rápida también contra el portal de SUNAT (sin reintentos y con espera corta), para no bloquear el formulario.
- La ubicación por nombre compara sin tildes y no asigna un distrito repetido de otra región.
- Un RUC con dígito verificador inválido ya no se consulta, y una respuesta con formato inesperado se trata como fallo de la conexión (pasa a la siguiente) en vez de mostrar un error técnico.
- Al cambiar el documento se limpian estado, condición y padrones del anterior; un contacto nunca consultado ya no aparece como «ACTIVO».

## 20260828.10 — 27/09/2026

- El token de cada conexión solo lo ven los administradores; el resto de usuarios sigue consultando RUC y DNI con normalidad.
- Cada compañía ve solo sus propias conexiones RUC/DNI y sus mapeos.
- Las conexiones RUC/DNI se pueden crear y borrar desde la lista (antes estaba bloqueado).
- Buen contribuyente y agente de retención: si la API ya trae el dato se respeta, y el padrón solo completa lo que falta. Con el padrón aún sin descargar ya no se desmarcan las casillas.
- Una descarga del padrón SUNAT sin RUCs ya no vacía la caché; y tras cada descarga diaria se actualizan las casillas de los contactos.
- Un estado o condición SUNAT desconocido ya no hace fallar la consulta: se ignora ese dato y se completa el resto.
- La consulta automática al escribir el RUC/DNI es más rápida (sin reintentos) y ya no crea representantes ni locales anexos si luego se descarta el contacto; eso queda para el botón «Actualizar desde API».
- La sincronización del padrón solo la lanza la acción planificada.

## 14/09/2026

- Menús de la app Perú reordenados; consultas RUC/DNI agrupadas en Configuración.

## 20260828.8 — 28/08/2026

- Los ajustes de RUC/DNI se ven dentro de la sección Perú de Ajustes (antes salían en blanco).
- Padrón SUNAT y conexiones RUC/DNI también en la app Perú.

## 20260827.6 — 27/08/2026

- Buen contribuyente y agente de retención editables en el contacto, como fuente única de las excepciones de retención.

## 20260815.5 — 18/08/2026

- Nueva conexión Decolecta (RUC contra SUNAT y DNI contra RENIEC), añadida también en bases ya instaladas.

## 20260717.1 — 16/07/2026

- Consulta configurable por datos, mapeo de campos, fallback en cascada y padrón SUNAT con descarga diaria.
