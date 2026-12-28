# -*- coding: utf-8 -*-
{
    'name': 'Gantt de Proyectos — Base (AL)',
    'summary': 'Capa de datos, mapeo de campos, seguridad y librería Gantt '
               'compartidas por las interfaces de Gantt (backend y website).',
    'description': """
Gantt de Proyectos — Módulo base
================================
Módulo *sin interfaz de usuario*: contiene todo lo que comparten las dos UIs de
la suite (``al_project_gantt_backend`` y ``al_project_gantt_website``).

* **Capa de datos única** (``al.gantt.data``, expuesta como
  ``project.project.get_gantt_data()``): devuelve proyectos, tareas,
  dependencias e hitos ya normalizados, en un formato **neutral** respecto de la
  librería de renderizado. Es el único punto de acceso a datos: ninguna UI
  consulta el ORM por su cuenta.
* **Mapeo de campos configurable** (``al.gantt.field.map``): detecta si la
  instancia tiene fechas de planificación (``planned_date_begin``, que aporta
  ``project_enterprise``) o solo ``date_deadline``, y permite sobreescribir la
  detección con el parámetro de sistema ``al_gantt.field_map`` (JSON).
* **Dependencias con tipo y desfase** (``al.gantt.link``): fin a comienzo,
  comienzo a comienzo, fin a fin y comienzo a fin, con días de espera o de
  traslape, en sincronía con «Bloqueada por» de Odoo.
* **Colores por estado configurables** (``al.gantt.state.color``), por compañía
  o globales — nada de colores incrustados en el código.
* **Seguridad centralizada**: grupos «Usuario/Administrador de Gantt», ACL y
  reglas de registro de los modelos propios. La visibilidad de proyectos y
  tareas se apoya en las reglas nativas de ``project`` (se lee **sin**
  ``sudo()``), en lugar de duplicarlas.
* **Librería dhtmlxGantt 10.0.1 (MIT)** vendorizada en ``static/lib/`` y
  **adaptador JS** compartido que traduce el formato neutral al de la librería.
  El base no declara la librería en ningún *bundle*: cada UI la carga de forma
  perezosa al montar su vista.

Escritura (``apply_gantt_changes``): mover, crear, borrar y enlazar tareas con
los permisos reales de cada una; ruta crítica, líneas base y exportación a Excel
y PDF.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    # Ícono nativo de la app a la que pertenece (como las l10n de Odoo).
    'icon': '/al_project_gantt_base/static/description/icon.png',
    'version': '20261228.4',
    'license': 'OPL-1',
    'depends': [
        'project',
        # Formato común de los documentos impresos (encabezado, pie y estilos).
        'al_report_base',
    ],
    'data': [
        'security/gantt_groups.xml',
        'security/ir.model.access.csv',
        'security/gantt_rules.xml',
        'data/gantt_state_color_data.xml',
        'report/gantt_report.xml',
        'report/gantt_report_templates.xml',
        'views/gantt_state_color_views.xml',
        'views/project_task_views.xml',
        'wizards/project_download_wizard_views.xml',
    ],
    'external_dependencies': {
        # Exportación a Excel (viene con los requisitos de Odoo).
        'python': ['xlsxwriter'],
    },
    'assets': {
        'web.assets_backend': [
            'al_project_gantt_base/static/src/fields/signed_integer_field.js',
            'al_project_gantt_base/static/src/project_download.js',
        ],
    },
    'post_init_hook': '_post_init_hook',
    'installable': True,
    'application': False,
}
