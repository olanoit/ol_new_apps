# -*- coding: utf-8 -*-
"""Paquete 2 de nómina (AC-03): fórmula entregada por la versión anterior
en TREM y MOV.

al_hr_pe registra en cada regla la fórmula del módulo leyéndola del archivo,
que ya trae la versión nueva. En estas dos reglas la versión nueva cambia la
fórmula: sin esto, una base con la fórmula anterior del módulo (sin editar)
contaría como editada a mano y la actualización la guardaría como si lo
fuera. Con la fórmula anterior registrada, solo se guarda la de las bases
que la editaron.
"""

PREVIOUS = {
    'rule_TREM': "result = (JOR + DSO + BUC + BAE + BALTI + BAGUA + BCOTA + BALTU\n"
                 "          + HE60 + HE100 + FER100 + AESC)",
    'rule_MOV': "result = payslip._l10n_pe_construction_amount('movilidad')",
}


def migrate(cr, version):
    cr.execute("""
        SELECT 1 FROM information_schema.columns
         WHERE table_name = 'hr_salary_rule'
           AND column_name = 'l10n_pe_module_amount_code'
    """)
    if not cr.fetchone():
        return
    for name, code in PREVIOUS.items():
        cr.execute("""
            UPDATE hr_salary_rule r
               SET l10n_pe_module_amount_code = %s
              FROM ir_model_data d
             WHERE d.model = 'hr.salary.rule' AND d.res_id = r.id
               AND d.module = 'al_hr_pe_construction' AND d.name = %s
        """, (code, name))
