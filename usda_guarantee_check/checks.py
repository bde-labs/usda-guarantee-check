"""The four checks. One finding list per file."""
from decimal import Decimal
from typing import List, Optional

from .fees import annual_fee_monthly, cents, limit, payment, upfront
from .income import debt_payments, household, repayment_monthly
from .model import Loan
from .ratios import waiver_problems

CENT = Decimal("0.01")
FEE, ANNUAL, INCOME, RATIOS = "upfront-fee", "annual-fee", "household-income", "ratios"
HUNDRED = Decimal(100)


class Finding:
    def __init__(self, name: str, check: str, severity: str, message: str) -> None:
        self.name, self.check, self.severity, self.message = name, check, severity, message

    def line(self) -> str:
        return "%s %s %s: %s" % (self.name, self.check, self.severity, self.message)


def money(v: Decimal) -> str:
    return "%s" % cents(v)


def differs(expected: Decimal, stated: Optional[Decimal]) -> bool:
    return stated is not None and abs(expected - stated) > CENT


def pct(v: Decimal) -> str:
    return "%s" % cents(v * HUNDRED)


def file_findings(name: str, loan: Loan) -> List[Finding]:
    out: List[Finding] = []

    def add(check: str, sev: str, msg: str) -> None:
        out.append(Finding(name, check, sev, msg))

    st = loan.stated
    up = upfront(loan)
    add(FEE, "info", "base %s, total loan %s, fee %s, financed %s, due at closing %s" % (
        money(up["base"]), money(up["total"]), money(up["fee"]), money(up["financed"]), money(up["closing"])))
    if differs(up["total"], st["total_loan"]):
        add(FEE, "error", "total loan mismatch: expected %s, stated %s" % (money(up["total"]), money(st["total_loan"] or Decimal(0))))
        if st["total_loan"] is not None and not differs(up["multiply"], st["total_loan"]):
            add(FEE, "info", "the stated total equals base x (1 + rate), %s; the fee is financed as base / (1 - rate)" % money(up["multiply"]))
    if differs(up["fee"], st["upfront_fee"]):
        add(FEE, "error", "upfront fee mismatch: expected %s, stated %s" % (money(up["fee"]), money(st["upfront_fee"] or Decimal(0))))
    cap = limit(loan) + up["financed"]
    if up["total"] > cap:
        add(FEE, "error", "loan %s exceeds the value limit %s plus the financed fee %s" % (money(up["total"]), money(limit(loan)), money(up["financed"])))
    elif up["total"] > limit(loan):
        add(FEE, "info", "loan %s is above the value limit %s by %s, within the financed fee" % (money(up["total"]), money(limit(loan)), money(up["total"] - limit(loan))))

    fee = annual_fee_monthly(loan, up["total"])
    pay = payment(up["total"], loan.loan["rate"])
    add(ANNUAL, "info", "first-year annual fee %s a month (%s balances), principal and interest %s" % (money(fee), loan.average, money(pay)))
    if differs(fee, st["first_year_monthly_fee"]):
        add(ANNUAL, "error", "first-year monthly fee mismatch: expected %s, stated %s" % (money(fee), money(st["first_year_monthly_fee"] or Decimal(0))))

    h = household(loan)
    add(INCOME, "info", "gross %s, dependents %d x %s, child care %s, elderly %s, medical %s, adjusted %s" % (
        money(h["gross"]), h["dependents"], money(loan.dep_amount), money(h["care"]), money(h["elderly"]), money(h["medical"]), money(h["adjusted"])))
    if differs(h["adjusted"], st["adjusted_income"]):
        add(INCOME, "error", "adjusted income mismatch: expected %s, stated %s" % (money(h["adjusted"]), money(st["adjusted_income"] or Decimal(0))))
    if loan.income_limit is not None:
        if h["adjusted"] > loan.income_limit:
            add(INCOME, "error", "adjusted income %s is over the limit %s" % (money(h["adjusted"]), money(loan.income_limit)))
        elif h["adjusted"] * 10 >= loan.income_limit * 9:
            add(INCOME, "warn", "adjusted income %s is within 10 percent of the limit %s" % (money(h["adjusted"]), money(loan.income_limit)))

    income = repayment_monthly(loan)
    piti = pay + loan.loan["taxes"] + loan.loan["insurance"] + loan.loan["hoa"] + fee
    debts = sum((d["counted"] for d in debt_payments(loan, income)), Decimal(0))
    if income == 0:
        add(RATIOS, "error", "no repayment income: no party to the note has income")
        return out
    r_piti, r_td = piti / income, (piti + debts) / income
    add(RATIOS, "info", "repayment income %s a month, PITI %s (%s percent), debts %s, total debt %s percent" % (
        money(income), money(piti), pct(r_piti), money(debts), pct(r_td)))
    for label, expected, stated in (("piti_ratio", r_piti, st["piti_ratio"]), ("td_ratio", r_td, st["td_ratio"])):
        if stated is not None and abs(expected * HUNDRED - stated) > CENT:
            add(RATIOS, "error", "%s mismatch: expected %s, stated %s" % (label, pct(expected), money(stated)))
    if r_piti > Decimal("0.29") or r_td > Decimal("0.41"):
        w = loan.waiver
        why = waiver_problems(r_piti, r_td, w)
        if loan.loan["refinance"]:
            add(RATIOS, "info", "ratios are over 29/41 on a refinance; the 32/44 waiver test is not applied")
        elif why:
            add(RATIOS, "error", "ratios are over 29/41 without a valid waiver: " + ", ".join(why))
        else:
            add(RATIOS, "info", "ratios are over 29/41 with a valid waiver (%s)" % ("GUS accept" if w["gus"] == "accept" else "32/44, scores and factors"))
    return out
