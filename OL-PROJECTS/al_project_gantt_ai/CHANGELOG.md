Historial de cambios — Gantt de Proyectos — Asistente IA (AL)
=============================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_project_gantt_ai.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261222.1 — 22/12/2026

- El botón de la IA sigue a los nuevos menús del Gantt.

## 20261129.10 — 29/11/2026

- Dictado por voz: un micrófono en el asistente permite dictar la pregunta en lugar de escribirla; el texto aparece en el cuadro y se revisa antes de enviar.
- Ajuste «Dictado por voz» (Privacidad) para apagarlo: la voz la transcribe el servicio de voz del navegador, no Odoo ni el proveedor de IA. Requiere un navegador con reconocimiento de voz (Chrome, Edge, Safari).

## 20261027.9 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261013.8 — 13/10/2026

- Usa el ícono de la app Gantt de la suite.

## 20261011.7 — 11/10/2026

- Modo oscuro: el panel del asistente, sus mensajes y las propuestas toman los colores del tema oscuro de Odoo (antes quedaban sobre fondo blanco).

## 20261010.6 — 10/10/2026

- Modelo por defecto de Anthropic actualizado a claude-opus-5-5 (el más reciente).

## 20261008.5 — 08/10/2026

- Etiquetas en español: los campos sin etiqueta propia (Activo, Nombre, Compañía, contadores…) y los heredados de Odoo (Creado por, Mensajes, Actividades…) ya no se muestran en inglés.

## 20261008.4 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).

## 20260817.3 — 27/09/2026

- Desmarcar «Enviar personas asignadas» en los ajustes ahora sí evita que los nombres se envíen al proveedor. Si ya lo había desmarcado, vuelva a guardarlo.
- El asistente ya no propone cambiar el avance cuando lo calcula Odoo con las horas, ni la fecha de inicio si la instalación no la guarda.
- La URL base debe usar https:// y el tiempo de espera máximo es de 100 segundos.
- La clave de API solo la ven los administradores en los ajustes.

## 25/08/2026

- Licencia OPL-1 en toda la suite.

## 18/08/2026

- Primera versión: panel de chat en el Gantt, propuestas revisables, proveedores Anthropic, OpenAI y DeepSeek y ajustes de conexión, comportamiento y privacidad.
