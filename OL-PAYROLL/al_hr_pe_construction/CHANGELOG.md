Historial de cambios — Planillas Perú - Construcción civil (AL)
===============================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_hr_pe_construction.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261230.1 — 30/12/2026

- Los rótulos de horas extras de la boleta (60 % y 100 %) dependen de la estructura del recibo y no del régimen del trabajador: un recibo de la estructura BASE muestra siempre 25 %, 35 % y 100 %.

## 20261229.3 — 29/12/2026

- La boleta de construcción civil rotula las horas extras al 60 % y al 100 %, como se pagan. Antes salían como 25 % y 35 %.

## 20261229.2 — 29/12/2026

- La bonificación por trabajo nocturno (BNOC) sin código SUNAT recibe el 0309 de la tabla 22: sale en la boleta y en la PLAME.

## 20261229.1 — 29/12/2026

- La boleta del obrero muestra en «Días laborados» los días que asistió en el periodo (5.6875, 6…) y ya no 30 en una boleta semanal.

## 20261218.2 — 18/12/2026

- Las etiquetas de «Conceptos de la base de aportes» muestran el nombre completo de cada regla.

## 20261218.1 — 18/12/2026

- Paquete 2 de nómina, AC-01: «Conceptos de la base de aportes» en la compañía (pestaña «Construcción civil (PE)», grupo «Cálculo del recibo»). TREM suma esa lista; la fórmula del módulo ya no enumera conceptos y la actualización conserva lo configurado. Botón «Restablecer la lista del módulo».
- AC-02: «Días para la movilidad» en la compañía: «Días exactos del tareaje» (como hasta ahora) o «Día parcial cuenta como día completo». Solo afecta a la movilidad.

## 20261213.1 — 13/12/2026

- Las extras al 60 % cuentan como sobretiempo también en la PLAME (.jor), no solo en la boleta.

## 20261210.1 — 10/12/2026

- La boleta de construcción civil ubica el jornal básico por una clase estable de la plantilla base.

## 20261208.1 — 08/12/2026

- El año se muestra sin separador de miles (2026, no 2,026): la opción de Odoo 19 es enable_formatting.

## 20261027.27 — 05/11/2026

- Corrección: una página vigilada a la que ya se llegó por un enlace de otra ya no se revisa ni se anota dos veces.

## 20261027.26 — 05/11/2026

- Búsqueda de la tabla salarial por página: revisa las páginas de CAPECO y de la FTCCP y detecta el PDF del convenio siguiente; las direcciones fijas quedan como respaldo.
- Frecuencia según la época: semanal del 1-dic al 31-ene y mensual el resto del año; una búsqueda que falla entera se reintenta al día siguiente.
- Registro de cada búsqueda en «Búsquedas de la tabla», con «Buscar ahora».
- Alerta por falta de tabla: actividad desde el 1-dic, actividad urgente si no hay tabla activa vigente y aviso en la boleta y en el lote.
- El campo «Fuente» se llena al importar y al encontrar una tabla ya cargada sin fuente.
- Corrección: quitar todas las direcciones vigiladas ya no hace que vuelvan las iniciales.

## 20261027.25 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261012.24 — 12/10/2026

- Construcción civil pasa a Configuración ▸ Construcción civil.

## 20261011.23 — 11/10/2026

- La boleta de construcción civil hereda el nuevo formato A4 de la boleta (al_report_base): jornal básico, categoría, obra y especialidad en la tabla del trabajador.

## 20261010.22 — 10/10/2026

- Centro de costo de la obra y obra del día en la marcación y en el detalle del tareaje: fija el centro de costo con el que la planilla reparte el costo del obrero entre sus obras; los días sin obra van a la obra de la ficha.

## 20261009.21 — 09/10/2026

- El asistente de importación de la tabla salarial distingue «Origen» (archivo o dirección) de «Origen leído» (nombre del archivo o URL).

## 20261008.20 — 08/10/2026

- CONAFOVICER pagado: la constancia de pago no se edita. El botón «Trabajadores» de la obra solo aparece si tiene trabajadores.

## 20261008.19 — 08/10/2026

- Etiquetas en español: los campos sin etiqueta propia (Activo, Nombre, Compañía, contadores…) y los heredados de Odoo (Creado por, Mensajes, Actividades…) ya no se muestran en inglés.

## 20261008.18 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).
- Multicompañía según la guía de Odoo 19: _check_company_auto y check_company en las relaciones; Odoo impide mezclar registros de compañías distintas.
- La compañía es de solo lectura en los formularios y listas: se toma de la compañía activa.

## 20261008.17 — 08/10/2026

- Los datos de construcción civil del trabajador pasan a «Planilla PE ▸ Construcción civil»; nombres legibles en el resumen CONAFOVICER y la tabla de jornales.

## 20261007.16 — 07/10/2026

- Corregido: los códigos PLAME del SCTR estaban invertidos (salud iba como 0805, que es pensión). Ahora usa los mismos de la estructura general, según la entidad contratada.

## 20261007.15 — 07/10/2026

- El dominical (D.S.O.) ya no se infla en una semana con feriado trabajado: el feriado trabajado se paga aparte y no genera otro sexto.
- Gratificación de la semana que cruza el 31 de julio o el 31 de diciembre: cada día devenga en su ventana (Fiestas Patrias ÷210, Navidad ÷150). Antes toda la semana tomaba la del mes de cierre.

## 20261007.14 — 07/10/2026

- Códigos PLAME (tabla 22) de construcción corregidos: descanso 0115, BUC 0311, movilidad 0909, bonificaciones por altura/contacto con agua/cota 0303-0310, escolaridad 0211 y CONAFOVICER 0602.
- Asignación escolar para hijos con estudios técnicos o superiores hasta los 24 años (convenio vigente; el módulo traía 21). Las compañías con el valor antiguo se actualizan solas.

## 20261007.13 — 07/10/2026

- Corregido: las horas extra que vuelca el tareaje (25 % y 35 % del régimen general) no se pagaban en construcción; ahora se pagan al 60 % y al 100 % del convenio.
- Una boleta en borrador creada antes de activar la tabla del convenio toma el jornal al calcularse (antes quedaba en 0); un jornal corregido a mano se respeta.

## 20260925.12 — 27/09/2026

- El feriado no laborado se paga: entra en los días pagados con su jornal, D.S.O. y BUC (D.Leg. 713). Antes una semana con feriado cobraba un jornal de menos.
- Trabajar en feriado o en el día de descanso paga la sobretasa del 100 % sobre el jornal (regla FER100, concepto SUNAT 0107).
- La movilidad solo se paga por los días en que se acude a la obra: ya no en vacaciones, descanso médico, licencias ni feriados no laborados.
- Una tabla salarial propia de la compañía sustituye de verdad a la nacional en las mismas fechas; antes ganaba siempre la nacional.
- Las boletas confirmadas conservan su jornal y su categoría aunque después cambie la ficha del trabajador; la boleta impresa muestra la categoría con la que se pagó.
- El resumen CONAFOVICER deposita lo retenido en cada boleta, aunque la tasa haya cambiado después. Reabrir un resumen ya pagado queda reservado al responsable de nómina, y el detalle de cada compañía solo lo ve esa compañía.
- ONP y AFP se reconocen por el tipo de afiliación y no por su nombre, y redondean como SUNAT (medio céntimo hacia arriba).
- Códigos SUNAT alineados con la planilla general: indemnización 0904, bonificación extraordinaria 0312 y vacaciones 0118.
- La tabla del convenio solo se descarga por https y de dominios conocidos (CAPECO, FTCCP, gob.pe); el administrador puede añadir otros en el parámetro del sistema al_hr_pe_construction.wage_table_hosts.
- Actualizar el módulo ya no restablece el BUC ni la BAE de las categorías que haya ajustado.

## 24/09/2026

- Los datos de construcción civil de la ficha del trabajador se restringen al personal de nómina, en la vista y en cada campo: sin ello, un usuario sin ese permiso recibía un error de acceso al abrir un empleado.

## 20260816.10 — 16/09/2026

- Botón Importar tabla del convenio: lee el PDF de CAPECO o de la FTCCP, lo valida contra los importes semanales publicados y crea la tabla archivada para revisión.
- Acción planificada mensual que busca convenios nuevos y crea una actividad para los responsables de planillas.
- Si la vigencia ya existe, el asistente muestra los cambios y permite actualizar la tabla; con origen Dirección web propone la dirección conocida.
- Historial en las tablas salariales, con la fuente del PDF y el aviso si el CONAFOVICER del convenio difiere del de la compañía.

## 20260816.7 — 18/08/2026

- El menú Construcción civil se ordena en Nómina ▸ Configuración ▸ Perú, entre los catálogos SUNAT y Documentos.
- La boleta del régimen adopta el nuevo diseño de la boleta legal.

## 20260803.6 — 03/08/2026

- Primera versión: maestros del convenio, estructura semanal, beneficios en planilla, CONAFOVICER y boleta del régimen.
- Pestaña Construcción civil (PE) en la empresa para editar las tasas del régimen.
