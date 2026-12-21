"""Cronograma de una venta financiada por el propio proveedor.

Funciones puras (sin ORM). Convenciones:

* La tasa es la **TEA** con año de 360 días y días reales de cada periodo:
  ``saldo × ((1 + TEA)^(días / 360) − 1)``.
* El interés compensatorio del precio no pagado lleva **IGV** (Ley del IGV, art. 14):
  en el método francés la cuota fija incluye capital, interés e IGV del interés.
* El interés se calcula solo sobre el saldo de capital: el interés no pagado no se
  capitaliza (Código Civil, art. 1249).
"""
from dateutil.relativedelta import relativedelta

DAYS_BASIS = 360.0


def period_rate(tea, days):
    """Tasa efectiva de ``days`` días a partir de la TEA (en %)."""
    return (1 + tea / 100.0) ** (days / DAYS_BASIS) - 1 if tea and days > 0 else 0.0


def due_dates(first_due, count, months, day):
    """Vencimientos desde ``first_due``, cada ``months`` meses, el día ``day`` (o el
    último del mes si no existe)."""
    return [first_due] + [first_due + relativedelta(months=months * index, day=day)
                          for index in range(1, count)]


def interest_rows(principals, start, tea, igv, rnd):
    """Filas del cronograma a partir del capital de cada vencimiento
    ``[(fecha, capital)]``. Un vencimiento anterior a ``start`` no genera interés,
    pero su capital sigue en el saldo hasta entonces."""
    rows = []
    balance = rnd(sum(amount for _date, amount in principals))
    previous = start
    for date, principal in principals:
        interest = rnd(balance * period_rate(tea, (date - previous).days))
        tax = rnd(interest * igv)
        previous = max(previous, date)
        balance = rnd(balance - principal)
        rows.append({'date_due': date, 'principal': principal, 'interest': interest, 'interest_tax': tax,
                     'amount': rnd(principal + interest + tax), 'balance': balance})
    return rows


def principals(financed, tea, start, dates, method, igv, rnd):
    """Capital de cada cuota: ``french`` (cuota total fija) o ``german`` (capital fijo).
    La última cuota absorbe el redondeo."""
    result = []
    balance = financed
    if method == 'german' or not tea:
        share = rnd(financed / len(dates))
        for date in dates[:-1]:
            result.append((date, share))
            balance = rnd(balance - share)
        return result + [(dates[-1], balance)]
    rates, previous = [], start
    for date in dates:
        rates.append(period_rate(tea, (date - previous).days))
        previous = date
    factor, discount = 1.0, 0.0
    for rate in rates:
        factor /= 1 + rate * (1 + igv)
        discount += factor
    installment = financed / discount
    for date, rate in zip(dates[:-1], rates[:-1]):
        interest = rnd(balance * rate)
        principal = rnd(installment - interest - rnd(interest * igv))
        result.append((date, principal))
        balance = rnd(balance - principal)
    return result + [(dates[-1], balance)]


def annual_cost(financed, flows):
    """TCEA (%): tasa efectiva anual (360 días) que iguala el importe financiado con
    los pagos ``[(días, importe)]``. Bisección: con pagos posteriores al inicio y suma
    mayor o igual que lo financiado, el valor presente decrece con la tasa."""
    flows = [(days, amount) for days, amount in flows if amount]
    if financed <= 0 or not flows or sum(amount for _days, amount in flows) <= financed:
        return 0.0

    def present_value(rate):
        return sum(amount / (1 + rate) ** (days / DAYS_BASIS) for days, amount in flows)

    low, high = 0.0, 1.0
    while present_value(high) > financed:
        high *= 2
        if high > 1e6:
            return 0.0
    for _step in range(200):
        middle = (low + high) / 2
        if present_value(middle) > financed:
            low = middle
        else:
            high = middle
        if high - low < 1e-10:
            break
    return (low + high) / 2 * 100.0
