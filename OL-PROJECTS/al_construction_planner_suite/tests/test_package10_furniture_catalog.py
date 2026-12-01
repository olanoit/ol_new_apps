# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-84, punto 15: con la función «Catálogo de
partidas» encendida, mobiliario no cambia. Se repiten las pruebas del Rubro
(paquetes 1.16 y 1.24) con la función encendida."""
from odoo.tests import tagged

from .test_package_116_stage2b import TestPackage116Stage2b, TestPackage116Stage2bFurniture
from .test_package_124 import TestPackage124

FEATURE = 'al_construction_planner.group_planner_feature_partida_catalog'


class CatalogOn:

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref('base.group_user').sudo()._apply_group(cls.env.ref(FEATURE))
        assert cls.env['construction.partida']._construction_catalog_active()


@tagged('post_install', '-at_install')
class TestPackage10Furniture116WithCatalog(CatalogOn, TestPackage116Stage2b):
    pass


@tagged('post_install', '-at_install')
class TestPackage10Furniture116bWithCatalog(CatalogOn, TestPackage116Stage2bFurniture):
    pass


@tagged('post_install', '-at_install')
class TestPackage10Furniture124WithCatalog(CatalogOn, TestPackage124):
    pass
