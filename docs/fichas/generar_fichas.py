#!/usr/bin/env python3
"""Genera las fichas ``static/description/index.html`` desde ``docs/fichas/*.yml``.

Uso (desde la raíz del repositorio, con el Python del entorno de Odoo)::

    python docs/fichas/generar_fichas.py                 # todas
    python docs/fichas/generar_fichas.py al_l10n_pe_ple  # una o varias
    python docs/fichas/generar_fichas.py --check         # ¿están al día?

Por qué un generador y no HTML a mano:

* **Aplicaciones descarta ``<style>``** al sanear la descripción, pero conserva
  los estilos en línea (grid, degradados, sombras), ``<img>``, tablas y
  ``<details>``. La ficha solo se ve bien en los dos sitios —Aplicaciones y la
  página completa— si todo el diseño va en línea, y eso a mano es inmantenible.
* El contenido de cada módulo vive en un YAML legible; el diseño, en un solo
  sitio. Cambiar el aspecto de las 31 fichas es volver a ejecutar esto.
* Versión, licencia, dependencias y módulos relacionados salen del manifest,
  así que no se desfasan.

Después se aplica ``docs/validacion/fichas_modulos.py`` (ASCII puro, enlace a
la ficha completa, pie sincronizado). Esquema del YAML: ``docs/fichas/README.md``.
"""
import ast
import html
import importlib.util
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]

def module_dir(module):
    """Carpeta del módulo dentro de su área (OL-ACCOUNTING/, OL-PAYROLL/…):
    la que tenga __manifest__.py."""
    for path in [ROOT / module, *ROOT.glob('*/%s' % module)]:
        if (path / '__manifest__.py').exists():
            return path
    return ROOT / module

SRC = ROOT / 'docs' / 'fichas'

_spec = importlib.util.spec_from_file_location(
    'fichas_modulos', ROOT / 'docs' / 'validacion' / 'fichas_modulos.py')
fichas = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fichas)

# ----------------------------------------------------------------------
# Paleta y tipografía: los tokens de marca de ALTA Latam, los mismos de los
# sitios web y de la documentación (mkdocs/content/assets/stylesheets/extra.css).
# Navy para el texto y los bloques oscuros, violeta para enlaces y realces,
# lila para los fondos suaves y ámbar solo como acento de la portada.
# ----------------------------------------------------------------------
INK = '#1F3145'          # navy
NAVY_DEEP = '#06182E'
MUTED = '#5A5A5A'
LINE = '#D7DEE5'
SOFT = '#F0EEF7'         # lila aire
BRAND = '#5F5594'        # violeta legible sobre blanco
BRAND_SOFT = '#E7E5F2'   # lila bruma
ACCENT = '#1F3145'
ACCENT_SOFT = '#F0EEF7'
AMBER = '#EF9F27'
# Tipografía de la marca: Calibri y, donde no está instalada, Carlito (misma
# métrica). La página completa carga Carlito de Google Fonts; Aplicaciones
# descarta el <head>, así que allí se ve Calibri si el equipo la tiene y, si
# no, la fuente del sistema.
FONT = "Calibri,Carlito,'Segoe UI',system-ui,-apple-system,Roboto,Arial,sans-serif"
FONT_LINK = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
             'family=Carlito:ital,wght@0,400;0,700;1,400;1,700&amp;display=swap"/>\n')
# Calibri es más estrecha y baja que las fuentes del sistema: los tamaños del
# diseño (pensados para estas) suben un 10 % para leerse igual.
FONT_SCALE = 1.1
FONT_SIZE = re.compile(r'font-size:(\d+(?:\.\d+)?)px')


def scale_fonts(markup):
    return FONT_SIZE.sub(
        lambda m: 'font-size:%gpx' % (round(float(m.group(1)) * FONT_SCALE * 2) / 2),
        markup)


MONO = 'ui-monospace,SFMono-Regular,Menlo,Consolas,monospace'

WRAP = 'max-width:1120px;margin:0 auto;padding:0 24px;'
CARD = ('background:#fff;border:1px solid %s;border-radius:12px;'
        'padding:22px;box-shadow:0 1px 2px rgba(6,24,46,.04);' % LINE)
H2 = ('font-size:28px;line-height:1.25;font-weight:800;color:%s;'
      'margin:0 0 8px;letter-spacing:-.01em;' % INK)
SUB = 'font-size:16px;color:%s;margin:0 0 28px;max-width:760px;' % MUTED
EYEBROW = ('display:inline-block;font-size:12px;letter-spacing:.14em;'
           'text-transform:uppercase;font-weight:700;color:%s;margin:0 0 10px;'
           % BRAND)
PILL = ('display:inline-block;font-size:12.5px;font-weight:600;'
        'padding:5px 12px;border-radius:999px;margin:0 6px 6px 0;')

EDITIONS = {
    'community': ('Community', ACCENT),
    'enterprise': ('Enterprise', '#714b67'),
}

# Módulos de Enterprise: si el módulo depende de alguno, no es Community.
ENTERPRISE_DEPENDS = {
    'account_accountant', 'account_asset', 'account_reports', 'hr_payroll',
    'hr_payroll_account', 'l10n_pe_reports', 'l10n_pe_reports_lib',
    'l10n_pe_reports_stock', 'project_enterprise', 'web_enterprise',
    'hr_payroll_holidays', 'documents', 'sign', 'planning', 'web_gantt',
}


class FichaError(Exception):
    pass


def esc(text):
    if isinstance(text, (dict, list)):
        # «- Texto: más texto» sin comillas: YAML lo lee como diccionario.
        raise FichaError(
            'valor %r donde se esperaba texto: si la línea lleva «:», póngala '
            'entre comillas' % (text,))
    if isinstance(text, bool) or text is None:
        # YAML 1.1 lee No/Sí/On/Off/Yes sin comillas como booleanos, y una
        # celda vacía como nula: en la ficha saldría «False» o «None».
        raise FichaError(
            'valor %r donde se esperaba texto: ponga la celda entre comillas '
            '(p. ej. "No")' % (text,))
    return html.escape(str(text), quote=True)


LINK = re.compile(r'\[([^\]]+)\]\(((?:https://|/)[^)\s"]+)\)')


def rich(text):
    """Texto con marcado mínimo: ``**negrita**``, ```código```,
    ``[enlace](https://…)`` (o una ruta de Odoo que empiece por ``/``) y saltos
    de párrafo con línea en blanco. El resto se escapa."""
    esc(text)  # rechaza booleanos y nulos antes de convertir a texto
    out = []
    for para in str(text).strip().split('\n\n'):
        chunk = esc(' '.join(para.split()))
        chunk = LINK.sub(
            lambda m: '<a href="%s" target="_blank" rel="noopener" style="color:%s;'
                      'font-weight:600;">%s</a>' % (m.group(2), BRAND, m.group(1)), chunk)
        parts = chunk.split('**')
        chunk = ''.join(p if i % 2 == 0 else '<strong>%s</strong>' % p
                        for i, p in enumerate(parts))
        parts = chunk.split('`')
        chunk = ''.join(
            p if i % 2 == 0 else
            '<code style="font-family:%s;font-size:.9em;background:%s;'
            'border:1px solid %s;border-radius:4px;padding:1px 5px;">%s</code>'
            % (MONO, SOFT, LINE, p)
            for i, p in enumerate(parts))
        out.append(chunk)
    return out


def paragraphs(text, style=''):
    return ''.join('<p style="margin:0 0 12px;%s">%s</p>' % (style, p)
                   for p in rich(text))


def inline(text):
    return '<br/>'.join(rich(text))


# Donde buscar el manifest de las dependencias (nombre legible en la ficha).
ADDONS_PATHS = [ROOT] + sorted(d for d in ROOT.iterdir() if d.is_dir() and not d.name.startswith('.')) + [
    ROOT.parents[1] / sub for sub in ('addons', 'ee19', 'odoo/addons')]


def manifest_of(module):
    for base in ADDONS_PATHS:
        path = base / module / '__manifest__.py'
        if path.exists():
            return ast.literal_eval(path.read_text())
    return {}


def shorten(text, limit=150):
    text = ' '.join(str(text).split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(' ', 1)[0].rstrip(',;:.') + '…'


ENTERPRISE_PATH = ROOT.parents[1] / 'ee19'


def needs_enterprise(module, _seen=None):
    """True si el módulo depende, directa o indirectamente, de Enterprise."""
    seen = _seen if _seen is not None else set()
    if module in seen:
        return False
    seen.add(module)
    if module in ENTERPRISE_DEPENDS or (ENTERPRISE_PATH / module).is_dir():
        return True
    return any(needs_enterprise(dep, seen)
               for dep in manifest_of(module).get('depends', []))


def figure(src, alt, margin_top=18, border=LINE,
           shadow='0 12px 32px rgba(6,24,46,.10)', width=None):
    """Captura a su tamaño natural, centrada y como mucho al ancho de la página.

    Con ``width:100%`` un diálogo de 650 px se ampliaba a 1070 px y salía
    borroso; ``max-width`` solo reduce las anchas."""
    return ('<div style="margin-top:%dpx;text-align:center;">'
            '<div style="display:inline-block;max-width:100%%;border-radius:12px;'
            'overflow:hidden;border:1px solid %s;box-shadow:%s;vertical-align:top;">'
            '<img src="%s" alt="%s" style="display:block;max-width:100%%;height:auto;%s"/>'
            '</div></div>' % (margin_top, border, shadow, esc(src), esc(alt),
                             'width:%dpx;' % width if width else ''))


# ----------------------------------------------------------------------
# Secciones
# ----------------------------------------------------------------------
def section(inner, alt=False, anchor=None):
    return ('<section%s style="padding:56px 0;background:%s;%s">'
            '<div style="%s">%s</div></section>\n'
            % (' id="%s"' % anchor if anchor else '',
               SOFT if alt else '#fff',
               'border-top:1px solid %s;border-bottom:1px solid %s;' % (LINE, LINE)
               if alt else '', WRAP, inner))


def heading(title, subtitle=None, eyebrow=None):
    return ((('<p style="%s">%s</p>' % (EYEBROW, esc(eyebrow))) if eyebrow else '')
            + '<h2 style="%s">%s</h2>' % (H2, esc(title))
            + ('<p style="%s">%s</p>' % (SUB, inline(subtitle)) if subtitle else ''))


def render_topbar(data, manifest, module):
    editions = data.get('ediciones') or (
        ['enterprise'] if needs_enterprise(module)
        else ['community', 'enterprise'])
    badges = ''.join(
        '<span style="%sbackground:%s;color:#fff;">%s</span>'
        % (PILL, EDITIONS[e][1], EDITIONS[e][0]) for e in editions)
    avail = ''.join(
        '<span style="%sbackground:#fff;color:%s;border:1px solid %s;">'
        '&#10003; %s</span>' % (PILL, INK, LINE, name)
        for name in ('On premise', 'Odoo.sh'))
    return (
        '<div style="background:#fff;border-bottom:1px solid %s;">'
        '<div style="%sdisplay:flex;flex-wrap:wrap;align-items:center;'
        'justify-content:space-between;gap:12px;padding-top:14px;padding-bottom:8px;">'
        '<div style="font-weight:800;font-size:18px;color:%s;margin-bottom:6px;">'
        'Alta<span style="color:%s;">BPO</span>'
        '<span style="font-weight:500;font-size:13px;color:%s;margin-left:10px;">'
        'Odoo 19 &#183; %s</span></div>'
        '<div><span style="font-size:12.5px;font-weight:700;color:%s;margin-right:8px;">'
        'Ediciones</span>%s<span style="font-size:12.5px;font-weight:700;color:%s;'
        'margin:0 8px 0 10px;">Despliegue</span>%s</div>'
        '</div></div>\n'
        % (LINE, WRAP, INK, BRAND, MUTED, esc(module), MUTED, badges, MUTED, avail))


def render_hero(data, manifest):
    tags = ''.join(
        '<span style="%sbackground:rgba(255,255,255,.1);color:#E7E5F2;'
        'border:1px solid rgba(255,255,255,.18);">%s</span>' % (PILL, esc(t))
        for t in data.get('etiquetas', []))
    email = (manifest.get('author', '').split('<')[-1].rstrip('>')
             if '<' in manifest.get('author', '') else '')
    website = manifest.get('website', '')
    buttons = ''
    if email:
        buttons += ('<a href="mailto:%s" style="display:inline-block;background:%s;'
                    'color:%s;font-weight:700;font-size:14px;text-decoration:none;'
                    'padding:11px 22px;border-radius:999px;margin:0 8px 8px 0;">'
                    '&#9993; Escríbenos</a>' % (esc(email), AMBER, NAVY_DEEP))
    if website:
        buttons += ('<a href="%s" target="_blank" rel="noopener" style="display:inline-block;'
                    'background:transparent;color:#fff;font-weight:700;font-size:14px;'
                    'text-decoration:none;padding:10px 22px;border-radius:999px;'
                    'border:1px solid rgba(255,255,255,.4);margin:0 8px 8px 0;">'
                    'Sitio web</a>' % esc(website))
    image = ''
    if data.get('portada'):
        image = figure(data['portada'], data['titulo'], margin_top=34,
                       border='rgba(255,255,255,.15)',
                       shadow='0 20px 50px rgba(0,0,0,.35)')
    return (
        '<header style="background:linear-gradient(135deg,#06182E 0%%,#5F5594 100%%);'
        'color:#fff;padding:60px 0 52px;">'
        '<div style="%s">'
        '<p style="%scolor:#EF9F27;">%s</p>'
        '<h1 style="font-size:42px;line-height:1.12;font-weight:800;margin:0 0 16px;'
        'letter-spacing:-.02em;color:#fff;">%s</h1>'
        '<p style="font-size:18px;color:#E7E5F2;max-width:720px;margin:0 0 24px;">%s</p>'
        '<div style="margin:0 0 18px;">%s</div><div>%s</div>%s'
        '</div></header>\n'
        % (WRAP, EYEBROW, esc(data.get('categoria', 'Odoo 19')), esc(data['titulo']),
           inline(data['subtitulo']), tags, buttons, image))


def render_highlights(data):
    items = data.get('destacados') or []
    if not items:
        return ''
    cards = ''.join(
        '<div style="%s">'
        '<div style="width:44px;height:44px;border-radius:10px;background:%s;color:#fff;'
        'display:flex;align-items:center;justify-content:center;font-size:20px;'
        'font-weight:800;margin-bottom:14px;">%s</div>'
        '<h3 style="font-size:17px;font-weight:700;color:%s;margin:0 0 8px;">%s</h3>'
        '<p style="font-size:14.5px;color:%s;margin:0;line-height:1.55;">%s</p></div>'
        % (CARD, ACCENT if i % 2 == 0 else BRAND, esc(item.get('icono', i + 1)),
           INK, esc(item['titulo']), MUTED, inline(item['texto']))
        for i, item in enumerate(items))
    return section(
        heading('Aspectos destacados', data.get('destacados_intro'), 'Resumen')
        + '<div style="display:grid;grid-template-columns:repeat(auto-fit,'
          'minmax(250px,1fr));gap:18px;">%s</div>' % cards)


def render_problem(data):
    if not data.get('contexto'):
        return ''
    ctx = data['contexto']
    return section(
        heading(ctx.get('titulo', 'Por qué este módulo'), None, 'Contexto')
        + '<div style="display:grid;grid-template-columns:repeat(auto-fit,'
          'minmax(300px,1fr));gap:28px;align-items:start;">'
          '<div style="font-size:16px;color:%s;line-height:1.65;">%s</div>'
          '<div style="background:%s;border-left:4px solid %s;border-radius:0 10px 10px 0;'
          'padding:18px 22px;font-size:15px;color:%s;line-height:1.6;">%s</div></div>'
        % (INK, paragraphs(ctx['texto']), BRAND_SOFT, BRAND, INK,
           paragraphs(ctx.get('nota', ''))), alt=True)


def render_steps(data, key='pasos', title='Paso a paso', eyebrow='Capturas'):
    steps = data.get(key) or []
    if not steps:
        return ''
    out = ''
    i = 0
    for step in steps:
        if step.get('seccion'):
            # Subtítulo que agrupa los pasos siguientes (una función del módulo).
            out += ('<div style="margin:%dpx 0 22px;padding:0 0 10px;border-bottom:2px solid %s;">'
                    '<h3 style="font-size:22px;font-weight:800;color:%s;margin:0;">%s</h3>%s</div>'
                    % (8 if not out else 20, BRAND, INK, esc(step['seccion']),
                       ('<p style="font-size:15px;color:%s;margin:6px 0 0;">%s</p>'
                        % (MUTED, inline(step['texto']))) if step.get('texto') else ''))
            continue
        i += 1
        route = ('<div style="display:inline-block;font-size:13px;font-weight:600;'
                 'color:%s;background:%s;border:1px solid #D7DEE5;border-radius:6px;'
                 'padding:4px 10px;margin:0 0 12px;">&#128205; %s</div>'
                 % (ACCENT, ACCENT_SOFT, esc(step['ruta']))) if step.get('ruta') else ''
        image = ''
        if step.get('imagen'):
            image = figure(step['imagen'], step['titulo'])
            if step.get('pie'):
                image += ('<p style="font-size:13px;color:%s;text-align:center;'
                          'margin:10px 0 0;">%s</p>' % (MUTED, inline(step['pie'])))
        if step.get('tabla'):
            image = table(step['tabla'][0], step['tabla'][1:], step['titulo']) + image
        if step.get('codigo'):
            image = ('<pre style="background:%s;color:#fff;border-radius:10px;padding:14px 16px;'
                     'font-size:13px;overflow-x:auto;margin:10px 0;">%s</pre>'
                     % (INK, esc(step['codigo'].rstrip()))) + image
        tips = ''.join(
            '<li style="margin:0 0 6px;">%s</li>' % inline(t)
            for t in step.get('puntos', []))
        if tips:
            tips = ('<ul style="margin:6px 0 0;padding-left:20px;font-size:15px;'
                    'color:%s;line-height:1.6;">%s</ul>' % (INK, tips))
        out += (
            '<div style="display:flex;gap:18px;margin:0 0 44px;">'
            '<div style="flex:0 0 38px;height:38px;border-radius:50%%;background:%s;'
            'color:#fff;font-weight:800;display:flex;align-items:center;'
            'justify-content:center;font-size:16px;">%d</div>'
            '<div style="flex:1;min-width:0;">'
            '<h3 style="font-size:21px;font-weight:700;color:%s;margin:4px 0 10px;">%s</h3>'
            '%s<div style="font-size:15.5px;color:%s;line-height:1.65;">%s</div>%s%s'
            '</div></div>'
            % (INK, i, INK, esc(step['titulo']), route, INK,
               paragraphs(step.get('texto', '')), tips, image))
    return section(heading(data.get(key + '_titulo', title),
                           data.get(key + '_intro'), eyebrow) + out,
                   anchor=key)


def render_features(data):
    groups = data.get('funcionalidades') or []
    if not groups:
        return ''
    if groups and isinstance(groups[0], str):
        groups = [{'grupo': None, 'items': groups}]
    cols = ''
    for group in groups:
        items = ''.join(
            '<li style="display:flex;gap:10px;margin:0 0 10px;font-size:15px;'
            'color:%s;line-height:1.5;"><span style="color:%s;font-weight:800;">'
            '&#10003;</span><span>%s</span></li>' % (INK, ACCENT, inline(item))
            for item in group['items'])
        title = ('<h3 style="font-size:16px;font-weight:700;color:%s;margin:0 0 14px;">%s</h3>'
                 % (INK, esc(group['grupo']))) if group.get('grupo') else ''
        cols += ('<div style="%s">%s<ul style="list-style:none;margin:0;padding:0;">'
                 '%s</ul></div>' % (CARD, title, items))
    return section(
        heading('Funcionalidades', data.get('funcionalidades_intro'), 'Qué incluye')
        + '<div style="display:grid;grid-template-columns:repeat(auto-fit,'
          'minmax(300px,1fr));gap:18px;">%s</div>' % cols, alt=True,
        anchor='funcionalidades')


def render_examples(data):
    examples = data.get('ejemplos') or []
    if not examples:
        return ''
    out = ''
    for ex in examples:
        body = paragraphs(ex.get('texto', ''))
        if ex.get('tabla'):
            head, *rows = ex['tabla']
            for row in rows:
                if len(row) != len(head):
                    raise FichaError(
                        'tabla «%s»: la fila %r tiene %d celdas y la cabecera %d '
                        '(¿una celda con coma sin comillas?)'
                        % (ex['titulo'], row, len(row), len(head)))
            th = ''.join(
                '<th style="text-align:left;padding:10px 12px;background:%s;color:#fff;'
                'font-size:13px;font-weight:700;white-space:nowrap;">%s</th>'
                % (INK, esc(c)) for c in head)
            trs = ''.join(
                '<tr>%s</tr>' % ''.join(
                    '<td style="padding:9px 12px;border-bottom:1px solid %s;font-size:14px;'
                    'color:%s;background:%s;">%s</td>'
                    % (LINE, INK, '#fff' if r % 2 == 0 else SOFT, inline(c)) for c in row)
                for r, row in enumerate(rows))
            body += ('<div style="overflow-x:auto;border:1px solid %s;border-radius:10px;'
                     'margin:6px 0 14px;"><table style="width:100%%;border-collapse:collapse;">'
                     '<thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>'
                     % (LINE, th, trs))
        if ex.get('codigo'):
            body += ('<pre style="background:%s;color:#e6e9ec;padding:16px 18px;'
                     'border-radius:10px;overflow-x:auto;font-family:%s;font-size:13px;'
                     'line-height:1.6;margin:6px 0 14px;white-space:pre;">%s</pre>'
                     % (INK, MONO, esc(ex['codigo'].rstrip())))
        if ex.get('nota'):
            body += ('<div style="background:%s;border-left:4px solid %s;'
                     'border-radius:0 8px 8px 0;padding:12px 16px;font-size:14.5px;'
                     'color:%s;">%s</div>' % (BRAND_SOFT, BRAND, INK, inline(ex['nota'])))
        out += ('<div style="%smargin:0 0 22px;"><h3 style="font-size:19px;font-weight:700;'
                'color:%s;margin:0 0 12px;">%s</h3><div style="font-size:15.5px;color:%s;'
                'line-height:1.65;">%s</div></div>' % (CARD, INK, esc(ex['titulo']), INK, body))
    return section(heading(data.get('ejemplos_titulo', 'Ejemplos prácticos'),
                           data.get('ejemplos_intro'), 'Casos')
                   + out, anchor='ejemplos')


def render_setup(data, manifest):
    steps = data.get('configuracion') or []
    depends = manifest.get('depends', [])
    names = []
    for dep in depends:
        dep_manifest = manifest_of(dep)
        label = dep_manifest.get('name')
        names.append('<code style="font-family:%s;font-size:13px;background:%s;'
                     'border:1px solid %s;border-radius:4px;padding:2px 6px;'
                     'margin:0 6px 6px 0;display:inline-block;">%s</code>%s'
                     % (MONO, SOFT, LINE, esc(dep),
                        (' <span style="color:%s;font-size:13px;">%s</span>'
                         % (MUTED, esc(label))) if label else ''))
    deps = ('<div style="%s"><h3 style="font-size:16px;font-weight:700;color:%s;'
            'margin:0 0 12px;">Dependencias</h3><div style="line-height:2;">%s</div>'
            '%s</div>'
            % (CARD, INK, '<br/>'.join(names) or 'Ninguna',
               ('<p style="font-size:14px;color:%s;margin:12px 0 0;">%s</p>'
                % (MUTED, inline(data['requisitos_nota'])))
               if data.get('requisitos_nota') else ''))
    items = ''.join(
        '<li style="margin:0 0 12px;padding-left:4px;">%s</li>' % inline(s)
        for s in steps)
    setup = ('<div style="%s"><h3 style="font-size:16px;font-weight:700;color:%s;'
             'margin:0 0 12px;">Puesta en marcha</h3><ol style="margin:0;padding-left:22px;'
             'font-size:15px;color:%s;line-height:1.6;">%s</ol></div>'
             % (CARD, INK, INK, items)) if items else ''
    return section(
        heading('Instalación y configuración', data.get('configuracion_intro'), 'Empezar')
        + '<div style="display:grid;grid-template-columns:repeat(auto-fit,'
          'minmax(320px,1fr));gap:18px;align-items:start;">%s%s</div>' % (setup, deps),
        alt=True, anchor='configuracion')


def render_faq(data):
    faq = data.get('faq') or []
    if not faq:
        return ''
    items = ''.join(
        '<details style="background:#fff;border:1px solid %s;border-radius:10px;'
        'padding:14px 18px;margin:0 0 10px;"><summary style="cursor:pointer;'
        'font-weight:700;font-size:16px;color:%s;">%s</summary>'
        '<div style="font-size:15px;color:%s;line-height:1.65;margin-top:10px;">%s</div>'
        '</details>' % (LINE, INK, esc(q['pregunta']), INK, paragraphs(q['respuesta']))
        for q in faq)
    return section(heading('Preguntas frecuentes', None, 'Dudas') + items, anchor='faq')


def render_releases(data, manifest):
    releases = data.get('novedades') or []
    if not releases:
        return ''
    items = ''
    for i, rel in enumerate(releases):
        changes = ''.join('<li style="margin:0 0 6px;">%s</li>' % inline(c)
                          for c in rel['cambios'])
        version = rel.get('version') or (manifest.get('version') if i == 0 else '')
        items += (
            '<div style="display:flex;gap:18px;margin:0 0 18px;">'
            '<div style="flex:0 0 120px;"><div style="font-weight:800;color:%s;'
            'font-size:15px;">%s</div><div style="font-size:13px;color:%s;">%s</div></div>'
            '<div style="flex:1;%s"><ul style="margin:0;padding-left:18px;font-size:15px;'
            'color:%s;line-height:1.6;">%s</ul></div></div>'
            % (BRAND if i == 0 else INK, esc(version), MUTED, esc(rel.get('fecha', '')),
               CARD, INK, changes))
    return section(heading('Novedades', None, 'Historial') + items, alt=True)


def render_related(data):
    related = data.get('relacionados') or []
    if not related:
        return ''
    cards = ''
    for module in related:
        manifest = manifest_of(module)
        if not manifest:
            continue
        # El ícono del manifiesto (los módulos de la suite usan el nativo de
        # su app, p. ej. /account/static/description/icon.png) o el propio.
        icon_path = manifest.get('icon')
        if not icon_path and (module_dir(module) / 'static' / 'description' / 'icon.png').exists():
            icon_path = '/%s/static/description/icon.png' % module
        icon = ('<img src="%s" alt="" style="width:40px;height:40px;border-radius:8px;'
                'margin-bottom:10px;"/>' % icon_path) if icon_path else ''
        cards += (
            '<a href="/%s/static/description/index.html" target="_blank" rel="noopener" '
            'style="%sdisplay:block;text-decoration:none;">%s'
            '<div style="font-size:15.5px;font-weight:700;color:%s;margin:0 0 6px;">%s</div>'
            '<div style="font-size:13.5px;color:%s;line-height:1.5;">%s</div></a>'
            % (module, CARD, icon, INK, esc(manifest.get('name', module)), MUTED,
               esc(shorten(manifest.get('summary', '')))))
    return section(heading('Módulos relacionados', None, 'Suite AltaBPO')
                   + '<div style="display:grid;grid-template-columns:repeat(auto-fit,'
                     'minmax(240px,1fr));gap:18px;">%s</div>' % cards)


def render_footer(data, manifest, module):
    return (
        '<footer style="background:%s;color:#C9C5E0;padding:34px 0;font-size:13.5px;">'
        '<div style="%s">'
        '<p style="margin:0 0 6px"><strong>%s</strong> · versión %s · %s</p>'
        '<p style="margin:0">%s</p></div></footer>\n'
        % (NAVY_DEEP, WRAP, esc(module), esc(manifest.get('version', '')),
           esc(manifest.get('license', '')),
           inline(data.get('pie', 'Desarrollado por AltaBPO para Odoo 19.'))))


def table(head, rows, where, widths=None):
    """Tabla con cabecera oscura; valida que todas las filas cuadren."""
    for row in rows:
        if len(row) != len(head):
            raise FichaError(
                '%s: la fila %r tiene %d celdas y la cabecera %d '
                '(¿una celda con coma sin comillas?)' % (where, row, len(row), len(head)))
    th = ''.join(
        '<th style="text-align:left;padding:10px 12px;background:%s;color:#fff;'
        'font-size:13px;font-weight:700;%s">%s</th>'
        % (INK, ('width:%s;' % widths[k]) if widths else 'white-space:nowrap;', esc(c))
        for k, c in enumerate(head))
    trs = ''.join(
        '<tr>%s</tr>' % ''.join(
            '<td style="padding:9px 12px;border-bottom:1px solid %s;font-size:14px;'
            'color:%s;background:%s;vertical-align:top;">%s</td>'
            % (LINE, INK, '#fff' if r % 2 == 0 else SOFT, inline(c)) for c in row)
        for r, row in enumerate(rows))
    return ('<div style="overflow-x:auto;border:1px solid %s;border-radius:10px;'
            'margin:6px 0 14px;"><table style="width:100%%;border-collapse:collapse;">'
            '<thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (LINE, th, trs))


def render_index(data):
    """Índice con enlaces a las secciones presentes (las fichas son largas)."""
    entries = [
        ('libros', data.get('libros_titulo', 'Guía de los libros'), data.get('libros')),
        ('flujos', 'Flujo del proceso', data.get('flujos')),
        ('pasos', data.get('pasos_titulo', 'Paso a paso'), data.get('pasos')),
        ('campos', 'Referencia de campos', data.get('campos')),
        ('asientos', 'Asientos contables', data.get('asientos')),
        ('funcionalidades', 'Funcionalidades', data.get('funcionalidades')),
        ('ejemplos', data.get('ejemplos_titulo', 'Ejemplos prácticos'), data.get('ejemplos')),
        ('configuracion', 'Instalación y configuración', True),
        ('faq', 'Preguntas frecuentes', data.get('faq')),
        ('caso', data.get('caso_titulo', 'Caso completo'), data.get('caso')),
    ]
    links = ''.join(
        '<a href="#%s" style="display:inline-block;font-size:14px;font-weight:600;'
        'color:%s;text-decoration:none;background:#fff;border:1px solid %s;'
        'border-radius:999px;padding:7px 14px;margin:0 8px 8px 0;">%s</a>'
        % (anchor, INK, LINE, esc(label)) for anchor, label, present in entries if present)
    sections = [s for s in data.get('pasos') or [] if s.get('seccion')]
    functions = ''
    if sections:
        functions = ('<p style="font-size:13px;font-weight:700;color:%s;margin:14px 0 8px;'
                     'text-transform:uppercase;letter-spacing:.08em;">Funciones cubiertas</p>'
                     '<div>%s</div>' % (MUTED, ''.join(
                         '<span style="%sbackground:%s;color:%s;border:1px solid #D7DEE5;">%s</span>'
                         % (PILL, ACCENT_SOFT, ACCENT, esc(s['seccion'])) for s in sections)))
    return ('<div style="background:%s;border-bottom:1px solid %s;padding:22px 0 14px;">'
            '<div style="%s"><p style="font-size:13px;font-weight:700;color:%s;margin:0 0 10px;'
            'text-transform:uppercase;letter-spacing:.08em;">En esta ficha</p>%s%s</div></div>\n'
            % (SOFT, LINE, WRAP, MUTED, links, functions))


def render_books(data):
    """Guía por libro u obligación: qué es, ficha (norma, periodicidad, origen
    del dato…) y qué revisar. Para módulos que cubren varios libros o
    formatos legales; ``libros_mapa`` añade una tabla resumen al final."""
    books = data.get('libros') or []
    if not books:
        return ''
    out = ''
    for i, book in enumerate(books):
        where = 'libro «%s»' % book['titulo']
        color = ACCENT if i % 2 == 0 else BRAND
        formats = ''.join(
            '<span style="%sbackground:#fff;color:%s;border:1px solid %s;">%s</span>'
            % (PILL, INK, LINE, inline(f)) for f in book.get('formatos', []))
        facts = ''
        for row in book.get('ficha', []):
            if len(row) != 2:
                raise FichaError('%s: cada fila de «ficha» es [aspecto, detalle]; %r'
                                 % (where, row))
            facts += ('<div style="padding:10px 0;border-bottom:1px solid %s;">'
                      '<div style="font-size:12px;font-weight:700;color:%s;'
                      'text-transform:uppercase;letter-spacing:.06em;margin:0 0 3px;">%s</div>'
                      '<div style="font-size:14.5px;color:%s;line-height:1.55;">%s</div></div>'
                      % (LINE, MUTED, esc(row[0]), INK, inline(row[1])))
        if facts:
            facts = ('<div style="background:%s;border:1px solid %s;border-radius:10px;'
                     'padding:6px 18px 4px;">%s</div>' % (SOFT, LINE, facts))
        checks = ''.join(
            '<li style="display:flex;gap:10px;margin:0 0 8px;"><span style="color:%s;'
            'font-weight:800;">&#10003;</span><span>%s</span></li>' % (ACCENT, inline(c))
            for c in book.get('revisar', []))
        if checks:
            checks = ('<p style="font-size:13px;font-weight:700;color:%s;margin:16px 0 8px;'
                      'text-transform:uppercase;letter-spacing:.08em;">Antes de presentar</p>'
                      '<ul style="list-style:none;margin:0;padding:0;font-size:15px;'
                      'color:%s;line-height:1.55;">%s</ul>' % (MUTED, INK, checks))
        note = ('<div style="background:%s;border-left:4px solid %s;border-radius:0 8px 8px 0;'
                'padding:12px 16px;font-size:14.5px;color:%s;margin-top:16px;">%s</div>'
                % (BRAND_SOFT, BRAND, INK, inline(book['nota']))) if book.get('nota') else ''
        out += (
            '<div style="%smargin:0 0 24px;">'
            '<div style="display:flex;gap:16px;align-items:center;margin:0 0 16px;">'
            '<div style="flex:0 0 auto;min-width:56px;height:56px;padding:0 10px;'
            'box-sizing:border-box;border-radius:12px;background:%s;color:#fff;'
            'display:flex;align-items:center;justify-content:center;font-size:20px;'
            'font-weight:800;">%s</div>'
            '<div style="flex:1;min-width:0;"><h3 style="font-size:22px;font-weight:800;'
            'color:%s;margin:0 0 8px;">%s</h3><div style="margin:0 0 -6px;">%s</div></div></div>'
            '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));'
            'gap:24px;align-items:start;">'
            '<div style="font-size:15.5px;color:%s;line-height:1.65;">%s%s</div>%s</div>%s</div>'
            % (CARD, color, esc(book['codigo']), INK, esc(book['titulo']), formats,
               INK, paragraphs(book.get('texto', '')), checks, facts, note))
    if data.get('libros_mapa'):
        head, *rows = data['libros_mapa']
        out += ('<h3 style="font-size:19px;font-weight:700;color:%s;margin:12px 0 8px;">'
                'Mapa de todos los libros PLE</h3>%s'
                % (INK, table(head, rows, 'libros_mapa')))
    return section(heading(data.get('libros_titulo', 'Guía de los libros'),
                           data.get('libros_intro'), 'Libro por libro')
                   + out, anchor='libros')


def render_flows(data):
    flows = data.get('flujos') or []
    if not flows:
        return ''
    out = ''
    for flow in flows:
        out += ('<div style="margin:0 0 34px;">'
                '<h3 style="font-size:20px;font-weight:700;color:%s;margin:0 0 8px;">%s</h3>'
                '<div style="font-size:15.5px;color:%s;line-height:1.65;">%s</div>%s%s</div>'
                % (INK, esc(flow['titulo']), INK, paragraphs(flow.get('texto', '')),
                   figure(diagram_path(flow), flow['titulo'], margin_top=8,
                          shadow='none', width=diagram_width(data['_module'], flow)),
                   ('<p style="font-size:13px;color:%s;text-align:center;margin:10px 0 0;">%s</p>'
                    % (MUTED, inline(flow['pie']))) if flow.get('pie') else ''))
    return section(heading('Flujo del proceso', data.get('flujos_intro'), 'Diagrama')
                   + out, alt=True, anchor='flujos')


def diagram_path(flow):
    return 'diagramas/%s.png' % flow['id']


# diagramas.py dibuja a escala 1,5 para que se vean nítidos.
DIAGRAM_SCALE = 1.5


def diagram_width(module, flow):
    """Ancho en CSS del diagrama: su tamaño real, no el de sus píxeles."""
    from PIL import Image

    path = module_dir(module) / 'static' / 'description' / diagram_path(flow)
    with Image.open(path) as image:
        return int(image.size[0] / DIAGRAM_SCALE)


def render_fields(data):
    groups = data.get('campos') or []
    if not groups:
        return ''
    out = ''
    for group in groups:
        route = ('<div style="display:inline-block;font-size:13px;font-weight:600;color:%s;'
                 'background:%s;border:1px solid #D7DEE5;border-radius:6px;padding:4px 10px;'
                 'margin:0 0 10px;">&#128205; %s</div>'
                 % (ACCENT, ACCENT_SOFT, esc(group['ruta']))) if group.get('ruta') else ''
        out += ('<div style="margin:0 0 26px;"><h3 style="font-size:19px;font-weight:700;'
                'color:%s;margin:0 0 8px;">%s</h3>%s%s%s</div>'
                % (INK, esc(group['grupo']), route,
                   paragraphs(group['texto']) if group.get('texto') else '',
                   table(['Campo', 'Qué hace', 'Por defecto', 'Efecto'], group['campos'],
                         'campos «%s»' % group['grupo'],
                         widths=['20%', '40%', '14%', '26%'])))
    return section(heading('Referencia de campos', data.get('campos_intro'), 'Detalle')
                   + out, anchor='campos')


def parse_amount(value, where):
    """«S/ 1.234,56», «1234.56», 0 o vacío → float."""
    if value in ('', None, '-', '—'):
        return 0.0
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value).replace('S/', '').replace('US$', '').replace('$', '').strip()
    if ',' in text:
        text = text.replace('.', '').replace(',', '.')
    try:
        return float(text)
    except ValueError:
        raise FichaError('%s: importe no numérico %r' % (where, value))


def money(value):
    text = '{:,.2f}'.format(value)
    return 'S/ ' + text.replace(',', 'X').replace('.', ',').replace('X', '.')


def render_entries(data):
    entries = data.get('asientos') or []
    if not entries:
        return ''
    out = ''
    for entry in entries:
        where = 'asiento «%s»' % entry['titulo']
        rows, debit_total, credit_total = [], 0.0, 0.0
        for line in entry['lineas']:
            if len(line) != 4:
                raise FichaError('%s: cada línea es [cuenta, descripción, debe, haber]; %r'
                                 % (where, line))
            account, label, debit, credit = line
            d, c = parse_amount(debit, where), parse_amount(credit, where)
            debit_total += d
            credit_total += c
            rows.append('<tr><td style="padding:8px 12px;border-bottom:1px solid %s;'
                        'font-family:%s;font-size:13.5px;color:%s;white-space:nowrap;">%s</td>'
                        '<td style="padding:8px 12px;border-bottom:1px solid %s;font-size:14px;color:%s;">%s</td>'
                        '<td style="padding:8px 12px;border-bottom:1px solid %s;font-size:14px;'
                        'text-align:right;white-space:nowrap;color:%s;">%s</td>'
                        '<td style="padding:8px 12px;border-bottom:1px solid %s;font-size:14px;'
                        'text-align:right;white-space:nowrap;color:%s;">%s</td></tr>'
                        % (LINE, MONO, INK, esc(account), LINE, INK, inline(label),
                           LINE, INK, money(d) if d else '', LINE, INK, money(c) if c else ''))
        if abs(debit_total - credit_total) > 0.005:
            raise FichaError('%s no cuadra: debe %.2f, haber %.2f'
                             % (where, debit_total, credit_total))
        cell = ('padding:9px 12px;background:%s;color:#fff;font-size:13px;font-weight:700;'
                % INK)
        body = (
            '<div style="overflow-x:auto;border:1px solid %s;border-radius:10px;margin:8px 0 12px;">'
            '<table style="width:100%%;border-collapse:collapse;"><thead><tr>'
            '<th style="%stext-align:left;">Cuenta</th><th style="%stext-align:left;">Descripción</th>'
            '<th style="%stext-align:right;">Debe</th><th style="%stext-align:right;">Haber</th>'
            '</tr></thead><tbody>%s<tr>'
            '<td colspan="2" style="padding:9px 12px;font-weight:700;font-size:14px;background:%s;">Total</td>'
            '<td style="padding:9px 12px;font-weight:700;font-size:14px;text-align:right;background:%s;">%s</td>'
            '<td style="padding:9px 12px;font-weight:700;font-size:14px;text-align:right;background:%s;">%s</td>'
            '</tr></tbody></table></div>'
            % (LINE, cell, cell, cell, cell, ''.join(rows), SOFT, SOFT, money(debit_total),
               SOFT, money(credit_total)))
        meta = ''
        if entry.get('referencia'):
            meta = ('<span style="%sbackground:%s;color:%s;border:1px solid %s;font-family:%s;">%s</span>'
                    % (PILL, SOFT, INK, LINE, MONO, esc(entry['referencia'])))
        out += ('<div style="%smargin:0 0 22px;"><div style="display:flex;flex-wrap:wrap;'
                'align-items:center;justify-content:space-between;gap:8px;">'
                '<h3 style="font-size:19px;font-weight:700;color:%s;margin:0;">%s</h3>%s</div>'
                '<div style="font-size:15px;color:%s;line-height:1.6;margin-top:8px;">%s</div>%s%s</div>'
                % (CARD, INK, esc(entry['titulo']), meta, INK,
                   paragraphs(entry.get('texto', '')), body,
                   ('<div style="background:%s;border-left:4px solid %s;border-radius:0 8px 8px 0;'
                    'padding:10px 14px;font-size:14px;color:%s;">%s</div>'
                    % (BRAND_SOFT, BRAND, INK, inline(entry['nota']))) if entry.get('nota') else ''))
    return section(heading('Asientos contables', data.get('asientos_intro'), 'Contabilidad')
                   + out, alt=True, anchor='asientos')


def render(module, data):
    manifest = manifest_of(module)
    data = dict(data, _module=module)
    body = (render_topbar(data, manifest, module)
            + render_hero(data, manifest)
            + render_index(data)
            + render_highlights(data)
            + render_problem(data)
            + render_books(data)
            + render_flows(data)
            + render_steps(data)
            + render_fields(data)
            + render_entries(data)
            + render_features(data)
            + render_examples(data)
            + render_setup(data, manifest)
            + render_faq(data)
            + render_releases(data, manifest)
            + render_steps(data, 'caso', 'Caso completo', 'Ejemplo')
            + render_related(data)
            + render_footer(data, manifest, module))
    return (
        '<!DOCTYPE html>\n<html lang="es">\n<head>\n'
        '<meta charset="utf-8"/>\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1"/>\n'
        '<title>%s</title>\n%s</head>\n'
        '<body style="margin:0;font-family:%s;color:%s;background:#fff;line-height:1.55;">\n'
        '%s</body>\n</html>\n' % (esc(data['titulo']), FONT_LINK, FONT, INK,
                                  scale_fonts(body)))


def build(module, check=False):
    source = SRC / ('%s.yml' % module)
    data = yaml.safe_load(source.read_text(encoding='utf-8'))
    manifest = manifest_of(module)
    target = module_dir(module) / 'static' / 'description' / 'index.html'
    _check_diagrams(module, data)
    content = render(module, data)
    content = fichas.sync_footer(
        fichas.add_link(fichas.encode(content), module), module, manifest)
    _check_diagrams(module, data)
    missing = [
        img for img in _images(data)
        if not (module_dir(module) / 'static' / 'description' / img).exists()]
    if missing:
        raise SystemExit('%s: faltan imágenes %s' % (module, missing))
    current = target.read_text(encoding='utf-8') if target.exists() else ''
    if content == current:
        return False
    if not check:
        target.write_text(content, encoding='utf-8')
    return True


def _images(data):
    images = [data['portada']] if data.get('portada') else []
    images += [s['imagen'] for key in ('pasos', 'caso')
               for s in data.get(key) or [] if s.get('imagen')]
    images += [diagram_path(f) for f in data.get('flujos') or []]
    return images


def _check_diagrams(module, data):
    """Cada diagrama debe estar dibujado desde el texto Mermaid actual."""
    base = module_dir(module) / 'static' / 'description'
    for flow in data.get('flujos') or []:
        source = base / ('diagramas/%s.mmd' % flow['id'])
        if not source.exists() or source.read_text(encoding='utf-8') != flow['mermaid']:
            raise FichaError(
                'el diagrama «%s» no está dibujado o cambió: ejecute '
                'docs/fichas/diagramas.py %s' % (flow['id'], module))


def main(argv):
    check = '--check' in argv
    modules = [a for a in argv if not a.startswith('--')] or sorted(
        p.stem for p in SRC.glob('*.yml'))
    changed = []
    for module in modules:
        try:
            if build(module, check=check):
                changed.append(module)
        except (FichaError, yaml.YAMLError) as error:
            raise SystemExit('%s: %s' % (module, error))
    for module in changed:
        print('%s %s' % ('desfasada' if check else 'generada', module))
    print('%d de %d fichas %s' % (len(changed), len(modules),
                                  'desfasadas' if check else 'generadas'))
    return 1 if check and changed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
