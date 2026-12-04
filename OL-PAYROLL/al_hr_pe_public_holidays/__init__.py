# -*- coding: utf-8 -*-
from . import models


def post_init_hook(env):
    """Aplica de inmediato los feriados del año en curso y del siguiente:
    el cron recién corre el 2 de enero y el año de la instalación quedaba
    sin feriados."""
    env["pe.public.holiday"]._apply_yearly_holidays_safely()
