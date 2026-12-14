Historial de cambios — Planillas Perú - Contabilización (AL)
============================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_hr_pe_account.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261214.1 — 14/12/2026

- El asiento del lote se genera aunque en el mes coincidan la gratificación o la CTS y un cese: los beneficios truncos que contabiliza el propio lote ya no se toman como doble gasto.

## 20261211.1 — 11/12/2026

- Gratificación: lo provisionado como bono extraordinario se revierte en su propia cuenta de provisión (no en la de gratificación), de modo que el cargo concilia con la provisión y no deja saldo en ninguna de las dos.

## 20261205.22 — 05/12/2026

- CTS y gratificación: el cargo con que el asiento revierte lo provisionado queda conciliado, por trabajador, con los asientos de provisión del semestre. Si la provisión y el pasivo usan la misma cuenta (4114), antes ese cargo quedaba abierto y el pago lo tomaba como un cobro al trabajador. Una migración concilia los asientos ya contabilizados.

## 20261205.21 — 05/12/2026

- Pago de la planilla: la cuenta CTS se reconoce por la propia cuenta y no por el contacto, así que también se respeta en asientos que llevan un contacto anterior del trabajador; una línea de CTS sin cuenta CTS queda sin cuenta en lugar de ir a la de sueldo.

## 20261205.20 — 05/12/2026

- Pago de la planilla: la CTS se abona en la cuenta CTS del trabajador y el sueldo, la gratificación y lo demás nunca van a esa cuenta. Antes el pago tomaba la primera cuenta del trabajador, aunque fuera la de CTS. Sin una cuenta del tipo que corresponde, el pago queda sin cuenta y el lote lo señala.

## 20261205.19 — 05/12/2026

- CTS y gratificación: «Generar asiento» trae solo lo provisionado en el semestre, lo revierte y lleva a gasto solo la diferencia. Antes, sin pulsar «Obtener provisiones», el gasto del semestre se duplicaba.

## 20261205.18 — 05/12/2026

- Asiento del lote: los cargos a una cuenta que se detalla por trabajador (descuentos de AFP, ONP y 5.ª contra remuneraciones por pagar; vacaciones gozadas contra su provisión) llevan el contacto del trabajador. Antes iban al contacto de planillas y el auxiliar por trabajador mostraba el bruto en vez del neto.

## 20261204.17 — 04/12/2026

- Liquidación de cese: con «Truncos en el asiento del lote» (activo por defecto) el asiento solo aplica la provisión acumulada contra el gasto, porque la boleta de cese y el asiento del lote ya registran los truncos, el neto y las retenciones.
- El botón «Generar asiento» de cada cesado vuelve a abrir el asistente.
- El asiento de lote toma «con analítica» de los parámetros también cuando el asistente se crea sin abrir el formulario.

## 20261203.16 — 03/12/2026

- «Contabilizar solo por lote» (Ajustes ▸ Nómina): pone el diario del asiento en las estructuras salariales peruanas, con lo que desaparece el aviso de diario sin configurar en las boletas, y evita el asiento estándar al validar. Se activa solo donde ya se contabilizaba así.

## 20261104.15 — 04/11/2026

- Reparto por centro de costo: se reparte solo por el plan de los centros; las claves de otros planes viajan con cada parte y lo que no suma 100 % queda sin centro de costo.

## 20261103.14 — 03/11/2026

- Asiento por centro de costo: las cuentas por pagar ya no llevan analítica, porque su abono anulaba el gasto del centro.
- Opciones nuevas: una línea de gasto por centro de costo y exigir centro de costo; el asistente avisa qué trabajadores no lo tienen.
- La provisión mensual reparte el gasto según el tareaje del periodo, como el sueldo.

## 20261027.13 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261012.12 — 12/10/2026

- «Asiento de planilla por lote» pasa a Recibos de nómina ▸ Pagos y contabilidad y «Cuentas por condición» a Configuración ▸ Salario; se quita el menú principal «Contabilidad».

## 20261010.11 — 10/10/2026

- Cuentas por condición en las reglas salariales (pestaña Contabilidad de la regla y Nómina ▸ Contabilidad ▸ Cuentas por condición): otra cuenta de cargo o de abono según el tipo de trabajador (T08), el departamento o el centro de costo; gana la fila más específica y lo vacío conserva la cuenta de la regla. Recupera la cuenta por centro de costo de v18.
- Asiento de planilla por lote con el reparto del tareaje: con «Asiento de lote con analítica», la distribución de cada boleta sale de los días u horas por centro de costo (regla > tareaje > ficha); con cuentas por centro de costo, el importe se parte por centro de costo antes de elegir la cuenta.

## 20261008.10 — 08/10/2026

- Liquidación: el botón «Generar asiento» de cada cesado solo aparece mientras no tiene asiento, y su «No R.» se bloquea al generarlo.

## 20261008.9 — 08/10/2026

- Etiquetas en español: los campos sin etiqueta propia (Activo, Nombre, Compañía, contadores…) y los heredados de Odoo (Creado por, Mensajes, Actividades…) ya no se muestran en inglés.

## 20261008.8 — 08/10/2026

- Diario, contacto, analítica y cuentas de beneficios sociales en Ajustes ▸ Nómina ▸ Perú (por compañía).
- Los asistentes validan en el servidor que lo que reciben sea de su compañía (_check_company_auto y check_company).

## 20261008.7 — 08/10/2026

- Métodos de botón con la convención de Odoo (action_load_provisions, action_open_move_wizard, action_generate_move, action_open_move); el asiento se abre con el ícono de Odoo (fa-bars).

## 20261008.6 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).
- Multicompañía según la guía de Odoo 19: _check_company_auto y check_company en las relaciones; Odoo impide mezclar registros de compañías distintas.

## 20261007.5 — 07/10/2026

- Corregido: si la nómina estándar ya había contabilizado las boletas una por una, el asiento peruano del lote duplicaba el gasto; ahora lo impide y explica cómo configurarlo.

## 20260816.4 — 27/09/2026

- Los asientos de CTS, gratificación, liquidación y provisiones usan siempre las cuentas de la compañía del documento, aunque la compañía activa sea otra; y configurar los parámetros de una compañía ya no cambia las cuentas de otra.
- El «ajuste por redondeo» solo admite descuadres de céntimos: si falta una cuenta de cargo o de abono, el asiento avisa en lugar de mandar la diferencia a la cuenta de ajuste.
- El asiento del lote solo contabiliza boletas validadas o pagadas y avisa si quedan boletas en borrador.
- El asiento de beneficios sociales se calcula en el momento de generarlo, con los importes vigentes, y puede generarlo el personal de nómina sin permisos contables.

## 18/08/2026

- El menú pasa a llamarse Contabilidad y se ordena al final del flujo de Nómina.

## 20260722.2 — 25/07/2026

- Primera versión en Odoo 19: asiento de planilla por lote por ORM, asientos de beneficios sociales y analítica nativa opcional.
