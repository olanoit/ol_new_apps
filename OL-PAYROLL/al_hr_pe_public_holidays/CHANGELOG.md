Historial de cambios — Planillas Perú - Feriados (AL)
=====================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_hr_pe_public_holidays.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261210.3 — 10/12/2026

- El feriado de construcción civil ya no llega a los horarios generales cuando se aplica sin la planilla PE, y al volver a aplicar se retira de los horarios que no le tocan.
- La tarea programada corre cada semana (antes una vez al año): los horarios creados después reciben los feriados.

## 20261204.14 — 04/12/2026

- Feriados seguidos (28 y 29 de julio, Jueves y Viernes Santo) en un calendario con otro huso horario que el usuario: el segundo ya no choca con el primero al crearse.

## 20261204.13 — 04/12/2026

- Al aplicar, se respeta el feriado cargado a mano ese día (antes la actualización fallaba porque Odoo no admite dos que se traslapen). Al instalar o actualizar, un feriado que falla por otra configuración se registra en el log y no detiene la actualización.

## 20261204.12 — 04/12/2026

- Los feriados se aplican al instalar el módulo (año en curso y siguiente) y al actualizarlo; el cron recién corría el 2 de enero. Los feriados sin tipo de entrada (cargados antes que la nómina peruana, como la Navidad) toman el de descanso al aplicarse.

## 20261027.11 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261008.10 — 08/10/2026

- Etiquetas en español: los campos sin etiqueta propia (Activo, Nombre, Compañía, contadores…) y los heredados de Odoo (Creado por, Mensajes, Actividades…) ya no se muestran en inglés.

## 20261008.9 — 08/10/2026

- Los años se muestran sin separador de miles (2026, no 2.026) y no se suman al agrupar.
- Interfaz en español (antes «Apply to Calendars», «Full Day», «Half Day Rest Until»…) y agrupación por año sin separador de miles (2026, no 2.026).

## 20261008.8 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).

## 20261008.7 — 08/10/2026

- El feriado muestra su nombre como título; años sin separador de miles.

## 20261007.6 — 07/10/2026

- Feriados por régimen laboral: el 25 de octubre, Día del Trabajador de Construcción Civil (2026-2035), solo se aplica a los calendarios de los trabajadores de construcción.

## 20261007.5 — 07/10/2026

- La aplicación automática de feriados alcanza a todas las compañías, también a las creadas después (antes solo a las del usuario técnico).

## 20260827.4 — 27/09/2026

- El Domingo de Resurrección deja de figurar como feriado: no es feriado legal en el Perú. Quedan 16 feriados por año y los descansos que ya se habían creado para ese domingo se borran al actualizar.
- El campo de medio día pasa a llamarse **Half Day Rest Until**: indica la hora hasta la que dura el descanso, que empieza a las 00:00.

## 27/08/2026

- Los descansos ya no se desplazan cinco horas por la zona horaria del usuario que los aplica.

## 20260802.2 — 02/08/2026

- Integración con la planilla peruana, tipo de entrada de trabajo por feriado, aplicación solo a las compañías activas y descansos sin duplicados.
