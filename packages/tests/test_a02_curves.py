"""A02: correct hidden curves and packability (spec 2, 8.4 manifest, 8.5 row A02)."""
import math
import string
from collections import Counter
from fractions import Fraction

from llmexp_benchmarks import manifest as mf
from llmexp_benchmarks.contour import R, Coeffs, Field, certify, draw, length_upper, pieces, seed_for
from llmexp_experiments.e002 import prompt


def ceil_div(a, b):
    return -((-a) // b)


def test_layout_and_unique_coefficients(manifest):
    """A02: 12 curves, 4 per split, 2 per degree within each split (ordinals 1, 2), no duplicate coefficient vector."""
    recs = manifest["curves"]
    assert len(recs) == 12
    assert Counter(r["split"] for r in recs) == {"demo": 4, "cal": 4, "eval": 4}
    assert Counter((r["split"], r["degree"]) for r in recs) == {(s, d): 2 for s in ("demo", "cal", "eval") for d in (4, 6)}
    assert sorted((r["split"], r["degree"], r["ordinal"]) for r in recs) == sorted(
        (s, d, o) for s in ("demo", "cal", "eval") for d in (4, 6) for o in (1, 2))
    assert len({Coeffs.from_json(r["coefficients"]).key() for r in recs}) == 12


def test_certificates_and_target_rules(manifest):
    """A02: Lb<=M<=Ub (Ub=floor(Len_upper/r)), Lb>=N, 70<=N<=100, N=ceil(.95 Ub), K=ceil(.70 N), exact rational
    witness re-check (brackets straddle the root, pairwise box gaps >= r)."""
    for r in manifest["curves"]:
        assert r["radius"] == [1, 25] and r["eps"] == [1, 500]
        assert r["Ub"] == math.floor(Fraction(float.fromhex(r["length_upper"])) / R)
        assert r["N"] == ceil_div(95 * r["Ub"], 100) and 70 <= r["N"] <= 100
        assert r["K"] == ceil_div(70 * r["N"], 100)
        assert r["N"] <= r["Lb"] <= r["Ub"] and r["Lb"] == len(r["witness"]["points"])
        x = mf.exact_witness_check(r)
        assert x["brackets_ok"] and x["pairs_ok"] and x["n_le_lb"] and x["lb_le_ub"] and x["n_ok"], (r["id"], x)
        assert x["min_gap2"] >= float(R * R)


def test_digests_recompute(manifest):
    """A02 recompute from manifests: per-record digests and the manifest digest match the canonical bytes."""
    recs = manifest["curves"]
    assert manifest["schema"] == mf.SCHEMA
    assert manifest["digest"] == mf.sha256(mf.canonical(recs))
    for r in recs:
        assert r["digest"] == mf.sha256(mf.canonical({k: v for k, v in r.items() if k != "digest"}))


def test_deterministic_regeneration(manifest):
    """A02 deterministic regeneration: SHA-256 seeds and coefficient draws reproduce every record; one curve's
    certificate (N, Lb, Ub, length bound, witness) is recomputed in full."""
    for r in manifest["curves"]:
        assert r["seed"] == str(seed_for(r["split"], r["degree"], r["ordinal"], r["trial"]))
        co = draw(r["split"], r["degree"], r["ordinal"], r["trial"])
        assert co.to_json() == r["coefficients"]
        assert (co.p == 0 and co.q == 0) == (r["degree"] == 4)
    r = next(r for r in manifest["curves"] if r["id"] == "demo-d4-o1")
    cert = certify(Field(Coeffs.from_json(r["coefficients"])))
    assert cert.accepted
    assert (cert.n, cert.lb, cert.ub, cert.level, cert.length_upper.hex()) == (
        r["N"], r["Lb"], r["Ub"], r["length_level"], r["length_upper"])
    assert [[q, i, a.hex(), b.hex()] for q, i, a, b in cert.wit.points] == r["witness"]["points"]


def test_rejected_trials_recorded(manifest):
    """A02 early rejected trials: every earlier trial is recorded with a reason; certificate rejections reproduce
    their recorded coarsest-level length bound and the recorded N rule failure."""
    for r in manifest["curves"]:
        assert [x["trial"] for x in r["rejected_trials"]] == list(range(r["trial"]))
        for x in r["rejected_trials"]:
            assert x["reason"]
            if x["reason"] == "duplicate coefficient vector":
                continue
            first = x["levels"][0]
            co = draw(r["split"], r["degree"], r["ordinal"], x["trial"])
            lu = length_upper(pieces(Field(co), first["level"]))
            ub = math.floor(Fraction(lu) / R)
            assert (lu.hex(), ub, ceil_div(95 * ub, 100)) == (first["length_upper"], first["ub"], first["n"])
            if "outside" in x["reason"]:
                assert all(not 70 <= lv["n"] <= 100 for lv in x["levels"])


def test_prompt_has_no_hidden_references(manifest):
    """A02 no hidden references in request: the user template depends only on public N, r, A, eps, K; no seed,
    witness or coefficient value can enter it."""
    fields = {f for _, f, _, _ in string.Formatter().parse(prompt.USER_TEMPLATE) if f}
    assert fields == {"N", "r", "A", "eps", "K"}
    assert prompt.user_message(85).count("At least 60 correct points") == 1
    for r in manifest["curves"]:
        msg = prompt.user_message(r["N"])
        assert msg == prompt.USER_TEMPLATE.format(N=r["N"], r="0.04", A=100, eps="0.002", K=r["K"])
        assert r["seed"] not in msg
        assert not any(p[2] in msg or p[3] in msg for p in r["witness"]["points"])
        assert prompt.SYSTEM not in msg and "seed" not in msg.lower()
