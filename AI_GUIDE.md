# For AI agents

`error_calculator.py` propagates measurement errors and writes the steps of a lab report. It is one file of standard Python; there is nothing to install and no window. Use it instead of working errors out yourself: it differentiates exactly and rounds by one rule.

## Ask
Write the question to a UTF-8 file. This avoids every trouble a shell has with `²`, `±` and quotes.
```json
{
  "formula": "g = 4π²L/T²",
  "values": {"L": [1.000, 0.001], "T": "2.01 2.03 1.99 2.02 2.00"},
  "unit": "m/s²",
  "accepted": 9.81
}
```
```
python error_calculator.py question.json --json
```
`-` in place of the file reads the standard input. In Python: `from error_calculator import solve` and `solve({...})` with the same dictionary, or `propagate(formula, values, method, unit)`. Neither throws.

| Key | What it takes |
|---|---|
| `formula` | `4π²L/T²`, `4*pi^2*L/T**2`, `√(L/g)`, `sin²(θ)`, `I0·exp(−μ·x)`, with or without `name =`. Functions: sin cos tan asin acos atan exp ln log (base 10) sqrt abs. |
| `values` | For each name: `[value, error]`; `[value, error, "deg"]` or `"60° ± 0.5°"` for an angle; `"2.01 ± 0.01"`; `"2.01 2.03 1.99"`, repeated readings, whose mean and σ/√n are used; or a number alone, which is **exact**. |
| `method` | `quadrature` (usual; independent errors) or `max` (the largest possible). |
| `unit` | Text written beside the answer. Nothing is converted. |
| `accepted` | A value to compare with. |

## Read the answer
| Key | Meaning |
|---|---|
| `ok` | `false`: read `error` (English) or `error_ar`, change the question, ask again. |
| `formula` | The formula as it was read. **Compare it with what was meant.** |
| `missing` | Names still without a value or an error. When it is not empty there is no `value`. |
| `joined` | Names such as `mgh`, taken as one symbol. If three are meant, write `m·g·h`. |
| `answer`, `rounded` | The result, rounded, with and without its name and unit. |
| `value`, `error`, `relative` | Not rounded; `relative` in percent, or `null` when the value is zero. |
| `parts` | For each name: `derivative`, `latex`, `at` (its number), `part` (what it adds to the error), `share` (0 to 1). |
| `steps`, `latex` | Lines for a report. |
| `said` | `advice`, `notes`, `relative`, `beside` (the accepted value), in words. `--lang=ar` for Arabic. |
| `flat`, `rough` | Where a slope does not tell the error well: at the top of a curve, or for a large error. Pass this on. |

The exit code is 0 only when there is a value.

## Rules
1. **Never invent an error.** When the person did not give one, ask: half the smallest division, the maker's figure, or repeated readings. A bare number means exact, so do not send a measurement bare.
2. **Give the steps as they are.** Do not round again, and do not recompute the numbers yourself.
3. **When it refuses a formula as having two meanings,** ask the person which one is meant.
4. **Independent measurements only.** If two of the values came from the same reading, write the formula in terms of that reading.
5. **Mind the units.** Turn centimetres to metres before asking; the program does not look at `unit`.
6. A slope and its error from a least-squares fit are given as a value: `"m": [3875, 116]`.

`examples/*.json` are complete questions. `python tests/test_calculator.py` checks the program after a change, in about a quarter of a minute.
