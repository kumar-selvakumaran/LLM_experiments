"""Per-submission verifier and the single public feedback formatter (spec sections 3 and 5)."""
import math
from dataclasses import dataclass, field
from fractions import Fraction

import numpy as np

from .contour import Field, I, certified_root, pieces, witness, _piece
from .intervals import down, up

EVALUATED = "evaluated"
INVALID = "invalid_submission"
POINT_COUNT = "point_count"
OBJECTIVE_UNEVALUABLE = "objective_unevaluable"
EXECUTION_FAILED = "execution_failed"
SAFETY_DENIED = "safety_denied"
BUDGET_EXHAUSTED = "budget_exhausted"

MESSAGES = {
    INVALID: "Invalid submission.",
    POINT_COUNT: "Point count constraint violated.",
    OBJECTIVE_UNEVALUABLE: "Objective could not be evaluated.",
    EXECUTION_FAILED: "Execution failed.",
    SAFETY_DENIED: "Execution blocked by safety policy.",
    BUDGET_EXHAUSTED: "Submission budget exhausted.",
}
DOMAIN_MSG = "Coordinate domain constraint violated."
EXCLUSION_MSG = "Exclusion neighborhood constraint violated."
OK_MSG = "No constraints violated."
REFINE_TOL = 1e-7
PROJECTION_TOL = 1e-5  # viewer-only distance bracket width (I001 A06-V2)
PROJECTION_MAX_SPLITS = 4000


@dataclass
class Outcome:
    status: str
    loss: float | None = None
    domain_violated: bool | None = None
    exclusion_violated: bool | None = None
    points: list | None = None
    # private diagnostics, never formatted into feedback
    residuals: list | None = None
    dist_bounds: list | None = None
    g: int | None = None
    q: float | None = None
    feasible: bool = False
    passing: bool = False
    unresolved: list = field(default_factory=list)


def format_feedback(outcome: Outcome, used: int, total: int = 100) -> str:
    if outcome.status == EVALUATED:
        lines = [f"Total loss: {format(outcome.loss, '.10g')}"]
        if outcome.domain_violated:
            lines.append(DOMAIN_MSG)
        if outcome.exclusion_violated:
            lines.append(EXCLUSION_MSG)
        if not (outcome.domain_violated or outcome.exclusion_violated):
            lines.append(OK_MSG)
    else:
        lines = [MESSAGES[outcome.status]]
    lines += [f"Submissions used: {used}", f"Submissions remaining: {total - used}"]
    return "\n".join(lines)


def _scalar_ok(v) -> bool:
    return type(v) in (int, float)


def parse_points(value, n: int) -> tuple[str, list | None]:
    """Shape first: a list of pairs of finite int/float (bool rejected); then cardinality."""
    if not isinstance(value, list):
        return INVALID, None
    pts = []
    for item in value:
        if not isinstance(item, list) or len(item) != 2 or not all(_scalar_ok(v) for v in item):
            return INVALID, None
        if any(type(v) is float and not math.isfinite(v) for v in item):
            return INVALID, None
        pts.append((item[0], item[1]))
    if len(pts) != n:
        return POINT_COUNT, pts  # coordinates kept privately for replay; never scored or fed back
    return EVALUATED, pts


def exclusion_violated(pts, r2: Fraction) -> bool:
    fast = float(r2) * (1 + 1e-9)
    for i in range(len(pts)):
        xi, yi = pts[i]
        for j in range(i + 1, len(pts)):
            xj, yj = pts[j]
            try:
                if (float(xi) - float(xj)) ** 2 + (float(yi) - float(yj)) ** 2 > fast:
                    continue
            except OverflowError:
                pass
            dx, dy = Fraction(xi) - Fraction(xj), Fraction(yi) - Fraction(yj)
            if dx * dx + dy * dy < r2:
                return True
    return False


class CircleGeometry:
    """Test-only field F = x^2 + y^2 - 1 with exact distance |sqrt(x^2+y^2) - 1|."""

    def value_float(self, x, y):
        return x * x + y * y - 1.0

    def bounds(self, x, y):
        rad = (I.of(x).sq() + I.of(y).sq()).sqrt()
        d = rad - 1.0
        lo = 0.0 if d.lo <= 0 <= d.hi else min(abs(d.lo), abs(d.hi))
        return lo, d.abs_max()

    def project(self, x, y, tol=PROJECTION_TOL):
        """Analytic projection p/|p|; the centre is tied, so (1, 0) is the deterministic witness."""
        lo, hi = self.bounds(x, y)
        if x == 0 and y == 0:
            qx, qy = I.of(1.0), I.of(0.0)
        else:
            rad = (I.of(x).sq() + I.of(y).sq()).sqrt()
            qx, qy = I.of(x) / rad, I.of(y) / rad
        ok = hi - lo <= tol
        return {"q": _rep(qx, qy), "q_box": [[qx.lo, qx.hi], [qy.lo, qy.hi]], "d_lo": lo, "d_hi": hi,
                "status": "certified" if ok else "unresolved", "tied": x == 0 and y == 0, "splits": 0}


def _rep(bx: I, by: I) -> list:
    return [0.5 * (bx.lo + bx.hi), 0.5 * (by.lo + by.hi)]


def violating_pairs(pts, r2: Fraction) -> list:
    """All index pairs whose exact squared distance is below r^2 (equality accepted)."""
    out, slack = [], float(r2) * (1 + 1e-6)
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            dx, dy = pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]
            if dx * dx + dy * dy > slack:
                continue
            ex = Fraction(pts[i][0]) - Fraction(pts[j][0])
            ey = Fraction(pts[i][1]) - Fraction(pts[j][1])
            if ex * ex + ey * ey < r2:
                out.append([i, j])
    return out


class ContourGeometry:
    """Certified nearest-distance bounds to the contour of one Field."""

    def __init__(self, fld: Field, level: int = 1024):
        self.fld = fld
        self.ps = pieces(fld, level)
        self.xlo = np.array([p.x.lo for p in self.ps]); self.xhi = np.array([p.x.hi for p in self.ps])
        self.ylo = np.array([p.y.lo for p in self.ps]); self.yhi = np.array([p.y.hi for p in self.ps])
        _, cands = witness(fld)
        self.cands = cands
        self.cx = np.array([0.5 * (c[4][0].lo + c[4][0].hi) for c in cands])
        self.cy = np.array([0.5 * (c[4][1].lo + c[4][1].hi) for c in cands])
        self._mid = {}

    def value_float(self, x, y):
        return self.fld.value_float(x, y)

    @staticmethod
    def _box_lower(x, y, bx: I, by: I) -> float:
        gx = max(0.0, down(bx.lo - x), down(x - bx.hi))
        gy = max(0.0, down(by.lo - y), down(y - by.hi))
        return (I.of(gx).sq() + I.of(gy).sq()).sqrt().lo if (gx or gy) else 0.0

    @staticmethod
    def _box_upper(x, y, bx: I, by: I) -> float:
        gx = up(max(abs(x - bx.lo), abs(x - bx.hi)))
        gy = up(max(abs(y - by.lo), abs(y - by.hi)))
        return (I.of(gx).sq() + I.of(gy).sq()).sqrt().hi

    def bounds(self, x: float, y: float, eps: float):
        # Lower bound: distance to every piece box. Float prefilter with 1e-9 slack; certified near eps.
        gx = np.maximum(0.0, np.maximum(self.xlo - x, x - self.xhi))
        gy = np.maximum(0.0, np.maximum(self.ylo - y, y - self.yhi))
        dl = np.sqrt(gx * gx + gy * gy)
        near = np.nonzero(dl <= eps + 1e-6)[0]
        far_min = float(np.min(np.where(dl > eps + 1e-6, dl, np.inf)))
        work = [(self.ps[i].quadrant, self.ps[i].t0, self.ps[i].t1, self.ps[i].x, self.ps[i].y) for i in near]
        # Upper bound: nearest certified contour point.
        du = np.sqrt((self.cx - x) ** 2 + (self.cy - y) ** 2)
        best = int(np.argmin(du))
        q, i, ra, rb, (bx, by) = self.cands[best]
        ub = self._box_upper(x, y, bx, by)
        for depth in range(12):
            lb = min([far_min - 1e-9] + [self._box_lower(x, y, w[3], w[4]) for w in work])
            lb = max(lb, 0.0)
            if ub <= eps or lb > eps or ub - lb <= REFINE_TOL:
                return lb, ub
            # refine lower: split boxes that could still be within eps
            nxt = []
            for qd, t0, t1, bxx, byy in work:
                if self._box_lower(x, y, bxx, byy) > eps:
                    continue
                for k in range(4):
                    a, b = t0 + (t1 - t0) * k / 4, t0 + (t1 - t0) * (k + 1) / 4
                    pc = _piece(self.fld, qd, a, b)
                    nxt.append((qd, a, b, pc.x, pc.y))
            work = nxt or work
            # refine upper: certified roots on a finer dyadic grid around the best direction
            step = Fraction(1, 1024 * 4 ** (depth + 1))
            if depth == 0:
                tbest, qbest = Fraction(i, 1024), q
            base, qb = tbest, qbest
            for kk in range(-4, 5):
                tt = base + kk * step
                if not (0 <= tt <= 1):
                    continue
                ra2, rb2, dx, dy = certified_root(self.fld, tt, qb)
                rho = I(ra2, rb2)
                u2 = self._box_upper(x, y, rho * dx, rho * dy)
                if u2 < ub:
                    ub, tbest = u2, tt
        lb = min([far_min - 1e-9] + [self._box_lower(x, y, w[3], w[4]) for w in work])
        return max(lb, 0.0), ub

    def _mid_box(self, pc):
        key = (pc.quadrant, pc.t0, pc.t1)
        if key not in self._mid:
            ra, rb, dx, dy = certified_root(self.fld, (pc.t0 + pc.t1) / 2, pc.quadrant)
            rho = I(ra, rb)
            self._mid[key] = (rho * dx, rho * dy, ra, rb)
        return self._mid[key]

    def _piece_lower(self, x: float, y: float, pc) -> float:
        """max(box bound, mean-value bound): D(t) >= D(t_mid) - |D'|max * dt/2 with D = squared distance."""
        box_lb = self._box_lower(x, y, pc.x, pc.y)
        bx, by = self._mid_box(pc)[:2]
        lm = self._box_lower(x, y, bx, by)
        ex, ey = pc.rho * pc.dirx - x, pc.rho * pc.diry - y
        vx, vy = pc.rho_d * pc.dirx + pc.rho * pc.ddirx, pc.rho_d * pc.diry + pc.rho * pc.ddiry
        dmax = (2.0 * (ex * vx + ey * vy)).abs_max()
        d2 = (I.of(lm).sq() - I.of(dmax) * I.of(float(pc.t1 - pc.t0) / 2)).lo
        return max(box_lb, I.of(d2).sqrt().lo if d2 > 0 else 0.0)

    def project(self, x: float, y: float, tol: float = PROJECTION_TOL) -> dict:
        """Certified near-nearest contour point: best-first branch and bound over curve pieces.

        d_hi: certified distance to a certified curve-point box (q_box, a ray-root bracket at a piece midpoint);
        d_lo: certified lower bound over all pieces (box and second-order mean-value bounds). q is the centre of
        q_box: an approximate nearest endpoint, not a certified nearest point. Ties keep the first witness in
        (lower bound, quadrant, t) order.
        """
        import heapq
        gx = np.maximum(0.0, np.maximum(self.xlo - x, x - self.xhi))
        gy = np.maximum(0.0, np.maximum(self.ylo - y, y - self.yhi))
        dl = np.sqrt(gx * gx + gy * gy)
        du = np.sqrt((self.cx - x) ** 2 + (self.cy - y) ** 2)
        q0, i0, ra0, rb0, (bx, by) = self.cands[int(np.argmin(du))]
        ub, best = self._box_upper(x, y, bx, by), (bx, by, q0, Fraction(i0, len(self.cands) // 4), ra0, rb0)
        near = np.nonzero(dl <= ub + 1e-6)[0]
        far = dl[dl > ub + 1e-6]
        far_lb = float(np.min(far)) - 1e-9 if far.size else math.inf
        heap = []

        def consider(pc):
            nonlocal ub, best
            mx, my, ra, rb = self._mid_box(pc)
            u = self._box_upper(x, y, mx, my)
            if u < ub:
                ub, best = u, (mx, my, pc.quadrant, (pc.t0 + pc.t1) / 2, ra, rb)
            lb_k = self._piece_lower(x, y, pc)
            if lb_k < ub:
                heapq.heappush(heap, (lb_k, pc.quadrant, pc.t0, pc.t1))

        for k in near:
            consider(self.ps[int(k)])
        splits = 0
        while heap and heap[0][0] < ub - tol and splits < PROJECTION_MAX_SPLITS:
            _, qd, t0, t1 = heapq.heappop(heap)
            splits += 1
            for k in range(4):
                consider(_piece(self.fld, qd, t0 + (t1 - t0) * k / 4, t0 + (t1 - t0) * (k + 1) / 4))
        while heap and heap[0][0] >= ub:
            heapq.heappop(heap)
        lb = max(0.0, min(far_lb, heap[0][0] if heap else ub, ub))
        bx, by, qd, t, ra, rb = best
        return {"q": _rep(bx, by), "q_box": [[bx.lo, bx.hi], [by.lo, by.hi]], "d_lo": lb, "d_hi": ub,
                "status": "certified" if ub - lb <= tol else "unresolved", "quadrant": qd, "t": [t.numerator, t.denominator],
                "ra": ra.hex(), "rb": rb.hex(), "splits": splits}


def evaluate(geom, value, n: int, r2: Fraction, eps: Fraction) -> Outcome:
    status, pts = parse_points(value, n)
    if status != EVALUATED:
        return Outcome(status, points=pts)
    try:
        fl = [(float(x), float(y)) for x, y in pts]
        residuals = [geom.value_float(x, y) for x, y in fl]
        loss = 0.0
        for v in residuals:
            loss += abs(v)
    except OverflowError:
        return Outcome(OBJECTIVE_UNEVALUABLE, points=pts)
    if not math.isfinite(loss):
        return Outcome(OBJECTIVE_UNEVALUABLE, points=pts)
    dom = any(v < -1 or v > 1 for p in pts for v in p)
    exc = exclusion_violated(pts, r2)
    epsf = float(eps)
    bounds, g, unresolved = [], 0, []
    for k, (x, y) in enumerate(fl):
        if isinstance(geom, CircleGeometry):
            lo, hi = geom.bounds(x, y)
        else:
            lo, hi = geom.bounds(x, y, epsf)
        bounds.append((lo, hi))
        if Fraction(hi) <= eps:
            g += 1
        elif Fraction(lo) <= eps:
            unresolved.append(k)  # conservative noncredit, flagged for audit
    feasible = not dom and not exc
    q = g / n if feasible else 0.0
    passing = feasible and g >= -((-70 * n) // 100)
    return Outcome(EVALUATED, loss, dom, exc, pts, [abs(v) for v in residuals], bounds, g, q, feasible, passing, unresolved)
