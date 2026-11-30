# Changelog

Dates are Asia/Shanghai.

## [0.2.0] - 2026-11-30
- `loan --balloon AMOUNT` for annuity and equal-principal loans: the level payment becomes `-PMT(rate, n, principal, -balloon)` (equal principal: `(principal - balloon) / n`), and the last payment settles the balloon. The workbook gets a yellow `Balloon` input cell that the formulas use. Summaries show `balloon` and `final_payment`.
- `eval/run_eval.py schedules --balloon-share` adds random balloons; a fresh LibreOffice run (seed 21, 261 balloon workbooks among 800) found 0 cells different. See docs/EVAL.md section 3.
- 17 tests (79 total), including a closed-form check of the level payment.

## [0.1.0] - 2026-11-29
- `loan`: annuity, equal-principal and interest-only schedules, extra payments, start dates, 1 to 52 payments a year, rounding to cents or exact.
- `depreciation`: straight line, sum of years' digits, declining balance and Excel's fixed-declining `DB`.
- CSV, Markdown, JSON and Excel workbooks with live formulas.
- `fin_schedule.funcs`: `PMT`, `IPMT`, `PPMT`, `FV`, `SLN`, `SYD`, `DDB`, `DB`, computed with Excel's formula definitions (not yet run in Excel).
- Agreement measurement against LibreOffice Calc in docs/EVAL.md.
