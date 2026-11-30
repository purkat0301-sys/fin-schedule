> **Need a loan or depreciation schedule you can check, edit and hand to someone?**
> fin-schedule writes amortization and depreciation schedules as CSV, Markdown, JSON or an **Excel workbook with live formulas**, so changing the rate or the extra payment recalculates the whole table. The numbers are checked against LibreOffice's own `PMT`, `IPMT`, `PPMT`, `SLN`, `SYD`, `DDB` and `DB`. Zero dependencies.

<div align="center">

# fin-schedule

**Loan and depreciation schedules, checked against a spreadsheet engine.**

[![CI](https://github.com/purkat0301-sys/fin-schedule/actions/workflows/ci.yml/badge.svg)](https://github.com/purkat0301-sys/fin-schedule/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Dependencies: 0](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)

<img src="docs/loan.svg" alt="fin-schedule printing a quarterly loan schedule with extra payments" width="900">

<sub>Real output, made with <a href="https://github.com/purkat0301-sys/readme-shots">readme-shots</a>.</sub>

</div>

---

## Why

Online calculators give you a screen; a lender, an accountant or a spreadsheet user wants a table they can audit. Writing the formulas yourself means re-deriving the `PMT`/`IPMT` conventions each time (payment at the start or the end of the period, the rounding of each cent, the last payment that settles the balance). This tool does that once, prints the table, and can write it as a workbook whose cells are formulas on a few yellow input cells.

## Quick start

```bash
pip install git+https://github.com/purkat0301-sys/fin-schedule

# a 250,000 loan at 6.5% for 30 years, monthly
fin-schedule loan --principal 250000 --rate 6.5 --years 30 --format csv > loan.csv

# with an extra 200 a month and real dates, as a workbook
fin-schedule loan --principal 250000 --rate 6.5 --years 30 --extra 200 --start 2027-01-01 --format xlsx --out loan.xlsx

# an asset, declining balance
fin-schedule depreciation --cost 12000 --salvage 1000 --life 5 --method ddb
```

## What it does

| Command | Options |
|---|---|
| `loan` | `--type annuity` (level payment), `linear` (equal principal), `interest-only`; `--per-year 1, 2, 4, 12, 26, 52`; `--extra` principal every period; `--balloon` amount left for the last payment (annuity, linear); `--start` date; `--exact` to skip rounding each period to cents |
| `depreciation` | `--method sl` (straight line), `syd` (sum of years' digits), `ddb` (declining balance, `--factor`), `db` (Excel's fixed-declining `DB`, `--month` for a part first year) |

- Output: `--format md` (default), `csv`, `json`, `xlsx` (with `--out`). Exit codes: `0` ok, `2` bad input.
- The workbook has an `Inputs` sheet and a schedule sheet. Yellow cells (principal, rate, extra payment, start date, balloon, cost, salvage) can be changed and everything recalculates. The row count, payments per year and type are fixed when the file is made.
- Formula cells carry their calculated value, so previews and readers that do not calculate still show numbers.
- The functions `pmt`, `ipmt`, `ppmt`, `fv`, `sln`, `syd`, `ddb`, `db` are in `fin_schedule.funcs` with Excel's sign convention (money you pay is negative).

<div align="center"><img src="docs/depreciation.svg" alt="fin-schedule printing a fixed-declining-balance depreciation schedule" width="700"></div>

## What was measured

[docs/EVAL.md](docs/EVAL.md) has the numbers. LibreOffice Calc 25.2.3 is the oracle: the expected value is whatever it computes, and every workbook is written without cached values so it has to calculate.

- **20,000 random argument sets** for the eight functions on a fresh seed, run once after the last change: **0 disagreements** (11,624 equal numbers, 7,482 both errors, 894 listed known differences). Earlier batches found real bugs: argument limits that differ from LibreOffice, and a precision loss with a tiny rate (LibreOffice was the more accurate one), now fixed.
- **800 random workbooks** (600 loans, 200 assets, 472,134 cells, fresh seed) written by this tool, calculated by LibreOffice, and compared cell by cell with the Python schedule: **0 cells different**.
- **Balloon loans (0.2.0):** another 800 random workbooks on a new seed, 261 of them with a balloon, 411,211 cells: **0 cells different**.
- 79 unit tests, on Python 3.10 to 3.13, including the worked examples from Microsoft's function pages.

## Limits

- The workbook and the Python engine share one recurrence, so agreement proves the formulas compute what the code computes, not that the convention suits your lender (see EVAL.md). Compare the first rows with your loan documents.
- Only LibreOffice was used as an oracle. Excel was not run. Where LibreOffice and Excel references disagree (`SYD` outside its period range), we follow the Excel references and say so in EVAL.md.
- No day-count conventions (actual/360, 30/360), no variable rates, no fees, no tax rules. A balloon is paid together with the last scheduled payment. Payments fall one period after `--start`, on the same day of the month clamped to month end (like `EDATE`); weekly and fortnightly loans use 7 and 14 days.
- `DB` needs a salvage above zero, and `ddb`/`db` take whole periods only.
- This is a calculator, not financial advice.

## Compared with other options

- [numpy-financial](https://pypi.org/project/numpy-financial/) (known library, not run for this README) has `pmt`, `ipmt`, `ppmt` and friends as functions but does not write schedules or workbooks, and it has no `SYD`, `DDB` or `DB`.
- A GitHub search on 2026-11-29 for amortization and depreciation schedules found mostly small web apps and one-off spreadsheets; none was run.

## Develop

```bash
python -m pip install -r requirements-dev.txt -e .
python -m pytest
```

`eval/` needs LibreOffice (`soffice` on the PATH) and is not run in CI. Dependencies are pinned in `requirements-dev.txt`, and the workflow actions are pinned to commit SHAs. Plan: [ROADMAP.md](ROADMAP.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## License

MIT, see [LICENSE](LICENSE).
