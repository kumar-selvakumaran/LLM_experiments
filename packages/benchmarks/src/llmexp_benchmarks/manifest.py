"""Deterministic 12-curve manifest with certificates, and an exact-rational witness re-check for audit."""
import hashlib
import json
from fractions import Fraction

from .contour import (DEGREES, EPS, LENGTH_LEVELS, ORDINALS, R, ROOT_WIDTH, SPLITS, TRIALS, WITNESS_DIRS,
                      WITNESS_STARTS, Coeffs, Field, _rot, _unit, ceil_frac, certify, draw, seed_for)

SCHEMA = "e002-manifest/1"


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def curve_id(split: str, degree: int, ordinal: int) -> str:
    return f"{split}-d{degree}-o{ordinal}"


def generate(log=print) -> dict:
    records, seen = [], set()
    for split in SPLITS:
        for degree in DEGREES:
            for ordinal in ORDINALS:
                rejected, rec = [], None
                for trial in range(TRIALS):
                    co = draw(split, degree, ordinal, trial)
                    if co.key() in seen:
                        rejected.append({"trial": trial, "reason": "duplicate coefficient vector"})
                        continue
                    cert = certify(Field(co))
                    if not cert.accepted:
                        rejected.append({"trial": trial, "reason": cert.reason, "levels": cert.levels_tried})
                        continue
                    seen.add(co.key())
                    rec = {
                        "id": curve_id(split, degree, ordinal), "split": split, "degree": degree,
                        "ordinal": ordinal, "trial": trial, "seed": str(seed_for(split, degree, ordinal, trial)),
                        "coefficients": co.to_json(), "radius": [R.numerator, R.denominator],
                        "eps": [EPS.numerator, EPS.denominator], "N": cert.n, "K": ceil_frac(70 * cert.n, 100),
                        "Lb": cert.lb, "Ub": cert.ub, "length_upper": cert.length_upper.hex(),
                        "length_upper_decimal": repr(cert.length_upper), "length_level": cert.level,
                        "levels_tried": cert.levels_tried,
                        "witness": {"directions_per_quadrant": WITNESS_DIRS, "start": cert.wit.start,
                                    "points": [[q, i, ra.hex(), rb.hex()] for q, i, ra, rb in cert.wit.points]},
                        "precision": {"root_width": ROOT_WIDTH, "length_levels": list(LENGTH_LEVELS),
                                      "witness_starts": WITNESS_STARTS, "arithmetic": "binary64 outward rounding"},
                        "rejected_trials": rejected,
                    }
                    rec["digest"] = sha256(canonical(rec))
                    log(f"{rec['id']}: trial {trial} N={cert.n} Lb={cert.lb} Ub={cert.ub} level={cert.level} rejected={len(rejected)}")
                    break
                if rec is None:
                    raise RuntimeError(f"no certified curve for {split} d{degree} o{ordinal} within {TRIALS} trials")
                records.append(rec)
    m = {"schema": SCHEMA, "curves": records}
    m["digest"] = sha256(canonical(records))
    return m


def exact_witness_check(rec: dict) -> dict:
    """Independent exact check: each witness bracket straddles the root, and all boxes are >= r apart."""
    co = Coeffs.from_json(rec["coefficients"])
    fld = Field(co)
    r2 = Fraction(*rec["radius"]) ** 2
    boxes, sign_ok = [], True
    for q, i, ra_h, rb_h in rec["witness"]["points"]:
        dx, dy = _rot(*_unit(Fraction(i, rec["witness"]["directions_per_quadrant"])), q)
        ra, rb = Fraction(float.fromhex(ra_h)), Fraction(float.fromhex(rb_h))
        if not (fld.value_exact(ra * dx, ra * dy) < 0 < fld.value_exact(rb * dx, rb * dy)):
            sign_ok = False
        xs, ys = (ra * dx, rb * dx), (ra * dy, rb * dy)
        boxes.append((min(xs), max(xs), min(ys), max(ys)))
    pairs_ok, min_gap2 = True, None
    for a in range(len(boxes)):
        for b in range(a + 1, len(boxes)):
            x1, x2, y1, y2 = boxes[a]
            u1, u2, v1, v2 = boxes[b]
            gx = max(Fraction(0), u1 - x2, x1 - u2)
            gy = max(Fraction(0), v1 - y2, y1 - v2)
            g2 = gx * gx + gy * gy
            min_gap2 = g2 if min_gap2 is None else min(min_gap2, g2)
            if g2 < r2:
                pairs_ok = False
    lb = len(boxes)
    return {"lb": lb, "brackets_ok": sign_ok, "pairs_ok": pairs_ok, "min_gap2": float(min_gap2),
            "n_le_lb": rec["N"] <= lb, "lb_le_ub": lb <= rec["Ub"],
            "n_ok": 70 <= rec["N"] <= 100 and rec["N"] == ceil_frac(95 * rec["Ub"], 100)}
