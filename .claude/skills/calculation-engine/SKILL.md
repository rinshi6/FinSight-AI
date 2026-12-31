---
name: calculation-engine
description: Rules for FinSight AI calculation programs, covering operations, operands, percent scale, Decimal use and official FinQA semantics. Use when writing or changing calculation, formula, normalisation or numerical verification code.
---

# Calculation engine

## Programs

A program is a list of steps. Each step is one of `add`, `subtract`, `multiply`, `divide`, `exp`, `greater`, `table_sum`, `table_average`, `table_max`, `table_min`. An operand is a cited source value, an approved constant, or an earlier step (`#0`, `#1`).

- Validate the whole program before executing any step.
- A step may refer only to earlier steps.
- `greater` returns yes or no, and later steps cannot use it.
- Named formulas such as CAGR compile to a program, or use a dedicated tested function when they need a root.
- Never use `eval`, `exec` or `sympify` on model output. SymPy's string parsing evaluates code.

## Scale

Ratios are fractions: 30% is `Decimal("0.30")`. Multiply by 100 only when formatting. Reject a final `multiply(#n, 100)` in a ratio program and report it as a scale error.

## Two executors

| | Product engine | Benchmark adapter |
| --- | --- | --- |
| Type | `Decimal` built from strings | `float`, as in the official script |
| Units and currency | Checked and normalised | Ignored; numbers as printed |
| Rounding | Only at display | Five decimal places |
| Repeated row label | Cell positions, so not ambiguous | Last row wins |

Do not merge them. A benchmark quirk must never change what a user sees.

## Errors

Return typed errors for: division by zero, unknown operation, bad reference, missing operand, unit mismatch, currency mismatch, period mismatch, non-finite result. An `exp` step needs a limit on the size of its exponent. An error leads to a retry or an abstention, never to a guessed number.

## Tests that must stay green

- All 8,281 labelled programs match `exe_ans` through the benchmark adapter.
- Negative denominators, zero, brackets, percent literals and one-step programs.
- Property tests: parse and format round-trip, and `add` is order-independent.
