Historial de cambios — Gantt de Proyectos — Backend (AL)
========================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_project_gantt_backend.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261228.3 — 28/12/2026

- «Project» en «Exportar» ya no se traduce como «Proyecto»

## 20261228.2 — 28/12/2026

- Una pantalla heredada puede agregar botones después de «Exportar»

## 20261228.1 — 28/12/2026

- El cronograma puede mostrar un aviso debajo de la barra de herramientas.

## 20261222.3 — 22/12/2026

- Los menús «Filtros», «Mostrar», «Línea base» y «Exportar» son un punto de extensión; el Gantt de proyectos conserva su barra.

## 20261222.2 — 22/12/2026

- Paquete 20 de CREVAL, CR-161: mensaje de «Encadenar» con «Deshacer»; las tareas movidas quedan en ámbar y las flechas llevan un color por tipo.

## 20261129.24 — 29/11/2026

- La preferencia de proyectos del usuario pasa al módulo base (la comparte con el sitio web); el Gantt se usa igual.

## 20261128.23 — 28/11/2026

- Gantt: al planificar una actividad, si el asistente abre otra pantalla, el diálogo se cierra y la navegación sigue respondiendo.

## 20261102.22 — 02/11/2026

- Selector de proyectos: nombres completos y la búsqueda en la misma línea que las etiquetas.

## 20261102.21 — 02/11/2026

- Los proyectos se eligen como etiquetas (como un campo many2many_tags) en vez de un botón por proyecto.
- El Gantt ya no abre con todos los proyectos: abre con la última selección del usuario o, la primera vez, con el proyecto de la tarea modificada más reciente. Desde la ficha de un proyecto abre ese proyecto.
- Modo oscuro: los estilos propios usan las variables de Odoo y se ajustan solos.

## 20261101.20 — 01/11/2026

- M115-02: los botones de la barra admiten grupo y etiqueta; con grupos, la barra se arma en una fila por grupo y el contador de la selección queda en la primera. Sin grupos, como antes.

## 20261027.19 — 27/10/2026

- Recupera su ícono original; el isotipo de ALTA queda solo para los módulos que no tenían ícono.

## 20261027.18 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261013.17 — 13/10/2026

- Ícono propio de la app «Gantt» con el estilo de Odoo 19: icon.svg de 50×50 con formas planas y la paleta de Odoo, e icon.png de 100×100 sin fondo.

## 20261011.16 — 11/10/2026

- Modo oscuro: el diagrama (dhtmlxGantt), la barra de herramientas, el formulario de tarea, el menú contextual y las marcas de la ruta crítica, la línea base y los días no laborables toman los colores del tema oscuro de Odoo; el modo claro no cambia.

## 20261010.15 — 10/10/2026

- Puntos de extensión para pantallas que reutilizan el diagrama heredando su componente (como el cronograma de la planificación de obra): opciones extra para los datos, filas y columnas propias, casillas de selección en cascada con barra de selección y botones propios, y paneles a la derecha y debajo del diagrama. Sin heredarlo, el Gantt se ve y funciona igual.

## 20261009.14 — 09/10/2026

- Ícono propio en el menú principal (barras escalonadas de un diagrama de Gantt), con el estilo del de la app Perú (fondo de color y trazo blanco), para no confundirlo con la app oficial de Proyecto; en Aplicaciones sigue el ícono nativo.

## 20261008.13 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).

## 20260818.12 — 27/09/2026

- Al desmarcar un proyecto ya no desaparece de la barra: se puede volver a marcar, y «Todos» recupera todos los proyectos visibles.
- Arrastrar una barra solo guarda sus fechas; ya no reescribe responsables, etiquetas ni horas con lo que había en pantalla.
- Al cambiar de proyecto, el formulario de la tarea ofrece las etapas y personas del proyecto nuevo.
- Las tareas creadas desde la fila de un proyecto se crean en ese proyecto.

## 25/08/2026

- Licencia OPL-1 en toda la suite.

## 18/08/2026

- Primera versión: diagrama con filtros, edición, ruta crítica, línea base, encadenado, herramientas de vista, formulario de tarea, menú contextual, actividades y exportación a Excel y PDF.
