"""Command line: fin-schedule loan ... | fin-schedule depreciation ..."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import sys
from pathlib import Path

from . import __version__
from .schedule import (KINDS, METHODS, Asset, Loan, depreciation_schedule, depreciation_workbook, loan_schedule, loan_summary,
                       loan_workbook)
from .xlsxw import write_xlsx


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fin-schedule", description="Loan and depreciation schedules as CSV, Markdown, JSON or an Excel workbook with live formulas.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(s):
        s.add_argument("--format", choices=["csv", "md", "json", "xlsx"], default="md")
        s.add_argument("--out", type=Path, metavar="FILE", help="write here instead of stdout (required for xlsx)")

    L = sub.add_parser("loan", help="amortization schedule")
    L.add_argument("--principal", type=float, required=True)
    L.add_argument("--rate", type=float, required=True, metavar="PERCENT", help="annual interest rate in percent, for example 6.5")
    L.add_argument("--years", type=float, required=True)
    L.add_argument("--per-year", type=int, default=12, help="payments per year: 1, 2, 4, 12, 26 or 52 (default 12)")
    L.add_argument("--type", choices=KINDS, default="annuity", dest="kind")
    L.add_argument("--extra", type=float, default=0.0, help="extra principal paid every period")
    L.add_argument("--balloon", type=float, default=0.0,
                   help="amount left for the last payment (annuity or linear), e.g. a car loan's final payment")
    L.add_argument("--start", metavar="YYYY-MM-DD", help="loan start date; payments fall one period later each")
    L.add_argument("--exact", action="store_true", help="do not round to cents each period")
    common(L)

    D = sub.add_parser("depreciation", help="depreciation schedule")
    D.add_argument("--cost", type=float, required=True)
    D.add_argument("--salvage", type=float, default=0.0)
    D.add_argument("--life", type=int, required=True, help="number of periods (years)")
    D.add_argument("--method", choices=METHODS, default="sl", help="sl straight line, syd sum of years' digits, ddb declining balance, db fixed declining (Excel DB)")
    D.add_argument("--factor", type=float, default=2.0, help="ddb factor (default 2)")
    D.add_argument("--month", type=int, default=12, help="db: months in the first year (default 12)")
    common(D)
    return p


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.2f}"
    if isinstance(v, dt.date):
        return v.isoformat()
    return str(v)


def _md(header: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---:" if i else "---" for i, _ in enumerate(header)) + "|"]
    out += ["| " + " | ".join(_fmt(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _render(fmt: str, header: list[str], rows: list[list], summary: dict, records: list[dict]) -> str:
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(header)
        w.writerows([[_fmt(c) for c in r] for r in rows])
        return buf.getvalue()
    if fmt == "json":
        return json.dumps({"summary": summary, "rows": records}, indent=2, default=lambda o: o.isoformat()) + "\n"
    lines = [f"- {k.replace('_', ' ')}: {_fmt(v) if v is not None else 'n/a'}" for k, v in summary.items() if v is not None]
    return "\n".join(lines) + "\n\n" + _md(header, rows) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "loan":
            start = dt.date.fromisoformat(args.start) if args.start else None
            loan = Loan(args.principal, args.rate / 100, args.years, args.per_year, args.kind, args.extra, start, not args.exact,
                        args.balloon)
            rows = loan_schedule(loan)
            summary = loan_summary(loan, rows)
            header = ["n", "date", "opening", "payment", "interest", "principal", "extra", "closing"]
            table = [[r.n, r.date, r.opening, r.payment, r.interest, r.principal, r.extra, r.closing] for r in rows]
            records = [dict(zip(header, [r.n, r.date, r.opening, r.payment, r.interest, r.principal, r.extra, r.closing])) for r in rows]
            if not start:
                table = [[c for i, c in enumerate(r) if i != 1] for r in table]
                header = [h for h in header if h != "date"]
                for rec in records:
                    rec.pop("date")
            book = (lambda: loan_workbook(loan))
        else:
            asset = Asset(args.cost, args.salvage, args.life, args.method, args.factor, args.month)
            sched = depreciation_schedule(asset)
            header = ["period", "depreciation", "accumulated", "book_value"]
            table = [[s["period"], s["depreciation"], s["accumulated"], s["book_value"]] for s in sched]
            records = sched
            summary = {"method": args.method, "total_depreciation": round(sum(s["depreciation"] for s in sched), 2), "final_book_value": round(sched[-1]["book_value"], 2)}
            book = (lambda: depreciation_workbook(asset))
    except ValueError as exc:
        print(f"fin-schedule: {exc}", file=sys.stderr)
        return 2
    if args.format == "xlsx":
        if not args.out:
            print("fin-schedule: --out FILE is required for xlsx", file=sys.stderr)
            return 2
        write_xlsx(args.out, book())
        print(f"wrote {args.out}", file=sys.stderr)
        return 0
    text = _render(args.format, header, table, summary, records)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0
