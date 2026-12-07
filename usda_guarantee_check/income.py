"""Household (eligibility) income, deductions and repayment income. Exact Decimal."""
from decimal import Decimal
from typing import Any, Dict, List

from .model import Loan

ZERO = Decimal(0)
STUDENT_CAP = Decimal(480)
ASSET_LIMIT = Decimal(50000)


def is_dependent(m: Dict[str, Any]) -> bool:
    if m["role"] != "other":
        return False
    return m["age"] < 18 or m["student"] or m["disabled"]


def elderly_household(loan: Loan) -> bool:
    """One elderly or disabled household deduction, only when an applicant on the note is 62 or older or disabled."""
    return any(m["on_note"] and (m["age"] >= 62 or m["disabled"]) for m in loan.members)


def member_income(m: Dict[str, Any]) -> Decimal:
    if m["role"] == "foster":
        return ZERO
    if m["age"] < 18:
        return m["other"]
    earned = m["earned"]
    if m["student"] and m["role"] not in ("head", "spouse"):
        earned = min(earned, STUDENT_CAP)
    return earned + m["other"]


def asset_total(loan: Loan) -> Decimal:
    return sum((b for m in loan.members for b, _ in m["assets"]), ZERO)


def asset_income(loan: Loan) -> Decimal:
    if asset_total(loan) <= ASSET_LIMIT:
        return ZERO
    return sum((b * r for m in loan.members for b, r in m["assets"]), ZERO)


def household(loan: Loan) -> Dict[str, Any]:
    gross = sum((member_income(m) for m in loan.members), ZERO) + asset_income(loan)
    deps = sum(1 for m in loan.members if is_dependent(m))
    dep_amount = loan.dep_amount * deps
    care = sum((min(a, e) for a, e in loan.child_care), ZERO)
    elderly = elderly_household(loan)
    elderly_amount = loan.elderly_amount if elderly else ZERO
    medical = ZERO
    if elderly:
        need = loan.medical + sum((min(a, e) for a, e in loan.disability), ZERO)
        medical = max(ZERO, need - gross * loan.medical_rate)
    adjusted = max(ZERO, gross - dep_amount - care - elderly_amount - medical)
    return {"gross": gross, "dependents": deps, "dep_amount": dep_amount, "care": care, "elderly": elderly_amount, "medical": medical, "adjusted": adjusted}


def repayment_monthly(loan: Loan) -> Decimal:
    """Only parties to the note count."""
    return sum((member_income(m) for m in loan.members if m["on_note"]), ZERO) / 12


def debt_payments(loan: Loan, income: Decimal) -> List[Dict[str, Any]]:
    """Monthly payment counted for each debt (zero when omitted) and the reason."""
    out: List[Dict[str, Any]] = []
    for d in loan.debts:
        kind, pay, bal, months = d["type"], d["payment"], d["balance"], d["months"]
        if kind in ("child_care", "retirement_loan"):
            out.append({"counted": ZERO, "why": "%s is excluded" % kind})
        elif kind == "student" and pay == 0:
            out.append({"counted": bal * Decimal("0.005"), "why": "student loan at 0.50 percent of the balance"})
        elif kind == "revolving" and pay == 0:
            out.append({"counted": bal * Decimal("0.05"), "why": "revolving debt at 5 percent of the balance"})
        elif kind == "installment" and months <= 10 and pay <= income * Decimal("0.05"):
            out.append({"counted": ZERO, "why": "installment with %d months left omitted" % months})
        else:
            out.append({"counted": pay, "why": "payment"})
    return out
