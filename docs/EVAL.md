# What was measured

Run on 2026-11-29 with `eval/run_eval.py`. The oracle is **LibreOffice Calc 25.2.3**, an independent spreadsheet engine. Nothing is labelled by hand: the expected value is whatever LibreOffice computes.
Every workbook is written **without cached values**, so LibreOffice has to calculate each formula when it opens the file. (With cached values it would just show ours back.) Only counts are published.

## 1. The functions

Random arguments (including zero rates, zero and one payment, payment type 1, periods outside the valid range, a salvage above the cost) for `PMT`, `IPMT`, `PPMT`, `FV`, `SLN`, `SYD`, `DDB` and `DB` are written as formulas, calculated by LibreOffice and compared with `funcs.py`.
Two results agree when both are errors or both are numbers within a relative 1e-9.

```
cases: 20000 (seed 12)
both error: 7482
both value, equal: 11624
known difference: SYD with per outside 1..life or negative salvage (LibreOffice returns a number; Excel references document #NUM!, and so do we): 894
per function (cases / disagreements): DB 2492/0, DDB 2444/0, FV 2516/0, IPMT 2552/0, PMT 2552/0, PPMT 2425/0, SLN 2511/0, SYD 2508/0
```

What the batches found, in order:

| Batch | Cases | Disagreements | What it was for |
|---|---|---|---|
| seed 1, first run | 4,000 | 249 | found: `DDB` and `DB` argument limits that differ from LibreOffice (salvage above cost, cost 0, `DB` period life + 1 with 12 months in the first year), and `SYD` periods outside 1 to life |
| seeds 1, 2, 3 after the fixes | 8,000 each | 0, 0, 2 | seed 3 found `PMT` with 0 payments (see below) |
| seed 11 | 20,000 | 1 | found: precision loss with a tiny rate; in a 60-digit recomputation LibreOffice was the more accurate one. `(1+r)^n - 1` now uses `expm1`/`log1p` |
| **seed 12, run once after the last change** | **20,000** | **0** | |

The "known difference" lines in the output are not hidden disagreements: they are cases where LibreOffice returns a number and we report an error on purpose.
`SYD` with a period outside 1 to life, or a negative salvage: LibreOffice returns a number; Excel references (third-party pages and Microsoft's DAX documentation) state `#NUM!`, so we raise an error. We did not run Excel, so this is a documentation claim, not a measurement.
`PMT` with 0 payments: LibreOffice returns an arbitrary huge number for some inputs; a loan with no payments is meaningless, so we raise an error.

## 2. The schedules and workbooks

Random loans (annuity, equal principal, interest-only; rounded to cents or exact; with and without extra payments and start dates; 1 to 52 payments a year) and random assets (all four depreciation methods) are written with the workbook writer, again without cached values, calculated by LibreOffice, and every cell of the result is compared with the Python schedule (dates as spreadsheet serial numbers).

```
workbooks: 600 loans, 200 assets (seed 12); cells compared: 472134
workbooks with any cell different: 0   cells different: 0
per kind (workbooks / different): annuity/exact 94/0, annuity/rounded 190/0, depreciation/db 60/0, depreciation/ddb 51/0, depreciation/sl 48/0, depreciation/syd 41/0, interest-only/exact 50/0, interest-only/rounded 108/0, linear/exact 64/0, linear/rounded 94/0
```

Caveat: the workbook formulas and the Python engine implement the same recurrence, written by the same author. Agreement shows that the live formulas compute what the Python code computes in an independent engine, and that rounding to cents matches LibreOffice's `ROUND`; it does not show that the recurrence is the right convention for your lender. The textbook values in `tests/` (for example 250,000 at 6.5% over 30 years gives 1,580.17 a month) cover part of that.

## 3. Balloon payments (0.2.0)

Run on 2026-11-30 (北京时间 13:21) with the same oracle, LibreOffice Calc 25.2.3, on a fresh seed, once, after the balloon code was finished. 60% of the annuity and equal-principal loans got a random balloon between 1% and 95% of the principal; the level payment is then the workbook formula `-PMT(rate, n, principal, -balloon)` and the last payment settles the balance.

```
python eval/run_eval.py schedules --seed 21 --n 600 --balloon-share 0.6
workbooks: 600 loans, 200 assets (seed 21); cells compared: 411211
workbooks with any cell different: 0   cells different: 0
per kind (workbooks / different): annuity+balloon/exact 66/0, annuity+balloon/rounded 118/0, annuity/exact 34/0, annuity/rounded 71/0, depreciation/db 53/0, depreciation/ddb 41/0, depreciation/sl 61/0, depreciation/syd 45/0, interest-only/exact 43/0, interest-only/rounded 118/0, linear+balloon/exact 22/0, linear+balloon/rounded 55/0, linear/exact 25/0, linear/rounded 48/0
```

The same caveat as section 2 applies: this shows that the live workbook formulas compute what the Python code computes in an independent engine. A unit test also checks the exact level payment against the closed-form annuity formula `r*(P*(1+r)^n - B) / ((1+r)^n - 1)`, written without spreadsheet functions.
