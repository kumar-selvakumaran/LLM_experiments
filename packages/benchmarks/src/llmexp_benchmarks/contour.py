"""E002 hidden contour family, deterministic generator and packing certificates (spec section 2)."""
import hashlib
import math
import random
from dataclasses import dataclass, field
from fractions import Fraction

from .intervals import I, down, up

R = Fraction(1, 25)
EPS = Fraction(1, 500)
ROOT_WIDTH = 1e-10
WITNESS_DIRS = 1024
WITNESS_STARTS = 64
LENGTH_LEVELS = (256, 1024, 4096)
N_MIN, N_MAX = 70, 100
TRIALS = 64
SPLITS = ("demo", "cal", "eval")
DEGREES = (4, 6)
ORDINALS = (1, 2)


def seed_for(split: str, degree: int, ordinal: int, trial: int) -> int:
    key = f"E002|{split}|{degree}|{ordinal}|{trial}".encode("ascii")
    return int.from_bytes(hashlib.sha256(key).digest(), "big")


def _unit(t: Fraction) -> tuple[Fraction, Fraction]:
    return (1 - t * t) / (1 + t * t), 2 * t / (1 + t * t)


def _rot(c, s, k: int):
    """Rotate (c, s) by k*pi/2."""
    return [(c, s), (-s, c), (-c, -s), (s, -c)][k % 4]


@dataclass(frozen=True)
class Coeffs:
    degree: int
    a: Fraction
    b: Fraction
    c: Fraction
    d: Fraction
    e: Fraction
    p: Fraction
    q: Fraction
    sx: Fraction
    sy: Fraction
    k: int
    t: Fraction

    @property
    def cos_sin(self) -> tuple[Fraction, Fraction]:
        return _rot(*_unit(self.t), self.k)

    def key(self) -> tuple:
        return (self.degree, self.a, self.b, self.c, self.d, self.e, self.p, self.q, self.sx, self.sy, self.k, self.t)

    def to_json(self) -> dict:
        out = {"degree": self.degree, "k": self.k}
        for name in ("a", "b", "c", "d", "e", "p", "q", "sx", "sy", "t"):
            v = getattr(self, name)
            out[name] = [v.numerator, v.denominator]
        return out

    @staticmethod
    def from_json(d: dict) -> "Coeffs":
        f = {n: Fraction(*d[n]) for n in ("a", "b", "c", "d", "e", "p", "q", "sx", "sy", "t")}
        return Coeffs(degree=d["degree"], k=d["k"], **f)


def draw(split: str, degree: int, ordinal: int, trial: int) -> Coeffs:
    g = random.Random(seed_for(split, degree, ordinal, trial))
    h = lambda lo, hi: Fraction(g.randint(lo, hi), 100)
    a, b = h(-20, 20), h(-20, 20)
    c, d = h(25, 65), h(25, 65)
    e = h(0, 30)
    p, q = (h(10, 40), h(10, 40)) if degree == 6 else (Fraction(0), Fraction(0))
    sx, sy = h(45, 75), h(45, 75)
    k = g.randint(0, 3)
    t = h(0, 99)
    return Coeffs(degree, a, b, c, d, e, p, q, sx, sy, k, t)


class Field:
    """F(x, y) for one curve, with float, exact and along-ray interval evaluations."""

    def __init__(self, co: Coeffs):
        self.co = co
        cs, sn = co.cos_sin
        self.cs_q, self.sn_q = cs, sn
        self.fl = {n: float(getattr(co, n)) for n in ("a", "b", "c", "d", "e", "p", "q", "sx", "sy")}
        self.cs_f, self.sn_f = float(cs), float(sn)
        self.iv = {n: I.of(getattr(co, n)) for n in ("a", "b", "c", "d", "e", "p", "q", "sx", "sy")}
        self.cs_i, self.sn_i = I.of(cs), I.of(sn)

    def value_float(self, x: float, y: float) -> float:
        f = self.fl
        u = (self.cs_f * x + self.sn_f * y) / f["sx"]
        v = (-self.sn_f * x + self.cs_f * y) / f["sy"]
        u2, v2 = u * u, v * v
        return (u2 + v2 + f["a"] * u2 * u + f["b"] * v2 * v + f["c"] * u2 * u2 + f["d"] * v2 * v2
                + f["e"] * u2 * v2 + f["p"] * u2 * u2 * u2 + f["q"] * v2 * v2 * v2 - 1.0)

    def value_exact(self, x: Fraction, y: Fraction) -> Fraction:
        co = self.co
        u = (self.cs_q * x + self.sn_q * y) / co.sx
        v = (-self.sn_q * x + self.cs_q * y) / co.sy
        return (u**2 + v**2 + co.a * u**3 + co.b * v**3 + co.c * u**4 + co.d * v**4
                + co.e * u**2 * v**2 + co.p * u**6 + co.q * v**6 - 1)

    def m_of(self, dx: I, dy: I) -> tuple[I, I]:
        m1 = (self.cs_i * dx + self.sn_i * dy) / self.iv["sx"]
        m2 = (self.cs_i * dy - self.sn_i * dx) / self.iv["sy"]
        return m1, m2

    def alphas(self, m1: I, m2: I) -> tuple[I, I, I, I]:
        v = self.iv
        a2 = m1.sq() + m2.sq()
        a3 = v["a"] * m1**3 + v["b"] * m2**3
        a4 = v["c"] * m1**4 + v["d"] * m2**4 + v["e"] * m1.sq() * m2.sq()
        a6 = v["p"] * m1**6 + v["q"] * m2**6
        return a2, a3, a4, a6

    @staticmethod
    def ray_value(al, rho: I) -> I:
        a2, a3, a4, a6 = al
        r2 = rho.sq()
        return -1.0 + a2 * r2 + a3 * (r2 * rho) + a4 * r2.sq() + a6 * (r2.sq() * r2)


def direction(t: Fraction, quadrant: int) -> tuple[I, I]:
    c, s = _rot(*_unit(t), quadrant)
    return I.of(c), I.of(s)


def ray_root_float(fld: Field, dx: float, dy: float) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if fld.value_float(mid * dx, mid * dy) < 0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def certified_root(fld: Field, t: Fraction, quadrant: int) -> tuple[float, float, I, I]:
    """Bracket [ra, rb] of the root on the exact rational ray, width <= ROOT_WIDTH, with certified signs."""
    dx, dy = direction(t, quadrant)
    al = fld.alphas(*fld.m_of(dx, dy))
    est = ray_root_float(fld, 0.5 * (dx.lo + dx.hi), 0.5 * (dy.lo + dy.hi))
    ra, rb = est - 4e-11, est + 4e-11
    if not (Field.ray_value(al, I(ra)).hi < 0 < Field.ray_value(al, I(rb)).lo):
        lo, hi = 0.0, 1.0
        if not (Field.ray_value(al, I(lo)).hi < 0 < Field.ray_value(al, I(hi)).lo):
            raise ValueError("ray root not bracketed on [0, 1]")
        while hi - lo > ROOT_WIDTH:
            mid = 0.5 * (lo + hi)
            v = Field.ray_value(al, I(mid))
            if v.hi < 0:
                lo = mid
            elif v.lo > 0:
                hi = mid
            else:
                break
        ra, rb = lo, hi
    if rb - ra > ROOT_WIDTH:
        raise ValueError("root bracket wider than ROOT_WIDTH")
    return ra, rb, dx, dy


def box(ra: float, rb: float, dx: I, dy: I) -> tuple[I, I]:
    rho = I(ra, rb)
    return rho * dx, rho * dy


def box_dist2_lower(b1, b2) -> float:
    (x1, y1), (x2, y2) = b1, b2
    gx = max(0.0, down(x2.lo - x1.hi), down(x1.lo - x2.hi))
    gy = max(0.0, down(y2.lo - y1.hi), down(y1.lo - y2.hi))
    return down(down(gx * gx) + down(gy * gy))


R2 = R * R


def separated(b1, b2) -> bool:
    return Fraction(box_dist2_lower(b1, b2)) >= R2


@dataclass
class Piece:
    quadrant: int
    t0: Fraction
    t1: Fraction
    rho: I
    x: I
    y: I
    length_upper: float
    # enclosures over the piece, used by viewer-only projection bounds (not by certificates)
    dirx: I | None = None
    diry: I | None = None
    ddirx: I | None = None
    ddiry: I | None = None
    rho_d: I | None = None


def _piece(fld: Field, quadrant: int, t0: Fraction, t1: Fraction) -> Piece:
    T = I.of(t0).hull(I.of(t1))
    c0, s0 = _unit(t0)
    c1, s1 = _unit(t1)
    cb, sb = I.of(c1).hull(I.of(c0)), I.of(s0).hull(I.of(s1))
    one_t2 = 1.0 + T.sq()
    dc = -4.0 * T / one_t2.sq()
    ds = 2.0 * (1.0 - T.sq()) / one_t2.sq()
    rot = [(cb, sb, dc, ds), (-sb, cb, -ds, dc), (-cb, -sb, -dc, -ds), (sb, -cb, ds, -dc)][quadrant]
    dx, dy, ddx, ddy = rot
    m1, m2 = fld.m_of(dx, dy)
    m1d = (fld.cs_i * ddx + fld.sn_i * ddy) / fld.iv["sx"]
    m2d = (fld.cs_i * ddy - fld.sn_i * ddx) / fld.iv["sy"]
    al = fld.alphas(m1, m2)
    # radial root enclosure over the whole t-interval
    ests = []
    for tt in (t0, (t0 + t1) / 2, t1):
        c, s = _rot(*_unit(tt), quadrant)
        ests.append(ray_root_float(fld, float(c), float(s)))
    delta = 1e-9 + (max(ests) - min(ests))
    for _ in range(40):
        lo, hi = max(0.0, min(ests) - delta), max(ests) + delta
        if Field.ray_value(al, I(lo)).hi < 0 < Field.ray_value(al, I(hi)).lo:
            break
        delta *= 2
    else:
        raise ValueError("piece root enclosure failed")
    rho = I(lo, hi)
    a2, a3, a4, a6 = al
    v = fld.iv
    r2 = rho.sq()
    f_rho = 2.0 * a2 * rho + 3.0 * a3 * r2 + 4.0 * a4 * (r2 * rho) + 6.0 * a6 * (r2.sq() * rho)
    if f_rho.lo <= 0:
        raise ValueError("radial derivative not certified positive")
    a2d = 2.0 * (m1 * m1d + m2 * m2d)
    a3d = 3.0 * (v["a"] * m1.sq() * m1d + v["b"] * m2.sq() * m2d)
    a4d = 4.0 * (v["c"] * m1**3 * m1d + v["d"] * m2**3 * m2d) + 2.0 * v["e"] * (m1 * m1d * m2.sq() + m1.sq() * m2 * m2d)
    a6d = 6.0 * (v["p"] * m1**5 * m1d + v["q"] * m2**5 * m2d)
    f_t = a2d * r2 + a3d * (r2 * rho) + a4d * r2.sq() + a6d * (r2.sq() * r2)
    rho_d = f_t / f_rho
    speed2 = rho_d.sq() + r2 * (4.0 / one_t2.sq())
    speed = speed2.sqrt().hi
    width = float(t1 - t0)  # dyadic, exact
    return Piece(quadrant, t0, t1, rho, rho * dx, rho * dy, up(speed * width), dx, dy, ddx, ddy, rho_d)


def pieces(fld: Field, per_quadrant: int) -> list[Piece]:
    out = []
    for q in range(4):
        for i in range(per_quadrant):
            out.append(_piece(fld, q, Fraction(i, per_quadrant), Fraction(i + 1, per_quadrant)))
    return out


def length_upper(ps: list[Piece]) -> float:
    total = 0.0
    for p in ps:
        total = up(total + p.length_upper)
    return total


@dataclass
class Witness:
    points: list  # (quadrant, t numerator, ra, rb) in traversal order
    boxes: list
    start: int


def witness(fld: Field) -> tuple[Witness, list]:
    cands = []
    for q in range(4):
        for i in range(WITNESS_DIRS):
            t = Fraction(i, WITNESS_DIRS)
            ra, rb, dx, dy = certified_root(fld, t, q)
            cands.append((q, i, ra, rb, box(ra, rb, dx, dy)))
    n = len(cands)
    centers = [(0.5 * (c[4][0].lo + c[4][0].hi), 0.5 * (c[4][1].lo + c[4][1].hi)) for c in cands]
    fast = float(R2) * (1 + 1e-6)
    best = None
    for j in range(WITNESS_STARTS):
        s = j * n // WITNESS_STARTS
        acc = []
        for off in range(n):
            ci = (s + off) % n
            cx, cy = centers[ci]
            ok = True
            for pi in reversed(acc):
                px, py = centers[pi]
                if (cx - px) ** 2 + (cy - py) ** 2 > fast:
                    continue
                if not separated(cands[ci][4], cands[pi][4]):
                    ok = False
                    break
            if ok:
                acc.append(ci)
        if best is None or len(acc) > len(best[1]):
            best = (s, acc)
    s, idx = best
    acc = [cands[i] for i in idx]
    w = Witness([(q, i, ra, rb) for q, i, ra, rb, _ in acc], [c[4] for c in acc], s)
    return w, cands


def verify_witness_pairs(boxes) -> bool:
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if not separated(boxes[i], boxes[j]):
                return False
    return True


@dataclass
class Certificate:
    accepted: bool
    reason: str
    level: int | None = None
    length_upper: float | None = None
    ub: int | None = None
    n: int | None = None
    lb: int | None = None
    wit: Witness | None = None
    levels_tried: list = field(default_factory=list)


def ceil_frac(num: int, den: int) -> int:
    return -((-num) // den)


def certify(fld: Field) -> Certificate:
    w, _ = witness(fld)
    lb = len(w.points)
    if not verify_witness_pairs(w.boxes):
        return Certificate(False, "witness pair separation not certified", lb=lb)
    tried = []
    reason = "no length level evaluated"
    for level in LENGTH_LEVELS:
        lu = length_upper(pieces(fld, level))
        ub = math.floor(Fraction(lu) / R)
        n = ceil_frac(95 * ub, 100)
        tried.append({"level": level, "length_upper": lu.hex(), "ub": ub, "n": n})
        if lb > ub:
            return Certificate(False, f"inconsistent: Lb {lb} > Ub {ub}", level, lu, ub, n, lb, w, tried)
        if N_MIN <= n <= N_MAX and lb >= n:
            return Certificate(True, "accepted", level, lu, ub, n, lb, w, tried)
        reason = f"N {n} outside {N_MIN}..{N_MAX}" if not (N_MIN <= n <= N_MAX) else f"Lb {lb} < N {n}"
    return Certificate(False, reason + " at finest level", level, lu, ub, n, lb, w, tried)
