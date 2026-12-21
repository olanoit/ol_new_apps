---
modulos: [al_l10n_pe_financing]
---

# Ventas financiadas

Con **Ventas financiadas** (`al_l10n_pe_financing`) la empresa vende a plazos con interés: la
factura se cobra en cuotas, los intereses se documentan con notas de débito electrónicas y el
cliente recibe su cronograma con la TCEA.

La factura lleva solo el **precio**. Los intereses no van en ella: se ganan con el tiempo y se
documentan cuando vence cada cuota o cuando el cliente paga.

## Configuración

### Crear un plan

En **Perú ‣ Clientes ‣ Ventas financiadas ‣ Planes de financiamiento**, cree un plan. Es un
término de pago con la casilla **Venta financiada**:

| Campo | Qué define |
|---|---|
| Número de cuotas, Vence cada | Cuántas cuotas y cada cuántos meses o semanas vencen |
| Método | **Cuota fija (francés)**: siempre se paga lo mismo. **Capital fijo (alemán)**: la cuota baja cada periodo |
| Vencimiento | El mismo día de cada mes o un día fijo. Solo en cuotas mensuales |
| Interés compensatorio (TEA %) | Tasa efectiva anual, año de 360 días, **sin IGV** |
| Interés moratorio (TEA %) | Se cobra además, solo por el capital vencido. En cero, la tasa de [Cobranza](collection.md) |
| Intereses desde | La fecha de la factura o la del contrato |
| Cuota inicial (%), Cuota inicial obligatoria | Lo que se paga al emitir la factura |

### Ajustes

En **Cobranza ‣ Configuración ‣ Ajustes ‣ Ventas financiadas**:

- **Preparar notas de débito al vencer cada cuota**: cada día se crean en borrador. Desactivado,
  se crean al cobrar o desde **Liquidar intereses**.
- **Cuenta de ingreso**: si queda vacía, la 7722 del PCGE.
- **Adjuntar el cronograma al enviar la factura**.

## Facturar

Elija el plan como **Término de pago** de la factura. La pestaña **Financiamiento** muestra el
cronograma, que se recalcula mientras la factura está en borrador. Ahí puede ajustar para esa
venta la cuota inicial, el número de cuotas, la primera fecha y las tasas.

Al publicar, las condiciones quedan fijas. Los vencimientos de la factura y las cuotas del
comprobante electrónico llevan solo capital:

- la **cuota inicial** se cobra al emitir y no figura como cuota del crédito;
- la **detracción** la deposita el cliente en el Banco de la Nación y no se financia. Requiere
  **Separar la detracción en el asiento de la factura** en Ajustes ‣ Perú.

!!! note "Tasa máxima"
    Una factura con una tasa compensatoria mayor que la máxima del BCRP no se publica. Las tasas
    se registran en **Cobranza ‣ Configuración ‣ Tasas máximas del BCRP** cada mayo y noviembre.

### Ejemplo

Venta de S/ 10 000 más IGV, 20 % de cuota inicial y 12 cuotas fijas al 40 % TEA:

| Concepto | Importe |
|---|---|
| Precio al contado | S/ 11 800,00 |
| Cuota inicial | S/ 2 360,00 |
| Importe financiado | S/ 9 440,00 |
| Cuota mensual (capital, interés e IGV del interés) | S/ 971,08 |
| Total de intereses / IGV | S/ 1 875,44 / S/ 337,56 |
| Total por pagar | S/ 14 013,00 |
| TCEA | 48,59 % |

La TCEA supera la TEA porque incluye el IGV de los intereses.

### Ejemplo con detracción y cuotas semanales

Valorización de S/ 177 000 con detracción del 4 %, primer pago del 40 % y siete cuotas semanales
que empiezan cuatro semanas después:

1. Cree un plan de **7** cuotas, **Vence cada** 1 **Semanas**, con 40 % de cuota inicial.
2. En la factura, elija el plan y cambie **Primera cuota** a la fecha pactada.
3. Revise el cronograma y publique.

| Concepto | Sin intereses | Al 30 % TEA |
|---|---|---|
| Primer pago | S/ 70 800,00 | S/ 70 800,00 |
| Detracción | S/ 7 080,00 | S/ 7 080,00 |
| Importe financiado | S/ 99 120,00 | S/ 99 120,00 |
| Cada cuota semanal | S/ 14 160,00 | S/ 14 767,59 |
| Total que paga el cliente | S/ 177 000,00 | S/ 181 253,17 |

!!! tip "Cuotas de importes distintos"
    El plan calcula cuotas iguales o de capital igual. Si cada cuota tiene un importe propio y no
    hay intereses, use un término de pago normal con importes fijos y la última línea en
    porcentaje.

## Cobrar

En la factura, use **Cobrar cuota** y elija qué paga el cliente:

- **Lo vencido o la próxima cuota**;
- **Cancelar toda la deuda**;
- **Otro importe**: el exceso cancela las próximas cuotas o las últimas (acorta el plazo).

El asistente calcula los intereses **hasta la fecha de pago**, publica las notas de débito,
registra el cobro y lo aplica primero a los intereses y después al capital. Si el cliente paga
antes, paga menos intereses; si paga tarde, el compensatorio sigue corriendo y se suma el
moratorio.

!!! warning "Cobros por otras vías"
    Un pago registrado con **Pagar** o desde el extracto también reduce el capital, pero no
    documenta los intereses. Liquídelos con **Perú ‣ Clientes ‣ Ventas financiadas ‣ Liquidar
    intereses**. El método de pago debe tener cuenta de pagos pendientes; si no, Odoo no aplica
    el cobro hasta conciliar el extracto y el interés sigue corriendo.

## Documentar los intereses

| | Compensatorio | Moratorio |
|---|---|---|
| Se cobra por | El saldo de capital de cada día | El capital vencido |
| Nota de débito | Motivo 02, aumento en el valor | Motivo 01, intereses por mora |
| IGV | El mismo tratamiento de la venta | Inafecto |
| Se liquida en | Ventas financiadas | [Cobranza](collection.md) |

**Liquidar intereses** crea en borrador una nota por factura con las cuotas ya vencidas. Un
periodo documentado no se repite; si anula la nota, vuelve a quedar pendiente.

## Hoja resumen y cronograma

En la pestaña **Financiamiento**, **Imprimir cronograma** genera el PDF con el precio al contado, la cuota inicial, las tasas, el
total de intereses, la TCEA, las cuotas y las firmas, como pide el Código de Protección y Defensa
del Consumidor (arts. 93 y 96). También se adjunta al enviar la factura por correo.

## Seguimiento

- **Facturas financiadas**: todas las ventas con plan.
- **Cuotas**: por cobrar, vencidas y por mes de vencimiento.

## Lo que no hace

No registra el componente de financiación de la NIIF 15 en ventas sin interés, ni difiere el
ingreso para el Impuesto a la Renta (art. 58). Consúltelo con su contador.
