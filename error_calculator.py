"""The error of a result that is worked out from measurements, written as a lab report writes it.

    python error_calculator.py "g = 4π²L/T²" L=1.000±0.001 T=2.007±0.005 --unit=m/s² --accepted=9.81
    python error_calculator.py examples/germanium_band_gap.json        the same, asked in a file; "-" reads it from the standard input
        --max           the largest possible error, instead of the root of the squares
        --latex         the equations, for a report
        --json          the whole answer as JSON, for a program or an AI agent (AI_GUIDE.md)
        --lang=ar       the advice in Arabic

    from error_calculator import propagate
    propagate("g = 4π²L/T²", {"L": (1, .001), "T": (2.007, .005)})     value, error, share of each measurement, steps, LaTeX

The formula is read as it is written by hand: 4π²L/T², 4*pi^2*L/T**2, m·g·h, 2,5, θ or theta. What could be meant in two ways (1/2πf) is asked
about, not guessed. It is differentiated in symbols, so x − x has no error, and the derivative is written as by hand. Python alone: no library, no eval."""
from __future__ import annotations

import json
import math
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

FUNCS = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan, "exp": math.exp, "ln": math.log, "log": math.log10, "abs": abs}
ALIAS = {"arcsin": "asin", "arccos": "acos", "arctan": "atan", "tg": "tan", "log10": "log", "Ln": "ln", "LN": "ln", "Log": "log", "Sin": "sin", "Cos": "cos", "Tan": "tan"}
NOT_OURS = {"sinh", "cosh", "tanh", "cot", "sec", "csc", "cosec", "min", "max", "log2", "erf"}
GREEK = dict(alpha="α", beta="β", gamma="γ", delta="δ", epsilon="ε", eta="η", theta="θ", kappa="κ", lam="λ", mu="μ", nu="ν", xi="ξ", rho="ρ", sigma="σ", tau="τ", phi="φ", chi="χ", psi="ψ", omega="ω",
             Gamma="Γ", Delta="Δ", Theta="Θ", Lambda="Λ", Sigma="Σ", Phi="Φ", Psi="Ψ", Omega="Ω", pi="π", Pi="π", **{"lambda": "λ"})
TEX = {g: "\\" + n for n, g in GREEK.items() if n not in ("lam", "Pi")}
UP, DOWN = "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "₀₁₂₃₄₅₆₇₈₉"
SAME = str.maketrans({**dict(zip("٠١٢٣٤٥٦٧٨٩٫،", "0123456789.,")), **dict(zip(DOWN, "0123456789")), **dict.fromkeys("×·•∙⋅✕", "*"), **dict.fromkeys("÷∕⁄", "/"), **dict.fromkeys("−–—", "-"), "½": "(1/2)", "¼": "(1/4)", "¾": "(3/4)",
                      "\u00b5": "μ", "\u2126": "Ω", "ϕ": "φ", "ϑ": "θ", "∆": "Δ", "\u00a0": " ", "\t": " ", **dict.fromkeys("\u200e\u200f\u200b\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\ufeff", None)})
NUMBER = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d,.])|\d+(?:[.,]\d+)?|\.\d+)(?:[eE][-+]?\d+)?"
LETTER = r"(?:[α-γε-ωΑ-ΓΕ-Ω](?<!π)[0-9_]*|[^\W\d_α-ωΑ-Ω%s][^\Wα-ωΑ-Ω%s]*)" % (UP, UP)                  # a Greek letter is a name by itself: nλ is n·λ, and 4πε₀r four things
TOKEN = re.compile(r"\s*(?:(?P<n>%s)|(?P<up>[%s]+)|(?P<x>π|[Δδ]%s'*|[Δδ][0-9_]*'*|%s'*)|(?P<o>\*\*|[-+*/^()=√°|])|(?P<bad>\S))" % (NUMBER, UP, LETTER, LETTER))


class Refused(ValueError):
    """What cannot be answered, said in both languages."""

    def __init__(self, en: str, ar: str):
        super().__init__(en)
        self.ar = ar


def number(text) -> float:
    """As people and Excel write it: 0.1, 0,1, 1,111 (a thousand), Arabic digits, a true minus. ValueError otherwise."""
    s = str(text).strip().translate(SAME).replace(" ", "")
    if re.fullmatch(r"[-+]?[1-9]\d{0,2}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    v = float(s if "." in s else s.replace(",", "."))
    if not math.isfinite(v) or "_" in s:
        raise ValueError(text)
    return v


def readings(text: str) -> list[float]:
    """The numbers of a pasted column or a line: parted by lines, Tabs, spaces, or a semicolon. A comma is a decimal point, as in number(); or it parts
    them, when each has a point of its own or a space follows it."""
    s = str(text).translate(SAME)
    s = re.sub(r",(?=\s)|(?<=\s),", " ", s)
    cells = [c for c in re.split(r"[\s;]+", s) if c]
    if any(c.count(",") > 1 and not re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?", c) or c.count(".") > 1 for c in cells):
        cells = [q for c in cells for q in c.split(",") if q]
    return [number(c) for c in cells]


# ------------------------------------------------------------------ reading what was written
class Reader:
    """A formula into a tree: ("n", 2) ("x", "L") ("f", "sin", a) ("neg", a) and ("+" "-" "*" "/" "^", a, b)."""
    DEEP = 40

    def __init__(self, text: str):
        text = re.sub("([%s])(?=[^\\W\\d_])" % DOWN, r"\1 ", str(text)).translate(SAME)                        # after a small digit a new name begins: I₀e
        if len(text) > 500:
            raise Refused("the formula is too long", "المعادلة طويلة جداً")
        self.t, self.gap, self.i, self.deep, self.name, at = [], [], 0, 0, "", 0
        while text[at:].strip():
            m = TOKEN.match(text, at)
            kind, s = m.lastgroup, m.group(m.lastgroup)
            self.gap.append(m.start(kind) > at)
            at = m.end()
            if kind == "bad":
                raise Refused("«%s» has no meaning here" % s, "لا معنى لـ «%s» هنا" % s)
            if kind == "n" and re.fullmatch(r"[\d.,]+E\d", s):             # 2E1: twenty to a computer, twice E1 in a spectrum
                raise Refused("write %s·E%s, or %s×10^%s" % (s[:-2], s[-1], s[:-2], s[-1]), "اكتب \u2066%s·E%s\u2069، أو \u2066%s×10^%s\u2069" % (s[:-2], s[-1], s[:-2], s[-1]))
            if kind == "x":
                if re.search("[\u0600-\u06ff]", s):
                    raise Refused("write the names in Latin or Greek letters, as L: «%s»" % s, "اكتب الرموز بحروف لاتينية أو يونانية، مثل L لا «%s»" % s)
                s = self.letter(s)
            self.t.append((kind, "^" if s == "**" else s))
        if not self.t:
            raise Refused("there is no formula yet", "لا معادلة بعد")
        if len(self.t) > 1 and self.t[0][0] == "x" and self.t[1] == ("o", "="):                          # «g = …»: the name of what is worked out
            self.name, self.i = self.t[0][1], 2
        self.tree = self.sum()
        if self.i < len(self.t):
            self.stop()

    @staticmethod
    def letter(s: str) -> str:
        m = re.fullmatch(r"([^\W\d_]+)(_?\w*'*)", s)
        return ALIAS.get(s, s) if s in ALIAS else GREEK[m.group(1)] + m.group(2) if m and m.group(1) in GREEK else s

    def see(self, k: int = 0):
        return self.t[self.i + k] if self.i + k < len(self.t) else ("", "")

    def eat(self):
        q = self.see()
        self.i += 1
        return q

    def stop(self):
        kind, s = self.see()
        before = self.t[self.i - 1][1] if self.i else ""
        if s == "=":
            raise Refused("one «=» only, after the name of what you work out", "علامة = واحدة، بعد اسم ما تحسبه")
        if s == ")":
            raise Refused("a bracket is closed that was not opened", "قوس أُغلق ولم يُفتح")
        if not kind:
            raise Refused("something is missing after «%s»" % before if before else "the formula is not finished", "ينقص شيء بعد «%s»" % before if before else "المعادلة لم تكتمل")
        raise Refused("something is missing between «%s» and «%s»" % (before, s), "ينقص شيء بين «%s» و«%s»" % (before, s))

    def sum(self):
        self.deep += 1
        if self.deep > self.DEEP:
            raise Refused("too many brackets inside each other", "أقواس كثيرة داخل بعضها")
        e = self.product()
        while self.see() in (("o", "+"), ("o", "-")):
            e = (self.eat()[1], e, self.product())
        self.deep -= 1
        return e

    def begins(self) -> bool:
        """A factor written beside the last one, without a sign: 4π, m(g + a), (a + b)c. Not a number: «x 2» is a slip."""
        kind, s = self.see()
        return kind == "x" or (kind, s) in (("o", "("), ("o", "√"))

    def product(self):
        e, over = self.signed(), None
        while True:
            if self.see() in (("o", "*"), ("o", "/")):
                sign, at = self.eat()[1], self.i
                e, over = (sign, e, self.signed()), at if sign == "/" else None
            elif self.begins():
                half = e[0] == "/" and e[1][0] == e[2][0] == "n" and self.gap[self.i]                          # 1/2 m v²: a half, by its space
                if over is not None and not half:                      # 1/2πf: by hand it is 1/(2πf), to a computer (1/2)πf
                    a, b = "".join(s for _k, s in self.t[over:self.i]), self.see()[1]
                    raise Refused("after «/» put brackets: /(%s%s…) if all of it is under the line, or a * between them" % (a, b), "بعد «/» ضع قوسين: \u2066/(%s%s…)\u2069 إن كان كله تحت الكسر، أو ضع * بينهما" % (a, b))
                e, over = ("*", e, self.power()), None
            else:
                return e

    def signed(self):
        if self.see() in (("o", "-"), ("o", "+")):
            self.deep += 1
            if self.deep > self.DEEP:
                self.stop()
            sign, e = self.eat()[1], self.signed()
            self.deep -= 1
            return ("neg", e) if sign == "-" else e
        return self.power()

    def raised(self, e):
        if self.see()[0] == "up":
            s = "".join(str(UP.index(c)) if UP.index(c) < 10 else "-+"[UP.index(c) - 10] for c in self.eat()[1])
            if not re.fullmatch(r"[-+]?\d+", s):
                self.i -= 1
                self.stop()
            return ("^", e, ("n", Fraction(int(s))))
        if self.see() == ("o", "^"):
            self.eat()
            return ("^", e, self.exponent())
        return e

    def exponent(self):
        """What stands after «^». x^2y is x²y; but x^ab and e^-μx may be meant in two ways."""
        clear, at = self.see()[0] == "n" or self.see() == ("o", "("), self.i
        p = self.signed()
        if not clear and self.begins():
            a, b = "".join(s for _k, s in self.t[at:self.i]), self.see()[1]
            raise Refused("after «^» put brackets: ^(%s%s…), or a * between them" % (a, b), "بعد «^» ضع قوسين: \u2066^(%s%s…)\u2069، أو ضع * بينهما" % (a, b))
        return p

    def power(self):
        return self.raised(self.atom())

    def atom(self):
        kind, s = self.eat()
        if kind == "n":
            v = number(s)
            e = ("n", Fraction(repr(v)) if 1e-9 < abs(v) < 1e12 or v == 0 else v)
            if self.see() == ("o", "°"):
                self.eat()
                e = ("*", e, ("/", ("x", "π"), ("n", Fraction(180))))
            return e
        if (kind, s) == ("o", "("):
            return self.closed(")")
        if (kind, s) == ("o", "|"):
            return ("f", "abs", self.closed("|"))
        if (kind, s) == ("o", "√"):
            if self.see()[0] not in ("n", "x") and self.see() != ("o", "("):
                self.stop()
            return ("^", self.atom(), ("n", Fraction(1, 2)))
        if kind == "x" and s in ("sqrt", "Sqrt"):
            if self.see() != ("o", "("):
                raise Refused("write sqrt(…) with its brackets", "اكتب \u2066sqrt(…)\u2069 بقوسيها")
            return ("^", self.atom(), ("n", Fraction(1, 2)))
        if kind == "x" and s in FUNCS:
            n = self.eat() if self.see()[0] == "up" and self.see(1) == ("o", "(") else None               # sin²(θ), sin^2(θ)
            if self.see() == ("o", "^") and self.see(1)[0] == "n" and self.see(2) == ("o", "("):
                self.eat()
                n = ("up", "".join(UP[int(d)] for d in self.see()[1])) if self.see()[1].isdigit() else None
                self.eat()
            if n and n[1].startswith("⁻") or self.see() == ("o", "^") and self.see(1) == ("o", "-"):       # sin⁻¹(x) is the arcsine to one and 1/sin(x) to another
                raise Refused("write 1/%s(…)%s" % (s, ", or a%s(…) for the angle" % s if s in ("sin", "cos", "tan") else ""), "اكتب \u20661/%s(…)\u2069%s" % (s, "، أو \u2066a%s(…)\u2069 للزاوية" % s if s in ("sin", "cos", "tan") else ""))
            if self.see() != ("o", "("):
                raise Refused("write %s(…) with its brackets" % s, "اكتب \u2066%s(…)\u2069 بقوسيها" % s)
            self.eat()
            e = ("f", s, self.closed(")"))
            if n:
                self.i -= 1
                self.t[self.i] = n
                e = self.raised(e)
            return e
        if (kind, s) == ("x", "e") and self.see() == ("o", "^") and self.see(1)[0] != "n":                  # e^(−μx); but e² is a charge
            self.eat()
            return ("f", "exp", self.exponent())
        if kind == "x":
            if s in NOT_OURS and self.see() == ("o", "("):
                raise Refused("the function %s is not known here" % s, "الدالة %s غير معروفة هنا" % s)
            return ("x", s)
        self.i -= 1
        self.stop()

    def closed(self, end: str):
        e = self.sum()
        if self.see() != ("o", end):
            if not self.see()[0]:
                raise Refused("a bracket is not closed", "قوس لم يُغلق")
            self.stop()
        self.eat()
        return e


def names_of(e, out=None) -> list[str]:
    """The measured names, in the order they are written."""
    out = [] if out is None else out
    if e[0] == "x":
        if e[1] != "π" and e[1] not in out:
            out.append(e[1])
    else:
        for q in e[1:]:
            if isinstance(q, tuple):
                names_of(q, out)
    return out


def angles_of(e) -> list[str]:
    """The names that are angles by where they stand: alone in sin(θ) or sin((A + D)/2). Not ω and t in sin(ωt): there only their product is one."""
    out: list[str] = []

    def plain(q) -> bool:                                             # no two names multiplied, none under a line or a power, and no π: 2πν is one already
        k = q[0]
        return q != ("x", "π") and k in ("n", "x") or k == "neg" and plain(q[1]) or k in ("+", "-") and plain(q[1]) and plain(q[2]) or k == "*" and plain(q[1]) and plain(q[2]) and not (names_of(q[1]) and names_of(q[2])) or k == "/" and plain(q[1]) and not names_of(q[2])

    def look(q):
        if q[0] == "f" and q[1] in ("sin", "cos", "tan") and plain(q[2]):
            out.extend(n for n in names_of(q[2]) if n not in out)
        for r in q[1:]:
            if isinstance(r, tuple):
                look(r)
    look(e)
    return out


# ------------------------------------------------------------------ working it out
def power_of(b: float, p: float) -> float:
    if b == 0 and p < 0:
        raise Refused("division by zero", "قسمة على صفر")
    if b < 0 and p != int(p):
        raise Refused("the root of a negative number", "جذر عدد سالب")
    return math.pow(b, p)


def call_of(f: str, x: float) -> float:
    if f in ("ln", "log") and x <= 0:
        raise Refused("%s of a number that is not positive" % f, "%s لعدد غير موجب" % f)
    if f in ("asin", "acos") and abs(x) > 1:
        raise Refused("%s of a number beyond 1" % f, "%s لعدد أكبر من 1" % f)
    if f == "tan" and abs(math.cos(x)) < 1e-15:
        raise Refused("tan has no value at this angle", "لا قيمة لـ tan عند هذه الزاوية")
    return FUNCS[f](x)


def work(e, v: dict) -> float:
    """The value of a formula as it is written, or of a derivative in the form below."""
    k = e[0]
    if k == "n":
        return float(e[1])
    if k == "x":
        return math.pi if e[1] == "π" else v[e[1]]
    if k == "f":
        return call_of(e[1], work(e[2], v))
    if k == "neg":
        return -work(e[1], v)
    if k == "S":
        return math.fsum([float(e[1]), *(float(c) * work(t, v) for t, c in e[2])])
    if k == "P":
        r = float(e[1])
        for b, p in e[2]:
            r *= power_of(work(b, v), work(p, v))
        return r
    a, b = work(e[1], v), work(e[2], v)
    if k == "/" and b == 0:
        raise Refused("division by zero", "قسمة على صفر")
    return a + b if k == "+" else a - b if k == "-" else a * b if k == "*" else a / b if k == "/" else power_of(a, b)


def safe(e, v: dict) -> float:
    """work(), or Refused; and 0 for what is only the dust of the computer's own rounding, as cos(90°) = 6·10⁻¹⁷: what a hair's breadth in the readings
    changes by half of itself is nothing."""
    try:
        r = work(e, v)
    except OverflowError:
        r = math.inf
    if not math.isfinite(r):
        raise Refused("the numbers are too large", "الأرقام أكبر من أن تُحسب")
    if r and abs(r) < 1e-6:
        for n in v:
            try:
                if abs(work(e, {**v, n: v[n] * (1 + 4e-16)}) - r) > abs(r) / 2:
                    return 0.0
            except (Refused, OverflowError):
                pass
    return r


# ------------------------------------------------------------------ algebra: a sum ("S", c, ((term, coefficient), …)), a product ("P", c, ((base, power), …))
ZERO, ONE = ("n", Fraction(0)), ("n", Fraction(1))


def num(v):
    return ("n", v)


def tidy(v):
    """Fractions as long as they are small; what grows becomes a decimal."""
    return float(v) if isinstance(v, Fraction) and max(abs(v.numerator), v.denominator) > 10 ** 12 else v


def add(*items):
    c, terms = Fraction(0), {}

    def put(e, by):
        nonlocal c
        if e[0] == "n":
            c = tidy(c + e[1] * by)
        elif e[0] == "S":
            put(num(e[1]), by)
            for t, k in e[2]:
                put(t, k * by)
        else:
            k, t = (e[1], times(num(Fraction(1)), *(raise_(b, p) for b, p in e[2]))) if e[0] == "P" and e[1] != 1 else (Fraction(1), e)
            if t[0] == "S" and abs(k * by) == 1:                       # a − (b + c): so that x + 3 − (3 + x) is nothing
                put(t, k * by)
                return
            k = tidy(terms.pop(t, Fraction(0)) + k * by)
            if k:
                terms[t] = k
    for e in items:
        put(e, Fraction(1))
    if not terms:
        return num(c)
    if not c and len(terms) == 1:
        (t, k), = terms.items()
        return t if k == 1 else times(num(k), t)
    return ("S", c, tuple(sorted(terms.items(), key=lambda q: repr(q[0]))))


def times(*items):
    c, powers = Fraction(1), {}

    def put(b, p):
        nonlocal c
        p = add(powers.pop(b, ZERO), p)                                # √2·√2 is 2 only after they have met
        whole = p[0] == "n" and p[1] == int(p[1])
        if b[0] == "n" and p[0] == "n" and (q := fold(b[1], p[1])) is not None:
            c = tidy(c * q)
        elif b[0] == "P" and whole:
            put(num(b[1]), p)
            for bb, pp in b[2]:
                put(bb, times(pp, p))
        elif b[0] == "^" and whole:
            put(b[1], times(b[2], p))
        elif p != ZERO:
            powers[b] = p
    for e in items:
        if e[0] == "^":
            put(e[1], e[2])
        else:
            put(e, ONE)
    if not c:
        return ZERO
    if not powers:
        return num(c)
    if c == 1 and len(powers) == 1:
        (b, p), = powers.items()
        return b if p == ONE else ("^", b, p)
    return ("P", c, tuple(sorted(powers.items(), key=lambda q: repr(q[0]))))


def fold(b, p):
    """A number to a whole power, while it stays small; else None, and it is written as it is."""
    if p == 0 or b == 1:
        return Fraction(1)
    if p == 1:
        return b
    if b == 10 and p == int(p) and 11 < abs(p) < 300:                  # 1.6×10⁻¹⁹ stays as it is written
        return float("1e%d" % p)
    if p != int(p) or b == 0 and p < 0 or abs(p) > 40 or b and abs(p * math.log(abs(b))) > 27:
        return None
    return b ** int(p)


def raise_(b, p):
    if p == ZERO:
        return ONE
    if p == ONE:
        return b
    if b[0] == "^" and b[2][0] == "n" and p[0] == "n" and (p[1] == int(p[1]) or b[2][1] == int(b[2][1]) and int(b[2][1]) % 2):       # not √(x²), which is |x|
        return raise_(b[1], times(b[2], p))
    return times(("^", b, p))


def simple(e):
    """The tree in its own form, like terms together."""
    k = e[0]
    if k in ("n", "x"):
        return e
    if k == "f":
        return ("f", e[1], simple(e[2]))
    a = simple(e[1])
    if k == "neg":
        return times(num(Fraction(-1)), a)
    b = simple(e[2])
    if k == "+":
        return add(a, b)
    if k == "-":
        return add(a, times(num(Fraction(-1)), b))
    return times(a, b) if k == "*" else times(a, raise_(b, num(Fraction(-1)))) if k == "/" else raise_(a, b)


def has(e, x: str) -> bool:
    return e == ("x", x) or any(has(q, x) for q in e if isinstance(q, tuple))


def slope(e, x: str):
    """de/dx."""
    if not has(e, x):
        return ZERO
    k = e[0]
    if k == "x":
        return ONE
    if k == "S":
        return add(*(times(num(c), slope(t, x)) for t, c in e[2]))
    if k == "P":
        rows = [raise_(b, p) for b, p in e[2]]
        return add(*(times(num(e[1]), slope(q, x), *rows[:i], *rows[i + 1:]) for i, q in enumerate(rows)))
    if k == "^":
        u, p = e[1], e[2]
        if not has(p, x):
            return times(p, raise_(u, add(p, num(Fraction(-1)))), slope(u, x))
        return times(e, add(times(slope(p, x), ("f", "ln", u)), times(p, slope(u, x), raise_(u, num(Fraction(-1))))))
    f, u = e[1], e[2]
    under = lambda q: raise_(q, num(Fraction(-1)))
    square = lambda s: add(ONE, times(num(Fraction(s)), raise_(u, num(Fraction(2)))))
    d = {"sin": lambda: ("f", "cos", u), "cos": lambda: times(num(Fraction(-1)), ("f", "sin", u)), "tan": lambda: raise_(("f", "cos", u), num(Fraction(-2))), "exp": lambda: e, "ln": lambda: under(u),
         "log": lambda: under(times(u, ("f", "ln", num(Fraction(10))))), "abs": lambda: times(u, under(e)), "asin": lambda: raise_(square(-1), num(Fraction(-1, 2))),
         "acos": lambda: times(num(Fraction(-1)), raise_(square(-1), num(Fraction(-1, 2)))), "atan": lambda: under(square(1))}[f]()
    return times(d, slope(u, x))


# ------------------------------------------------------------------ writing it as by hand; the brackets are one rule for the text and for LaTeX
class Pen:
    """order: the names as they were written, so that πr²h stays in that order; typed: the numbers of the formula, so that a half-width over 2.355 stays so."""

    def __init__(self, order=(), typed=(), tex=False):
        self.rank, self.typed, self.tex, self.minus = {n: i for i, n in enumerate(order)}, set(typed), tex, "-" if tex else "−"

    def place(self, b) -> tuple:
        if b[0] == "n":
            return (0, 0)
        if b[0] == "x":
            return (1, -1 if b[1] == "π" else self.rank.get(b[1], 99))
        return (3 if b[0] == "f" else 2, 0)

    def name(self, x: str) -> str:
        if not self.tex:
            return x
        if x[0] in "Δδ" and len(x) > 1 and x[1].isalpha():
            return TEX[x[0]] + " " + self.name(x[1:])
        m = re.fullmatch(r"([^\W\d_]+)_?(\w*)('*)", x)
        a, b, c = m.groups() if m else (x, "", "")
        return (TEX.get(a) or (a if len(a) == 1 else "\\mathrm{%s}" % a)) + ("_{%s}" % b if b else "") + c

    def group(self, s: str) -> str:
        return "\\left(%s\\right)" % s if self.tex else "(%s)" % s

    def number(self, v) -> str:
        if isinstance(v, Fraction) and v.denominator == 1:
            return str(v.numerator)
        if isinstance(v, Fraction) and ends(v.denominator) and v.denominator <= 10 ** 9:
            return format(Decimal(v.numerator) / Decimal(v.denominator), "f")
        return write(float(v), self.tex)

    def split(self, c) -> tuple[str, str]:
        """A coefficient, over the line and under it: 5/4 and 2/3, but 0.2 and 9.81 as they are, and 1/2.355 as it was divided."""
        if isinstance(c, Fraction) and c.denominator != 1:
            if c.numerator < 20 and c.denominator in (2, 4, 8) or c.numerator < 10 ** 4 and c.denominator < 20 and not ends(c.denominator):
                return "" if c.numerator == 1 else str(c.numerator), str(c.denominator)
            if not ends(c.denominator):
                ways = [(k / c not in self.typed, k > 1 or len(self.number(k / c)) > 7, len(self.number(k / c)), k) for k in range(1, 100) if ends((k / c).denominator)]
                if ways and min(ways)[2] < 9:
                    k = min(ways)[3]
                    return "" if k == 1 else str(k), self.number(k / c)
                if c.denominator < 10 ** 4:
                    return "" if c.numerator == 1 else str(c.numerator), str(c.denominator)
        return "" if c == 1 else self.number(c), ""

    def call(self, f: str, up: str, inside: str) -> str:
        if f == "abs":
            return ("\\left|%s\\right|" if self.tex else "|%s|") % inside + up
        return ("\\" + {"asin": "arcsin", "acos": "arccos", "atan": "arctan"}.get(f, f) if self.tex else f) + up + self.group(inside)

    def factor(self, b, p, alone: bool) -> tuple[str, str]:
        """(b to the power p, how it ends): n a number, x a name, f a function, r a root, s a sum in its brackets, u something small above it, p a
        power in brackets. alone: nothing stands beside it, so a sum needs no brackets."""
        s = self.write(b)
        if p == ONE:
            return (s, "") if alone else (self.group(s), "s") if b[0] in "SP" else (s, "u" if s == "π" else b[0] if b[0] != "^" else "p")
        bare = b[0] == "x" or b[0] == "n" and re.fullmatch(r"[\d.]+", s)
        if p == num(Fraction(1, 2)):
            return "\\sqrt{%s}" % s if self.tex else "√" + (s if bare else "(%s)" % s), "r"
        whole = p[0] == "n" and p[1] == int(p[1])
        up = "^{%s}" % self.write(p) if self.tex else high(int(p[1])) if whole else "^" + (p[1] if p[0] == "x" else "(%s)" % self.write(p))
        if b[0] == "f" and b[1] not in ("abs", "exp") and whole:       # sin²(θ), but ln(x)^(3/2)
            return self.call(b[1], up, self.write(b[2])), "f"
        return (s if bare or b[0] == "f" and not self.tex else self.group(s)) + up, "u" if whole else "p"

    def beside(self, parts: list[tuple[str, str]]) -> str:
        """Factors one after the other: 4π²L, m·g·h, 2(a + b), L·sin(θ). What could be read as another thing gets its dot: m·g is not a name «mg»."""
        out, last = "", ""
        for s, kind in parts:
            if out and self.tex:
                out += " \\cdot " if s[0].isdigit() else " "
            elif out:
                word = kind != "f" and (s[0].isalpha() or s[0] == "√")
                close = last == "n" and (word and s[0] not in "eE" or s[0] == "(") or last == "u" and (word or s[0] == "(") or last in "xs" and s[0] in "(√" or last == "s" and word or last == "x" and s[0] == "π"
                out += "" if close and kind != "f" else "·"
            out, last = out + s, kind
        return out

    def product(self, c, powers) -> str:
        over, under = self.split(abs(c))
        rows = sorted(powers, key=lambda q: self.place(q[0]))
        top = [q for q in rows if not (q[1][0] == "n" and q[1][1] < 0)]
        low = [(b, num(-p[1])) for b, p in rows if p[0] == "n" and p[1] < 0]
        a = [(over, "n")] * bool(over) + [self.factor(b, p, len(top) == 1 and not over and self.tex and bool(low or under)) for b, p in top] or [("1", "n")]
        d = [(under, "n")] * bool(under) + [self.factor(b, p, len(low) == 1 and not under and self.tex) for b, p in low]
        s = self.beside(a)
        if d:
            q = self.beside(d)
            s = "\\frac{%s}{%s}" % (s, q) if self.tex else "%s/%s" % (s, q if len(d) == 1 else "(%s)" % q)
        return self.minus + s if c < 0 else s

    def write(self, e) -> str:
        k = e[0]
        if k == "n":
            return self.product(e[1], ())
        if k == "x":
            return self.name(e[1])
        if k == "f":
            return self.call(e[1], "", self.write(e[2]))
        if k == "^":
            return self.product(Fraction(1), ((e[1], e[2]),))
        if k == "P":
            return self.product(e[1], e[2])
        rows = sorted(e[2], key=lambda q: (q[1] < 0, min((self.rank.get(n, 99) for n in names_in(q[0])), default=99)))
        s = [self.write(times(num(c), t)) for t, c in rows]
        if e[1]:
            s.insert(0 if e[1] > 0 and s[0].startswith(self.minus) else len(s), self.write(num(e[1])))                # 1 − x², not −x² + 1
        return s[0] + "".join(" %s %s" % (self.minus, q[len(self.minus):]) if q.startswith(self.minus) else " + " + q for q in s[1:])


def ends(d: int) -> bool:
    """Is 1/d a decimal that ends?"""
    for q in (2, 5):
        while d % q == 0:
            d //= q
    return d == 1


def names_in(e) -> set:
    return set() if not isinstance(e, tuple) else {e[1]} if e[0] == "x" else set().union(*map(names_in, e))


def write(x: float, tex: bool = False) -> str:
    """Six figures, and powers of ten as they are written: 1.602×10⁻¹⁹."""
    s = "%.6g" % x
    minus = "-" if tex else "−"
    if "e" not in s:
        return s.replace("-", minus)
    a, b = s.split("e")
    a, b = a.replace("-", minus), int(b)
    return "%s \\times 10^{%d}" % (a, b) if tex else a + "×10" + high(b)


def high(n: int) -> str:
    return "".join(UP[int(d)] if d.isdigit() else "⁻" for d in str(n))


def rounded(value: float, error: float) -> str:
    """The error to one figure, or two when it begins with 1; the value to the same place, a half upwards. Beyond 10⁵ and under 10⁻³, with its
    power of ten: (1.602 ± 0.003) × 10⁻¹⁹."""
    v, e = Decimal(repr(float("%.15g" % value))), Decimal(repr(float("%.12g" % abs(error))))
    if e and abs(v) > e.scaleb(15):                                    # smaller than the figures a computer keeps
        return "%s ± %s" % (rounded(value, 0.0).removesuffix(" ± 0"), write(float(e)))
    if e:
        first = e.adjusted()
        place = first - (str(e.as_tuple().digits[0]) == "1")
        q = Decimal(1).scaleb(place)
        e, v = e.quantize(q, ROUND_HALF_UP), v.quantize(q, ROUND_HALF_UP)
    else:
        v = Decimal(repr(float("%.10g" % value))).normalize()
        place = min(0, v.as_tuple().exponent)
    v = abs(v) if not v else v
    top = (v or e).adjusted()
    if (v or e) and not -3 <= top <= 5:
        top = max(top, e.adjusted()) if e else top
        n = max(0, top - (place if e else v.as_tuple().exponent))
        return "(%s ± %s) × 10%s" % (*("%.*f" % (n, x.scaleb(-top)) for x in (v, e)), high(top)) if e else "%.*f × 10%s ± 0" % (n, v.scaleb(-top), high(top))
    n = max(0, -place)
    return "%.*f ± %s" % (n, v, "%.*f" % (n, e) if e else "0")


# ------------------------------------------------------------------ the answer
def value_of(name: str, given) -> tuple[float | None, float | None, bool, dict | None]:
    """(value, error, is it in degrees, what a mean says) of (value, error[, "deg"]), «2.01 ± 0.01», «60° ± 0.5°», several readings, or a number alone,
    which is exact. None: not written yet."""
    deg, more = False, None
    if isinstance(given, dict):
        given = given.get("readings") or (given.get("value"), given.get("error"), given.get("unit", ""))
    if isinstance(given, str):
        deg, given = "°" in given, given.replace("°", " ")
        given = given.split("±") if "±" in given else [given, None if len(given.split()) > 1 else 0]
    if isinstance(given, (int, float)):                               # a number alone is exact: 2, or the speed of light
        given = [given, 0]
    if not isinstance(given, (list, tuple)):
        raise Refused("%s: a value and its error" % name, "%s: قيمة وخطؤها" % name)
    given = list(given)
    if len(given) == 3 and (given[2] is None or isinstance(given[2], str) and given[2] in ("", "deg", "rad", "°")):
        deg = given.pop() in ("deg", "°")
    if len(given) > 2:
        given = [" ".join(str(q) for q in given), None]
    given += [None] * (2 - len(given))
    out = []
    for i, q in enumerate(given):
        if q is None or isinstance(q, str) and not q.strip():
            out.append(None)
            continue
        try:
            if i == 0 and isinstance(q, str) and len(r := readings(q)) > 1:
                more = mean(r)
                out = [more["mean"], more["error"]]
                break
            if isinstance(q, bool):
                raise ValueError
            out.append(number(q))
        except ValueError:
            raise Refused("%s: «%s» is not a number" % (name, str(q)[:30]), "%s: «%s» ليس رقماً" % (name, str(q)[:30])) from None
    if more is not None and given[1] not in (None, ""):                 # an error written beside the readings is the one used
        out[1] = value_of(name, (1, given[1]))[1]
    if out[1] is not None and out[1] < 0:
        raise Refused("%s: an error is not negative" % name, "%s: الخطأ لا يكون سالباً" % name)
    return out[0], out[1], deg, more


def propagate(formula: str, values: dict | None = None, method: str = "quadrature", unit: str = "") -> dict:
    """{ok, name, named (by the writer), names, angles, joined, formula, missing} and, when nothing is missing: {value, error, relative, rounded, answer, parts, steps, latex,
    flat, rough}. missing: the names without a value (blank) or without an error. angles: names that stand as an angle does, in sin(θ). joined: «mgh», one
    name here and perhaps three to the writer. flat: where the slope is nothing though the ends of the error are not. rough: where the error is so large that
    a slope does not tell it. Refused is said, never thrown: {ok: False, error, error_ar}."""
    try:
        return _propagate(formula, values or {}, method, str(unit or "").strip())
    except Refused as e:
        return dict(ok=False, error=str(e), error_ar=e.ar)
    except (ArithmeticError, ValueError, RecursionError):              # a number like 2e837
        return dict(ok=False, error="the numbers are too large", error_ar="الأرقام أكبر من أن تُحسب")


def _propagate(formula, values, method, unit):
    if method not in ("quadrature", "max"):
        raise Refused("method: quadrature or max", "الطريقة: quadrature أو max")
    r = Reader(formula)
    names = names_of(r.tree)
    if len(names) > 24:
        raise Refused("too many names", "أسماء كثيرة")
    given = {Reader.letter(str(k).strip().translate(SAME)): q for k, q in values.items()}
    f = r.name or next(n for n in ("f", "y", "F", "q") if n not in names)
    if f in names:
        raise Refused("%s is on both sides" % f, "%s في الطرفين" % f)
    typed = [number(s) for k, s in r.t if k == "n"]
    typed = [Fraction(repr(q)) for q in typed if 1e-9 < q < 1e12]
    e, pen, tex = simple(r.tree), Pen(names, typed), Pen(names, typed, True)
    out = dict(ok=True, name=f, named=bool(r.name), names=names, angles=angles_of(r.tree), formula="%s = %s" % (f, pen.write(e)))
    got = {n: value_of(n, given[n]) if n in given else (None, None, False, None) for n in names}
    out["missing"], out["blank"] = [n for n in names if None in got[n][:2]], [n for n in names if got[n][0] is None]
    out["joined"] = [n for n in names if re.fullmatch("[a-zA-Z]{2,4}", n) and n.lower() not in ("max", "min", "avg", "eff", "tot")]       # «mgh» is one name here: perhaps three are meant
    if out["missing"]:
        return out
    turn = math.pi / 180
    v = {n: q[0] * (turn if q[2] else 1) for n, q in got.items()}
    s = {n: q[1] * (turn if q[2] else 1) for n, q in got.items()}
    value, parts, flat, rough = safe(r.tree, v), [], [], []
    for n in names:
        d = slope(e, n)
        try:
            at = safe(d, v)
        except Refused:
            if not s[n]:
                at = 0.0
            else:
                raise Refused("the slope by %s has no value here, so its error cannot be worked out this way" % n, "لا قيمة للمشتقة بالنسبة إلى %s هنا، فلا يُحسب خطؤه بهذه الطريقة" % n) from None
        part = abs(at * s[n])
        ends = []
        for sign in (1, -1):
            try:
                ends.append(safe(r.tree, {**v, n: v[n] + sign * s[n]}) - value)
            except Refused:
                pass
        far = max(map(abs, ends), default=0.0)
        if not part:
            if far > 1e-12 * abs(value):                               # at the top of a hill: the slope is nothing, the ends are not
                flat.append(dict(name=n, change=far))
        elif len(ends) < 2 or max(abs(abs(q) - part) for q in ends) > .25 * part:
            rough.append(dict(name=n, low=min(ends, default=0.0), high=max(ends, default=0.0)))
        parts.append(dict(name=n, derivative=pen.write(d), latex=tex.write(d), at=at, part=part, share=0.0, unit="deg" if got[n][2] else "", **({"mean": got[n][3]} if got[n][3] else {})))
    error = math.hypot(*(p["part"] for p in parts)) if method == "quadrature" else math.fsum(p["part"] for p in parts)
    if not math.isfinite(error):
        raise Refused("the numbers are too large", "الأرقام أكبر من أن تُحسب")
    for p in parts:
        p["share"] = (p["part"] / error) ** (2 if method == "quadrature" else 1) if error else 0.0
    rough = [q for q in rough if next(p["share"] for p in parts if p["name"] == q["name"]) > .05]
    near = rounded(value, error)
    answer = "%s = %s" % (f, near if not unit else near + " " + unit if near.startswith("(") else "(%s) %s" % (near, unit))
    relative = abs(error / value) * 100 if value else (0.0 if not error else None)
    out.update(value=value, error=error, relative=relative, rounded=near, answer=answer, parts=parts, flat=flat, rough=rough)
    out["steps"] = steps(f, out, got, v, s, method)
    out["latex"] = in_latex(f, tex.write(e), out, s, method, unit, tex)
    return out


def steps(f, r, got, v, s, method) -> list[str]:
    """As they are written in a report, and the same in both languages."""
    out = ["%s = %s" % (r["formula"], write(r["value"]))]
    for n, q in got.items():
        if q[3]:
            out.append("%s = %s  (n = %d, σ = %s, σ/√n = %s)" % (n, q[3]["rounded"], q[3]["n"], write(q[3]["sigma"]), write(q[3]["standard_error"])))
        if q[2]:
            out.append("%s = %s° ± %s° = %s ± %s rad" % (n, write(q[0]), write(q[1]), write(v[n]), write(s[n])))
    those = [p for p in r["parts"] if s[p["name"]]]
    for p in those:
        out.append("∂%s/∂%s = %s%s" % (f, p["name"], p["derivative"], "" if p["derivative"] == write(p["at"]) else " = " + write(p["at"])))
    those = [p for p in those if p["part"]]
    if not those:
        out.append("Δ%s = 0" % f)
    elif len(those) == 1:
        p = those[0]
        out.append("Δ%s = %s × %s = %s" % (f, write(abs(p["at"])), write(s[p["name"]]), write(r["error"])))
    else:
        each = ["%s × %s" % (write(abs(p["at"])), write(s[p["name"]])) for p in those]
        if method == "quadrature":
            out.append("Δ%s = √[%s]" % (f, " + ".join("(%s)²" % q for q in each)))
            out.append("Δ%s = √[%s] = %s" % (f, " + ".join("(%s)²" % w if "×" in (w := write(p["part"])) else w + "²" for p in those), write(r["error"])))
        else:
            out.append("Δ%s = %s" % (f, " + ".join(each)))
            out.append("Δ%s = %s = %s" % (f, " + ".join(write(p["part"]) for p in those), write(r["error"])))
    out.append(r["answer"])
    if r["error"] and r["relative"] is not None:
        out.append("Δ%s/%s = %s%%" % (f, f, "%.2g" % r["relative"] if r["relative"] < 1 else "%.1f" % r["relative"]))
    return out


def in_latex(f, body, r, s, method, unit, tex) -> str:
    """A line for each equation, without an environment: Word takes them one by one, and Overleaf between \\begin{gather*} and \\end{gather*}."""
    F = tex.name(f)
    out = ["%s = %s = %s" % (F, body, write(r["value"], True))]
    those = [p for p in r["parts"] if s[p["name"]]]
    d = lambda p: "\\frac{\\partial %s}{\\partial %s}" % (F, tex.name(p["name"]))
    out += ["%s = %s%s" % (d(p), p["latex"], "" if p["latex"] == write(p["at"], True) else " = " + write(p["at"], True)) for p in those]
    if those:
        n = lambda p: tex.name(p["name"])
        out.append("\\Delta %s = " % F + ("\\sqrt{%s}" % " + ".join("\\left(%s \\Delta %s\\right)^{2}" % (d(p), n(p)) for p in those) if method == "quadrature" and len(those) > 1 else " + ".join("\\left|%s\\right| \\Delta %s" % (d(p), n(p)) for p in those)) + " = " + write(r["error"], True))
    near = re.sub(r"10([%s]+)" % UP, lambda m: "10^{%s}" % "".join("-" if c == "⁻" else str(UP.index(c)) for c in m.group(1)), r["rounded"]).replace("±", "\\pm").replace("×", "\\times").replace("(", "\\left(").replace(")", "\\right)")
    out.append("%s = %s" % (F, near if not unit else "%s\\ \\mathrm{%s}" % (near if near.startswith("\\left(") else "\\left(%s\\right)" % near, re.sub(r"([%s]+)" % UP, lambda m: "^{%s}" % "".join("-" if c == "⁻" else "+" if c == "⁺" else str(UP.index(c)) for c in m.group(1)), unit).replace("·", " \\cdot ").replace("Ω", "\\Omega ").replace("%", "\\%"))))
    return "\n".join(out)


def mean(x) -> dict:
    """Of repeated readings: the mean, σ by n − 1, and the error of the mean σ/√n."""
    x = [float(q) for q in x]
    n = len(x)
    if n < 2 or not all(map(math.isfinite, x)):
        raise Refused("two readings at least", "قراءتان على الأقل")
    m = math.fsum(x) / n
    sigma = math.sqrt(math.fsum((q - m) ** 2 for q in x) / (n - 1))
    if sigma < 1e-14 * abs(m):
        sigma = 0.0
    e = sigma / math.sqrt(n)
    return dict(n=n, mean=m, sigma=sigma, standard_error=e, error=e, rounded=rounded(m, e))


def compare(value: float, error: float, accepted) -> dict:
    """Beside the accepted value: how far, in a hundred and in errors. Within one error they agree; beyond two something else is at work."""
    try:
        a = number(accepted)
    except ValueError:
        raise Refused("the accepted value is not a number", "القيمة المقبولة ليست رقماً") from None
    away = abs(value - a)
    return dict(accepted=a, difference=value - a, percent=100 * away / abs(a) if a else None, errors=away / error if error else None, agrees=away <= error if error else None)


# ------------------------------------------------------------------ what is worth telling, in words
SAY = {
    "need_v": ("the value of %s", "قيمة %s"), "need_e": ("the error of %s", "خطأ %s"), "need": ("Still to write: %s", "بقي أن تكتب: %s"), "relative": ("Relative error %s%%", "الخطأ النسبي %s%%"),
    "again": ("Measure %s again: %d%% of the error is from it.", "أعد قياس %s: منه %d%% من الخطأ."), "spread": ("The error is spread: most of it from %s (%d%%).", "الخطأ موزّع: أكبره من %s (%d%%)."), "none": ("None of your measurements has an error.", "لا خطأ في أي قياس."),
    "mean": ("%s is the mean of %d readings: %s", "%s متوسط %d قراءات: %s"), "joined": ("%s is one symbol here. If you mean %s, write it so.", "%s رمز واحد هنا. إن قصدت %s فاكتبها هكذا."),
    "flat": ("%s: the slope is zero here, so this way does not show its error. At the ends of it the answer changes by %s.", "%s: المشتقة صفر هنا، فلا تُظهر هذه الطريقة خطأه. عند طرفيه يتغيّر الجواب %s."),
    "rough": ("The error of %s is large: at its ends the answer changes by %s and %s, so this is only near.", "خطأ %s كبير: عند طرفيه يتغيّر الجواب %s و%s، فالنتيجة تقريبية."),
    "agrees": ("The accepted value is inside your error (%s%% away).", "القيمة المقبولة داخل خطئك (الفرق %s%%)."), "near": ("Near the accepted value: %s of your errors away (%s%%).", "قريبة من المقبولة: الفرق %s من خطئك (%s%%)."),
    "apart": ("Away from the accepted value by %s of your errors (%s%%): something shifts all the readings, or the errors are larger than you wrote.", "بعيدة عن المقبولة: الفرق %s من خطئك (%s%%). شيء يزيح القراءات كلها، أو أخطاؤك أكبر ممّا كتبت."),
}


def said(r: dict, lang: str = "ar", accepted=None) -> dict:
    """Of an answer of propagate(): advice, one line; notes; relative; and beside, about the accepted value."""
    ar = lang != "en"
    w = lambda key, *with_: (("\u200f" if ar else "") + SAY[key][ar]) % with_                       # a sentence that begins with T is still read from the right
    x = (lambda s: "\u2066%s\u2069" % s) if ar else str
    small = lambda q: "%.2g" % q if abs(q) < 1 else "%.1f" % q
    out = dict(advice="", notes=[], relative="", beside="")
    if r["missing"]:
        need = [SAY["need_v" if n in r["blank"] else "need_e"][ar] % x(n) for n in r["missing"]]
        out["advice"] = w("need", ("، " if ar else ", ").join(need[:4]) + (" …" if len(need) > 4 else ""))
        out["notes"] = [w("joined", x(n), x("·".join(n))) for n in r["joined"] if n in r["blank"]]
        return out
    parts, flat = r["parts"], list(r["flat"])
    top = max(parts, key=lambda p: p["share"], default=None)
    if flat and not r["error"]:
        q = flat.pop(0)
        out["advice"] = w("flat", x(q["name"]), x("%.2g" % q["change"]))
    elif top and not r["error"]:
        out["advice"] = w("none")
    elif len(parts) > 1:
        out["advice"] = w("again" if top["share"] > .6 else "spread", x(top["name"]), round(100 * top["share"]))
    out["notes"] = ([w("mean", x(p["name"]), p["mean"]["n"], x(p["mean"]["rounded"])) for p in parts if "mean" in p] + [w("flat", x(q["name"]), x("%.2g" % q["change"])) for q in flat]
                    + [w("rough", x(q["name"]), x("%+.2g" % q["low"]), x("%+.2g" % q["high"])) for q in r["rough"]])
    if r["error"] and r["relative"] is not None:
        out["relative"] = w("relative", small(r["relative"]))
    if accepted not in (None, ""):
        c = compare(r["value"], r["error"], accepted)
        if c["errors"] is not None:
            per = small(c["percent"]) if c["percent"] is not None else "—"
            out["beside"] = w("agrees", per) if c["agrees"] else w("near" if c["errors"] <= 2 else "apart", "%.1f" % c["errors"], per)
    return out


def solve(asked: dict, lang: str = "en") -> dict:
    """One question as a dictionary: {formula, values, method, unit, accepted}. The answer of propagate(), and `said`: what it means, in words."""
    if not isinstance(asked, dict) or not isinstance(asked.get("values") or {}, dict):
        return dict(ok=False, error="a dictionary: {formula, values: {name: [value, error]}, unit, method, accepted}", error_ar="قاموس: formula، وvalues لكل رمز قيمته وخطؤه، وunit، وmethod، وaccepted")
    r = propagate(str(asked.get("formula") or ""), asked.get("values"), asked.get("method") or "quadrature", asked.get("unit") or "")
    if r["ok"]:
        try:
            r["said"] = said(r, lang, asked.get("accepted"))
        except Refused as e:
            return dict(ok=False, error=str(e), error_ar=e.ar)
    return r


def main(argv) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    words = [a for a in argv if not a.startswith("--")]
    more = dict(a[2:].split("=", 1) if "=" in a else (a[2:], "1") for a in argv if a.startswith("--"))
    strange = [k for k in more if k not in ("max", "latex", "json", "lang", "unit", "accepted")] + [w for w in words[1:] if "=" not in w]
    if not words or strange:
        print("not understood: %s\n" % ", ".join(strange) + __doc__ if strange else __doc__)
        return 2
    if words[0] == "-" or words[0].lower().endswith(".json"):
        try:
            if words[0] == "-":
                text = sys.stdin.buffer.read().decode("utf-8-sig")
            else:
                with open(words[0], encoding="utf-8-sig") as f:
                    text = f.read()
            asked = json.loads(text)
        except (OSError, ValueError) as e:
            print("%s: %s" % (words[0], e))
            return 1
    else:
        asked = dict(formula=words[0])
    if isinstance(asked, dict):
        if words[1:]:
            asked["values"] = {**(asked.get("values") or {}), **dict(w.split("=", 1) for w in words[1:])}
        asked.update({k: more[k] for k in ("unit", "accepted") if k in more}, **({"method": "max"} if "max" in more else {}))
    lang = "ar" if more.get("lang") == "ar" else "en"
    r = solve(asked, lang)
    if "json" in more:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    elif not r["ok"]:
        print(r["error_ar" if lang == "ar" else "error"])
    elif "latex" in more and "latex" in r:
        print(r["latex"])
    else:
        w = r["said"]
        print("\n".join([*r.get("steps", []), *([""] if "steps" in r else []), *(x for x in (w["advice"], *w["notes"], w["beside"]) if x)]))
    return 0 if "value" in r else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
