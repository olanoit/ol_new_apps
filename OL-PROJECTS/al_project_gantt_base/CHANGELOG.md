Historial de cambios — Gantt de Proyectos — Base (AL)
=====================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_project_gantt_base.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261228.4 — 28/12/2026

- Al descargar para Project la ventana se cierra y un aviso dice el nombre del archivo; si falla, queda abierta con el motivo

## 20261228.3 — 28/12/2026

- El aviso de un movimiento en bloque ya no habla de una sola tarea.

## 20261228.2 — 28/12/2026

- Al reprogramar, un módulo puede fijar filas y revisar el resultado antes de guardarlo.

## 20261228.1 — 28/12/2026

- Lectura y escritura de archivos XML de Microsoft Project

## 20261222.5 — 22/12/2026

- Edición de días, fechas y predecesoras por celda; «Deshacer» devuelve también las dependencias.

## 20261222.3 — 22/12/2026

- CR-161: la punta de cada flecha lleva el color de su tipo de dependencia.

## 20261222.2 — 22/12/2026

- Paquete 20 de CREVAL, CR-159: cada dependencia tiene tipo (FC, CC, FF, CF) y desfase; la tarea muestra su N° y sus días hábiles.
- CR-161: «Encadenar» respeta el tipo, el desfase y los días hábiles, y guarda toda la cadena o nada. «Ruta crítica» mide la holgura con las mismas reglas.

## 20261129.21 — 29/11/2026

- La preferencia «proyectos del Gantt» de cada usuario (su última selección) pasa del módulo de backend a este, para que el sitio web también la use. No cambia nada para quien ya la tenía guardada.

## 20261102.20 — 02/11/2026

- Colores con las variables de Odoo: el diagrama, el menú contextual y el formulario de tarea se ven bien en el modo oscuro.
- La columna «Tarea» tiene ancho de lectura y la rejilla se desplaza a lo ancho con su propia barra.

## 20261027.19 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261011.18 — 11/10/2026

- Diagrama de Gantt en PDF con el formato común de los documentos impresos (al_report_base), en A4 horizontal: encabezado con el recuadro R.U.C./tipo, tabla con cabecera gris oscuro y pie con la numeración.

## 20261010.17 — 10/10/2026

- La edición del diagrama admite que una interfaz deje arrastrar filas propias que no son tareas (por ejemplo, las etapas del cronograma de obra) y las guarde ella misma; las tareas se editan igual que antes.

## 20261008.16 — 08/10/2026

- Etiquetas en español: los campos sin etiqueta propia (Activo, Nombre, Compañía, contadores…) y los heredados de Odoo (Creado por, Mensajes, Actividades…) ya no se muestran en inglés.

## 20261008.15 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).
- Multicompañía según la guía de Odoo 19: _check_company_auto y check_company en las relaciones; Odoo impide mezclar registros de compañías distintas.
- La compañía es de solo lectura en los formularios y listas: se toma de la compañía activa.

## 20260818.14 — 27/09/2026

- Editar una subtarea cuyo padre no se ve (por un filtro o por el límite de tareas) ya no la separa de su padre: solo se guarda lo que de verdad se cambió.
- El avance de las tareas con partes de horas se muestra en su porcentaje real (antes salía 100 veces menor) y ya no se ofrece editarlo: lo calcula Odoo a partir de las horas.
- Sin el módulo de planificación de Odoo Enterprise ya se pueden editar las tareas desde el diagrama: se guarda la fecha límite y el inicio estimado se ignora.
- Las líneas base ya no dejan ver tareas de proyectos privados; solo el administrador del Gantt accede a ellas fuera del diagrama. De una línea base solo se puede cambiar el nombre.
- Excel, PDF y filtros de fecha usan la hora de cada usuario: una fecha límite a última hora ya no aparece al día siguiente.
- La reprogramación en cadena empuja también las tareas que dependen de dos predecesoras, y la ruta crítica se calcula por proyecto cuando se ven varios a la vez.
- Los colores por estado solo admiten hexadecimal o un nombre de color, y no puede haber dos colores globales para el mismo estado.
- El informe PDF solo aparece en Imprimir para quien tiene acceso al Gantt.

## 25/08/2026

- Licencia OPL-1 en toda la suite.

## 18/08/2026

- Primera versión: contrato de datos y de escritura, mapeo de campos, colores por estado, seguridad, ruta crítica, líneas base, calendario laboral, exportación a Excel y PDF y librería dhtmlxGantt 10.0.1.
