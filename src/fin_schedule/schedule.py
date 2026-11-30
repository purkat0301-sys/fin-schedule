"""Loan and depreciation schedules.

The loan recurrence (per period, r = annual rate / payments per year):

  interest   = opening * r
  payment    = annuity: MIN(opening + interest, level payment)   (the last payment settles the balance)
               linear:  MIN(opening, (principal - balloon) / n) + interest
               interest-only: interest (the last payment adds the balance)
  principal  = payment - interest
  extra      = MIN(extra per period, opening - principal)
  closing    = opening - principal - extra

A balloon B (annuity and linear only) is a part of the principal left for the last payment:
the level payment is -PMT(r, n, principal, -B), and the last payment, which settles the
balance, therefore includes B.

With rounding on, the level payment, the interest and the equal principal are rounded to cents.
The Excel writer uses the same recurrence as live formulas, so the workbook can be recalculated.
"""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass, field

from . import funcs
from .xlsxw import Cell, Formula, ref

KINDS = ("annuity", "linear", "interest-only")
METHODS = ("sl", "syd", "ddb", "db")
EXCEL_EPOCH = dt.date(1899, 12, 30)


def serial(d: dt.date) -> int:
    return (d - EXCEL_EPOCH).days


def add_months(d: dt.date, months: int) -> dt.date:
    """EDATE: same day of month, clamped to the end of a shorter month."""
    y, m = divmod(d.year * 12 + d.month - 1 + months, 12)
    return dt.date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


@dataclass
class Loan:
    principal: float
    annual_rate: float  # fraction, 0.065 for 6.5%
    years: float
    per_year: int = 12
    kind: str = "annuity"
    extra: float = 0.0
    start: dt.date | None = None
    round_cents: bool = True
    balloon: float = 0.0

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {', '.join(KINDS)}")
        if self.principal <= 0:
            raise ValueError("principal must be positive")
        if self.annual_rate < 0:
            raise ValueError("rate must not be negative")
        if self.per_year not in (1, 2, 4, 12, 26, 52):
            raise ValueError("payments per year must be 1, 2, 4, 12, 26 or 52")
        if self.extra < 0:
            raise ValueError("extra payment must not be negative")
        if self.balloon < 0 or self.balloon >= self.principal:
            raise ValueError("balloon must be 0 or more and less than the principal")
        if self.balloon and self.kind == "interest-only":
            raise ValueError("an interest-only loan already repays everything at the end; balloon is for annuity or linear")
        self.nper = int(round(self.years * self.per_year))
        if self.nper < 1:
            raise ValueError("the loan needs at least one payment")
        if self.nper > 5000:
            raise ValueError("more than 5000 payments is not supported")

    @property
    def rate(self) -> float:
        return self.annual_rate / self.per_year

    def rnd(self, x: float) -> float:
        return funcs.round_half_up(x, 2) if self.round_cents else x

    @property
    def level_payment(self) -> float:
        return self.rnd(-funcs.pmt(self.rate, self.nper, self.principal, -self.balloon))

    @property
    def equal_principal(self) -> float:
        return self.rnd((self.principal - self.balloon) / self.nper)

    def date(self, n: int) -> dt.date | None:
        if self.start is None:
            return None
        if self.per_year in (26, 52):
            return self.start + dt.timedelta(days=n * (364 // self.per_year))
        return add_months(self.start, n * (12 // self.per_year))


@dataclass
class Row:
    n: int
    date: dt.date | None
    opening: float
    payment: float
    interest: float
    principal: float
    extra: float
    closing: float


def loan_schedule(loan: Loan) -> list[Row]:
    rows: list[Row] = []
    opening = loan.principal
    level = loan.level_payment
    equal_principal = loan.equal_principal
    for n in range(1, loan.nper + 1):
        interest = loan.rnd(opening * loan.rate)
        last = n == loan.nper
        if loan.kind == "annuity":
            payment = opening + interest if last else min(opening + interest, level)
        elif loan.kind == "linear":
            payment = (opening if last else min(opening, equal_principal)) + interest
        else:
            payment = opening + interest if last else interest
        principal = payment - interest
        extra = max(0.0, min(loan.extra, opening - principal))
        closing = opening - principal - extra
        rows.append(Row(n, loan.date(n), opening, payment, interest, principal, extra, closing))
        opening = closing
    return rows


def loan_summary(loan: Loan, rows: list[Row]) -> dict:
    paid = [r for r in rows if r.payment > 0 or r.extra > 0]
    interest = sum(r.interest for r in rows)
    return {
        "payments_scheduled": loan.nper,
        "payments_made": len(paid),
        "level_payment": round(loan.level_payment, 2) if loan.kind == "annuity" else None,
        "balloon": round(loan.balloon, 2) if loan.balloon else None,
        "final_payment": round(paid[-1].payment + paid[-1].extra, 2) if paid else None,
        "total_interest": round(interest, 2),
        "total_paid": round(sum(r.payment + r.extra for r in rows), 2),
        "last_payment_date": paid[-1].date.isoformat() if paid and paid[-1].date else None,
    }


# ---- depreciation -------------------------------------------------------------------------------

@dataclass
class Asset:
    cost: float
    salvage: float
    life: int
    method: str = "sl"
    factor: float = 2.0
    month: int = 12

    def __post_init__(self) -> None:
        if self.method not in METHODS:
            raise ValueError(f"method must be one of {', '.join(METHODS)}")
        if self.cost <= 0 or self.salvage < 0 or self.salvage > self.cost:
            raise ValueError("cost must be positive and salvage between 0 and cost")
        if self.life < 1 or self.life > 200:
            raise ValueError("life must be between 1 and 200 periods")
        if not 1 <= self.month <= 12:
            raise ValueError("month must be 1 to 12")
        if self.method == "db" and self.salvage == 0:
            raise ValueError("the fixed-declining method (db) needs a salvage value above 0")

    @property
    def periods(self) -> int:
        return self.life + (1 if self.method == "db" and self.month < 12 else 0)

    def dep(self, period: int) -> float:
        if self.method == "sl":
            return funcs.sln(self.cost, self.salvage, self.life)
        if self.method == "syd":
            return funcs.syd(self.cost, self.salvage, self.life, period)
        if self.method == "ddb":
            return funcs.ddb(self.cost, self.salvage, self.life, period, self.factor)
        return funcs.db(self.cost, self.salvage, self.life, period, self.month)


def depreciation_schedule(a: Asset) -> list[dict]:
    out, acc = [], 0.0
    for p in range(1, a.periods + 1):
        d = a.dep(p)
        acc += d
        out.append({"period": p, "depreciation": d, "accumulated": acc, "book_value": a.cost - acc})
    return out


# ---- workbook -----------------------------------------------------------------------------------

def loan_workbook(loan: Loan, cached: bool = True) -> list[dict]:
    """Inputs sheet + Loan sheet whose cells are formulas on the inputs."""
    rows = loan_schedule(loan)
    I = "Inputs!"
    rd = (lambda e: f"ROUND({e},2)") if loan.round_cents else (lambda e: e)
    c = (lambda v: v) if cached else (lambda v: None)
    inputs = [
        ["Loan inputs (yellow cells can be changed; the other cells are fixed when the file is made)", None],
        ["Principal", Cell(loan.principal, "input_money")],
        ["Annual interest rate", Cell(loan.annual_rate, "input_percent")],
        ["Payments per year", Cell(loan.per_year, "int")],
        ["Number of payments", Cell(loan.nper, "int")],
        ["Extra payment per period", Cell(loan.extra, "input_money")],
        ["Start date", Cell(serial(loan.start), "input_date") if loan.start else None],
        ["Type", Cell(loan.kind)],
        [None, None],
        ["Level payment (annuity)", Cell(Formula(rd("-PMT(B3/B4,B5,B2,-B14)"), c(loan.level_payment)), "money")],
        ["Equal principal (linear)", Cell(Formula(rd("(B2-B14)/B5"), c(loan.equal_principal)), "money")],
        ["Total interest", Cell(Formula(f"SUM(Loan!E2:E{loan.nper + 1})", c(sum(r.interest for r in rows))), "money_bold")],
        ["Total paid", Cell(Formula(f"SUM(Loan!D2:D{loan.nper + 1})+SUM(Loan!G2:G{loan.nper + 1})", c(sum(r.payment + r.extra for r in rows))), "money_bold")],
        ["Balloon (part of the principal paid with the last payment)", Cell(loan.balloon, "input_money")],
    ]
    head = ["Payment", "Date", "Opening balance", "Payment", "Interest", "Principal", "Extra", "Closing balance"]
    sched: list[list] = [[Cell(h, "bold") for h in head]]
    step_months = 12 // loan.per_year if loan.per_year not in (26, 52) else 0
    for r in rows:
        k = r.n + 1  # sheet row
        opening = "Inputs!B2" if r.n == 1 else f"H{k - 1}"
        interest = rd(f"C{k}*{I}$B$3/{I}$B$4")
        if loan.kind == "annuity":
            pay = f"IF(A{k}={I}$B$5,C{k}+E{k},MIN(C{k}+E{k},{I}$B$10))"
        elif loan.kind == "linear":
            pay = f"IF(A{k}={I}$B$5,C{k},MIN(C{k},{I}$B$11))+E{k}"
        else:
            pay = f"IF(A{k}={I}$B$5,C{k}+E{k},E{k})"
        if loan.start is None:
            date_cell = None
        elif step_months:
            date_cell = Cell(Formula(f"EDATE({I}$B$7,A{k}*{step_months})", c(serial(r.date))), "date")
        else:
            date_cell = Cell(Formula(f"{I}$B$7+A{k}*{364 // loan.per_year}", c(serial(r.date))), "date")
        sched.append([
            r.n,
            date_cell,
            Cell(Formula(opening, c(r.opening)), "money"),
            Cell(Formula(pay, c(r.payment)), "money"),
            Cell(Formula(interest, c(r.interest)), "money"),
            Cell(Formula(f"D{k}-E{k}", c(r.principal)), "money"),
            Cell(Formula(f"MAX(0,MIN({I}$B$6,C{k}-F{k}))", c(r.extra)), "money"),
            Cell(Formula(f"C{k}-F{k}-G{k}", c(r.closing)), "money"),
        ])
    return [
        {"name": "Inputs", "rows": inputs, "widths": [46, 16]},
        {"name": "Loan", "rows": sched, "widths": [9, 12, 17, 14, 14, 14, 12, 17], "freeze_row": 1},
    ]


def depreciation_workbook(a: Asset, cached: bool = True) -> list[dict]:
    rows = depreciation_schedule(a)
    c = (lambda v: v) if cached else (lambda v: None)
    inputs = [
        ["Asset inputs (yellow cells can be changed; the other cells are fixed when the file is made)", None],
        ["Cost", Cell(a.cost, "input_money")],
        ["Salvage value", Cell(a.salvage, "input_money")],
        ["Life (periods)", Cell(a.life, "int")],
        ["Method", Cell(a.method)],
        ["Factor (ddb)", Cell(a.factor, "input_int") if a.method == "ddb" else None],
        ["First-year months (db)", Cell(a.month, "input_int") if a.method == "db" else None],
    ]
    fn = {
        "sl": lambda k: "SLN(Inputs!$B$2,Inputs!$B$3,Inputs!$B$4)",
        "syd": lambda k: f"SYD(Inputs!$B$2,Inputs!$B$3,Inputs!$B$4,A{k})",
        "ddb": lambda k: f"DDB(Inputs!$B$2,Inputs!$B$3,Inputs!$B$4,A{k},Inputs!$B$6)",
        "db": lambda k: f"DB(Inputs!$B$2,Inputs!$B$3,Inputs!$B$4,A{k},Inputs!$B$7)",
    }[a.method]
    sched: list[list] = [[Cell(h, "bold") for h in ("Period", "Depreciation", "Accumulated", "Book value")]]
    for r in rows:
        k = r["period"] + 1
        acc = f"B{k}" if k == 2 else f"C{k - 1}+B{k}"
        sched.append([
            r["period"],
            Cell(Formula(fn(k), c(r["depreciation"])), "money"),
            Cell(Formula(acc, c(r["accumulated"])), "money"),
            Cell(Formula(f"Inputs!$B$2-C{k}", c(r["book_value"])), "money"),
        ])
    return [{"name": "Inputs", "rows": inputs, "widths": [40, 16]}, {"name": "Depreciation", "rows": sched, "widths": [9, 16, 16, 16], "freeze_row": 1}]
