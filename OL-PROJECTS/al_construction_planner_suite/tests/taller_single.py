# -*- coding: utf-8 -*-
"""ZZ-TALLER armado desde Project (paquete 30, anexo A): las partidas del
presupuesto, sus actividades y las fechas que le tocan a cada una."""
from datetime import date

#: ítem | partida | N° de Project | inicio | fin
PARTIDAS = """
01.01.01|Movilización de equipos y materiales|5|1307|1307
01.01.02|Instalación eléctrica e iluminación provisional|6|1307|1307
01.01.03|Limpieza permanente de obra|12|1307|1308
01.01.04|Limpieza final de obra|13|1108|1308
01.02.01|Demolición de tabiquería de drywall|8|1307|1707
01.02.02|Acarreo y eliminación de desmonte|10,11|1307|1308
01.02.03|Picado y resane de piso para tuberías|15,16|1407|1707
02.01.01|Sobrelosa de concreto de 10 cm|20|2007|2107
02.01.02|Sardinel de concreto para base de tabique|23|2107|2107
02.02.01|Nivelado de piso|21|2107|2107
02.03.01|Tabique de drywall|28,29,30|2207|2707
02.04.01|Resane de muros y cielo raso|17,18|1607|1707
02.04.02|Pintura epóxica en piso|24|1308|1408
02.04.03|Pintura en muros interiores|34|2707|1408
02.04.04|Pintura en cielo raso|35|2707|1408
02.05.01|Anaquel metálico 3.25 x 2.40 m|39|1208|1208
02.06.01|Mantenimiento de puertas existentes|38,40|1008|1208
03.01.01|Red de agua fría|45,46|1507|2207
03.01.02|Válvula de agua de 1 pulgada|47|2207|2207
03.01.03|Red de desagüe de 2 pulgadas|49,50,52|1507|2407
03.01.04|Sumidero de bronce de 2 pulgadas|51|2407|2407
03.02.01|Salida de ventilación de 2 pulgadas|54,55|1507|2107
03.03.01|Lavadero|40|1008|1208
03.04.01|Prueba hidrostática de agua|57|2207|2207
03.04.02|Prueba de estanqueidad de desagüe|59|2407|2707
04.01.01|Salida de interruptor|76|2207|2707
04.01.02|Salida de tomacorriente|77,78|1507|1707
04.02.01|Tubería conduit de 3/4 de pulgada|70|1707|2707
04.03.01|Alimentador del tablero|71|0408|0508
04.03.02|Cableado de circuitos|73|3007|0308
04.04.01|Tablero general|63|0308|1008
04.05.01|Tomacorriente bipolar|80|1208|1308
04.05.02|Tomacorriente schuko|81|1208|1308
04.06.01|Instalación de luminarias de emergencia|82|1008|1108
04.06.02|Instalación de luminarias|83|1008|1108
04.07.01|Pruebas eléctricas|97|1008|1008
05.01.01|Salida para dispositivo de detección|87,88,89,90,91|1707|2407
05.02.01|Instalación de dispositivos de detección|93|0308|1008
"""


def day(text):
    return date(2026, int(text[2:]), int(text[:2]))


def partidas():
    """[(ítem, nombre, [N° de Project], inicio, fin)]"""
    rows = [line.split('|') for line in PARTIDAS.strip().splitlines()]
    return [(item, name, [int(n) for n in numbers.split(',')], day(start), day(end))
            for item, name, numbers, start, end in rows]


def passage():
    """``{N° de Project: [ítem]}``, como lo deja «Pasar a la cotización»."""
    result = {}
    for item, _name, numbers, _start, _end in partidas():
        for number in numbers:
            result.setdefault(number, []).append(item)
    return result
