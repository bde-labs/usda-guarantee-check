"""Ratio limits and the 32/44 waiver test."""
from decimal import Decimal
from typing import Any, Dict, List, Tuple


def limits(income: Decimal) -> Tuple[Decimal, Decimal, Decimal, Decimal]:
    """Monthly 29 percent, 41 percent, 32 percent and 44 percent of repayment income."""
    return income * Decimal("0.29"), income * Decimal("0.41"), income * Decimal("0.32"), income * Decimal("0.44")


def waiver_problems(r_piti: Decimal, r_td: Decimal, waiver: Dict[str, Any]) -> List[str]:
    """Empty when GUS accepted the file, or when PITI <= 32, TD <= 44, every score is 680 or more and a factor is listed."""
    if waiver["gus"] == "accept":
        return []
    why: List[str] = []
    if r_piti > Decimal("0.32") or r_td > Decimal("0.44"):
        why.append("ratios are over 32/44")
    if not waiver["scores"] or min(waiver["scores"]) < 680:
        why.append("a credit score is under 680")
    if not waiver["factors"]:
        why.append("no compensating factor")
    return why
