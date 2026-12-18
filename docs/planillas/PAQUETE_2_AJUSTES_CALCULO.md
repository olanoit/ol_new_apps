# Paquete 2 de nómina · Ajustes de cálculo de construcción civil

Diseño y entrega del requerimiento «Ajustes de cálculo de construcción civil y
su permanencia ante actualizaciones» (borrador del 15-dic-2026). Entregado el
18-dic-2026 en `al_hr_pe` y `al_hr_pe_construction`.

## Decisiones pendientes del requerimiento

| Pendiente | Decisión (18-dic-2026) |
|---|---|
| P1 · ¿Conceptos por compañía o por estructura? | Por compañía, como propone AC-01. |
| P2 · ¿AC-03 conserva los puntos 4 a 6? | Sí, se entregan completos. |
| P3 · ¿Marcar las dos reglas «No actualizable» mientras tanto? | Ya no hace falta: AC-01 y AC-02 se entregan juntos. |
| P4 · ¿BNOC pasa a ser regla del módulo? | No en este paquete. Sigue siendo regla de la base y se puede elegir en la lista. |

## AC-01 · Conceptos de la base de aportes

- Campo de la compañía `l10n_pe_construction_trem_rule_ids` («Conceptos de la base de
  aportes»), con su historial en la compañía.
  - La lista inicial son los doce conceptos que traía la fórmula: JOR, DSO, BUC, BAE,
    BALTI, BAGUA, BCOTA, BALTU, HE60, HE100, FER100 y AESC.
  - Las compañías que ya existían reciben esa lista en la actualización. La función
    de datos `_l10n_pe_construction_init_trem_rules` solo llena listas vacías.
- La fórmula de TREM es `result = payslip._l10n_pe_construction_contribution_base(result_rules)`.
  Suma el total de cada concepto de la lista; un concepto que no se calculó suma cero.
- Solo admite reglas de ingreso de la estructura con secuencia menor que TREM,
  incluidas las creadas en la base.
  - El selector usa un campo calculado con las reglas permitidas.
  - Una restricción rechaza la lista vacía y las reglas no permitidas.
- «Restablecer la lista del módulo» devuelve los doce conceptos. Solo lo ve quien
  puede editar la compañía.
- Las etiquetas muestran «código nombre» completos, y la regla se busca también por
  su código.

## AC-02 · Días para la movilidad

- Campo de la compañía `l10n_pe_construction_mobility_days` con dos opciones:
  - «Días exactos del tareaje» (valor inicial);
  - «Día parcial cuenta como día completo».
- El criterio se aplica en `_l10n_pe_construction_mobility_days`: con la segunda
  opción, una fracción de día asistido cuenta como día entero, con una tolerancia de
  0,001. La fórmula de MOV no cambia, y el jornal, el dominical y la BUC siguen con
  los días exactos.

## AC-03 · Reglas que difieren del módulo

### Campos nuevos de la regla

| Campo | Qué guarda |
|---|---|
| `l10n_pe_module_*` | La fórmula y la condición que entregó el módulo. |
| `l10n_pe_saved_*` | Lo que tenía la base antes de que una actualización lo restableciera. |
| `l10n_pe_restored_date` | Fecha de la actualización que restableció la regla. |
| `l10n_pe_module_state` | Estado almacenado: igual, difiere o restablecida. |
| `l10n_pe_update_protected` | Lee la marca `noupdate` del identificador externo. |

- Solo se consideran las reglas con identificador externo de un módulo `al_hr_pe*`.
  Las de otras localizaciones y las creadas en la base no tienen estado y quedan
  fuera del filtro.

### Cómo se registra la fórmula del módulo

- Se registra en cada carga, en `_load_records`. No se leen archivos en cada consulta.
- Las reglas de `al_hr_pe` van en `noupdate` y no se recargan. Para ellas la toma
  `_l10n_pe_seed_module_formulas`, que corre con la sincronización de cada
  actualización. Usa la fórmula vigente de `L10N_PE_AUDIT_RULES` o, si no está ahí,
  la del archivo.

### Qué hace una actualización

- **Antes de recargar:** si la fórmula de la base no es la que el módulo entregó la
  vez anterior, es una edición a mano. Se guarda con quién y cuándo la modificó, y la
  regla queda «Restablecida por la actualización».
- **Al terminar el archivo:** `_l10n_pe_notify_restored_rules` crea una actividad
  para cada administrador de nómina con la lista de reglas restablecidas. La
  actividad queda en la primera regla de la lista.
- **Quién y cuándo:** los datos de control se escriben sin cambiar «Última
  modificación» ni «Modificada por» (`_l10n_pe_write_keep_audit`).
- **Versión anterior a este control:** la migración `19.0.20261218.1` de
  construcción registra como fórmula anterior la que traían TREM y MOV. Así, solo se
  guarda la fórmula de las bases que las editaron a mano.

### Pantallas

- **Lista de reglas:**
  - filtros «Difieren del módulo» (difiere o restablecida) y «Protegidas de
    actualizaciones»;
  - columnas Estructura, Última modificación, Modificada por, Protegida de
    actualizaciones y Estado (difiere en ámbar, restablecida en rojo).
- **Formulario de la regla:**
  - aviso con quién y cuándo la modificó;
  - dice si la próxima actualización la restablece o si está protegida;
  - botón «Comparar con el módulo» e historial con actividades.
- **«Comparar con el módulo»:**
  - las dos fórmulas lado a lado, con las líneas distintas resaltadas;
  - «Volver a aplicar» (solo el administrador de nómina, y solo si hay fórmula
    guardada) y «Cerrar».

## Diferencias frente al requerimiento

1. **Filtro:** «Difieren del módulo» incluye también las reglas «Restablecida por la
   actualización», como en la maqueta. Tras la actualización su fórmula es la del
   módulo, pero tienen algo que revisar.
2. **Fórmula del módulo:** es la que el módulo cargó la última vez, no la que se lee
   del archivo en cada consulta. Coinciden mientras el código y la base estén en la
   misma versión.
3. **Actividad:** se crea una por cada administrador de nómina (miembros activos del
   grupo de administrador de nómina). Para que la regla admita actividades, se le
   agregó historial (`mail.thread`).
4. **Filtro adicional:** se agregó «Protegidas de actualizaciones», que no estaba
   pedido.
5. **Condición:** la comparación muestra la condición solo cuando difiere; si no,
   compara solo la fórmula.
6. **Ventana de comparación:** se abre en tamaño extragrande de Odoo, no exactamente
   al 80 % del ancho.
7. **Pruebas de pantalla:** comprueban que cada pantalla abre con sus elementos y que
   el usuario de nómina no ve «Volver a aplicar» (`test_screens_render`). No hay un
   recorrido automático clic a clic; los clics se recorrieron en creval-dev, con
   capturas.
8. **Régimen general:** que sus recibos no cambien lo cubren las 442 pruebas de
   `al_hr_pe`, `al_hr_pe_benefits` y `al_hr_pe_construction`, no una prueba nueva. La
   estructura BASE no se tocó.

## Verificación en creval-dev (creval_dev_1)

### Actualizaciones

| Hora | Versiones | Resultado |
|---|---|---|
| 12:09 | 20261218.1 | Actualización real con TREM y MOV editadas a mano. Las dos quedaron «Restablecida por la actualización», con la fórmula del 15-dic guardada, y 4 administradores de nómina recibieron la actividad. |
| 12:16 | `al_hr_pe` .2 y `al_hr_pe_construction` .2 | Segunda actualización después de configurar AC-01 y AC-02. La lista y la opción de movilidad se conservaron, y TREM siguió con la fórmula del módulo. |
| 12:21 | `al_hr_pe` .3 | Arreglo de «Modificada por». Las fechas y los usuarios de las reglas se recuperaron del respaldo previo. |

### Configuración aplicada

Se aplicó desde la pantalla, como pide «Configuración y datos»:

- **Lista:** sin AESC y con BNOC y VAC10 (JOR, DSO, BUC, BAE, BALTI, BAGUA, BCOTA,
  BALTU, BNOC, HE60, HE100, FER100, VAC10).
- **Días para la movilidad:** «Día parcial cuenta como día completo».

### Recibos

Los 4 recibos de construcción de la base, recalculados sin escribir, dan los mismos
importes que con las fórmulas editadas a mano en TREM, MOV, ONP, AFP, prima, EsSalud y
neto: 0 diferencias.

### Reglas que difieren después de la entrega

AF, BAS, TINGR y TDESN, editadas a mano en `al_hr_pe` el 3-nov y el 7-dic. Son
`noupdate`, así que están protegidas. La empresa decide si mantenerlas.

## Pruebas

- `al_hr_pe_construction/tests/test_payroll_package_2.py`: 17 pruebas, con un usuario
  de nómina sin permisos de administrador. Cubren los criterios de AC-01 (1 a 6),
  AC-02 (1 a 5) y AC-03 (1 a 6), además de las pantallas.
- La actualización del módulo se reproduce recargando el archivo de la estructura en
  modo actualización.
- Suites de `al_hr_pe`, `al_hr_pe_benefits` y `al_hr_pe_construction`: 442 pruebas (con `-u al_hr_pe,al_hr_pe_construction`),
  0 fallos.

## Antes de llevarlo a otras bases

- **creval_main_1:** tiene TREM y MOV editadas a mano el 15-dic. La actualización las
  guardará y avisará. Después hay que configurar la compañía igual que en creval-dev
  (lista y movilidad), y no pulsar «Volver a aplicar» en TREM ni en MOV.
- **creval_sta_1:** tiene las fórmulas del módulo, así que no se guardará nada.
  Después hay que configurar la compañía si debe calcular como la empresa.
