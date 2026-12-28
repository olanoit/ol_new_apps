# -*- coding: utf-8 -*-
from . import controllers
from . import models
from . import tools
from . import wizards
from .hooks import create_missing_links


def _post_init_hook(env):
    create_missing_links(env)
