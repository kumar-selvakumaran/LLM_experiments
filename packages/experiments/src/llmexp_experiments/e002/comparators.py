"""Section 5 numeric comparators. They see only the public aggregate feedback text, never private scores."""
import random
from fractions import Fraction

from llmexp_benchmarks import scorer as bs

from .fixtures import separated_sample

NONADAPTIVE, ADAPTIVE = "nonadaptive", "adaptive"


def oracle(geom, n, r2, eps):
    used = [0]

    def submit(points):
        used[0] += 1
        return bs.format_feedback(bs.evaluate(geom, points, n, r2, eps), used[0])

    def charge():
        used[0] += 1
    return submit, charge


def parse(feedback: str):
    lines = feedback.split("\n")
    loss = float(lines[0].split(": ", 1)[1]) if lines[0].startswith("Total loss: ") else None
    return loss, loss is not None and lines[1] == bs.OK_MSG


def in_domain(p) -> bool:
    return -1.0 <= p[0] <= 1.0 and -1.0 <= p[1] <= 1.0


def run(kind: str, geom, n: int, r2: Fraction, eps: Fraction, seed: int, attempts: int = 100) -> list[dict]:
    rng = random.Random(seed)
    submit, charge = oracle(geom, n, r2, eps)
    inc, inc_loss, rows = None, None, []
    for a in range(1, attempts + 1):
        how = "sample"
        if kind == ADAPTIVE and a > 10 and inc is not None:
            sd = 0.20 + (0.02 - 0.20) * (a - 11) / 89
            k = rng.randrange(n)
            pts, how = [list(p) for p in inc], "unchanged_incumbent"
            for _ in range(100):
                cand = [inc[k][0] + rng.gauss(0.0, sd), inc[k][1] + rng.gauss(0.0, sd)]
                trial = [list(p) for p in inc]
                trial[k] = cand
                if in_domain(cand) and not bs.exclusion_violated(trial, r2):
                    pts, how = trial, f"perturb[{k}] sd={sd:.6f}"
                    break
        else:
            pts, _ = separated_sample(rng, n, r2)
        if pts is None:
            charge()
            rows.append({"attempt": a, "how": "sampler_failure", "points": None, "feedback": None, "loss": None,
                         "feasible": False, "incumbent_loss": inc_loss})
            continue
        fb = submit(pts)
        loss, feasible = parse(fb)
        if feasible and (inc_loss is None or loss < inc_loss):
            inc, inc_loss = pts, loss
        rows.append({"attempt": a, "how": how, "points": pts, "feedback": fb, "loss": loss, "feasible": feasible,
                     "incumbent_loss": inc_loss})
    return rows
