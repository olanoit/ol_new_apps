# Organizar el chatter (`al_chatter_layout`)

Cada usuario oculta, muestra, mueve (automático, al costado, debajo) o cambia de
ancho el chatter. Guía de uso: `mkdocs/content/applications/general/chatter_layout.md`.

## Cómo funciona

- Preferencias en `res.users.settings` (`al_chatter_position`, `al_chatter_hidden`,
  `al_chatter_width`), que ya viajan con la sesión.
- `form_patch.js` parte del diseño nativo (`mailLayout`, `uiService.size`) y del
  resultado compilado del formulario; no reemplaza plantillas.
- `ui_size_patch.js` corrige `utils.getSize()`: los rangos de Odoo van de entero a
  entero y un ancho de 767.2 px (media pantalla de 1920 px al 125 %) no coincidía con
  ninguno, por lo que se conservaba el tamaño anterior.

No instalar junto con `web_chatter_position` (OCA) ni `muk_web_chatter`: cambian el
mismo punto del compilador de formularios.
