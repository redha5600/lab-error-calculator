<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/banner_dark.jpg">
  <img src="docs/banner_light.jpg" alt="The name Kankoon, beside a swinging pendulum and a bell curve with a value in the middle of its error">
</picture>

# Lab Error Calculator

**English** · [العربية](README.ar.md) · [What is new](CHANGELOG.md) · [For AI agents](AI_GUIDE.md)

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue)
[![Tests](https://github.com/redha5600/lab-error-calculator/actions/workflows/tests.yml/badge.svg)](https://github.com/redha5600/lab-error-calculator/actions/workflows/tests.yml)
![License](https://img.shields.io/badge/License-MIT-yellow)

Write the formula as you write it by hand, and beside each symbol what you measured and its error. You get the result with its error, rounded, and **every step as a lab report asks for it**.

<p align="center"><img src="docs/page.png" alt="The page: the pendulum's formula, the length and the period with their errors, the answer g = (9.80 ± 0.05) m/s², and the steps" width="760"></p>

- **The steps**, with the partial derivatives written as by hand, to copy into a report, or as LaTeX.
- **Which measurement to repeat**: how much of the error comes from each one.
- **Repeated readings**: paste them in the cell of the value, and it uses their mean and σ/√n.
- **In English and Arabic**, and nothing leaves your computer.

## Get it
It needs [Python](https://www.python.org/downloads/) 3.10 or newer, and nothing else. With Git (or **Code → Download ZIP** on this page, and open a terminal in the folder):
```
git clone https://github.com/redha5600/lab-error-calculator
cd lab-error-calculator
python window.py
```
The page opens in your browser. It is given by your own computer to itself, and works without the internet.

## In a terminal
```
python error_calculator.py "g = 4π²L/T²" "L=1.000±0.001" "T=2.007±0.005" --unit=m/s² --accepted=9.81
```
```
g = 4π²L/T² = 9.80088
∂g/∂L = 4π²/T² = 9.80088
∂g/∂T = −8π²L/T³ = −9.76669
Δg = √[(9.80088 × 0.001)² + (9.76669 × 0.005)²]
Δg = √[0.00980088² + 0.0488335²] = 0.0498073
g = (9.80 ± 0.05) m/s²
Δg/g = 0.51%

Measure T again: 96% of the error is from it.
The accepted value is inside your error (0.093% away).
```
`4*pi^2*L/T**2` is read the same way. `--max` adds the errors without squares, `--latex` gives the equations, `--json` the whole answer for another program.

## Used in my own laboratory work
I worked out errors of my own university experiments with it. They are in [`examples`](examples), as buttons on the page, and run like this: `python error_calculator.py examples/germanium_band_gap.json`

| Experiment | Result | What it said |
|---|---|---|
| Slope of a Geiger–Müller plateau, from three readings at each end | 0.028 ± 0.009 % per volt | The error is a third of the slope: more readings are needed, not a better formula. |
| Lifetime of minority carriers in a diode, read on an oscilloscope | 6.4 ± 0.9 μs | 76 % of the error is the time read on the screen, not the two currents. |
| Energy gap of germanium, from a fitted slope | 0.668 ± 0.020 eV | The accepted 0.67 eV is inside the error. |
| Temperature coefficient of a thermistor | −0.0150 ± 0.0011 K⁻¹ | |

The LaTeX of the second one, as it stands in a report:

<p align="center"><img src="docs/report.png" alt="The equations for the lifetime of minority carriers: the formula, its three partial derivatives, the error, and the result (6.4 ± 0.9) μs" width="620"></p>

## Good to know
- **It asks instead of guessing.** `1/2πf` may mean two things, so it asks for `1/(2πf)` or `(1/2)πf`. It always shows the formula as it read it.
- **The measurements are taken as independent**, and their errors as small. When an error is too large for this way, it says so.
- **An error is rounded to one figure**, or two when it begins with 1, and the value to the same place.
- **Angles** in `sin`, `cos` and `tan` may be written in degrees: `60° ± 0.5°`.
- **The unit** is only written beside the answer. Nothing is converted, so put in values whose units agree.
- **It does not know your errors.** What you write for them is your own judgement of your instruments.

## Tests
```
python tests/test_calculator.py
```
Each run makes thousands of formulas at random and compares the value with Python's, the derivatives with numerical ones, and then reads again what it wrote, in letters and in LaTeX. Three results are also compared with forty thousand simulated measurements.

## Author
**Ridha Abbas Ibrahim Al-Musawi**, fourth-year physics student, Al-Nahrain University, Baghdad · ORCID [0009-0002-3692-4670](https://orcid.org/0009-0002-3692-4670) · to cite this program: [CITATION.cff](CITATION.cff)

To draw the graphs of the same report: [Graph Paper Physics Studio](https://github.com/redha5600/graph-paper-physics-studio)

<sub>Kankoon, on the banner, is the name that stands over all my projects. Built with the help of an AI assistant.</sub>
