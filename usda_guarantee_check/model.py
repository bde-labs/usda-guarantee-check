"""Load and validate one loan file. Every problem raises InputError (exit 2). No floats."""
import json
from decimal import Decimal, getcontext
from typing import Any, Callable, Dict, List, Optional, Tuple

getcontext().prec = 60
DIGITS = "0123456789"
YEARS = {"FY2027": (Decimal("0.01"), Decimal("0.0035"))}
ROUNDINGS = ("cent_half_up", "dollar_down")
AVERAGES = ("start_of_month", "end_of_month")
REGIMES = ("hb_2025", "cfr_5611")
ROLES = ("head", "spouse", "other", "foster")
DEBT_TYPES = ("student", "revolving", "installment", "child_care", "retirement_loan", "other")
GUS = ("accept", "refer", "none")
MAX_BYTES = 1000000


class InputError(Exception):
    pass


class Loan:
    def __init__(self, v: Dict[str, Any]) -> None:
        self.__dict__.update(v)


def _obj(v: Any, keys: Tuple[str, ...], where: str) -> Dict[str, Any]:
    if not isinstance(v, dict) or sorted(v) != sorted(keys):
        raise InputError("%s must be an object with exactly the keys %s" % (where, ", ".join(keys)))
    return v


def _dec(v: Any, where: str) -> Decimal:
    if not isinstance(v, str) or not 0 < len(v) <= 20 or v.count(".") > 1 or v[0] == "." or v[-1] == "." or any(c not in DIGITS + "." for c in v):
        raise InputError("%s must be an unsigned decimal string" % where)
    return Decimal(v)


def _opt(v: Any, where: str) -> Optional[Decimal]:
    return None if v is None else _dec(v, where)


def _int(v: Any, where: str, low: int, high: int) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
        raise InputError("%s must be an integer from %d to %d" % (where, low, high))
    return v


def _bool(v: Any, where: str) -> bool:
    if not isinstance(v, bool):
        raise InputError("%s must be true or false" % where)
    return v


def _list(v: Any, where: str, high: int, item: Callable[[Any, str], Any]) -> List[Any]:
    if not isinstance(v, list) or len(v) > high:
        raise InputError("%s must be a list of at most %d items" % (where, high))
    return [item(x, where) for x in v]


def _member(x: Any, w: str) -> Dict[str, Any]:
    o = _obj(x, ("role", "age", "on_note", "full_time_student", "disabled", "annual_earned", "annual_other", "assets"), w)
    if o["role"] not in ROLES:
        raise InputError("%s.role must be one of %s" % (w, ", ".join(ROLES)))

    def asset(a: Any, ww: str) -> Tuple[Decimal, Decimal]:
        p = _obj(a, ("balance", "rate"), ww + ".assets")
        return _dec(p["balance"], ww + ".assets.balance"), _dec(p["rate"], ww + ".assets.rate")
    return {"role": o["role"], "age": _int(o["age"], w + ".age", 0, 120), "on_note": _bool(o["on_note"], w + ".on_note"),
            "student": _bool(o["full_time_student"], w + ".full_time_student"), "disabled": _bool(o["disabled"], w + ".disabled"),
            "earned": _dec(o["annual_earned"], w + ".annual_earned"), "other": _dec(o["annual_other"], w + ".annual_other"),
            "assets": _list(o["assets"], w + ".assets", 20, asset)}


def load_loan(data: Any) -> Loan:
    top = ("settings", "household", "deductions", "loan", "debts", "waiver", "stated")
    d = dict(_obj(data, top, "file"))
    s = _obj(d["settings"], ("fiscal_year", "rounding", "annual_fee_average", "deduction_regime", "deduction_amounts", "income_limit"), "settings")
    if not isinstance(s["fiscal_year"], str) or s["fiscal_year"] not in YEARS:
        raise InputError("settings.fiscal_year must be one of %s" % ", ".join(sorted(YEARS)))
    for key, allowed in (("rounding", ROUNDINGS), ("annual_fee_average", AVERAGES), ("deduction_regime", REGIMES)):
        if s[key] not in allowed:
            raise InputError("settings.%s must be one of %s" % (key, ", ".join(allowed)))
    amounts = s["deduction_amounts"]
    if s["deduction_regime"] == "hb_2025":
        if amounts is not None:
            raise InputError("settings.deduction_amounts must be null for hb_2025")
        dep, eld, med = Decimal(480), Decimal(400), Decimal("0.03")
    else:
        a = _obj(amounts, ("dependent", "elderly", "medical_threshold"), "settings.deduction_amounts")
        dep, eld, med = _dec(a["dependent"], "dependent"), _dec(a["elderly"], "elderly"), _dec(a["medical_threshold"], "medical_threshold")
        if med > 1:
            raise InputError("settings.deduction_amounts.medical_threshold must be at most 1")
    d.update(upfront_rate=YEARS[s["fiscal_year"]][0], annual_rate=YEARS[s["fiscal_year"]][1], rounding=s["rounding"], average=s["annual_fee_average"],
             dep_amount=dep, elderly_amount=eld, medical_rate=med, income_limit=_opt(s["income_limit"], "settings.income_limit"))
    d["members"] = _list(d["household"], "household", 30, _member)
    if not d["members"]:
        raise InputError("household must list at least one member")
    dd = _obj(d["deductions"], ("child_care", "disability", "medical"), "deductions")

    def pair(x: Any, w: str) -> Tuple[Decimal, Decimal]:
        p = _obj(x, ("amount", "earnings"), w)
        return _dec(p["amount"], w + ".amount"), _dec(p["earnings"], w + ".earnings")
    d["child_care"] = _list(dd["child_care"], "deductions.child_care", 20, pair)
    d["disability"] = _list(dd["disability"], "deductions.disability", 20, pair)
    d["medical"] = _dec(dd["medical"], "deductions.medical")
    lo = _obj(d["loan"], ("appraised_value", "purchase_price", "eligible_costs", "fee_financed", "note_rate", "term_months", "monthly_taxes", "monthly_insurance",
                          "hoa", "new_construction_without_warranty", "refinance"), "loan")
    ff = lo["fee_financed"]
    if ff not in ("all", "none"):
        ff = _dec(ff, "loan.fee_financed")
    rate = _dec(lo["note_rate"], "loan.note_rate")
    if not 0 < rate < 1 or lo["term_months"] != 360 or isinstance(lo["term_months"], bool):
        raise InputError("loan.note_rate must be above 0 and below 1 and loan.term_months must be 360")
    d["loan"] = {"value": _dec(lo["appraised_value"], "loan.appraised_value"), "price": _dec(lo["purchase_price"], "loan.purchase_price"),
                 "costs": _dec(lo["eligible_costs"], "loan.eligible_costs"), "financed": ff, "rate": rate, "taxes": _dec(lo["monthly_taxes"], "loan.monthly_taxes"),
                 "insurance": _dec(lo["monthly_insurance"], "loan.monthly_insurance"), "hoa": _dec(lo["hoa"], "loan.hoa"),
                 "new_construction": _bool(lo["new_construction_without_warranty"], "loan.new_construction_without_warranty"),
                 "refinance": _bool(lo["refinance"], "loan.refinance")}
    if d["loan"]["price"] <= 0:
        raise InputError("loan.purchase_price must be above 0")

    def debt(x: Any, w: str) -> Dict[str, Any]:
        o = _obj(x, ("type", "payment", "balance", "months_left"), w)
        if o["type"] not in DEBT_TYPES:
            raise InputError("%s.type must be one of %s" % (w, ", ".join(DEBT_TYPES)))
        return {"type": o["type"], "payment": _dec(o["payment"], w + ".payment"), "balance": _dec(o["balance"], w + ".balance"),
                "months": _int(o["months_left"], w + ".months_left", 0, 600)}
    d["debts"] = _list(d["debts"], "debts", 50, debt)
    wv = _obj(d["waiver"], ("gus_result", "credit_scores", "compensating_factors"), "waiver")
    if wv["gus_result"] not in GUS:
        raise InputError("waiver.gus_result must be one of %s" % ", ".join(GUS))
    factors = wv["compensating_factors"]
    if not isinstance(factors, list) or len(factors) > 10 or any(not isinstance(f, str) or not 1 <= len(f) <= 60 for f in factors):
        raise InputError("waiver.compensating_factors must be a list of up to 10 short strings")
    d["waiver"] = {"gus": wv["gus_result"], "scores": _list(wv["credit_scores"], "waiver.credit_scores", 10, lambda x, y: _int(x, y, 300, 850)),
                   "factors": factors}
    st = _obj(d["stated"], ("total_loan", "upfront_fee", "first_year_monthly_fee", "adjusted_income", "piti_ratio", "td_ratio"), "stated")
    d["stated"] = {k: _opt(v, "stated." + k) for k, v in st.items()}
    return Loan(d)


def _no_float(text: str) -> Any:
    raise InputError("a float literal is not allowed; use a decimal string")


def read_loan(path: str) -> Loan:
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_BYTES + 1)
    except OSError:
        raise InputError("cannot read file")
    if len(raw) > MAX_BYTES:
        raise InputError("larger than %d bytes" % MAX_BYTES)
    try:
        return load_loan(json.loads(raw.decode("utf-8"), parse_float=_no_float, parse_constant=_no_float))
    except UnicodeDecodeError:
        raise InputError("not valid UTF-8")
    except (ValueError, RecursionError):
        raise InputError("invalid JSON")
