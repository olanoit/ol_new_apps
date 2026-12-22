# -*- coding: utf-8 -*-
"""Notación de predecesoras de MS Project: ``20FC+12; 23CC``."""
import re

from .schedule_engine import FF, FS, SF, SS

#: Siglas de Project en español y en inglés.
LINK_CODES = {'FC': FS, 'CC': SS, 'FF': FF, 'CF': SF, 'FS': FS, 'SS': SS, 'SF': SF}
ITEM = re.compile(
    r'^(\d{1,9})\s*(FC|CC|FF|CF|FS|SS|SF)?\s*(?:([+-])\s*(\d{1,4})\s*(?:d|d[ií]as?)?\.?)?$',
    re.IGNORECASE)


class NotationError(ValueError):
    """``args[0]`` es la parte que no se entiende."""


def parse_predecessors(text):
    """``[(número, tipo, desfase)]`` en el orden en que se escribieron."""
    result = []
    for part in re.split(r'[;,]', text or ''):
        part = part.strip()
        if not part:
            continue
        match = ITEM.match(part)
        if not match:
            raise NotationError(part)
        number, kind, sign, lag = match.groups()
        result.append((int(number), LINK_CODES[(kind or 'FC').upper()],
                       int(lag or 0) * (-1 if sign == '-' else 1)))
    return result
