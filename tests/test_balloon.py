import math
import zipfile

import pytest

from fin_schedule.cli import main
from fin_schedule.schedule import Loan, loan_schedule, loan_summary, loan_workbook


def mk(**kw):
    base = dict(principal=30000, annual_rate=0.075, years=4, balloon=10000)
    base.update(kw)
    return Loan(**base)


@pytest.mark.parametrize("kind", ["annuity", "linear"])
@pytest.mark.parametrize("round_cents", [True, False])
@pytest.mark.parametrize("extra", [0, 150])
def test_balloon_schedule_repays_everything(kind, round_cents, extra):
    rows = loan_schedule(mk(kind=kind, round_cents=round_cents, extra=extra))
    assert abs(rows[-1].closing) < 1e-6
    assert math.isclose(sum(r.principal + r.extra for r in rows), 30000, abs_tol=1e-6)


def test_annuity_balloon_closed_form():
    """Exact mode: before the last payment the balance is balloon + one more level payment's principal.

    Closed form (no spreadsheet functions): payment = r*(P*(1+r)^n - B) / ((1+r)^n - 1).
    """
    loan = mk(round_cents=False)
    r, n = 0.075 / 12, 48
    g = (1 + r) ** n
    assert math.isclose(loan.level_payment, r * (30000 * g - 10000) / (g - 1), rel_tol=1e-12)
    rows = loan_schedule(loan)
    assert all(math.isclose(x.payment, loan.level_payment, rel_tol=1e-12) for x in rows[:-1])
    assert math.isclose(rows[-1].payment, loan.level_payment + 10000, rel_tol=1e-9)


def test_zero_rate_balloon():
    loan = mk(annual_rate=0, years=1, principal=1200, balloon=600)
    rows = loan_schedule(loan)
    assert loan.level_payment == 50.0 and rows[-1].payment == 650.0


def test_linear_balloon_equal_principal():
    loan = mk(kind="linear")
    rows = loan_schedule(loan)
    assert loan.equal_principal == 416.67
    assert math.isclose(rows[0].principal, 416.67, abs_tol=1e-9) and math.isclose(rows[-1].principal, 30000 - 416.67 * 47, abs_tol=1e-6)


def test_balloon_summary_and_rounded_final_payment():
    loan = mk()
    s = loan_summary(loan, loan_schedule(loan))
    assert s["balloon"] == 10000 and s["level_payment"] == 546.08 and s["final_payment"] == 10545.92
    assert loan_summary(mk(balloon=0), loan_schedule(mk(balloon=0)))["balloon"] is None


@pytest.mark.parametrize("kw, msg", [
    (dict(balloon=-1), "balloon"), (dict(balloon=30000), "balloon"), (dict(kind="interest-only"), "interest-only"),
])
def test_balloon_validation(kw, msg):
    with pytest.raises(ValueError, match=msg):
        mk(**kw)


def test_workbook_has_balloon_input_and_formulas(tmp_path):
    sheets = loan_workbook(mk())
    inputs = sheets[0]["rows"]
    assert inputs[13][0].startswith("Balloon") and inputs[13][1].value == 10000
    assert inputs[9][1].value.text == "ROUND(-PMT(B3/B4,B5,B2,-B14),2)"
    assert inputs[10][1].value.text == "ROUND((B2-B14)/B5,2)"
    out = tmp_path / "b.xlsx"
    assert main(["loan", "--principal", "30000", "--rate", "7.5", "--years", "4", "--balloon", "10000",
                 "--format", "xlsx", "--out", str(out)]) == 0
    with zipfile.ZipFile(out) as z:
        assert any("PMT(B3/B4,B5,B2,-B14)" in z.read(n).decode() for n in z.namelist() if n.startswith("xl/worksheets/"))


def test_cli_balloon_errors(capsys):
    assert main(["loan", "--principal", "1000", "--rate", "5", "--years", "1", "--balloon", "1000"]) == 2
    assert "balloon" in capsys.readouterr().err
