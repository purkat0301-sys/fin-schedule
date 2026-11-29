import datetime as dt
import math

import pytest

from fin_schedule.schedule import Asset, Loan, add_months, depreciation_schedule, loan_schedule, loan_summary, serial


def test_add_months_clamps_to_month_end():
    assert add_months(dt.date(2027, 1, 31), 1) == dt.date(2027, 2, 28)
    assert add_months(dt.date(2028, 1, 31), 1) == dt.date(2028, 2, 29)
    assert add_months(dt.date(2027, 8, 30), 6) == dt.date(2028, 2, 29)
    assert add_months(dt.date(2027, 12, 15), 2) == dt.date(2028, 2, 15)


def test_serial_numbers_match_the_spreadsheet_epoch():
    assert serial(dt.date(1900, 3, 1)) == 61
    assert serial(dt.date(2027, 1, 1)) == 46388


def mk(**kw):
    base = dict(principal=10000, annual_rate=0.06, years=2)
    base.update(kw)
    return Loan(**base)


@pytest.mark.parametrize("kind", ["annuity", "linear", "interest-only"])
@pytest.mark.parametrize("round_cents", [True, False])
@pytest.mark.parametrize("extra", [0, 250])
def test_balance_ends_at_zero_and_principal_is_repaid(kind, round_cents, extra):
    loan = mk(kind=kind, round_cents=round_cents, extra=extra)
    rows = loan_schedule(loan)
    assert len(rows) == 24
    assert abs(rows[-1].closing) < 1e-6
    assert math.isclose(sum(r.principal + r.extra for r in rows), 10000, abs_tol=1e-6)
    for a, b in zip(rows, rows[1:]):
        assert math.isclose(b.opening, a.closing, abs_tol=1e-9)


def test_annuity_level_payment_and_total_interest():
    loan = mk(principal=250000, annual_rate=0.065, years=30)
    rows = loan_schedule(loan)
    assert loan.level_payment == 1580.17
    assert rows[0].payment == 1580.17 and rows[0].interest == 1354.17
    assert abs(loan_summary(loan, rows)["total_interest"] - 318861.0) < 15  # about 318,861 over 360 payments


def test_linear_has_equal_principal_and_falling_payments():
    rows = loan_schedule(mk(kind="linear", years=1, principal=1200, annual_rate=0.12))
    assert all(abs(r.principal - 100) < 1e-9 for r in rows)
    assert rows[0].payment > rows[-1].payment


def test_interest_only_pays_balance_at_the_end():
    rows = loan_schedule(mk(kind="interest-only", principal=1000, annual_rate=0.12, years=1))
    assert all(r.principal == 0 for r in rows[:-1]) and abs(rows[-1].principal - 1000) < 1e-9


def test_extra_payments_shorten_the_loan():
    base = loan_schedule(mk(years=5))
    fast = loan_schedule(mk(years=5, extra=300))
    paid = [r for r in fast if r.payment > 0]
    assert len(paid) < len(base)
    assert sum(r.interest for r in fast) < sum(r.interest for r in base)


def test_zero_rate():
    rows = loan_schedule(mk(annual_rate=0, years=1, principal=1200))
    assert all(r.interest == 0 and r.payment == 100 for r in rows)


def test_dates_one_period_after_start():
    rows = loan_schedule(mk(years=1, start=dt.date(2027, 1, 31)))
    assert [r.date for r in rows[:3]] == [dt.date(2027, 2, 28), dt.date(2027, 3, 31), dt.date(2027, 4, 30)]
    weekly = loan_schedule(mk(years=0.1, per_year=52, start=dt.date(2027, 1, 1)))
    assert weekly[1].date - weekly[0].date == dt.timedelta(days=7)
    assert loan_schedule(mk())[0].date is None


@pytest.mark.parametrize(
    "kw",
    [dict(principal=0), dict(annual_rate=-0.1), dict(per_year=5), dict(extra=-1), dict(kind="bullet"), dict(years=0.001), dict(years=1000)],
)
def test_loan_validation(kw):
    with pytest.raises(ValueError):
        mk(**kw)


def test_depreciation_methods_end_where_expected():
    for m in ("sl", "syd"):
        rows = depreciation_schedule(Asset(12000, 2000, 5, m))
        assert math.isclose(rows[-1]["book_value"], 2000)
    ddb = depreciation_schedule(Asset(12000, 2000, 5, "ddb"))
    assert ddb[-1]["book_value"] >= 2000 - 1e-9 and ddb[0]["depreciation"] == 4800
    db = depreciation_schedule(Asset(12000, 1000, 5, "db", month=6))
    assert len(db) == 6


def test_depreciation_validation():
    for bad in (dict(cost=0, salvage=0, life=5), dict(cost=100, salvage=200, life=5), dict(cost=100, salvage=0, life=0), dict(cost=100, salvage=0, life=5, method="db"), dict(cost=100, salvage=1, life=5, method="x")):
        with pytest.raises(ValueError):
            Asset(**bad)
