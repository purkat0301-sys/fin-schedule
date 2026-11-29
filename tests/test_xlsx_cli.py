import csv
import io
import json
import re
import zipfile
from xml.etree import ElementTree as ET

import pytest

from fin_schedule.cli import main
from fin_schedule.schedule import Loan, loan_workbook
from fin_schedule.xlsxw import Cell, Formula, col_letter, ref, write_xlsx


def test_col_letters():
    assert [col_letter(i) for i in (1, 26, 27, 52, 703)] == ["A", "Z", "AA", "AZ", "AAA"]
    assert ref(3, 2) == "B3"


def test_workbook_is_valid_zip_and_xml(tmp_path):
    f = tmp_path / "w.xlsx"
    write_xlsx(f, [{"name": "A & B", "rows": [["x < y", 1, 2.5, True, None, Formula("SUM(B1:C1)", 3.5), Formula("A1", "x < y"), Cell(0.05, "percent")]]}])
    with zipfile.ZipFile(f) as z:
        assert z.testzip() is None
        for n in z.namelist():
            ET.fromstring(z.read(n))
        sheet = z.read("xl/worksheets/sheet1.xml").decode()
        assert "<f>SUM(B1:C1)</f><v>3.5</v>" in sheet and "x &lt; y" in sheet
        assert 'name="A &amp; B"' in z.read("xl/workbook.xml").decode()


def test_uncached_formulas_have_no_value(tmp_path):
    f = tmp_path / "w.xlsx"
    write_xlsx(f, [{"name": "S", "rows": [[Formula("1+1", None)]]}])
    sheet = zipfile.ZipFile(f).read("xl/worksheets/sheet1.xml").decode()
    assert "<f>1+1</f></c>" in sheet and "<v>" not in sheet


def test_loan_workbook_formulas_and_cache():
    loan = Loan(10000, 0.06, 1)
    cached = loan_workbook(loan, cached=True)
    bare = loan_workbook(loan, cached=False)
    cell = cached[1]["rows"][1][3]  # first payment, D2
    assert isinstance(cell.value, Formula) and cell.value.cached is not None
    assert bare[1]["rows"][1][3].value.cached is None
    assert cell.value.text.startswith("IF(A2=Inputs!$B$5")
    assert [s["name"] for s in cached] == ["Inputs", "Loan"]


def run(capsys, *a):
    code = main([str(x) for x in a])
    return code, capsys.readouterr()


def test_cli_loan_csv(capsys):
    code, out = run(capsys, "loan", "--principal", "10000", "--rate", "6", "--years", "1", "--format", "csv")
    rows = list(csv.reader(io.StringIO(out.out)))
    assert code == 0 and rows[0][:3] == ["n", "opening", "payment"] and len(rows) == 13 and rows[-1][-1] == "0.00"


def test_cli_loan_json_and_dates(capsys):
    code, out = run(capsys, "loan", "--principal", "1200", "--rate", "0", "--years", "1", "--start", "2027-01-31", "--format", "json")
    data = json.loads(out.out)
    assert data["summary"]["total_interest"] == 0 and data["rows"][0]["date"] == "2027-02-28"


def test_cli_depreciation_md(capsys):
    code, out = run(capsys, "depreciation", "--cost", "12000", "--salvage", "2000", "--life", "5", "--method", "syd")
    assert code == 0 and "| 1 | 3333.33 |" in out.out and "final book value: 2000.00" in out.out


def test_cli_xlsx_needs_out_and_writes(tmp_path, capsys):
    code, out = run(capsys, "loan", "--principal", "1000", "--rate", "5", "--years", "1", "--format", "xlsx")
    assert code == 2 and "--out" in out.err
    f = tmp_path / "l.xlsx"
    code, out = run(capsys, "loan", "--principal", "1000", "--rate", "5", "--years", "1", "--format", "xlsx", "--out", f)
    assert code == 0 and zipfile.is_zipfile(f)
    sheet = zipfile.ZipFile(f).read("xl/worksheets/sheet2.xml").decode()
    assert len(re.findall(r"<row ", sheet)) == 13


@pytest.mark.parametrize("args", [["loan", "--principal", "0", "--rate", "5", "--years", "1"], ["depreciation", "--cost", "100", "--salvage", "500", "--life", "3"], ["loan", "--principal", "10", "--rate", "5", "--years", "1", "--start", "2027-13-01"]])
def test_cli_errors_exit_2(args, capsys):
    code, out = run(capsys, *args)
    assert code == 2 and out.err.startswith("fin-schedule:")
