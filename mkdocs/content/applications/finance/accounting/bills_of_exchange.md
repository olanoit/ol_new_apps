---
modulos: [al_l10n_pe_account_letter]
---

# Letras de cambio

En el Perú es habitual financiar ventas y compras **canjeando facturas por
letras de cambio** con vencimientos escalonados, que luego se llevan al banco
en **cobranza libre** o en **descuento**, y que a veces hay que **renovar**
(refinanciar) o **protestar**. El módulo **Letras de cambio y canje**
(`al_l10n_pe_account_letter`) convierte cada canje en un documento con estados
que **genera y concilia los asientos**: canje de facturas por letras, envío al
banco, liquidación del descuento, cobro, protesto, refinanciación y canje
masivo, para clientes y proveedores. Lo usan créditos y cobranzas, tesorería y
contabilidad.

La **factura negociable** no es una letra: se gestiona con
[factoring](factoring.md). El módulo no se integra con los bancos, no emite el
título físico y no devenga intereses de la letra.

## Configuración

1. Vaya a **Perú ‣ Configuración ‣ Cuentas de la localización ‣ Cuentas de
   letras** y cree una fila por tipo de cuenta (por cobrar o por pagar), tipo
   de letra (en cartera, cobranza libre, descuento, protestada) y moneda; como
   mínimo, **En cartera**.
2. En la compañía, configure las cuentas de las operaciones con el banco:
   obligación (4511), intereses (6734), gastos (6391) y redondeo.
3. Cree los diarios generales de letras y márquelos en **Diario de letras**
   (por cobrar o por pagar). La moneda del canje es la del diario: para letras
   en dólares, use un diario en US$. Si las letras no son preimpresas, indique
   una **Numeración de letras** en el diario y se numerarán solas al canjear.
   Con un solo diario de letras, el canje lo propone automáticamente.
4. Cree las cuentas **Redondeo** de tipo gasto y de otros ingresos.
5. Asigne a los usuarios el grupo **Gestión de letras**.

## Conceptos

| Término | Significado | En Odoo |
|---|---|---|
| Canje | Reemplazo de facturas pendientes por letras: CLC para clientes, CLP para proveedores | **Perú ‣ Clientes ‣ Letras por cobrar ‣ Canje de letras** |
| En cartera | Letra en poder de la empresa | Situación de la letra |
| Cobranza libre | Letra entregada al banco solo para cobrarla | Situación (cuenta 1233) |
| Descuento | El banco adelanta el dinero antes del vencimiento; es una deuda con el banco hasta que el cliente paga | Situación (cuenta 1234, obligación 4511) |
| Protesto | Constancia de que la letra no se pagó | Asistente **Protesto** |
| Refinanciación | Lo adeudado de un canje pasa a un canje nuevo con otros vencimientos | Canje ‣ **Refinanciar** |

Las cuentas siguen el PCGE: subcuentas de **123 Letras por cobrar** (en
cartera, en cobranza, en descuento), **423 Letras por pagar**, **45
Obligaciones financieras** para el descuento, **673 Intereses** y **639 Gastos
bancarios**.

```mermaid
flowchart TD
    A[Factura del cliente pendiente] --> B[Canje en borrador: socio, diario de letras, fecha]
    B --> C[Agregar las facturas y Confirmar]
    C --> D[Crear letras: cantidad, primer vencimiento y días entre letras]
    D --> E[Numerar cada letra y Canjear]
    E --> F[Asiento del canje: 1232 letras contra 1212 factura conciliada]
    F --> G{Enviar al banco}
    G -- En cartera --> H[Cobro directo del cliente]
    G -- Cobranza libre --> I[Envío: 1233 contra 1232]
    G -- Descuento --> J[Envío: 1234 contra 1232]
    I --> K[Cobro del banco: banco y 6391 contra 1233]
    J --> L[Liquidación: banco, 6734 y 6391 contra 4511]
    L --> M{¿El cliente pagó al banco?}
    M -- Sí --> N[Cobro: 4511 contra 1234]
    M -- No --> O[Protesto: el banco carga 4511 contra banco; letra protestada]
    O --> P[Refinanciar: canje nuevo con lo adeudado]
```

## Canjear facturas por letras

1. Vaya a **Perú ‣ Clientes ‣ Letras por cobrar ‣ Canje de letras** y haga clic
   en **Nuevo**. Elija el cliente; el diario y la fecha (hoy) vienen propuestos.
2. En **Facturas**, haga clic en **Agregar documentos**: se listan las
   facturas pendientes del cliente con una casilla. Active las que va a canjear
   (o **Marcar todos**) y haga clic en **Agregar**. También puede elegir un
   documento en **Agregar una línea**: el tipo se llena solo. Para un saldo de
   apertura o una letra (refinanciación) elija antes el tipo **00** o **99**.
   Revise **Importe a canjear** y haga clic en **Confirmar**: el canje pasa a
   **Confirmado**.
3. En **Letras**, indique si canjea el **Saldo total** o un **Importe
   parcial**, la **Cantidad de letras**, el **Primer vencimiento** y los **Días
   entre letras**, y haga clic en **Crear letras**: el sistema reparte importes
   y vencimientos. **Por distribuir** debe quedar en cero.
4. Numere cada letra (o déjelas vacías si el diario tiene numeración) y haga
   clic en **Canjear**. Se genera el asiento del canje, la factura queda
   conciliada y el canje, **Canjeado**.

El sistema no permite repetir un número de letra para el mismo cliente y
diario, ni una letra que venza en la fecha del canje o antes.

![Crear letras con cantidad, primer vencimiento y días entre letras](bills_of_exchange/create-letters.png)

Para proveedores, el canje es CLP, con letras por pagar (cuenta 423).

### Ejemplo

Un cliente compra mercadería por S/ 3 000,00 + IGV = S/ 3 540,00 y
acepta canjearla por **3 letras de S/ 1 180,00** a 30, 60 y 90 días.

Factura de venta:

| Cuenta | Descripción | Debe | Haber |
|---|---|---|---|
| 1212000 | Facturas por cobrar emitidas en cartera | 3 540,00 | |
| 7011100 | Venta de mercaderías | | 3 000,00 |
| 4011100 | IGV – Cuenta propia | | 540,00 |
| **Totales** | | **3 540,00** | **3 540,00** |

Canje (CLC): la factura queda conciliada. Si las letras no sumaran exacto, la
diferencia iría a la cuenta de redondeo.

| Cuenta | Descripción | Debe | Haber |
|---|---|---|---|
| 1232000 | Letras por cobrar en cartera — LET-001 | 1 180,00 | |
| 1232000 | Letras por cobrar en cartera — LET-002 | 1 180,00 | |
| 1232000 | Letras por cobrar en cartera — LET-003 | 1 180,00 | |
| 1212000 | Facturas por cobrar — factura canjeada | | 3 540,00 |
| **Totales** | | **3 540,00** | **3 540,00** |

![Canje con sus facturas y las tres letras numeradas](bills_of_exchange/exchange-with-letters.png)

!!! note "Nota"
    - Se permite el canje parcial: baje el importe de la factura o use **Pago
      parcial**.
    - La fecha del canje no puede ser futura.
    - La moneda del canje es la del diario de letras. Para canjear facturas en
      dólares, use un diario de letras en US$ y configure sus filas de
      **Cuentas de letras** en dólares; el canje usa el
      [tipo de cambio](../fiscal_localizations/peru/exchange_rates.md) de la
      localización.

## Enviar las letras al banco

En el canje, haga clic en **Enviar al banco** y elija **Todas las letras en
cartera** o **Una letra**. Indique la **Modalidad** (**Cobranza libre** o
**Descuento**), la fecha de envío y la **Cuenta bancaria** de la compañía (solo
se ofrecen las de la moneda de las letras): el banco se toma de ella. El **N.º de planilla del banco** es opcional. Para
enviar varios canjes a la vez, selecciónelos en la lista y use **Enviar al
banco**.

Después, el canje muestra solo las operaciones que admiten sus letras:
**Liquidar descuento** (letras descontadas sin liquidar), **Cobro del banco** y
**Protesto**. Los asistentes traen las letras y la cuenta bancaria cuando no
hay duda.

![Asistente de envío al banco por letra, con tipo Descuento](bills_of_exchange/send-to-bank-wizard.png)

### Descuento

La letra 1 del ejemplo se descuenta, con intereses de S/ 35,00 y comisión y
gastos de S/ 4,50. Al recibir la liquidación del banco, haga clic en **Liquidar
descuento**; cuando el cliente paga al banco, registre el cobro.

| Asiento | Cuenta | Debe | Haber |
|---|---|---|---|
| Envío a descuento | 1234000 Letras en descuento | 1 180,00 | |
| | 1232000 Letras en cartera | | 1 180,00 |
| Liquidación del descuento | 1041000 Banco (neto) | 1 140,50 | |
| | 6734000 Intereses por documentos descontados | 35,00 | |
| | 6391000 Gastos bancarios | 4,50 | |
| | 4511000 Obligación con el banco (valor nominal) | | 1 180,00 |
| Cobro (el cliente pagó al banco) | 4511000 Obligación con el banco | 1 180,00 | |
| | 1234000 Letras en descuento | | 1 180,00 |

### Cobranza libre

La letra 2 va a cobranza libre, con gastos de cobranza de S/ 5,00. Cuando el
banco cobra, haga clic en **Cobro del banco**.

| Asiento | Cuenta | Debe | Haber |
|---|---|---|---|
| Envío a cobranza | 1233000 Letras en cobranza | 1 180,00 | |
| | 1232000 Letras en cartera | | 1 180,00 |
| Cobro del banco | 1041000 Banco (neto) | 1 175,00 | |
| | 6391000 Gastos bancarios | 5,00 | |
| | 1233000 Letras en cobranza | | 1 180,00 |

## Protestar y refinanciar

Si la letra descontada no se paga, el banco la carga en la cuenta. Haga clic en
**Protesto**, elija el banco, la letra y los gastos del protesto (S/ 12,00 en
el ejemplo):

| Cuenta | Descripción | Debe | Haber |
|---|---|---|---|
| 1232000 | Letras en cartera (vuelve a cobrarse al cliente) | 1 180,00 | |
| 1234000 | Letras en descuento | | 1 180,00 |
| 4511000 | Obligación con el banco | 1 180,00 | |
| 1041000 | Banco (cargo por la letra protestada) | | 1 180,00 |
| 6391000 | Gastos bancarios del protesto | 12,00 | |
| 1041000 | Banco (gastos) | | 12,00 |
| **Totales** | | **2 372,00** | **2 372,00** |

La letra queda **Protestada** y vuelve a estar pendiente a cargo del cliente.
La cuenta de letras protestadas es la configurada en **Cuentas de letras**; sin
ella, se usa la de cartera.
Si el protesto se registra fuera del plazo legal, el canje lo anota: revíselo
con el área legal.

Para refinanciar, haga clic en **Refinanciar** en el canje, o use **Acciones ‣
Refinanciación masiva**. Si alguna letra sigue en el banco (cobranza libre o
descuento sin protestar), el asistente lo advierte: registre antes su cobro o
su protesto. La fecha no puede ser anterior al protesto. El canje nuevo trae
solo lo que se debe: las letras
protestadas (desde el apunte del protesto) y las que siguen en cartera; las
cobradas no entran. Confirme, cree las letras nuevas con otras fechas y
**Canjear**: el asiento cierra los saldos de origen sin perder su rastro.

!!! note "Nota"
    Los cobros, liquidaciones y protestos usan el diario del banco y quedan en
    sus cuentas de recibos o pagos pendientes (1041003 / 1041004 en el plan
    peruano) hasta conciliarlos con el extracto, como cualquier pago de
    Odoo.

### Canje masivo

El canje masivo consolida varios canjes ya canjeados de un mismo socio en un
solo registro; los canjes de origen pasan a **Historial de canje**.

## Reportes

- **Canje de letras**: cada canje con su total, saldo y próximo vencimiento
  (en rojo si venció sin cobrarse). Filtros **Con saldo**, **Vencidas sin
  cobrar** y por situación de las letras (en cartera, cobranza libre,
  descuento, protestadas); busque por **N.º de letra**.
- **Perú ‣ Clientes ‣ Letras por cobrar ‣ Letras por cobrar** y **Letras por pagar**: saldo,
  vencidas en rojo, por banco y por situación.
- **Análisis de letras**: tabla dinámica por tipo, moneda y mes de vencimiento.
- Los asientos van al libro diario y al libro de inventarios y balances (detalle
  de las cuentas 12 y 42) de los [libros electrónicos](../fiscal_localizations/peru/ple.md).
- La factura muestra su **Estado de canje** y el canje que la canceló.

![Letras por cobrar con su saldo, vencimiento y banco](bills_of_exchange/letters-receivable.png)

## Casos especiales

| Situación | Qué pasa | Qué hacer |
|---|---|---|
| No aparece ningún diario en el canje | Solo se ofrecen diarios marcados en **Diario de letras** (o, si ninguno lo está, con «letra» y «cobrar» o «pagar» en el nombre) | Marcar o crear el diario |
| No aparece la factura | Solo se ofrecen documentos publicados, con saldo, del socio y de la moneda del diario | Revisar el socio y la moneda; para dólares, usar un diario de letras en US$ |
| «La letra … ya existe» | El número se repite para el mismo cliente y diario | Corregir el número o usar la numeración del diario |
| «No se ha configurado la cuenta» al enviar al banco | Falta la fila de cuenta para ese tipo de letra y moneda | Completar **Cuentas de letras** |
| Se intenta cobrar con **Pagar**, un pago múltiple o una aplicación de documentos una letra que está en el banco (cobranza libre o descuento) | Bloqueado: la letra la cobra el banco | **Cobro del banco** en el canje cuando el banco abone, o **Protesto** si no se pagó (protestada, se puede cobrar directo) |

## Datos de demostración

Una base creada **con datos de demostración** carga, al instalar el módulo, un
ejemplo completo en la compañía **PE Company** (la compañía peruana de la demo
de Odoo, con el plan contable de Perú). Las fechas se calculan respecto del día de la instalación. En una base
sin datos de demostración no se carga nada.

- Cuentas de letras del PCGE (1232, 1233 y 1234 por cobrar; 4230 por pagar) y
  cuentas «Redondeo».
- Diarios **Letras por cobrar** (DLEC) y **Letras por pagar** (DLEP).
- Canje de la factura de cliente de S/ 1 180,00 en tres letras de S/ 393,33 con
  su redondeo de S/ 0,01; la primera, enviada a **cobranza libre**.
- Canje de la factura de proveedor de S/ 2 360,00 en dos letras.

!!! info "Ver también"
    - [Ley 27287, Ley de Títulos Valores](https://www.leyes.congreso.gob.pe/Documentos/Leyes/27287.pdf)
    - [Plan Contable General Empresarial 2019 (MEF)](https://cdn.www.gob.pe/uploads/document/file/315820/PCGE_2019.pdf)
    - [Odoo: pagos](https://www.odoo.com/documentation/19.0/es/applications/finance/accounting/payments.html)
    - [Factoring](factoring.md)
