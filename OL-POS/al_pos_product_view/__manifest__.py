# -*- coding: utf-8 -*-
{
    'name': 'TPV - Catálogo de productos: filtro por etiquetas y vista lista (AL)',
    'summary': 'Chips de filtro por etiqueta de producto sobre el catálogo '
               'del TPV y conmutador cuadrícula/lista con filas compactas, '
               'popup de información enriquecido y preferencia por cajero.',
    'description': """
Catálogo de productos del TPV: filtro por etiquetas y vista lista
==================================================================
Unificación en un solo módulo de dos funcionalidades (originalmente los
módulos ``mblz_pos_filter_products_by_active_ingredient`` y
``mblz_pos_product_switch_view``), usando las **etiquetas de producto
estándar** (``product.tag``) en lugar del modelo de principios activos —
sin dependencias externas.

**Filtro por etiquetas**

* Fila de **chips** (uno por etiqueta usada por algún producto cargado)
  sobre la grilla de productos, debajo del selector de categorías.
  Selección múltiple con semántica OR y botón *Limpiar*.
* Convive con la búsqueda por texto, las categorías y el modo "Agrupar
  por categoría"; se engancha antes del tope de 100 productos visibles.
* **Botón de recarga** para traer cambios del backend (nuevas,
  renombradas, recoloreadas, eliminadas) sin salir de la sesión.
* Campo **"Mostrar en la barra de filtros del TPV"** por etiqueta para
  acotar los chips visibles, con edición masiva en lista.
* Casilla de activación por caja en los ajustes del TPV (activada por
  defecto) y **etiquetas de ejemplo** (Bebidas, Textil, Abarrotes,
  Servicios, Promoción) en las bases con datos de demostración.

**Conmutador de vista cuadrícula/lista**

* Botón sobre el catálogo para alternar entre las tarjetas nativas y
  una **vista de lista compacta**: miniatura, nombre, SKU, código de
  barras, etiquetas, stock disponible, cantidad en carrito y precio con
  impuestos según ``iface_tax_included``.
* Botón de información en filas y tarjetas que abre el
  **ProductInfoPopup reorganizado**: banner superior de stock por
  bodega, productos opcionales como tarjetas y panel "Información
  General" en dos columnas.
* Vista por defecto configurable por TPV y **preferencia persistente
  por cajero** (cascada usuario → configuración → cuadrícula),
  editable también desde las preferencias del usuario.

**Stock y filtros del catálogo**

* **Stock al día** de la ubicación de la caja en filas y tarjetas
  (badge verde o rojo), refrescado al buscar, al cambiar de categoría o
  de vista y al añadir un producto, con botón *Actualizar stock*.
* Desplegable **Filtros** con la disponibilidad de stock (todos, con
  stock, sin stock) y **facetas** de los filtros aplicados (stock y
  etiquetas) que se quitan con un clic; los productos que el filtro
  necesita y la caja no había cargado se traen del servidor.
* Desglose de la tarifa bajo el precio de la lista (descuento o
  recargo sobre el precio de venta) y precio correcto con reglas de
  tarifa por variante.
* Tarjetas de inventario por almacén en la ficha del producto.
* Opción por caja para **limpiar la búsqueda al añadir** un producto.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-POS/Apps',
    # Ícono nativo de la app a la que pertenece (como las l10n de Odoo).
    'icon': '/al_pos_product_view/static/description/icon.png',
    'version': '20261027.9',
    'license': 'OPL-1',
    # `stock` ya viene transitivamente vía point_of_sale ->
    # stock_account -> stock; se declara explícito porque
    # models/product_template.py usa `qty_available` directamente.
    'depends': [
        'point_of_sale',
        'pos_stock',
        'stock',
    ],
    'data': [
        'views/product_tag_views.xml',
        'views/res_config_settings_views.xml',
        'views/res_users_views.xml',
    ],
    # Etiquetas de ejemplo solo en bases con datos de demostración (las
    # instalaciones previas las conservan: son noupdate).
    'demo': [
        'data/product_tag_data.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            # --- Filtro por etiquetas ---
            'al_pos_product_view/static/src/tag_filter/scss/tag_selector.scss',
            # El patch del PosStore va primero: los componentes de abajo
            # leen su nuevo estado/helpers.
            'al_pos_product_view/static/src/tag_filter/overrides/pos_store_patch.js',
            'al_pos_product_view/static/src/tag_filter/components/tag_selector/tag_selector.js',
            'al_pos_product_view/static/src/tag_filter/components/tag_selector/tag_selector.xml',
            'al_pos_product_view/static/src/tag_filter/overrides/product_screen/product_screen_patch.js',
            'al_pos_product_view/static/src/tag_filter/overrides/product_screen/product_screen_patch.xml',
            # --- Conmutador de vista cuadrícula/lista ---
            'al_pos_product_view/static/src/switch_view/scss/product_list_view.scss',
            'al_pos_product_view/static/src/switch_view/utils/product_price.js',
            'al_pos_product_view/static/src/switch_view/utils/stock_badge.js',
            # Stock en vivo y filtro de stock (antes que los componentes que
            # leen su estado).
            'al_pos_product_view/static/src/switch_view/overrides/pos_store/pos_store.js',
            'al_pos_product_view/static/src/switch_view/components/product_list_row/product_list_row.js',
            'al_pos_product_view/static/src/switch_view/components/product_list_row/product_list_row.xml',
            'al_pos_product_view/static/src/switch_view/components/catalog_filter/catalog_filter.scss',
            'al_pos_product_view/static/src/switch_view/components/catalog_filter/catalog_filter.js',
            'al_pos_product_view/static/src/switch_view/components/catalog_filter/catalog_filter.xml',
            'al_pos_product_view/static/src/switch_view/overrides/product_screen/product_screen.js',
            'al_pos_product_view/static/src/switch_view/overrides/product_screen/product_screen.xml',
            'al_pos_product_view/static/src/switch_view/overrides/product_card/product_card.scss',
            'al_pos_product_view/static/src/switch_view/overrides/product_card/product_card.js',
            'al_pos_product_view/static/src/switch_view/overrides/product_card/product_card.xml',
            'al_pos_product_view/static/src/switch_view/overrides/product_info_popup/product_info_popup.scss',
            'al_pos_product_view/static/src/switch_view/overrides/product_info_popup/product_info_popup.js',
            'al_pos_product_view/static/src/switch_view/overrides/product_info_popup/product_info_popup.xml',
        ],
        # Los tours se cargan con `start_tour()` en HttpCase; viven en el
        # bundle genérico `web.assets_tests`, NO en el bundle del TPV.
        # Modo oscuro del TPV (cookie pos_color_scheme=dark).
        'point_of_sale.assets_prod_dark': [
            'al_pos_product_view/static/src/switch_view/scss/product_view.dark.scss',
        ],
        'web.assets_tests': [
            'al_pos_product_view/static/tests/tours/**/*',
        ],
    },
    'installable': True,
    'application': False,
}
