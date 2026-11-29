"""Financial functions (PMT, IPMT, PPMT, FV, SLN, SYD, DDB, DB) computed with Excel's formula definitions (not yet run in Excel).

Signs follow Excel: money you receive is positive, money you pay is negative.
Inputs are checked the way Excel does, and a bad input raises ValueError.
"""

from __future__ import annotations

import math


def round_half_up(x: float, digits: int = 0) -> float:
    """ROUND as spreadsheets do it: half away from zero, judged on the 15 significant digits shown."""
    from decimal import ROUND_HALF_UP, Decimal

    d = Decimal(repr(float(f"{x:.15g}")))
    return float(d.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP))


def fv(rate: float, nper: float, pmt: float, pv: float = 0.0, type: int = 0) -> float:
    if rate == 0:
        return -(pv + pmt * nper)
    g = (1 + rate) ** nper
    gm1 = math.expm1(nper * math.log1p(rate))  # (1 + rate)^nper - 1 without cancellation for a tiny rate
    return -(pv * g + pmt * (1 + rate * type) * gm1 / rate)


def pmt(rate: float, nper: float, pv: float, fv_: float = 0.0, type: int = 0) -> float:
    if nper == 0:
        raise ValueError("nper must not be 0")
    if rate == 0:
        return -(pv + fv_) / nper
    g = (1 + rate) ** nper
    gm1 = math.expm1(nper * math.log1p(rate))
    return -(rate * (pv * g + fv_)) / ((1 + rate * type) * gm1)


def ipmt(rate: float, per: int, nper: int, pv: float, fv_: float = 0.0, type: int = 0) -> float:
    if per < 1 or per > nper:
        raise ValueError("per must be between 1 and nper")
    p = pmt(rate, nper, pv, fv_, type)
    if type == 1:
        if per == 1:
            return 0.0
        return (fv(rate, per - 2, p, pv, 1) - p) * rate
    return fv(rate, per - 1, p, pv, 0) * rate


def ppmt(rate: float, per: int, nper: int, pv: float, fv_: float = 0.0, type: int = 0) -> float:
    return pmt(rate, nper, pv, fv_, type) - ipmt(rate, per, nper, pv, fv_, type)


def sln(cost: float, salvage: float, life: float) -> float:
    if life == 0:
        raise ValueError("life must not be 0")
    return (cost - salvage) / life


def syd(cost: float, salvage: float, life: float, per: float) -> float:
    if life <= 0 or per < 1 or per > life or salvage < 0:
        raise ValueError("life must be positive, per between 1 and life, salvage not negative")
    return (cost - salvage) * (life - per + 1) * 2 / (life * (life + 1))


def ddb(cost: float, salvage: float, life: int, period: int, factor: float = 2.0) -> float:
    if cost < 0 or salvage < 0 or salvage > cost or life <= 0 or period < 1 or period > life or factor <= 0:
        raise ValueError("invalid DDB arguments")
    rate = factor / life
    book = cost
    dep = 0.0
    for _ in range(period):
        dep = max(0.0, min(book * rate, book - salvage))
        book -= dep
    return dep


def db(cost: float, salvage: float, life: int, period: int, month: int = 12) -> float:
    if cost <= 0 or salvage < 0 or salvage > cost or life <= 0 or period < 1 or period > life + 1 or not 1 <= month <= 12:
        raise ValueError("invalid DB arguments")
    rate = round_half_up(1 - (salvage / cost) ** (1 / life), 3)
    total = 0.0
    dep = 0.0
    for p in range(1, period + 1):
        if p == 1:
            dep = cost * rate * month / 12
        elif p == life + 1:
            dep = (cost - total) * rate * (12 - month) / 12
        else:
            dep = (cost - total) * rate
        total += dep
    return dep
