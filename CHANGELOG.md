# Changelog

Dates are Asia/Shanghai.

## [0.1.0] - 2026-11-29
- `loan`: annuity, equal-principal and interest-only schedules, extra payments, start dates, 1 to 52 payments a year, rounding to cents or exact.
- `depreciation`: straight line, sum of years' digits, declining balance and Excel's fixed-declining `DB`.
- CSV, Markdown, JSON and Excel workbooks with live formulas.
- `fin_schedule.funcs`: `PMT`, `IPMT`, `PPMT`, `FV`, `SLN`, `SYD`, `DDB`, `DB`, computed with Excel's formula definitions (not yet run in Excel).
- Agreement measurement against LibreOffice Calc in docs/EVAL.md.
