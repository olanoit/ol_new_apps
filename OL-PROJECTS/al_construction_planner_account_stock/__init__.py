# -*- coding: utf-8 -*-
from . import models
from . import wizards


def post_init_hook(env):
    """Paquete 10, CR-92: con «Requerimientos de obra» instalado, el nivel de
    gerencia del consumo es de la gerencia de operaciones."""
    tier = env.ref('al_construction_planner_account_stock.tier_consumption_management',
                   raise_if_not_found=False)
    operations = env.ref('al_construction_material_request.group_construction_operations_manager',
                         raise_if_not_found=False)
    head = env.ref('al_construction_planner.group_planner_project_head', raise_if_not_found=False)
    if tier and operations and tier.reviewer_group_id == head:
        tier.reviewer_group_id = operations
