# -*- coding: utf-8 -*-
"""Fórmulas corregidas por la auditoría de planillas (27/09/2026).

Las reglas salariales van en datos ``noupdate``: actualizar el módulo no
corrige las bases ya instaladas. ``hr.salary.rule._l10n_pe_sync_formulas``
reescribe, por xmlid, solo las reglas cuya fórmula sigue IGUAL a alguna
de las entregadas antes (una fórmula ajustada a mano se respeta y se avisa
en el log). Es idempotente: lo llama la migración y también un
``<function>`` de datos en cada actualización, para cubrir bases que ya
estaban en la versión nueva cuando se amplió la lista de variantes.
"""

# xmlid -> (fórmula entregada antes, fórmula nueva). La «antes» puede ser
# una tupla con todas las variantes entregadas en versiones anteriores.
L10N_PE_AUDIT_RULES = {
    'salary_rule_FER': (
        "result = worked_days['FER'].number_of_days * (version.wage/30)",
        "# Feriado o descanso semanal LABORADO (D.Leg. 713 arts. 3-4 y 9): la\n# remuneración del día de descanso ya va en el sueldo (DOM); la labor se\n# paga ADEMÁS con una sobretasa del 100 %, es decir, doble.\nresult = worked_days['FER'].number_of_days * (version.wage/30) * 2",
    ),
    'salary_rule_AF': ((
        # Antes de los derechohabientes (bases que nunca recibieron esa
        # versión de la fórmula: el dato va en noupdate).
        "if version.children > 0 and version.l10n_pe_labor_regime != 'fourth-fifth':\n    if worked_days['DVAC'].number_of_days ==30 or worked_days['SENF'].number_of_days ==30 or worked_days['SMAR'].number_of_days ==30:\n        result=0\n    else:\n        result = payslip.family_allowance\nelse:\n    result = 0",
        "if payslip.l10n_pe_family_allowance_ok and version.l10n_pe_labor_regime != 'fourth-fifth':\n    if worked_days['DVAC'].number_of_days ==30 or worked_days['SENF'].number_of_days ==30 or worked_days['SMAR'].number_of_days ==30:\n        result=0\n    else:\n        result = payslip.family_allowance\nelse:\n    result = 0"),
        "# Ley 25129: no alcanza a los practicantes (modalidades formativas, Ley\n# 28518), que perciben una subvención y no una remuneración.\nif payslip.l10n_pe_family_allowance_ok and version.l10n_pe_labor_regime != 'practicante':\n    if worked_days['DVAC'].number_of_days ==30 or worked_days['SENF'].number_of_days ==30 or worked_days['SMAR'].number_of_days ==30:\n        result=0\n    else:\n        result = payslip.family_allowance\nelse:\n    result = 0",
    ),
    'salary_rule_ONP': (
        "if payslip.membership_id.name == 'ONP':\n    result = round((payslip.l10n_pe_retirement_fund/100) * AONP, 2)\nelse:\n    result = 0",
        '# SNP: afiliación que no es AFP (ONP; «sin régimen» tiene tasa 0). Por\n# flag y tasas, nunca por el nombre de la entidad.\nif payslip.membership_id and not payslip.membership_id.is_afp:\n    result = round((payslip.l10n_pe_retirement_fund/100) * AONP, 2)\nelse:\n    result = 0',
    ),
    'salary_rule_A_JUB': (
        "if payslip.membership_id.name == 'ONP':\n    result = 0\nelif payslip.membership_id.name == 'AFP HABITAT':\n    result = round((payslip.l10n_pe_retirement_fund/100) * AAFP, 2)\nelif payslip.membership_id.name == 'AFP INTEGRA':\n    result = round((payslip.l10n_pe_retirement_fund/100) * AAFP, 2)\nelif payslip.membership_id.name == 'AFP PRIMA':\n    result = round((payslip.l10n_pe_retirement_fund/100) * AAFP, 2)\nelif payslip.membership_id.name == 'AFP PROFUTURO':\n    result = round((payslip.l10n_pe_retirement_fund/100) * AAFP, 2)\nelif payslip.membership_id.name == 'JUB. PROFUTURO TRÁNSITO':\n    result = round((payslip.l10n_pe_retirement_fund/100) * AAFP, 2)\nelif payslip.membership_id.name == 'SIN RÉGIMEN':\n    result = 0\nelse:\n    result = 0",
        'if payslip.membership_id.is_afp:\n    result = round((payslip.l10n_pe_retirement_fund/100) * AAFP, 2)\nelse:\n    result = 0',
    ),
    'salary_rule_COMFI': (
        "if version.l10n_pe_commission_type == 'flow':\n    if payslip.membership_id.name == 'ONP':\n        result = 0\n    elif payslip.membership_id.name == 'AFP HABITAT':\n        result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\n    elif payslip.membership_id.name == 'AFP INTEGRA':\n        result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\n    elif payslip.membership_id.name == 'AFP PRIMA':\n        result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\n    elif payslip.membership_id.name == 'AFP PROFUTURO':\n        result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\n    elif payslip.membership_id.name == 'JUB. PROFUTURO TRÁNSITO':\n        result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\n    else:\n        result = 0\nelse:\n    result = 0",
        "if version.l10n_pe_commission_type == 'flow' and payslip.membership_id.is_afp:\n    result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\nelse:\n    result = 0",
    ),
    'salary_rule_COMMIX': (
        "if version.l10n_pe_commission_type == 'mixed':\n    if payslip.membership_id.name == 'ONP':\n        result = 0\n    elif payslip.membership_id.name == 'AFP HABITAT':\n        result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\n    elif payslip.membership_id.name == 'AFP INTEGRA':\n        result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\n    elif payslip.membership_id.name == 'AFP PRIMA':\n        result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\n    elif payslip.membership_id.name == 'AFP PROFUTURO':\n        result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\n    elif payslip.membership_id.name == 'JUB. PROFUTURO TRÁNSITO':\n        result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\n    else:\n        result = 0\nelse:\n    result = 0",
        "if version.l10n_pe_commission_type == 'mixed' and payslip.membership_id.is_afp:\n    result = round((payslip.l10n_pe_commission/100) * AAFP, 2)\nelse:\n    result = 0",
    ),
    'salary_rule_SEGI': (
        "if version.l10n_pe_is_older:\n    result = 0\nelse:\n    if payslip.membership_id.name == 'ONP':\n        result = 0\n    elif payslip.membership_id.name in ('AFP HABITAT', 'AFP INTEGRA', 'AFP PRIMA', 'AFP PROFUTURO'):\n        if AAFP < payslip.l10n_pe_insurable_remuneration:\n            result = round((payslip.l10n_pe_prima_insurance/100) * AAFP, 2)\n        else:\n            result = round((payslip.l10n_pe_prima_insurance/100) * payslip.l10n_pe_insurable_remuneration, 2)\n    elif payslip.membership_id.name == 'JUB. PROFUTURO TRÁNSITO':\n        result = 0\n    else:\n        result = 0",
        '# Prima de seguro sobre el afecto, con el tope asegurable de la SBS. Los\n# mayores de 65 no la pagan; las entidades sin prima (p. ej. jubilado en\n# tránsito) tienen tasa 0.\nif version.l10n_pe_is_older or not payslip.membership_id.is_afp:\n    result = 0\nelif AAFP < payslip.l10n_pe_insurable_remuneration:\n    result = round((payslip.l10n_pe_prima_insurance/100) * AAFP, 2)\nelse:\n    result = round((payslip.l10n_pe_prima_insurance/100) * payslip.l10n_pe_insurable_remuneration, 2)',
    ),
    'salary_rule_ESSALUD': (
        "if version.l10n_pe_labor_regime not in ('fourth-fifth', 'practicante'):\n    if version.social_insurance_id.name == 'EPS':\n        result = AESSALUD * version.social_insurance_id.percent/100\n    else:\n        if AESSALUD > payslip.rmv:\n            result = AESSALUD * 0.09\n        else:\n            result = payslip.rmv * 0.09\nelse:\n    result = 0",
        "if version.l10n_pe_labor_regime != 'practicante':\n    if version.social_insurance_id.name == 'EPS':\n        result = AESSALUD * version.social_insurance_id.percent/100\n    else:\n        if AESSALUD > payslip.rmv:\n            result = AESSALUD * 0.09\n        else:\n            result = payslip.rmv * 0.09\nelse:\n    result = 0",
    ),
    'salary_rule_NETVACA': (
        'net_vac = VAC+VATRU-((TAT-QUINTA) * VACAFE)\nif net_rem < 0:\n    result = net_vac + net_rem\nelse:\n    result = (net_vac - ADE_VAC) if abs(net_vac - ADE_VAC) >0.1 else 0',
        '# El neto de remuneraciones SIN el tope en cero de NETREMU se recalcula\n# aquí: antes se leía la variable local de otra regla.\nnet_rem = TINGR-TDESN-VAC-VATRU-GRA_TRU-BON9_TRU-CTS_TRU-((TAT-QUINTA) * REMAFE)-QUINTA+ADE_VAC\nnet_vac = VAC+VATRU-((TAT-QUINTA) * VACAFE)\nif net_rem < 0:\n    result = net_vac + net_rem\nelse:\n    result = (net_vac - ADE_VAC) if abs(net_vac - ADE_VAC) >0.1 else 0',
    ),
    # Auditoría del 07/10/2026: la excepción J (pensionista por jubilación,
    # AFPnet) tampoco aporta, como la I (invalidez).
    'salary_rule_AAFP': (
        "if version.l10n_pe_exception in ('I','O'):\n    result=0\nelse:\n    result = BAS_M+AF+TOT_EXT+BONR+SMAR+SENF+COMP_VAC+VAC+VATRU+COMI",
        "if version.l10n_pe_exception in ('I','J','O'):\n    result=0\nelse:\n    result = BAS_M+AF+TOT_EXT+BONR+SMAR+SENF+COMP_VAC+VAC+VATRU+COMI",
    ),
}


L10N_PE_EXTRA_HOURS_TYPES = ('wd_HE25', 'wd_HE35', 'wd_HE100')

# Reglas que suman en el coste del empleado (campo nativo ``employer_cost``,
# «Costo total» del lote, y su tablero): el total de ingresos más los aportes
# del empleador. Solo con los aportes, el costo salía menor que el neto.
L10N_PE_EMPLOYER_COST_RULES = (
    'salary_rule_TINGR', 'salary_rule_ESSALUD', 'salary_rule_EPS225', 'salary_rule_SVLEY',
    'salary_rule_SCTRS', 'salary_rule_SCTRP')


# ----------------------------------------------------------------------
# Auditoría del 07/10/2026: se encadenan sobre la fórmula vigente.
# ----------------------------------------------------------------------
def _chain(xmlid, transform):
    """Nueva fórmula a partir de la vigente; la vigente pasa a «antes»."""
    old, current = L10N_PE_AUDIT_RULES[xmlid]
    old = old if isinstance(old, tuple) else (old,)
    L10N_PE_AUDIT_RULES[xmlid] = (old + (current,), transform(current))


# D.Leg. 713, art. 15: la remuneración vacacional es la ordinaria, que
# incluye la asignación familiar; con 30 días de vacaciones se perdía.
_chain('salary_rule_AF', lambda code: code.replace(
    "worked_days['DVAC'].number_of_days ==30 or ", ''))
# La edad se mide al cierre del periodo de la boleta, no a la fecha de la
# versión del contrato.
_chain('salary_rule_SEGI', lambda code: code.replace(
    'version.l10n_pe_is_older', 'payslip.l10n_pe_is_older'))
# EsSalud con EPS: también con la base mínima de la RMV (D.S. 009-97-SA, art. 6).
_chain('salary_rule_ESSALUD', lambda code: code.replace(
    "        result = AESSALUD * version.social_insurance_id.percent/100",
    "        # base mínima: la RMV (D.S. 009-97-SA, art. 6), también con EPS\n"
    "        result = max(AESSALUD, payslip.rmv) * version.social_insurance_id.percent/100"))
L10N_PE_AUDIT_RULES['salary_rule_EPS225'] = (
    "if version.social_insurance_id.name == 'EPS':\n    result = AESSALUD * 0.0225\nelse:\n    result = 0",
    "if version.social_insurance_id.name == 'EPS':\n    # base mínima: la RMV (D.S. 009-97-SA, art. 6)\n"
    "    result = max(AESSALUD, payslip.rmv) * 0.0225\nelse:\n    result = 0",
)
# Sobretasa nocturna mínima (D.S. 007-2002-TR, art. 8): entra en el básico
# del mes para que la tomen todas las bases afectas.
L10N_PE_AUDIT_RULES['salary_rule_BAS_M'] = (
    "result = BAS + FER - FAL - TAR + DMED + DPAT + LCGH - LSGH",
    "result = BAS + FER + NOCT - FAL - TAR + DMED + DPAT + LCGH - LSGH",
)
# La indemnización (input INDEM: vacacional, despido…) salía en la boleta
# pero no llegaba al neto: el total de ingresos no la sumaba.
L10N_PE_AUDIT_RULES['salary_rule_TINGR'] = (
    "result = BAS_M+AF+TOT_EXT+BONR+BONI_EX+SMAR+SENF+COMP_VAC+VAC+VATRU+GRA+GRA_TRU+BON9+BON9_TRU+CTS+CTS_TRU+COMI+UTIL",
    "result = BAS_M+AF+TOT_EXT+BONR+BONI_EX+SMAR+SENF+COMP_VAC+VAC+VATRU+GRA+GRA_TRU+BON9+BON9_TRU+CTS+CTS_TRU+COMI+UTIL+INDEM",
)
# Indemnización vacacional (INDVAC, 0504): llega al neto y es renta de 5ta
# extraordinaria; no entra en las bases de aportes.
_chain('salary_rule_TINGR', lambda code: code + '+INDVAC')
L10N_PE_AUDIT_RULES['salary_rule_REAQ'] = (
    "result = BONI_EX+UTIL",
    "result = BONI_EX+UTIL+INDVAC",
)


# Odoo 20: la tasa de EsSalud sale del parámetro de reglas «l10n_pe_essalud_rate»
# (antes 0.09 escrito en la fórmula).
_ESSALUD_OLD, _ESSALUD_PREV = L10N_PE_AUDIT_RULES['salary_rule_ESSALUD']
L10N_PE_AUDIT_RULES['salary_rule_ESSALUD'] = (
    (_ESSALUD_OLD if isinstance(_ESSALUD_OLD, tuple) else (_ESSALUD_OLD,)) + (
        _ESSALUD_PREV,
        "if version.l10n_pe_labor_regime != 'practicante':\n    if version.social_insurance_id.name == 'EPS':\n        # base mínima: la RMV (D.S. 009-97-SA, art. 6), también con EPS\n        result = max(AESSALUD, payslip.rmv) * version.social_insurance_id.percent/100\n    else:\n        if AESSALUD > payslip.rmv:\n            result = AESSALUD * 0.09\n        else:\n            result = payslip.rmv * 0.09\nelse:\n    result = 0",
    ),
    "if version.l10n_pe_labor_regime != 'practicante':\n    # Base mínima: la RMV (D.S. 009-97-SA, art. 6), también con EPS.\n    base = max(AESSALUD, payslip.rmv)\n    if version.social_insurance_id.name == 'EPS':\n        result = base * version.social_insurance_id.percent/100\n    else:\n        # Tasa de EsSalud (Ley 26790): parámetro de reglas nativo.\n        result = base * payslip._rule_parameter('l10n_pe_essalud_rate')/100\nelse:\n    result = 0",
)


# ----------------------------------------------------------------------
# Revisión del núcleo en Odoo 20 (31/10/2026).
# ----------------------------------------------------------------------
def _add(xmlid, old, new):
    """Regla que entra por primera vez en la lista: «antes» es la fórmula
    que trae el XML hasta ahora."""
    L10N_PE_AUDIT_RULES[xmlid] = (old, new)


# B1 + C1. EsSalud/EPS: sin remuneración en el mes (subsidio o licencia sin
# goce todo el mes) no hay aporte, ni con la base mínima de la RMV; la EPS
# se reconoce por el código de la tabla 32 del T-Registro (01: EsSalud +
# EPS), no por el nombre del registro.
_EPS_BY_CODE = "version.social_insurance_id.l10n_pe_tregistro_code == '01'"
_chain('salary_rule_ESSALUD', lambda code: code.replace(
    "    # Base mínima: la RMV (D.S. 009-97-SA, art. 6), también con EPS.\n"
    "    base = max(AESSALUD, payslip.rmv)\n"
    "    if version.social_insurance_id.name == 'EPS':",
    "    # Base mínima: la RMV (D.S. 009-97-SA, art. 6), también con EPS. Sin\n"
    "    # remuneración en el mes (subsidio o licencia sin goce todo el mes) no\n"
    "    # hay aporte.\n"
    "    base = max(AESSALUD, payslip.rmv) if AESSALUD > 0 else 0\n"
    "    # EPS por el código de la tabla 32 del T-Registro, no por el nombre.\n"
    "    if %s:" % _EPS_BY_CODE))
_chain('salary_rule_EPS225', lambda code: code.replace(
    "if version.social_insurance_id.name == 'EPS':\n"
    "    # base mínima: la RMV (D.S. 009-97-SA, art. 6)\n"
    "    result = max(AESSALUD, payslip.rmv) * 0.0225",
    "if %s:\n"
    "    # base mínima: la RMV (D.S. 009-97-SA, art. 6); sin remuneración en el\n"
    "    # mes no hay aporte\n"
    "    result = (max(AESSALUD, payslip.rmv) if AESSALUD > 0 else 0) * 0.0225"
    % _EPS_BY_CODE))

# B2. Los subsidios (0915/0916) están afectos al SNP igual que al SPP: AAFP
# ya los sumaba y AONP no.
_add('salary_rule_AONP',
     "result = BAS_M+AF+TOT_EXT+BONR+COMP_VAC+VAC+VATRU+COMI",
     "result = BAS_M+AF+TOT_EXT+BONR+SMAR+SENF+COMP_VAC+VAC+VATRU+COMI")

# B3. Asignación familiar: se anula si en todo el periodo (acotado al
# contrato) no hay remuneración, no solo con 30 días exactos de subsidio
# (febrero tiene 28, otros meses 31) y también con licencia sin goce.
_chain('salary_rule_AF', lambda code: code.replace(
    "    if worked_days['SENF'].number_of_days ==30 or worked_days['SMAR'].number_of_days ==30:\n",
    "    # Sin remuneración en todo el periodo (subsidio o licencia sin goce\n"
    "    # todos los días de contrato del mes) no hay asignación.\n"
    "    dias = worked_days['DLAB'].number_of_days+worked_days['DOM'].number_of_days+worked_days['FAL'].number_of_days+worked_days['DVAC'].number_of_days+worked_days['DMED'].number_of_days+worked_days['DPAT'].number_of_days+worked_days['LCGH'].number_of_days+worked_days['LSGH'].number_of_days+worked_days['SMAR'].number_of_days+worked_days['SENF'].number_of_days\n"
    "    sin_rem = worked_days['SENF'].number_of_days+worked_days['SMAR'].number_of_days+worked_days['LSGH'].number_of_days\n"
    "    if dias and sin_rem >= dias:\n"))

# B4. Valor hora = remuneración diaria / horas de la jornada ordinaria
# (D.S. 007-2002-TR): las del calendario de la versión, no 8 fijas.
_HOUR_COMMENT = ("# Valor hora: remuneración diaria entre las horas de la jornada ordinaria\n"
                 "# (D.S. 007-2002-TR), las del calendario de la versión.\n")
_HOURS = "(version.resource_calendar_id.hours_per_day or 8)"
for _code, _rate in (('HE25', 25), ('HE35', 35), ('HE100', 100)):
    _add('salary_rule_%s' % _code,
         "result = (((version.wage+AF)/30/8) * (1+%s/100)) * worked_days['%s'].number_of_hours"
         % (_rate, _code),
         _HOUR_COMMENT
         + "result = (((version.wage+AF)/30/%s) * (1+%s/100)) * worked_days['%s'].number_of_hours"
         % (_HOURS, _rate, _code))
_add('salary_rule_TAR',
     "result = worked_days['TAR'].number_of_hours * (version.wage/30/8)",
     _HOUR_COMMENT
     + "result = worked_days['TAR'].number_of_hours * (version.wage/30/%s)" % _HOURS)

# Feriado o descanso laborado unas horas (D.Leg. 713, art. 9): la labor se
# paga por las horas trabajadas ese día, no por el día completo. Una línea
# FER sin horas (tareajes o boletas anteriores) se sigue pagando por días.
_chain('salary_rule_FER', lambda code: (
    "# Feriado o descanso semanal LABORADO (D.Leg. 713 arts. 3-4 y 9): la\n"
    "# remuneración del día de descanso ya va en el sueldo (DOM); la labor se\n"
    "# paga ADEMÁS con una sobretasa del 100 %, es decir, doble, y por las HORAS\n"
    "# trabajadas ese día (art. 9: «la retribución correspondiente por la labor\n"
    "# efectuada»). Valor hora: remuneración diaria entre las horas de la jornada\n"
    "# ordinaria (D.S. 007-2002-TR), las del calendario de la versión.\n"
    "if worked_days['FER'].number_of_hours:\n"
    "    result = worked_days['FER'].number_of_hours * (version.wage/30/" + _HOURS + ") * 2\n"
    "else:\n"
    "    # Línea sin horas (datos anteriores): por días.\n"
    "    result = worked_days['FER'].number_of_days * (version.wage/30) * 2"))


# ----------------------------------------------------------------------
# Revisión de beneficios sociales, ronda 2 (01/11/2026).
# ----------------------------------------------------------------------
# BAS: sueldo completo solo si la boleta cubre el mes calendario entero.
# Antes comparaba los días con el día final de la boleta y una boleta del 1
# al 20 (cese) o del 1 al 15 (aumento desde el 16) pagaba el mes completo.
# Se mantiene el criterio de 30 días comerciales del mes completo.
_BAS_HEAD = (
    "if version.wage_type == 'hourly':\n"
    "    hour_lab = worked_days['DLAB'].number_of_hours+worked_days['DOM'].number_of_hours+worked_days['FAL'].number_of_hours+worked_days['LSGH'].number_of_hours\n"
    "    if version.schedule_pay == 'daily':\n"
    "        result = hour_lab * (version.wage/version.resource_calendar_id.hours_per_day)\n"
    "    elif version.schedule_pay == 'weekly':\n"
    "        result = hour_lab * (version.wage/version.resource_calendar_id.full_time_required_hours)\n"
    "    else:\n"
    "        result = hour_lab * (version.wage/30/8)\n"
    "else:\n"
    "    total_dias = worked_days['DLAB'].number_of_days+worked_days['DOM'].number_of_days+worked_days['FAL'].number_of_days+worked_days['DVAC'].number_of_days+worked_days['DMED'].number_of_days+worked_days['DPAT'].number_of_days+worked_days['LCGH'].number_of_days+worked_days['LSGH'].number_of_days+worked_days['SMAR'].number_of_days+worked_days['SENF'].number_of_days\n"
    "    dias_lab = worked_days['DLAB'].number_of_days+worked_days['DOM'].number_of_days+worked_days['FAL'].number_of_days+worked_days['LSGH'].number_of_days\n")
_add('salary_rule_BAS',
     _BAS_HEAD
     + "    if total_dias >= payslip.date_to.day:\n"
       "        if dias_lab >= payslip.date_to.day:\n"
       "            result = version.wage\n"
       "        else:\n"
       "            result = ((dias_lab + (30-payslip.date_to.day)) * (version.wage/30)) if dias_lab != 0 else 0\n"
       "    else:\n"
       "        result = dias_lab * (version.wage/30)",
     _BAS_HEAD
     + "    # Sueldo del mes (30 días comerciales) solo si la boleta cubre el mes\n"
       "    # calendario entero; una boleta parcial (cese o aumento a mitad de mes)\n"
       "    # paga sus días.\n"
       "    dias_mes = payslip._l10n_pe_month_days()\n"
       "    mes_completo = payslip.date_from.day == 1 and payslip.date_to.day == dias_mes\n"
       "    if mes_completo and total_dias >= dias_mes:\n"
       "        if dias_lab >= dias_mes:\n"
       "            result = version.wage\n"
       "        else:\n"
       "            result = ((dias_lab + (30-dias_mes)) * (version.wage/30)) if dias_lab != 0 else 0\n"
       "    else:\n"
       "        result = dias_lab * (version.wage/30)")

# Decisión 3: la indemnización vacacional (INDVAC) es inafecta a 5ta (LIR,
# art. 18 inc. c); sigue en el neto (TINGR).
_chain('salary_rule_REAQ', lambda code: (
    "# La indemnización vacacional (INDVAC) es inafecta a 5ta (LIR, art. 18\n"
    "# inc. c): llega al neto pero no a la renta.\n"
    "result = BONI_EX+UTIL"))

# Decisión 4: la proyección de 5ta (LIR, art. 40) es con la remuneración
# ordinaria mensual; las horas extra, comisiones y bonos del mes ya no se
# repiten en los meses que faltan.
_add('salary_rule_PIAQ',
     "result = version.wage+AF+TOT_EXT+BONR+COMI",
     "# Proyección con la remuneración ordinaria mensual (LIR, art. 40): sueldo y\n"
     "# asignación familiar. Las horas extra, comisiones y bonos del mes no se\n"
     "# proyectan; entran en la renta del mes en que se pagan.\n"
     "result = version.wage+AF")

# Los subsidios de maternidad (0915) e incapacidad temporal (0916) están
# afectos a 5ta (tabla 22 de la PLAME): entran en la renta del mes (ROAQ),
# no en la proyección (PIAQ).
_add('salary_rule_ROAQ',
     "result = BAS_M+AF+TOT_EXT+BONR+COMP_VAC+VAC+VATRU+GRA_TRU+BON9_TRU+COMI",
     "# Los subsidios de maternidad (0915) e incapacidad temporal (0916) están\n"
     "# afectos a 5ta (tabla 22 de la PLAME).\n"
     "result = BAS_M+AF+TOT_EXT+BONR+SMAR+SENF+COMP_VAC+VAC+VATRU+GRA_TRU+BON9_TRU+COMI")

# Subvención adicional de los practicantes (Ley 28518, art. 47 b): regla
# propia SUBV_AD en vez de la gratificación (GRA, 0406). Llega al neto y es
# renta de 5ta del mes; no entra en las bases de aportes.
_chain('salary_rule_TINGR', lambda code: code + '+SUBV_AD')
_chain('salary_rule_REAQ', lambda code: (
    "# La indemnización vacacional (INDVAC) es inafecta a 5ta (LIR, art. 18\n"
    "# inc. c): llega al neto pero no a la renta. La subvención adicional de\n"
    "# los practicantes (SUBV_AD) es renta de 5ta del mes en que se paga.\n"
    "result = BONI_EX+UTIL+SUBV_AD"))

# Ley 28518, art. 47: la subvención no está sujeta a ninguna retención a
# cargo del beneficiario; la subvención adicional (SUBV_AD) sale de la 5ta.
_chain('salary_rule_REAQ', lambda code: (
    "# La indemnización vacacional (INDVAC) es inafecta a 5ta (LIR, art. 18\n"
    "# inc. c): llega al neto pero no a la renta.\n"
    "result = BONI_EX+UTIL"))


# ----------------------------------------------------------------------
# Traído de 19.0 (diciembre de 2026): va al final para aplicarse sobre las
# fórmulas de Odoo 20 de arriba.
# ----------------------------------------------------------------------
# La parte que ya va en la remuneración vacacional liquidada no se paga otra vez.
_chain('salary_rule_AF', lambda code: code.replace(
    "        result = payslip.family_allowance\n",
    "        result = payslip.family_allowance\n"
    "        if inputs['VAC'].amount > 0:\n"
    "            # ya pagada dentro de la remuneración vacacional\n"
    "            result = max(0, result - payslip.l10n_pe_vacation_allowance)\n"))
# La base mínima es proporcional a los días no subsidiados del mes
# (D.S. 009-97-SA, art. 33; Informe 008-2022-SUNAT/7T0000).
for _xmlid in ('salary_rule_ESSALUD', 'salary_rule_EPS225'):
    _chain(_xmlid, lambda code: code.replace(
        'payslip.rmv', 'payslip._l10n_pe_health_min_base()'))
