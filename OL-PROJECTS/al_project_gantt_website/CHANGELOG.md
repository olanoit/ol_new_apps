Historial de cambios — Gantt de Proyectos — Website (AL)
========================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_project_gantt_website.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261129.14 — 29/11/2026

- La página trae las mejoras del backend: los proyectos se eligen como etiquetas con buscador (en vez de un botón por proyecto).
- La página ya no abre con todos los proyectos: abre con la última selección del usuario (la misma que en el backend) o, la primera vez, con el proyecto de actividad más reciente.
- Búsqueda con contador de coincidencias y botón para limpiarla; «Añadir subtarea» en el menú contextual; aviso al capturar una línea base y mensaje centrado cuando no hay tareas.

## 20261027.13 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261008.12 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).

## 20260818.11 — 27/09/2026

- El menú «Gantt» del sitio solo lo ven los usuarios con acceso al Gantt (antes lo veían también visitantes y clientes del portal).
- El PDF descargado desde el sitio respeta los filtros, la escala, la ruta crítica y la línea base que se están viendo.
- Al desmarcar un proyecto ya no desaparece de la barra, y la edición y el formulario se actualizan al cambiar de proyecto.

## 25/08/2026

- Licencia OPL-1 en toda la suite.

## 18/08/2026

- Primera versión: página /gantt restringida a usuarios internos, con filtros, edición, ruta crítica, línea base, herramientas de vista, menú contextual y exportación.
