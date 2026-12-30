"""Thousands of formulas beside Python and beside differences, what the calculator writes read again, what may be typed, what is refused, and its other doors.
    python tests/test_calculator.py [formulas|typed|refused|numbers|answers|asked]      each by itself, or all of them side by side"""
from __future__ import annotations

import http.client
import json
import math
import os
import random
import re
import statistics
import subprocess
import sys
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
warnings.simplefilter("ignore")
import error_calculator as E  # noqa: E402
import window  # noqa: E402

HIDDEN = 0x08000000 if os.name == "nt" else 0                         # no black window on Windows

FAILS, COUNT, ARABIC = [], [0], re.compile("[\u0600-\u06ff]")
MATH = dict(sin=math.sin, cos=math.cos, tan=math.tan, asin=math.asin, acos=math.acos, atan=math.atan, exp=math.exp, ln=math.log, log=math.log10, sqrt=math.sqrt, abs=abs, pi=math.pi, __builtins__={})


def check(ok, what, extra=""):
    COUNT[0] += 1
    if not ok:
        FAILS.append(what)
    print(("ok   " if ok else "FAIL ") + what + (" " + str(extra).replace("\n", " / ") if extra != "" else ""), flush=True)


close = lambda a, b, t=1e-6: abs(a - b) <= t * max(1, abs(a), abs(b))
real = lambda s, v: eval(s.replace("^", "**"), dict(MATH, **v))                                       # the formulas of this test alone


def made(R, deep):
    """A formula at random, made to be tricky for signs, powers and brackets."""
    if deep == 0 or R.random() < .16:
        return R.choice(["x", "y", "z", "x", "y", "2", "3", "0.5", "pi", "1.25", "-2", "0.2", "9.81", "2.355", "7"])
    a, b, k = made(R, deep - 1), made(R, deep - 1), R.random()
    for top, form in ((.20, "(%s)+(%s)"), (.38, "(%s)-(%s)"), (.56, "(%s)*(%s)"), (.70, "(%s)/(%s)")):
        if k < top:
            return form % (a, b)
    if k < .82:
        return "(%s)^%s" % (a, R.choice(["2", "3", "(-1)", "(-2)", "(1/2)", "0.5", "(3/2)", "(y/3)", "(x)", "1.7", "(-1/2)", "4"]))
    return "-(%s)" % a if k < .86 else "%s(%s)" % (R.choice(["sin", "cos", "tan", "asin", "acos", "atan", "exp", "ln", "log", "sqrt", "abs"]), a)


def tex(s: str) -> str:
    """Its LaTeX as a formula of Python: read by another way than the one that wrote it."""
    out, fn, i = [], "", 0

    def group(i):
        d, j = 0, i
        while True:
            d += (s[j] == "{") - (s[j] == "}")
            j += 1
            if not d:
                return tex(s[i + 1:j - 1]), j
    while i < len(s):
        if s.startswith("\\frac", i):
            a, i = group(i + 5)
            b, i = group(i)
            out.append("((%s)/(%s))" % (a, b))
        elif s.startswith("\\sqrt", i):
            a, i = group(i + 5)
            out.append("sqrt(%s)" % a)
        elif s.startswith("\\left", i):
            kind, d, j = s[i + 5], 1, i + 6
            while d:
                if s.startswith("\\left", j) or s.startswith("\\right", j):
                    more = s.startswith("\\left", j)
                    d, j = d + (1 if more else -1), j + (6 if more else 7)
                else:
                    j += 1
            q, i = tex(s[i + 6:j - 7]), j
            q = "(%s)" % q if kind == "(" else "abs(%s)" % q
            out.append("(%s%s%s)" % (fn[0], q, fn[1]) if fn else q)
            fn = ""
        elif s.startswith("\\cdot", i) or s.startswith("\\times", i):
            i += 5 if s[i + 1] == "c" else 6
            out.append("*")
        elif s.startswith("\\pi", i):
            out.append("pi")
            i += 3
        elif s[i] == "\\":
            m = re.match(r"\\(arcsin|arccos|arctan|sin|cos|tan|exp|ln|log)", s[i:])
            fn, i = (m.group(1).replace("arc", "a"), ""), i + len(m.group(0))
        elif s[i] == "^":
            a, i = group(i + 1)
            if fn:
                fn = (fn[0], "**(%s)" % a)
            else:
                out[-1] = "(%s**(%s))" % (out[-1], a)
        elif s[i] in " +-":
            out += [s[i]] * (s[i] != " ")
            i += 1
        else:
            m = re.match(r"[\d.]+|[a-z]", s[i:])
            out.append(m.group(0))
            i += len(m.group(0))
    t = ""
    for q in out:
        t += ("*" if t and t[-1] not in "+-*" and q[0] not in "+-*" else "") + q
    return t


def slope(f, v, n):
    h = 1e-4 * max(1, abs(v[n]))
    g = lambda k: (real(f, {**v, n: v[n] + k}) - real(f, {**v, n: v[n] - k})) / (2 * k)
    return (4 * g(h / 2) - g(h)) / 3


def formulas():
    R, n, bad, end = random.Random(int(time.time()) // 86400), 0, [], time.time() + 14                 # others every day
    while time.time() < end and len(bad) < 6:
        f, v = made(R, R.choice([1, 2, 2, 3, 3, 4])), {k: R.uniform(.3, 2.2) for k in "xyz"}
        names = set(re.findall(r"\b[xyz]\b", f))
        try:
            want = real(f, v)
        except (ValueError, ZeroDivisionError, OverflowError, TypeError):
            want = None
        r = E.propagate(f, {k: (v[k], .001) for k in names})
        if not names or not isinstance(want, float) or not abs(want) < 1e6:
            continue
        n += 1
        if not r["ok"]:                                               # where a slope has no value, or a root is not real though its size is
            bad += [] if "slope" in r["error"] or "root" in r["error"] else [("refused", f, r["error"])]
            continue
        again = E.propagate(r["formula"].split(" = ")[1], {k: (v[k], .001) for k in names})
        bad += [] if close(r["value"], want, 1e-9) or abs(want) < 1e-9 else [("value", f, r["value"], want)]
        bad += [] if again["ok"] and ("value" not in again or close(again["value"], want, 1e-3)) else [("written", f, r["formula"])]
        for p in r["parts"]:
            try:
                d = slope(f, v, p["name"])
                smooth = abs(d) < 1e5 and close(slope(f, {**v, p["name"]: v[p["name"]] * (1 + 1e-7)}, p["name"]), d, 1e-4) and close(slope(f, {**v, p["name"]: v[p["name"]] * (1 + 1e-5)}, p["name"]), d, 1e-2)
            except (ValueError, ZeroDivisionError, OverflowError, TypeError):
                smooth = False
            if smooth and not close(p["at"], d, 2e-4):
                bad.append(("slope", f, p["name"], p["derivative"], p["at"], d))
            try:
                text, latex = E.safe(E.Reader(p["derivative"]).tree, v), real(tex(p["latex"]), v)
            except Exception as e:
                bad.append(("not read", f, p["derivative"], p["latex"], repr(e)))
                continue
            if not (close(text, p["at"], 3e-5) and close(latex, p["at"], 3e-5)):
                bad.append(("read as another", f, p["derivative"], p["latex"], p["at"], text, latex))
    check(n > 400 and not bad, "%d formulas at random: value, slope, and the slope as it writes it, in letters and in LaTeX, read again" % n, bad)


def typed():
    v = {k: (1.5, .1) for k in "xyzgLTmhVIRθλdnμeωtφADabCr"} | {k: (1.5, .1) for k in ("E1", "E2", "I0", "IR", "mgh", "ε0", "x_1", "Δx")}
    same = {"g = 4*pi^2*L/T^2": "g = 4π²L/T²", "4pi^2 L/T**2": "f = 4π²L/T²", "m·g·h": "f = m·g·h", "m g h": "f = m·g·h", "mgh": "f = mgh", "9,8*x": "f = 9.8x", "٩٫٨*x": "f = 9.8x", "1,234.5 x": "f = 1234.5x", "x²": "f = x²", "x⁻¹": "f = 1/x", "√(x+y)": "f = √(x + y)", "2√x": "f = 2√x",
            "sin²(θ)": "f = sin²(θ)", "sin^2(theta)": "f = sin²(θ)", "nλ/(2d)": "f = n·λ/(2d)", "n lambda/(2 d)": "f = n·λ/(2d)", "ωt": "f = ω·t", "1/2 m V²": "f = m·V²/2", "½·m·V²": "f = m·V²/2", "3/4 π r³": "f = 3πr³/4", "I₀e^(−μ x)": "f = I0·exp(−μ·x)", "e²/(4πε₀R)": "f = e²/(4πε0·R)", "1.6×10⁻¹⁹x": "f = 1.6×10⁻¹⁹x",
            "1.6e-19 x": "f = 1.6×10⁻¹⁹x", "(E2−E1)/2.355": "f = (E2 − E1)/2.355", "2·E1": "f = 2·E1", "πr²h": "f = πr²h", "x^2y": "f = x²y", "-x²": "f = −x²", "(-x)²": "f = x²", "x^y^z": "f = x^(y^z)", "|x|²": "f = |x|²", "log10(x)": "f = log(x)", "arcsin(x/2)": "f = asin(x/2)", "Δx/x": "f = Δx/x", "m(g+a)": "f = m(g + a)", "V÷I": "f = V/I",
            "a/b/x": "f = a/(b·x)", "a/b*x": "f = a·x/b", "10 log(x/y)": "f = 10·log(x/y)", "x_1": "f = x_1", "T = 2π√(L/g)": "T = 2π√(L/g)", "sin(60°)x": "f = x·sin(π/3)", "1 − x²": "f = 1 − x²"}
    wrong = {f: E.propagate(f, v).get("formula") or E.propagate(f, v)["error"] for f, want in same.items() if E.propagate(f, v).get("formula") != want}
    check(not wrong, "%d ways a student writes, each read as it is meant" % len(same), wrong)
    a = lambda f: E.propagate(f)["angles"]
    check(a("sin((A+D)/2)/sin(A/2)") == ["A", "D"] and a("2d sin(θ)/n") == ["θ"] and a("A sin(ωt + φ)") == [] and a("sin(2πx)") == [] and a("asin(x)") == [], "which are angles, by where they stand")
    check(E.propagate("mgh + V x")["joined"] == ["mgh"] and E.propagate("V/(IR)")["joined"] == ["IR"], "«mgh» is said to be one name")
    r = E.propagate("L/T²", {"L": (1, ""), "T": ("", "")})
    check(r["ok"] and r["missing"] == ["L", "T"] and r["blank"] == ["T"] and "value" not in r, "nothing is worked out from what was not written", r["missing"])
    s = E.said(r, "ar")
    check("قيمة \u2066T\u2069" in s["advice"] and "خطأ \u2066L\u2069" in s["advice"] and not ARABIC.search(str(E.said(r, "en"))), "and it says what is missing", s["advice"])


def refused():
    asked = ["1/2πf", "1/2x", "V/I R", "x^ab c", "e^-μx", "2E1", "sin⁻¹(x)", "ln^-1(x)"]                 # two meanings: it asks
    broken = ["", "2*", "(", "(x", "x)", ")x", "x 2", "2 3", "sin θ", "sqrt x", "sinh(x)", "3=x", "x=y=2", "g = g+1", "x!", "x%", "x,y", "x;y", "x[0]", "x.y", "__import__('os')", "\"x\"", "lambda: x", "الطول*2", "x" * 600, "(" * 60 + "x" + ")" * 60, "-" * 100 + "x", "x/0", "ln(-x)", "√(-x)", "asin(5x)",
              "10^400 x", "exp(1000x)", "9^9^9^9", "x^1e9", "√(x-1.5)", "|x-1.5|", "2(x+", "/x", "^2", "x**", "=", "g =", "²", "√", "|x", "x|", "°", "x~y", "{x}"]
    began, bad = time.time(), []
    for f in asked + broken:
        r = E.propagate(f, {k: (1.5, .1) for k in "xyzVIRμθabcgfe"})
        if r["ok"] or not ARABIC.search(r["error_ar"]) or ARABIC.search(r["error"].split("«")[0]):
            bad.append((f[:20], r.get("formula") or r["error"]))
    check(not bad and time.time() - began < 2, "%d refused, in both languages, and none thrown" % len(asked + broken), bad)
    check(all("(" in E.propagate(f)["error"] or "·" in E.propagate(f)["error"] for f in asked), "what has two meanings is asked about, with how to write each")
    cells = [{"L": ("x", .1)}, {"L": (1, -.1)}, {"L": (float("nan"), 1)}, {"L": True}, {"L": None}, {"L": ("1e999", 1)}, {"L": []}]
    said = [E.propagate("2L", c) for c in cells]
    check(all(not r["ok"] or r["missing"] for r in said), "and a cell that is no number", [r.get("error") or r["missing"] for r in said])
    R, end, n = random.Random(9), time.time() + 4, 0
    letters = "xyLT0123456789.,+-*/^()=√πθ²³⁻·×|° e E sin( ln( ½ٱ٣\u200f\"'[]{}\\"
    while time.time() < end:                                          # whatever a hand on a keyboard may do
        f = "".join(R.choice(letters) for _ in range(R.randint(1, 24)))
        E.propagate(f, {"x": (R.choice([0, 1, -1, 1e300, 1e-300]), .1), "y": ("2,5", "1")})
        n += 1
    check(n > 500, "%d heaps of letters, and nothing is thrown" % n)


def numbers():
    rows = [(9.800878, .0498, "9.80 ± 0.05"), (1.602e-19, 3e-22, "(1.602 ± 0.003) × 10⁻¹⁹"), (.096, .0096, "0.096 ± 0.010"), (123456, 789, "123500 ± 800"), (1234567, 789, "(1.2346 ± 0.0008) × 10⁶"), (.5, 2, "1 ± 2"), (0, .3, "0.0 ± 0.3"), (-.02, .5, "0.0 ± 0.5"), (-9.8, .05, "-9.80 ± 0.05"),
            (1, .15, "1.00 ± 0.15"), (1, .0951, "1.00 ± 0.10"), (2.5, .25, "2.5 ± 0.3"), (1e-4, 1e-3, "(0.1 ± 1.0) × 10⁻³"), (299792458, 0, "2.99792458 × 10⁸ ± 0"), (5, 0, "5 ± 0"), (1e5, 1e-25, "100000 ± 1×10⁻²⁵")]
    wrong = [(v, e, E.rounded(v, e), w) for v, e, w in rows if E.rounded(v, e) != w]
    check(not wrong, "rounding: the error to one figure, two when it begins with 1, a half upwards", wrong)
    R = random.Random(3)
    far = max(abs(v - float(a)) / e for v, e in ((R.uniform(-1e4, 1e4), 10 ** R.uniform(-6, 3)) for _ in range(20000)) for a in [E.rounded(v, e).replace("(", "").split(" ")[0]] if "10" not in E.rounded(v, e).split("±")[1][-6:] or "×" not in E.rounded(v, e))
    check(far < .56, "and the value is never moved by more than half of the last figure of its error", "%.2f" % far)
    parts = {"2,01\n2,03\n1,99": [2.01, 2.03, 1.99], "2.01 2.03": [2.01, 2.03], "٢٫٠١\n٢٫٠٣": [2.01, 2.03], "1,234.5\n1,236.5": [1234.5, 1236.5], "2.01, 2.03, 1.99": [2.01, 2.03, 1.99], "2.01,2.03,1.99": [2.01, 2.03, 1.99], "2,01;2,03": [2.01, 2.03], "2.01\t2.03": [2.01, 2.03], "−1 −2": [-1, -2]}
    wrong = {k: E.readings(k) for k, w in parts.items() if E.readings(k) != w}
    check(not wrong, "a column of readings, whatever parts them, and a comma for a point", wrong)
    bad = 0
    for _ in range(300):
        x = [R.gauss(R.uniform(-50, 50), R.uniform(.001, 5)) for _ in range(R.randint(2, 30))]
        m = E.mean(x)
        bad += not (close(m["mean"], statistics.fmean(x), 1e-12) and close(m["sigma"], statistics.stdev(x), 1e-9) and close(m["error"], statistics.stdev(x) / len(x) ** .5, 1e-9))
    check(not bad and E.mean([2.01] * 4)["rounded"] == "2.01 ± 0", "300 means, their σ and their errors", bad)


def answers():
    r = E.propagate("g = 4π²L/T²", {"L": (1.0, .001), "T": (2.007, .005)}, unit="m/s²")
    check(r["steps"] == ["g = 4π²L/T² = 9.80088", "∂g/∂L = 4π²/T² = 9.80088", "∂g/∂T = −8π²L/T³ = −9.76669", "Δg = √[(9.80088 × 0.001)² + (9.76669 × 0.005)²]", "Δg = √[0.00980088² + 0.0488335²] = 0.0498073", "g = (9.80 ± 0.05) m/s²", "Δg/g = 0.51%"], "the pendulum, as a report has it", r["steps"][:3])
    check([round(p["share"], 3) for p in r["parts"]] == [.039, .961] and "\\left(9.80 \\pm 0.05\\right)\\ \\mathrm{m/s^{2}}" in r["latex"], "whose share it is, and its LaTeX")
    check(close(E.propagate("4π²L/T²", {"L": (1, .001), "T": (2.007, .005)}, "max")["error"], .0586343, 1e-5), "the largest error: the sum of the sizes")
    r = E.propagate("n = sin((A+D)/2)/sin(A/2)", {"A": (60, .5, "deg"), "D": "40° ± 0.5°"})
    check(r["rounded"] == "1.532 ± 0.008" and r["steps"][1].startswith("A = 60° ± 0.5° = 1.0472"), "angles in degrees", r["answer"])
    check(E.propagate("x − x", {"x": (3, 1)})["error"] == 0 and E.propagate("x·x", {"x": (3, .1)})["error"] == E.propagate("x²", {"x": (3, .1)})["error"], "the same measurement twice is not two")
    r = E.propagate("sin(A)", {"A": (90, 1, "deg")})
    check(r["rounded"] == "1 ± 0" and close(r["flat"][0]["change"], 1.523e-4, 1e-3) and "0.00015" in E.said(r, "en")["advice"], "at 90° the slope is nothing, and it says what the ends do", E.said(r, "en")["advice"])
    r = E.propagate("I0 cos²(θ)", {"I0": (5, .1), "θ": (90, 1, "deg")})
    check(r["value"] == 0 and r["error"] == 0 and r["flat"][0]["name"] == "θ", "cos(90°) is nothing, not 6·10⁻¹⁷")
    check(E.propagate("1/x", {"x": (1, .6)})["rough"] and not E.propagate("1/x", {"x": (1, .01)})["rough"], "an error too large for a slope is said to be")
    r = E.propagate("g=4π²L/T²", {"L": "1.000 ± 0.001", "T": "2.01 2.03 1.99 2.02 2.00"})
    check(r["rounded"] == "9.77 ± 0.07" and r["parts"][1]["mean"]["n"] == 5 and "n = 5" in r["steps"][1], "readings in a value: their mean and its error", r["rounded"])
    check(E.propagate("g=4π²L/T²", {"L": (1, .001), "T": ("2.01 2.03 1.99", ".02")})["parts"][1]["part"] > .15, "an error written beside the readings is the one used")
    check([E.propagate("h·3e8/λ", {"h": 6.62607015e-34, "λ": (632.8e-9, 1e-9)})["answer"], E.propagate("V = πr²h", {"r": (1, 0), "h": (2, 0)})["answer"]] == ["f = (3.141 ± 0.005) × 10⁻¹⁹", "V = 6.283185307 ± 0"], "very small, and without errors")
    c = [E.said(E.propagate("x", {"x": (9.8, .05)}), "en", a)["beside"] for a in ("9.81", "9,87", "10.2")]
    check(c[0].startswith("The accepted value is inside") and c[1].startswith("Near") and c[2].startswith("Away"), "beside the accepted value: inside, near, away", c)
    R, far = random.Random(4), 0.0                                    # against a cloud of measurements, for small errors
    for f, v in (("4*pi**2*L/T**2", dict(L=(1, .001), T=(2.007, .005))), ("m/(pi*r**2*h)", dict(m=(250, .5), r=(1.25, .01), h=(16, .05))), ("ln(a/b)/x", dict(a=(1000, 12), b=(400, 8), x=(2, .02)))):
        s = [real(f, {k: R.gauss(*q) for k, q in v.items()}) for _ in range(40000)]
        far = max(far, abs(E.propagate(f, v)["error"] / statistics.stdev(s) - 1))
    check(far < .02, "beside forty thousand measurements made at random", "%.1f%% apart" % (100 * far))
    q = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "error_calculator.py"), "g = 4π²L/T²", "L=1.000±0.001", "T=2.007±0.005"], capture_output=True, text=True, encoding="utf-8", creationflags=HIDDEN)
    check(q.returncode == 0 and "g = 9.80 ± 0.05" in q.stdout.splitlines(), "from the command line")
    check(E.propagate("a + b - 0.3", {"a": (0.1, .01), "b": (0.2, .01)})["value"] == 0.0, "0.1 + 0.2 - 0.3 cancels floating-point dust to exact zero")
    check(E.angles_of(E.Reader("y = L * tan(θ)").tree) == ["θ"], "tan(θ) is recognised as an angle automatically")


def asked():
    """The other doors: the command line, a file, the standard input, and the page's own server."""
    run = lambda *a, **k: subprocess.run([sys.executable, "-B", "-X", "utf8", str(HERE / "error_calculator.py"), *a], capture_output=True, timeout=60, creationflags=HIDDEN, **k)
    q = run("g = 4π²L/T²", "L=1.000±0.001", "T=2.007±0.005", "--unit=m/s²", "--accepted=9.81", "--json")
    r = json.loads(q.stdout.decode("utf-8"))
    check(q.returncode == 0 and r["answer"] == "g = (9.80 ± 0.05) m/s²" and r["said"]["beside"].startswith("The accepted value is inside"), "as JSON", r["answer"])
    q = run("-", "--json", input=json.dumps({"formula": "V/I", "values": {"V": [4.72, 0.04], "I": [0.118, 0.001]}, "unit": "Ω"}).encode())
    check(json.loads(q.stdout.decode("utf-8"))["answer"] == "f = (40.0 ± 0.5) Ω", "from the standard input")
    q = run("V/I", "V=4.72±0.04")
    check(q.returncode == 1 and "the value of I" in q.stdout.decode("utf-8"), "what is missing is said, and it is no success")
    q = run("1/2πf", "f=50±1", "--lang=ar")
    check(q.returncode == 1 and ARABIC.search(q.stdout.decode("utf-8")), "a refusal in Arabic")
    check([run(*a).returncode for a in ((), ("V/I", "--jsn"), ("V/I", "V"), ("nothing.json",))] == [2, 2, 2, 1], "a word that is not known is not passed over")
    want = dict(pendulum="g = (9.80 ± 0.05) m/s²", geiger_plateau_slope="s = (0.028 ± 0.009) %/V", minority_carrier_lifetime="τ = (6.4 ± 0.9) μs", germanium_band_gap="E = (0.668 ± 0.020) eV", thermistor_coefficient="α = (-0.0150 ± 0.0011) 1/K")
    got = {f.stem: E.solve(json.loads(f.read_text(encoding="utf-8"))).get("answer") for f in (HERE / "examples").glob("*.json")}
    check(got == want, "%d examples, each with the answer of the README" % len(want), {k: got.get(k) for k in got if got.get(k) != want.get(k)})
    check(all(not E.solve(x)["ok"] for x in (None, [], {"values": 3}, {"formula": "x", "values": [1]}, {"formula": "2x", "values": {"x": 1}, "accepted": "z"}, {"formula": None})), "a question that is no question is refused, not thrown")
    server = window.ThreadingHTTPServer(("127.0.0.1", 0), window.Door)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    def go(way, path, body=None, host="127.0.0.1", **more):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        c.request(way, path, body, {"Host": host, **more})
        a = c.getresponse()
        return a.status, a.read().decode("utf-8")
    code, text = go("GET", "/?lang=en")
    check(code == 200 and "/*EXAMPLES*/" not in text and "geiger_plateau_slope" in text and not re.search(r"(?:src|href)=|https?://", text), "the page, with its examples, asks nothing of the internet")
    code, text = go("POST", "/solve", json.dumps({"formula": "sin(A)", "values": {"A": ["30", "1", "deg"]}, "lang": "ar"}))
    check(code == 200 and json.loads(text)["rounded"] == "0.500 ± 0.015" and ARABIC.search(json.loads(text)["said"]["relative"]), "and it is answered")
    check([go("GET", "/", host="other.example")[0], go("GET", "/error_calculator.py")[0], go("POST", "/solve", "{")[0], go("POST", "/solve", **{"Content-Length": "200001"})[0], go("POST", "/other", "{}")[0]] == [404, 404, 400, 400, 400], "no file, no other name, and nothing that is not a question")
    server.shutdown()


PARTS = dict(formulas=formulas, typed=typed, refused=refused, numbers=numbers, answers=answers, asked=asked)
if __name__ == "__main__":
    if len(sys.argv) > 1:
        PARTS[sys.argv[1]]()
        print("\n%s: %d checks" % ("FAILED: " + "; ".join(FAILS) if FAILS else "ALL OK", COUNT[0]))
        sys.stdout.flush()
        os._exit(bool(FAILS))
    with ThreadPoolExecutor(3) as pool:
        done = list(pool.map(lambda n: subprocess.run([sys.executable, "-B", "-X", "utf8", __file__, n], capture_output=True, text=True, encoding="utf-8", creationflags=HIDDEN), PARTS))
    text = "\n".join(r.stdout + r.stderr for r in done)
    print("\n".join(s for s in text.splitlines() if s and not s.startswith("ALL OK")))
    total = sum(int(n) for n in re.findall(r"^(?:ALL OK|FAILED.*): (\d+) checks", text, re.M))
    print("\n%s: %d checks" % ("FAILED" if any(r.returncode for r in done) else "ALL OK", total))
    sys.exit(any(r.returncode for r in done))
