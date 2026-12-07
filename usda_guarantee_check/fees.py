"""The upfront fee (base / (1 - rate)) and the first-year annual fee. Exact Decimal."""
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from typing import Dict, List, Tuple

from .model import Loan

CENT = Decimal("0.01")


def rnd(loan: Loan, v: Decimal) -> Decimal:
    if loan.rounding == "dollar_down":
        return v.quantize(Decimal(1), rounding=ROUND_DOWN)
    return v.quantize(CENT, rounding=ROUND_HALF_UP)


def cents(v: Decimal) -> Decimal:
    return v.quantize(CENT, rounding=ROUND_HALF_UP)


def base_amount(loan: Loan) -> Decimal:
    return loan.loan["price"] + loan.loan["costs"]


def upfront(loan: Loan) -> Dict[str, Decimal]:
    """Total loan, fee, financed fee and cash due at closing for the declared financing."""
    base, rate, ff = base_amount(loan), loan.upfront_rate, loan.loan["financed"]
    if ff == "all":
        total = rnd(loan, base / (1 - rate))
    elif ff == "none":
        total = rnd(loan, base)
    else:
        total = rnd(loan, base + Decimal(ff))
    fee = rnd(loan, total * rate)
    financed = total - base
    return {"base": base, "total": total, "fee": fee, "financed": financed, "closing": fee - financed, "multiply": rnd(loan, base * (1 + rate))}


def limit(loan: Loan) -> Decimal:
    v = loan.loan["value"]
    return v * Decimal("0.90") if loan.loan["new_construction"] else v


def payment(total: Decimal, rate: Decimal) -> Decimal:
    r = rate / 12
    return total * r / (1 - (1 + r) ** -360)


def balances(total: Decimal, rate: Decimal) -> Tuple[List[Decimal], Decimal]:
    """Exact scheduled balances B0..B12 (start of month 1 to end of month 12) and the payment."""
    r, pay = rate / 12, payment(total, rate)
    out, b = [total], total
    for _ in range(12):
        b = b * (1 + r) - pay
        out.append(b)
    return out, pay


def annual_fee_monthly(loan: Loan, total: Decimal) -> Decimal:
    bal, _ = balances(total, loan.loan["rate"])
    window = bal[:12] if loan.average == "start_of_month" else bal[1:13]
    return cents(sum(window, Decimal(0)) / 12 * loan.annual_rate / 12)
