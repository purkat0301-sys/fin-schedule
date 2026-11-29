import math

import pytest

from fin_schedule import funcs


def approx(a, b, tol=0.005):
    return abs(a - b) <= tol


def test_pmt_documented_example():
    assert approx(funcs.pmt(0.08 / 12, 10, 10000), -1037.03)


def test_pmt_type_1_and_zero_rate():
    assert approx(funcs.pmt(0.08 / 12, 10, 10000, 0, 1), -1030.16)
    assert funcs.pmt(0, 10, 1000) == -100
    assert funcs.pmt(0, 10, 1000, 200) == -120


def test_ipmt_ppmt_documented_example():
    assert approx(funcs.ipmt(0.10 / 12, 1, 36, 8000), -66.67)
    assert approx(funcs.ipmt(0.10, 3, 3, 8000), -292.45)


def test_interest_plus_principal_is_payment():
    for per in (1, 7, 36):
        assert math.isclose(funcs.ipmt(0.004, per, 36, 8000) + funcs.ppmt(0.004, per, 36, 8000), funcs.pmt(0.004, 36, 8000))


def test_ipmt_first_period_of_annuity_due_is_zero():
    assert funcs.ipmt(0.01, 1, 12, 1000, 0, 1) == 0.0


def test_fv():
    assert approx(funcs.fv(0.06 / 12, 10, -200, -500, 1), 2581.40)


def test_loan_balance_runs_to_zero():
    r, n, pv = 0.005, 60, 10000
    p = funcs.pmt(r, n, pv)
    assert abs(funcs.fv(r, n, p, pv)) < 1e-8


def test_sln_syd_documented_examples():
    assert funcs.sln(30000, 7500, 10) == 2250
    assert approx(funcs.syd(30000, 7500, 10, 1), 4090.91)
    assert approx(funcs.syd(30000, 7500, 10, 10), 409.09)


def test_ddb_documented_examples():
    assert approx(funcs.ddb(2400, 300, 3650, 1), 1.32)
    assert approx(funcs.ddb(2400, 300, 120, 1), 40.00)
    assert approx(funcs.ddb(2400, 300, 10, 1), 480.00)
    assert approx(funcs.ddb(2400, 300, 10, 2, 1.5), 306.00)
    assert approx(funcs.ddb(2400, 300, 10, 10), 22.12)


def test_db_documented_example():
    expected = [186083.33, 259639.42, 176814.44, 120410.64, 81999.64, 55841.76, 15845.10]
    got = [funcs.db(1_000_000, 100_000, 6, p, 7) for p in range(1, 8)]
    for g, e in zip(got, expected):
        assert approx(g, e)


def test_db_rate_rounds_half_up():
    assert funcs.round_half_up(2.675, 2) == 2.68
    assert funcs.round_half_up(-2.675, 2) == -2.68
    assert funcs.round_half_up(0.0005, 3) == 0.001


@pytest.mark.parametrize(
    "call",
    [
        lambda: funcs.pmt(0.01, 0, 100),
        lambda: funcs.ipmt(0.01, 0, 12, 100),
        lambda: funcs.ipmt(0.01, 13, 12, 100),
        lambda: funcs.sln(100, 10, 0),
        lambda: funcs.syd(100, 10, 5, 6),
        lambda: funcs.syd(100, -1, 5, 1),
        lambda: funcs.ddb(100, 10, 5, 0),
        lambda: funcs.ddb(100, 200, 5, 1),
        lambda: funcs.db(100, 10, 5, 1, 13),
        lambda: funcs.db(0, 10, 5, 1),
    ],
)
def test_bad_arguments_raise(call):
    with pytest.raises(ValueError):
        call()


def test_ddb_never_goes_below_salvage():
    total = sum(funcs.ddb(10000, 1000, 5, p) for p in range(1, 6))
    assert math.isclose(total, 9000)
