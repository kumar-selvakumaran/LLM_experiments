"""Validated interval arithmetic on binary64 with outward rounding.

IEEE 754 round-to-nearest leaves each result within half an ulp of the exact value,
so widening every computed endpoint by one ulp (math.nextafter) gives a sound enclosure.
"""
import math
from fractions import Fraction

_INF = math.inf


def down(x: float) -> float:
    return math.nextafter(x, -_INF)


def up(x: float) -> float:
    return math.nextafter(x, _INF)


class I:
    __slots__ = ("lo", "hi")

    def __init__(self, lo: float, hi: float | None = None):
        self.lo = lo
        self.hi = lo if hi is None else hi
        if not (self.lo <= self.hi):
            raise ValueError(f"bad interval [{self.lo}, {self.hi}]")

    @staticmethod
    def of(v) -> "I":
        """Smallest float interval known to contain the exact value v (int, float or Fraction)."""
        if isinstance(v, I):
            return v
        f = float(v)
        if isinstance(v, float) or Fraction(f) == Fraction(v):
            return I(f, f)
        return I(down(f), up(f))

    def __repr__(self):
        return f"I({self.lo!r}, {self.hi!r})"

    def __add__(a, b):
        b = I.of(b)
        return I(down(a.lo + b.lo), up(a.hi + b.hi))

    __radd__ = __add__

    def __neg__(a):
        return I(-a.hi, -a.lo)

    def __sub__(a, b):
        b = I.of(b)
        return I(down(a.lo - b.hi), up(a.hi - b.lo))

    def __rsub__(a, b):
        return I.of(b) - a

    def __mul__(a, b):
        b = I.of(b)
        p = (a.lo * b.lo, a.lo * b.hi, a.hi * b.lo, a.hi * b.hi)
        return I(down(min(p)), up(max(p)))

    __rmul__ = __mul__

    def __truediv__(a, b):
        b = I.of(b)
        if b.lo <= 0 <= b.hi:
            raise ZeroDivisionError("interval divisor contains zero")
        q = (a.lo / b.lo, a.lo / b.hi, a.hi / b.lo, a.hi / b.hi)
        return I(down(min(q)), up(max(q)))

    def __rtruediv__(a, b):
        return I.of(b) / a

    def sq(a) -> "I":
        if a.lo >= 0:
            return I(down(a.lo * a.lo), up(a.hi * a.hi))
        if a.hi <= 0:
            return I(down(a.hi * a.hi), up(a.lo * a.lo))
        m = max(-a.lo, a.hi)
        return I(0.0, up(m * m))

    def __pow__(a, n: int) -> "I":
        if n == 0:
            return I(1.0)
        if n % 2 == 0:
            return a.sq() ** (n // 2) if n > 2 else a.sq()
        r = a
        for _ in range(n - 1):
            r = r * a
        return r

    def sqrt(a) -> "I":
        lo = 0.0 if a.lo <= 0 else max(0.0, down(math.sqrt(a.lo)))
        return I(lo, up(math.sqrt(max(a.hi, 0.0))))

    def abs_max(a) -> float:
        return max(-a.lo, a.hi)

    def hull(a, b) -> "I":
        b = I.of(b)
        return I(min(a.lo, b.lo), max(a.hi, b.hi))
