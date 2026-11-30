"""Compare fin-schedule with LibreOffice Calc, an independent spreadsheet engine.

  python eval/run_eval.py functions --seed 1 --n 4000
  python eval/run_eval.py schedules --seed 1 --n 300

functions   random arguments for PMT, IPMT, PPMT, FV, SLN, SYD, DDB and DB are put in a workbook as formulas
            (no cached values, so LibreOffice has to calculate them) and compared with funcs.py.
schedules   random loans and assets are written with the workbook writer without cached values, calculated by
            LibreOffice, and every cell of the result is compared with the Python schedule.

Nothing is labelled by hand: the expected value is whatever LibreOffice computes. Only counts are printed.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import random
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from fin_schedule import funcs  # noqa: E402
from fin_schedule.schedule import (Asset, Loan, depreciation_schedule, depreciation_workbook, loan_schedule, loan_workbook,  # noqa: E402
                                   serial)
from fin_schedule.xlsxw import write_xlsx  # noqa: E402

CSV_FILTER = "csv:Text - txt - csv (StarCalc):44,34,76,1,,0,false,false,false,false,false,-1"


def lo_convert(files: list[Path], outdir: Path) -> None:
    cmd = ["soffice", "--headless", "--convert-to", CSV_FILTER, "--outdir", str(outdir)] + [str(f) for f in files]
    subprocess.run(cmd, check=True, capture_output=True, timeout=1800)


def num(s: str):
    try:
        return float(s)
    except ValueError:
        pass
    try:  # LibreOffice writes date cells as text even when asked for raw values
        return float(serial(dt.date.fromisoformat(s)))
    except ValueError:
        return None  # an error value such as #NUM! or Err:502


def close(a: float, b: float, rel: float = 1e-9) -> bool:
    return abs(a - b) <= rel * max(1.0, abs(a), abs(b))


# ---- functions ---------------------------------------------------------------------------------------------

def gen_cases(rnd: random.Random, n: int) -> list[tuple[str, tuple]]:
    cases = []
    for _ in range(n):
        fn = rnd.choice(["PMT", "IPMT", "PPMT", "FV", "SLN", "SYD", "DDB", "DB"])
        rate = rnd.choice([0, 0, rnd.uniform(0, 0.02), rnd.uniform(0, 0.3) / 12, rnd.uniform(-0.01, 0.0)])
        nper = rnd.choice([1, 2, 12, 36, 60, 360, rnd.randint(1, 480), 0])
        pv = rnd.choice([rnd.uniform(1, 1e6), -rnd.uniform(1, 1e6), 0])
        fvv = rnd.choice([0, 0, rnd.uniform(-1e5, 1e5)])
        typ = rnd.choice([0, 1])
        per = rnd.choice([1, nper, rnd.randint(1, max(nper, 1)), nper + 1, 0])
        cost = rnd.choice([rnd.uniform(1, 1e6), 1000, 0, -5])
        salvage = rnd.choice([0, rnd.uniform(0, 1) * abs(cost), cost * 1.5, 1])
        life = rnd.choice([1, 3, 5, 10, rnd.randint(1, 40), 0])
        period = rnd.choice([1, life, rnd.randint(1, max(life, 1)), life + 1, 0])
        factor = rnd.choice([2, 2, 1.5, 3, 1, 0])
        month = rnd.choice([12, 12, 6, 1, 7, 13, 0])
        if fn in ("PMT", "FV"):
            cases.append((fn, (rate, nper, pv, fvv, typ)))
        elif fn in ("IPMT", "PPMT"):
            cases.append((fn, (rate, per, nper, pv, fvv, typ)))
        elif fn == "SLN":
            cases.append((fn, (cost, salvage, life)))
        elif fn == "SYD":
            cases.append((fn, (cost, salvage, life, period)))
        elif fn == "DDB":
            cases.append((fn, (cost, salvage, life, period, factor)))
        else:
            cases.append((fn, (cost, salvage, life, period, month)))
    return cases


PY = {"PMT": funcs.pmt, "FV": funcs.fv, "IPMT": funcs.ipmt, "PPMT": funcs.ppmt, "SLN": funcs.sln, "SYD": funcs.syd, "DDB": funcs.ddb, "DB": funcs.db}


def cmd_functions(a) -> int:
    rnd = random.Random(a.seed)
    cases = gen_cases(rnd, a.n)
    rows = []
    for fn, args in cases:
        rows.append([f"{fn}({','.join(repr(float(x)) for x in args)})"])
    from fin_schedule.xlsxw import Formula

    work = Path(tempfile.mkdtemp(prefix="finsched-"))
    try:
        write_xlsx(work / "f.xlsx", [{"name": "F", "rows": [[Formula(r[0], None)] for r in rows]}])
        lo_convert([work / "f.xlsx"], work)
        got = [row[0] for row in csv.reader(open(work / "f-F.csv", encoding="utf-8"))]
    finally:
        if not a.keep:
            shutil.rmtree(work, ignore_errors=True)
    if len(got) != len(cases):
        print(f"row count mismatch: {len(got)} vs {len(cases)}")
        return 1
    per = Counter()
    bad = Counter()
    kinds = Counter()
    for (fn, args), g in zip(cases, got):
        lo = num(g)
        try:
            args2 = list(args)
            if fn in ("IPMT", "PPMT"):
                args2[1], args2[2], args2[5] = int(args2[1]), int(args2[2]), int(args2[5])
            elif fn in ("PMT", "FV"):
                args2[4] = int(args2[4])
            elif fn in ("DDB", "DB", "SYD"):
                args2[2] = int(args2[2]) if fn != "SYD" else args2[2]
                args2[3] = int(args2[3])
                if fn == "DB":
                    args2[4] = int(args2[4])
            mine = PY[fn](*args2)
        except (ValueError, ZeroDivisionError, OverflowError):
            mine = None
        per[fn] += 1
        if lo is None and mine is None:
            kinds["both error"] += 1
        elif lo is not None and mine is not None and close(lo, mine):
            kinds["both value, equal"] += 1
        elif fn == "SYD" and lo is not None and mine is None and (args[3] < 1 or args[3] > args[2] or args[1] < 0) and args[2] > 0:
            kinds["known difference: SYD with per outside 1..life or negative salvage (LibreOffice returns a number; Excel references document #NUM!, and so do we)"] += 1
        elif fn in ("PMT", "IPMT", "PPMT") and lo is not None and mine is None and args[1 if fn == "PMT" else 2] == 0:
            kinds["known difference: nper = 0 (we report an error; LibreOffice returns an arbitrary huge number for some inputs)"] += 1
        else:
            kinds["DISAGREE"] += 1
            bad[fn] += 1
            if a.show and kinds["DISAGREE"] <= a.show:
                print("  e.g.", fn, args, "LO:", g, "ours:", mine)
    print(f"cases: {len(cases)} (seed {a.seed})")
    for k, v in sorted(kinds.items()):
        print(f"{k}: {v}")
    print("per function (cases / disagreements): " + ", ".join(f"{f} {per[f]}/{bad[f]}" for f in sorted(per)))
    return 0 if not bad else 1


# ---- schedules ---------------------------------------------------------------------------------------------

def gen_loan(rnd: random.Random, balloon_share: float = 0.0) -> Loan:
    ppy = rnd.choice([12, 12, 12, 4, 2, 1, 26, 52])
    years = rnd.choice([1, 2, 5, 10, 30, 0.5, 2.5, 15])
    nper_cap = 600
    years = max(years, 1 / ppy * 2)
    while round(years * ppy) > nper_cap:
        years /= 2
    principal = round(rnd.choice([1000, 2500, 18999.99, 250000, 1234567.89, rnd.uniform(500, 900000)]), 2)
    kind = rnd.choice(["annuity", "annuity", "linear", "interest-only"])
    balloon = 0.0
    if kind != "interest-only" and rnd.random() < balloon_share:
        balloon = round(principal * rnd.choice([0.1, 0.3, 0.5, rnd.uniform(0.01, 0.95)]), 2)
    return Loan(
        principal=principal,
        annual_rate=rnd.choice([0, 0.01, 0.0399, 0.065, 0.1, rnd.uniform(0, 0.25)]),
        years=years, per_year=ppy, kind=kind,
        extra=rnd.choice([0, 0, 0, 50, 333.33, 1000]),
        start=rnd.choice([None, dt.date(2027, 1, 31), dt.date(2028, 2, 29), dt.date(2026, 12, 1), dt.date(2027, 8, 30)]),
        round_cents=rnd.choice([True, True, False]),
        balloon=balloon,
    )


def read_sheet(path: Path) -> list[list[str]]:
    return list(csv.reader(open(path, encoding="utf-8")))


def cmd_schedules(a) -> int:
    rnd = random.Random(a.seed)
    work = Path(tempfile.mkdtemp(prefix="finsched-"))
    try:
        loans = [gen_loan(rnd, a.balloon_share) for _ in range(a.n)]
        assets = []
        for _ in range(a.n // 3):
            m = rnd.choice(["sl", "syd", "ddb", "db"])
            cost = round(rnd.uniform(1000, 900000), 2)
            salv = round(rnd.choice([0, 1, rnd.uniform(0, 0.4)]) * (cost if m != "db" else 1) if m != "db" else rnd.uniform(1, 0.4 * cost), 2)
            assets.append(Asset(cost, salv, rnd.choice([1, 3, 5, 7, 10, 25]), m, rnd.choice([2.0, 1.5, 3.0]), rnd.choice([12, 12, 6, 1])))
        files = []
        for i, ln in enumerate(loans):
            write_xlsx(work / f"loan{i}.xlsx", loan_workbook(ln, cached=False))
            files.append(work / f"loan{i}.xlsx")
        for i, asset in enumerate(assets):
            write_xlsx(work / f"asset{i}.xlsx", depreciation_workbook(asset, cached=False))
            files.append(work / f"asset{i}.xlsx")
        for k in range(0, len(files), 100):
            lo_convert(files[k:k + 100], work)
        cells = bad_cells = 0
        bad_sched = 0
        by_kind = Counter()
        bad_kind = Counter()
        examples = []
        for i, ln in enumerate(loans):
            mine = loan_schedule(ln)
            lo = read_sheet(work / f"loan{i}-Loan.csv")[1:]
            kind = f"{ln.kind}{'+balloon' if ln.balloon else ''}{'/rounded' if ln.round_cents else '/exact'}"
            by_kind[kind] += 1
            ok = len(lo) == len(mine)
            if ok:
                for r, row in zip(mine, lo):
                    exp = [r.n, serial(r.date) if r.date else None, r.opening, r.payment, r.interest, r.principal, r.extra, r.closing]
                    for e, g in zip(exp, row):
                        if e is None:
                            continue
                        cells += 1
                        gv = num(g)
                        if gv is None or not close(gv, e, 1e-9) and abs(gv - e) > 1e-6:
                            bad_cells += 1
                            ok = False
                            if len(examples) < a.show:
                                examples.append((i, kind, r.n, e, g))
            if not ok:
                bad_sched += 1
                bad_kind[kind] += 1
        for i, asset in enumerate(assets):
            mine = depreciation_schedule(asset)
            lo = read_sheet(work / f"asset{i}-Depreciation.csv")[1:]
            kind = f"depreciation/{asset.method}"
            by_kind[kind] += 1
            ok = len(lo) == len(mine)
            if ok:
                for r, row in zip(mine, lo):
                    for e, g in zip([r["period"], r["depreciation"], r["accumulated"], r["book_value"]], row):
                        cells += 1
                        gv = num(g)
                        if gv is None or abs(gv - e) > 1e-6 * max(1, abs(e)):
                            bad_cells += 1
                            ok = False
                            if len(examples) < a.show:
                                examples.append((i, kind, r["period"], e, g))
            if not ok:
                bad_sched += 1
                bad_kind[kind] += 1
    finally:
        if not a.keep:
            shutil.rmtree(work, ignore_errors=True)
    print(f"workbooks: {len(loans)} loans, {len(assets)} assets (seed {a.seed}); cells compared: {cells}")
    print(f"workbooks with any cell different: {bad_sched}   cells different: {bad_cells}")
    print("per kind (workbooks / different): " + ", ".join(f"{k} {by_kind[k]}/{bad_kind[k]}" for k in sorted(by_kind)))
    for e in examples:
        print("  e.g.", e)
    return 0 if not bad_sched else 1


def main() -> int:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, n in (("functions", 4000), ("schedules", 300)):
        s = sub.add_parser(name)
        s.add_argument("--seed", type=int, default=1)
        s.add_argument("--n", type=int, default=n)
        s.add_argument("--keep", action="store_true")
        s.add_argument("--show", type=int, default=0, help="print this many example disagreements")
        s.add_argument("--balloon-share", type=float, default=0.0,
                       help="schedules: share of annuity/linear loans that get a random balloon (0.0 to 1.0)")
    a = p.parse_args()
    return {"functions": cmd_functions, "schedules": cmd_schedules}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
