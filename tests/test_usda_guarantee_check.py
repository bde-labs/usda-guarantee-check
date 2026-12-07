import contextlib
import copy
import io
import json
import os
import unittest
from decimal import Decimal
from typing import Any, Dict, List

from usda_guarantee_check.checks import file_findings
from usda_guarantee_check.cli import main
from usda_guarantee_check.fees import annual_fee_monthly, upfront
from usda_guarantee_check.income import debt_payments, household, repayment_monthly
from usda_guarantee_check.model import InputError, Loan, load_loan
from usda_guarantee_check.ratios import limits, waiver_problems

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = Decimal


def path(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


def sample(name: str) -> Dict[str, Any]:
    with open(path(name), "rb") as fh:
        data: Dict[str, Any] = json.loads(fh.read().decode("utf-8"))
    return data


def make(settings: Any = None, loan: Any = None, members: Any = None, debts: Any = None, deductions: Any = None, stated: Any = None, waiver: Any = None) -> Loan:
    d = copy.deepcopy(sample("loan_clean.json"))
    d["settings"].update(settings or {})
    d["loan"].update(loan or {})
    d["stated"] = dict(d["stated"], **(stated or {}))
    d["waiver"].update(waiver or {})
    if members is not None:
        d["household"] = members
    if debts is not None:
        d["debts"] = debts
    if deductions is not None:
        d["deductions"].update(deductions)
    return load_loan(d)


def person(role: str = "other", age: int = 30, note: bool = False, student: bool = False, disabled: bool = False, earned: str = "0", other: str = "0") -> Dict[str, Any]:
    return {"role": role, "age": age, "on_note": note, "full_time_student": student, "disabled": disabled, "annual_earned": earned, "annual_other": other, "assets": []}


def lines(loan: Loan) -> List[str]:
    return [f.line() for f in file_findings("f", loan)]


def run_cli(*args: str) -> List[Any]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(args))
    return [code, out.getvalue(), err.getvalue()]


class UsdaGuaranteeCheckTests(unittest.TestCase):
    def test_divide_not_multiply(self) -> None:
        a = upfront(make(loan={"purchase_price": "100000", "eligible_costs": "0"}))
        self.assertEqual([a["total"], a["fee"], a["multiply"]], [D("101010.10"), D("1010.10"), D("101000.00")])
        b = make(loan={"purchase_price": "153500"})
        self.assertEqual(upfront(b)["total"], D("155050.51"))
        c = make(settings={"rounding": "dollar_down"}, loan={"purchase_price": "153500"})
        self.assertEqual(upfront(c)["total"], D("155050"))
        out = lines(make(loan={"purchase_price": "153500"}, stated={"total_loan": "155035"}))
        self.assertIn("f upfront-fee error: total loan mismatch: expected 155050.51, stated 155035.00", out)
        self.assertTrue(any("the stated total equals base x (1 + rate), 155035.00" in x for x in out))
        self.assertFalse(any("total loan mismatch" in x for x in lines(make(loan={"purchase_price": "153500"}, stated={"total_loan": "155050.51"}))))

    def test_partial_financing(self) -> None:
        a = upfront(make(loan={"purchase_price": "100000", "fee_financed": "500"}))
        self.assertEqual([a["total"], a["fee"], a["financed"], a["closing"]], [D("100500"), D("1005.00"), D("500"), D("505.00")])
        n = upfront(make(loan={"purchase_price": "100000", "fee_financed": "none"}))
        self.assertEqual([n["total"], n["fee"], n["financed"], n["closing"]], [D("100000"), D("1000.00"), D("0"), D("1000.00")])
        self.assertTrue(any("total loan 100500.00, fee 1005.00, financed 500.00, due at closing 505.00" in x for x in lines(make(loan={"purchase_price": "100000", "fee_financed": "500"}))))

    def test_loan_over_value_only_by_fee(self) -> None:
        ok = lines(make(loan={"purchase_price": "100000", "appraised_value": "100000"}))
        self.assertFalse(any("exceeds the value limit" in x for x in ok))
        self.assertTrue(any("upfront-fee info: loan 101010.10 is above the value limit 100000.00 by 1010.10, within the financed fee" in x for x in ok))
        over = lines(make(loan={"purchase_price": "100500", "appraised_value": "100000"}))
        self.assertTrue(any("upfront-fee error: loan 101515.15 exceeds the value limit 100000.00 plus the financed fee 1015.15" in x for x in over))
        new = lines(make(loan={"purchase_price": "95000", "appraised_value": "100000", "new_construction_without_warranty": True}))
        self.assertTrue(any("exceeds the value limit 90000.00" in x for x in new))

    def test_annual_fee_average_policy(self) -> None:
        loan = {"purchase_price": "100000", "note_rate": "0.06"}
        start = make(settings={"annual_fee_average": "start_of_month"}, loan=loan)
        end = make(settings={"annual_fee_average": "end_of_month"}, loan=loan)
        total = upfront(start)["total"]
        self.assertEqual([total, annual_fee_monthly(start, total), annual_fee_monthly(end, total)], [D("101010.10"), D("29.30"), D("29.27")])
        out = lines(make(settings={"annual_fee_average": "end_of_month"}, loan=loan, stated={"first_year_monthly_fee": "29.30"}))
        self.assertIn("f annual-fee error: first-year monthly fee mismatch: expected 29.27, stated 29.30", out)

    def test_household_case_study(self) -> None:
        h = household(make())
        self.assertEqual([h["gross"], h["dep_amount"], h["care"], h["adjusted"]], [D("92638.80"), D("1440"), D("2400"), D("88798.80")])
        self.assertEqual(h["dependents"], 3)
        self.assertEqual(lines(make(stated={"adjusted_income": "88798.80"}))[2][:25], "f household-income info: ")
        self.assertIn("f household-income error: adjusted income mismatch: expected 88798.80, stated 92638.80", lines(make(stated={"adjusted_income": "92638.80"})))
        limit = lines(make(settings={"income_limit": "88000"}))
        self.assertTrue(any("household-income error: adjusted income 88798.80 is over the limit 88000.00" in x for x in limit))
        near = lines(make(settings={"income_limit": "95000"}))
        self.assertTrue(any("household-income warn: adjusted income 88798.80 is within 10 percent of the limit 95000.00" in x for x in near))
        rich = [{"balance": "60000", "rate": "0.01"}]
        head = person("head", 40, True, earned="50000")
        head["assets"] = rich
        self.assertEqual(household(make(members=[head]))["gross"], D("50600"))

    def test_student_480_cap_and_minor_excluded(self) -> None:
        base = [person("head", 40, True, earned="50000")]
        student = person("other", 20, student=True, earned="5000")
        self.assertEqual(household(make(members=base + [student]))["gross"], D("50480"))
        spouse = person("spouse", 20, True, student=True, earned="5000")
        self.assertEqual(household(make(members=base + [spouse]))["gross"], D("55000"))
        minor = person("other", 16, earned="8000", other="1200")
        self.assertEqual(household(make(members=base + [minor]))["gross"], D("51200"))
        foster = person("foster", 9, earned="0", other="3000")
        h = household(make(members=base + [foster]))
        self.assertEqual([h["gross"], h["dependents"]], [D("50000"), 0])
        self.assertEqual(household(make(members=base + [student]))["dependents"], 1)

    def test_elderly_needs_applicant(self) -> None:
        base = [person("head", 40, True, earned="50000")]
        elder = person("other", 67, False)
        h = household(make(members=base + [elder]))
        self.assertEqual([h["elderly"], h["medical"], h["dependents"]], [D("0"), D("0"), 0])
        borrower = household(make(members=[person("head", 67, True, earned="50000")]))
        self.assertEqual(borrower["elderly"], D("400"))
        disabled = household(make(members=[person("head", 50, True, disabled=True, earned="50000")]))
        self.assertEqual(disabled["elderly"], D("400"))
        no_care = household(make(members=base + [elder], deductions={"medical": "20000"}))
        self.assertEqual(no_care["medical"], D("0"))

    def test_deduction_regimes_differ(self) -> None:
        elderly = [person("head", 67, True, earned="92638.80"), person("other", 5)]
        ded = {"medical": "12000", "child_care": []}
        hb = household(make(members=elderly, deductions=ded))
        self.assertEqual([hb["dep_amount"], hb["elderly"], hb["medical"]], [D("480"), D("400"), D("9220.836")])
        cfr = household(make(settings={"deduction_regime": "cfr_5611", "deduction_amounts": {"dependent": "480", "elderly": "525", "medical_threshold": "0.10"}},
                             members=elderly, deductions=ded))
        self.assertEqual([cfr["dep_amount"], cfr["elderly"], cfr["medical"]], [D("480"), D("525"), D("2736.120")])
        with self.assertRaises(InputError):
            make(settings={"deduction_regime": "cfr_5611"})
        with self.assertRaises(InputError):
            make(settings={"deduction_amounts": {"dependent": "480", "elderly": "525", "medical_threshold": "0.10"}})

    def test_ratio_waiver_rules(self) -> None:
        self.assertEqual(limits(D("6860")), (D("1989.40"), D("2812.60"), D("2195.20"), D("3018.40")))
        ok = {"gus": "refer", "scores": [700, 680], "factors": ["reserves"]}
        self.assertEqual(waiver_problems(D("0.30"), D("0.42"), ok), [])
        self.assertEqual(waiver_problems(D("0.30"), D("0.42"), dict(ok, scores=[700, 679])), ["a credit score is under 680"])
        self.assertEqual(waiver_problems(D("0.33"), D("0.42"), ok), ["ratios are over 32/44"])
        self.assertEqual(waiver_problems(D("0.30"), D("0.45"), dict(ok, factors=[])), ["ratios are over 32/44", "no compensating factor"])
        self.assertEqual(waiver_problems(D("0.40"), D("0.60"), dict(ok, gus="accept", scores=[500])), [])
        busy = [{"type": "student", "payment": "0", "balance": "20000", "months_left": 120}, {"type": "revolving", "payment": "0", "balance": "18000", "months_left": 0}]
        free = {"td_ratio": None}
        out = lines(make(debts=busy, stated=free, waiver={"gus_result": "refer", "credit_scores": [700, 679], "compensating_factors": ["reserves"]}))
        self.assertIn("f ratios error: ratios are over 29/41 without a valid waiver: a credit score is under 680", out)
        good = lines(make(debts=busy, stated=free, waiver={"gus_result": "refer", "credit_scores": [700, 680], "compensating_factors": ["reserves"]}))
        self.assertTrue(any("ratios are over 29/41 with a valid waiver (32/44, scores and factors)" in x for x in good))
        refi = lines(make(debts=busy, stated=free, loan={"refinance": True}, waiver={"gus_result": "refer", "credit_scores": [600], "compensating_factors": []}))
        self.assertTrue(any("on a refinance; the 32/44 waiver test is not applied" in x for x in refi))
        self.assertFalse(any(" error: " in x for x in refi))
        self.assertTrue(any("no repayment income" in x for x in lines(make(members=[person("head", 40, False, earned="50000")]))))

    def test_student_loan_half_percent_and_10_month_omit(self) -> None:
        loan = make()
        income = repayment_monthly(loan)
        self.assertEqual(income, D("92638.80") / 12)

        def counted(*debts: Dict[str, Any]) -> List[Decimal]:
            return [x["counted"] for x in debt_payments(make(debts=list(debts)), income)]

        def debt(kind: str, pay: str, bal: str, months: int) -> Dict[str, Any]:
            return {"type": kind, "payment": pay, "balance": bal, "months_left": months}
        self.assertEqual(counted(debt("student", "0", "20000", 120), debt("student", "250", "20000", 120)), [D("100.000"), D("250")])
        self.assertEqual(counted(debt("revolving", "0", "3000", 0), debt("revolving", "35", "3000", 0)), [D("150.00"), D("35")])
        self.assertEqual(counted(debt("installment", "200", "1800", 10), debt("installment", "200", "2000", 11), debt("installment", "400", "4000", 10)),
                         [D("0"), D("200"), D("400")])
        self.assertEqual(counted(debt("child_care", "300", "0", 0), debt("retirement_loan", "300", "9000", 40), debt("other", "75", "900", 12)), [D("0"), D("0"), D("75")])
        self.assertEqual(sum(counted(debt("student", "0", "20000", 120), debt("installment", "200", "1800", 10)), D(0)), D("100.000"))

    def test_float_input_exit_2(self) -> None:
        code, out, err = run_cli(path("loan_float.json"))
        self.assertEqual([code, out], [2, ""])
        self.assertIn("a float literal is not allowed", err)
        bad = copy.deepcopy(sample("loan_clean.json"))
        bad["settings"]["fiscal_year"] = "FY2020"
        with self.assertRaises(InputError):
            load_loan(bad)
        bad = copy.deepcopy(sample("loan_clean.json"))
        bad["loan"]["term_months"] = 240
        with self.assertRaises(InputError):
            load_loan(bad)
        bad = copy.deepcopy(sample("loan_clean.json"))
        bad["loan"]["purchase_price"] = 280000
        with self.assertRaises(InputError):
            load_loan(bad)
        self.assertEqual(run_cli("--bogus")[0], 2)
        self.assertEqual(run_cli()[0], 2)
        self.assertEqual(run_cli(path("missing.json"))[0], 2)

    def test_cli_clean_sample_exit_0(self) -> None:
        code, out, err = run_cli(path("loan_clean.json"))
        self.assertEqual([code, err], [0, ""])
        self.assertTrue(out.endswith("files: 1, errors: 0, warnings: 0" + chr(10)))
        self.assertTrue(all(32 <= ord(c) < 127 or c == chr(10) for c in out))

    def test_cli_bad_sample_exit_1(self) -> None:
        code, out, err = run_cli(path("loan_bad.json"))
        self.assertEqual([code, err], [1, ""])
        for check in ("upfront-fee error", "annual-fee error", "household-income error", "household-income warn", "ratios error"):
            self.assertIn(check, out)
        self.assertTrue(out.endswith("files: 1, errors: 7, warnings: 1" + chr(10)))


if __name__ == "__main__":
    unittest.main()
